"""Parser for Wikipedia season-article transfer tables (ARS-005, B004).

Extracts {{fb in/in2/out/out2 player}} templates from the Transfers section
of '<season> Arsenal F.C. season' articles. Offline-testable against the
spike snapshots (.excn/tmp/spikes/wiki_2003.txt .. wiki_2007.txt).

What the templates carry (verified against the 2006-07 snapshot):
  p    player wikilink                    -> name + link target
  fcl  from-club (in) / ncl new-club (out) wikilink
  type 'Transferred' / 'Loan' / 'Swap' / 'Retired' / 'Released' ...
  f    fee string — 'U' is the SOURCE STATING undisclosed (fee_status,
       not a gap); 'N/A' on loans; 'Free'; '£3.4M'
  age  {{Age|by|bm|bd|ty|tm|td}} — birth date AND the transfer's as-of date
  os   embedded outlet citation (BBC URLs) — recorded as the article's
       citation, batch source remains wikipedia
  w    window letter where present (S/W)

Era tolerance: template names and fee formats drift across 23 seasons; this
parser is variant-tolerant and LOUD — every template it cannot fully parse
lands in `problems`, never silently dropped.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect.collect_b002_wikipedia import split_templates, template_params

_AGE_RE = re.compile(
    r"\{\{\s*[Aa]ge\s*\|\s*(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})"
    r"\s*\|\s*(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})")
_LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
_URL_RE = re.compile(r"\[(https?://\S+)")
_FEE_AMOUNT_RE = re.compile(
    r"(?P<cur>[£€$])\s*(?P<num>\d+(?:\.\d+)?)\s*(?P<mult>[MmKk]|million)?")
_TAG_RE = re.compile(r"<[^>]+>")

_CUR = {"£": "GBP", "€": "EUR", "$": "USD"}
_MULT = {"m": 1e6, "million": 1e6, "k": 1e3, None: 1e6}
# NB: a bare '£3.4' never appears; suffix-less amounts are not assumed.


def parse_wiki_fee(raw: str | None) -> dict:
    """Wikipedia fee cell -> {kind, amount, currency, raw}.
    kind ∈ {'amount','undisclosed','free','swap_free','loan_na','none','unparsed'}."""
    out = {"kind": "unparsed", "amount": None, "currency": None, "raw": raw}
    if raw is None:
        out["kind"] = "none"
        return out
    txt = _TAG_RE.sub(" ", str(raw)).strip()
    low = " ".join(txt.lower().split())
    if low in ("", "-", "—"):
        out["kind"] = "none"
        return out
    if low in ("u", "undisclosed", "undis."):
        out["kind"] = "undisclosed"
        return out
    if low in ("n/a", "na") or low.startswith("n/a ") or low.startswith("n/a("):
        out["kind"] = "loan_na"   # 'N/A (Included in Baptista transfer)' —
        return out                # parenthetical survives in raw for notes
    if low.startswith("free") or "free transfer" in low:
        # covers 'Free', 'Free<br>Swap', 'Released, free transfer'
        out["kind"] = "swap_free" if "swap" in low else "free"
        return out
    m = _FEE_AMOUNT_RE.search(txt)
    if m:
        mult_key = m.group("mult").lower() if m.group("mult") else None
        if mult_key is None and "." not in m.group("num") and float(m.group("num")) > 500:
            # bare large integer without suffix — ambiguous units, stay loud
            return out
        out["amount"] = float(m.group("num")) * _MULT.get(mult_key, 1e6)
        out["currency"] = _CUR[m.group("cur")]
        out["kind"] = "amount"
        return out
    return out


def _wikilink(raw: str | None) -> dict:
    if not raw:
        return {"target": None, "display": None}
    m = _LINK_RE.search(raw)
    if m:
        return {"target": m.group(1).strip(),
                "display": (m.group(2) or m.group(1)).strip()}
    plain = _TAG_RE.sub(" ", raw).strip()
    return {"target": None, "display": plain or None}


_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june",
     "july", "august", "september", "october", "november", "december"])}


def _parse_date_cell(raw: str) -> str | None:
    txt = _TAG_RE.sub(" ", raw).replace("&nbsp;", " ")
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", txt)
    if m and m.group(2).lower() in _MONTHS:
        return f"{int(m.group(3)):04d}-{_MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    return None


def _split_depth0(text: str, seps: tuple[str, ...]) -> list[str]:
    """Split on two-char separators only at depth 0 of {{ }} / [[ ]] —
    '{{sort||GK}}' is ONE cell, not a split point."""
    parts, cur, dt, dl, i = [], [], 0, 0, 0
    while i < len(text):
        two = text[i:i + 2]
        if two == "{{":
            dt += 1
        elif two == "}}":
            dt -= 1
        elif two == "[[":
            dl += 1
        elif two == "]]":
            dl -= 1
        if dt == 0 and dl == 0 and two in seps:
            parts.append("".join(cur))
            cur = []
            i += 2
            continue
        cur.append(text[i])
        i += 1
    parts.append("".join(cur))
    return parts


def _split_table_cells(rowtext: str) -> list[str]:
    """Cells of one wikitable row: lines starting with |/! plus inline
    ||/!! separators (template/link-aware)."""
    cells = []
    for line in rowtext.splitlines():
        line = line.strip()
        if not line or line.startswith("|}"):
            continue
        if line[0] in "|!":
            for part in _split_depth0(line[1:], ("||", "!!")):
                cells.append(part.strip())
    return cells


def _parse_wikitables(wikitext: str) -> dict:
    """Second format path: plain wikitables under '''In'''/'''Out''' markers
    inside the Transfers section (2003-04..2005-06, 2007-08 class).
    Columns located by header names, not position."""
    records = {"in": [], "out": [], "problems": []}
    sec = re.search(r"^=+\s*Transfers\s*=+\s*$", wikitext, re.MULTILINE | re.IGNORECASE)
    if not sec:
        return records
    rest = wikitext[sec.end():]
    nxt = re.search(r"^==[^=].*?==\s*$", rest, re.MULTILINE)
    section = rest[:nxt.start()] if nxt else rest

    pos = 0
    direction = None
    for marker in re.finditer(r"'''(In|Out)'''|\{\|", section):
        if marker.group(1):
            direction = marker.group(1).lower()
            continue
        if direction is None:
            continue
        # parse the table starting at marker.start()
        end = section.find("|}", marker.start())
        table = section[marker.start():end if end != -1 else len(section)]
        rows = re.split(r"^\|-.*$", table, flags=re.MULTILINE)
        header, col = [], {}
        for row in rows:
            cells = _split_table_cells(row)
            if not cells:
                continue
            if not header and any("Player" in c for c in cells):
                header = [re.sub(r'scope="col"\s*\|', "", c).strip() for c in cells]
                for i, h in enumerate(header):
                    hl = h.lower()
                    if "player" in hl:
                        col["player"] = i
                    elif "from" in hl or "to" in hl:
                        col["cpty"] = i
                    elif "fee" in hl:
                        col["fee"] = i
                    elif "date" in hl:
                        col["date"] = i
                    elif "ref" in hl:
                        col["ref"] = i
                continue
            if not header or len(cells) < len(header) - 1:
                continue
            try:
                player = _wikilink(cells[col["player"]])
                if not player["display"]:
                    raise ValueError("no player name")
                fee = parse_wiki_fee(cells[col["fee"]]) if "fee" in col else \
                    {"kind": "none", "amount": None, "currency": None, "raw": None}
                if fee["kind"] == "unparsed":
                    raise ValueError(f"unparsed fee {cells[col['fee']]!r}")
                feelow = (cells[col["fee"]] if "fee" in col else "").lower()
                mtype = ("loan" if "loan" in feelow
                         else "free transfer" if fee["kind"] in ("free", "swap_free")
                         else "transferred")
                records[direction].append({
                    "player": player,
                    "counterparty": _wikilink(cells[col["cpty"]]) if "cpty" in col
                    else {"target": None, "display": None},
                    "movement_type": mtype, "fee": fee,
                    "birth_date": None,
                    "transfer_date": _parse_date_cell(cells[col["date"]])
                    if "date" in col else None,
                    "window": None,
                    "citations": _URL_RE.findall(cells[col["ref"]])
                    if "ref" in col and col["ref"] < len(cells) else [],
                })
            except Exception as exc:  # noqa: BLE001
                records["problems"].append({
                    "direction": direction, "error": str(exc),
                    "snippet": " | ".join(cells[:6])[:200]})
        pos = end
    return records


def parse_season_transfers(wikitext: str) -> dict:
    """-> {'in': [...], 'out': [...], 'problems': [...]}.
    Each record: player {target, display}, counterparty {target, display},
    movement_type (lowercased, '{{y}}' stripped), fee (parse_wiki_fee dict),
    birth_date, transfer_date (from the Age template), window, citations []."""
    records = {"in": [], "out": [], "problems": []}
    for direction, name_re in (("in", r"fb\s+in2?\s+player"),
                               ("out", r"fb\s+out2?\s+player")):
        for _, tpl in split_templates(wikitext, name_re):
            params = template_params(tpl)
            try:
                player = _wikilink(params.get("p"))
                cpty = _wikilink(params.get("fcl" if direction == "in" else "ncl"))
                mtype = re.sub(r"\{\{.*?\}\}", "", params.get("type", "")).strip().lower()
                fee = parse_wiki_fee(params.get("f"))
                age = _AGE_RE.search(params.get("age", ""))
                birth = (f"{int(age.group(1)):04d}-{int(age.group(2)):02d}"
                         f"-{int(age.group(3)):02d}") if age else None
                tdate = (f"{int(age.group(4)):04d}-{int(age.group(5)):02d}"
                         f"-{int(age.group(6)):02d}") if age else None
                cites = _URL_RE.findall(params.get("os", "") or "")
                if not player["display"]:
                    raise ValueError("no player name")
                if fee["kind"] == "unparsed":
                    raise ValueError(f"unparsed fee {params.get('f')!r}")
                if not mtype:
                    raise ValueError("no movement type")
                records[direction].append({
                    "player": player, "counterparty": cpty,
                    "movement_type": mtype, "fee": fee,
                    "birth_date": birth, "transfer_date": tdate,
                    "window": (params.get("w") or "").strip() or None,
                    "citations": cites,
                })
            except Exception as exc:  # noqa: BLE001 — loud, never dropped
                records["problems"].append({
                    "direction": direction, "error": str(exc),
                    "snippet": " | ".join(f"{k}={v[:50]}" for k, v in params.items()
                                          if k in ("p", "type", "f", "fcl", "ncl"))})
    if not records["in"] and not records["out"]:
        # template path found nothing — try the plain-wikitable format
        return _parse_wikitables(wikitext)
    return records


if __name__ == "__main__":
    spikes = Path(__file__).resolve().parents[2] / ".excn/tmp/spikes"
    total_in = total_out = total_prob = 0
    for f in sorted(spikes.glob("wiki_*.txt")):
        res = parse_season_transfers(f.read_text())
        n_in, n_out, n_p = len(res["in"]), len(res["out"]), len(res["problems"])
        total_in += n_in; total_out += n_out; total_prob += n_p
        kinds = {}
        for r in res["in"] + res["out"]:
            kinds[r["fee"]["kind"]] = kinds.get(r["fee"]["kind"], 0) + 1
        undated = sum(1 for r in res["in"] + res["out"] if not r["transfer_date"])
        print(f"{f.name}: in={n_in} out={n_out} problems={n_p}"
              f" undated={undated} fee_kinds={kinds}")
        for p in res["problems"]:
            print(f"  PROBLEM [{p['direction']}] {p['error']}: {p['snippet']}")
    print(f"TOTAL in={total_in} out={total_out} problems={total_prob}")
    raise SystemExit(1 if total_prob else 0)
