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
from collect.collect_b002_wikipedia import (heading_chain, split_templates,
                                            template_params)

_AGE_RE = re.compile(
    r"\{\{\s*[Aa]ge\s*\|\s*(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})"
    r"\s*\|\s*(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})")
_LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
_URL_RE = re.compile(r"\[(https?://\S+)")
_FEE_AMOUNT_RE = re.compile(
    r"(?P<cur>[£€$])\s*(?P<num>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*"
    r"(?P<mult>[MmKk]|million)?")
_TAG_RE = re.compile(r"<[^>]+>")
_REF_RE = re.compile(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", re.DOTALL)
_ROWSPAN_RE = re.compile(r'rowspan\s*=\s*"?(\d+)"?', re.IGNORECASE)

_CUR = {"£": "GBP", "€": "EUR", "$": "USD"}
_MULT = {"m": 1e6, "million": 1e6, "k": 1e3, None: 1e6}
# NB: a bare '£3.4' never appears; suffix-less amounts are not assumed.


def _scrub_templates(text: str) -> str:
    """Remove ALL top-level {{...}} blocks (efn/small/flagicon annotations).
    Safe for fee cells: no fee VALUE lives inside a template there."""
    out, depth, i = [], 0, 0
    while i < len(text):
        two = text[i:i + 2]
        if two == "{{":
            depth += 1
            i += 2
            continue
        if two == "}}" and depth:
            depth -= 1
            i += 2
            continue
        if depth == 0:
            out.append(text[i])
        i += 1
    return "".join(out)


def parse_wiki_fee(raw: str | None) -> dict:
    """Wikipedia fee cell -> {kind, amount, currency, raw}.
    kind ∈ {'amount','undisclosed','free','swap_free','loan_na',
    'end_of_contract','training_compensation','none','unparsed'}."""
    out = {"kind": "unparsed", "amount": None, "currency": None, "raw": raw}
    if raw is None:
        out["kind"] = "none"
        return out
    txt = _scrub_templates(_TAG_RE.sub(" ", _REF_RE.sub(" ", str(raw))))
    txt = txt.replace("''", "").strip()
    low = " ".join(txt.lower().split())
    if low in ("", "-", "—"):
        out["kind"] = "none"
        return out
    if low in ("u", "undisclosed", "undis.") or low.startswith("undisclosed"):
        # 'Undisclosed (~£800,000)' stays undisclosed — the parenthetical is
        # outlet speculation, preserved in raw for annotation, never a value
        out["kind"] = "undisclosed"
        return out
    if low in ("n/a", "na") or low.startswith("n/a ") or low.startswith("n/a("):
        out["kind"] = "loan_na"   # 'N/A (Included in Baptista transfer)' —
        return out                # parenthetical survives in raw for notes
    if low.startswith("free") or "free transfer" in low:
        # covers 'Free', 'Free<br>Swap', 'Released, free transfer'
        out["kind"] = "swap_free" if "swap" in low else "free"
        return out
    if low in ("released", "contract terminated", "end of contract",
               "retired", "mutual consent") or low.startswith("released"):
        # fee-column vocabulary for no-fee departures (2018-21 class)
        out["kind"] = "end_of_contract"
        return out
    if low.startswith("training compensation"):
        out["kind"] = "training_compensation"   # mandated youth payment,
        return out                              # amount unstated by source
    if low.startswith("swap"):
        out["kind"] = "swap"                    # player exchange, no cash fee
        return out                              # stated (Mkhitaryan/Sánchez)
    m = _FEE_AMOUNT_RE.search(txt)
    if m:
        num_raw = m.group("num")
        mult_key = m.group("mult").lower() if m.group("mult") else None
        if "," in num_raw:                      # '£800,000' — exact units
            out["amount"] = float(num_raw.replace(",", ""))
        elif mult_key is None and "." not in num_raw and float(num_raw) > 500:
            return out                          # bare big int, ambiguous — loud
        else:
            out["amount"] = float(num_raw) * _MULT.get(mult_key, 1e6)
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


_MONTH_NAMES = ["january", "february", "march", "april", "may", "june",
                "july", "august", "september", "october", "november", "december"]
_MONTHS = {m: i + 1 for i, m in enumerate(_MONTH_NAMES)}
_MONTHS.update({m[:3]: i + 1 for i, m in enumerate(_MONTH_NAMES)})  # 'Sep' class


def _parse_date_cell(raw: str) -> str | None:
    txt = _TAG_RE.sub(" ", raw).replace("&nbsp;", " ")
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", txt)
    if m and m.group(2).lower() in _MONTHS:
        return f"{int(m.group(3)):04d}-{_MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    return None


def _split_depth0(text: str, seps: tuple[str, ...]) -> list[str]:
    """Split on separators (1 or 2 chars) only at depth 0 of {{ }} / [[ ]] —
    '{{sort||GK}}' is ONE cell, not a split point. Longer separators match
    first, so '|' as a separator never splits inside a '||'."""
    parts, cur, dt, dl, i = [], [], 0, 0, 0
    ordered = sorted(seps, key=len, reverse=True)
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
        if dt == 0 and dl == 0:
            hit = next((s for s in ordered if text[i:i + len(s)] == s), None)
            if hit:
                # don't split a bare '|' that is half of a '||'
                if not (hit == "|" and (text[i:i + 2] == "||"
                                        or (i > 0 and text[i - 1] == "|"))):
                    parts.append("".join(cur))
                    cur = []
                    i += len(hit)
                    continue
        cur.append(text[i])
        i += 1
    parts.append("".join(cur))
    return parts


def _strip_cell_attrs(cell: str) -> str:
    """Wikitable cells may carry attribute prefixes:
    'style="..." data-sort-value="X" | content' — keep the content."""
    parts = _split_depth0(cell, ("|",))
    if len(parts) > 1 and "=" in parts[0] and "[[" not in parts[0]:
        return "|".join(parts[1:]).strip()
    return cell


def _split_table_cells_raw(rowtext: str) -> list[str]:
    """Cells of one wikitable row, attribute prefixes RETAINED (rowspan
    detection needs them). Caption lines ('|+ ...') are table metadata,
    not cells — counting one shifted every column index by +1 (the
    2014-15 dts-in-fee class)."""
    cells = []
    for line in rowtext.splitlines():
        line = line.strip()
        if not line or line.startswith("|}") or line.startswith("|+"):
            continue
        if line[0] in "|!":
            for part in _split_depth0(line[1:], ("||", "!!")):
                cells.append(part.strip())
    return cells


def _is_header_row(cells: list[str]) -> bool:
    return any(re.fullmatch(r"(Player|Name)", c.strip()) or "Player" in c
               for c in cells)


def _split_table_cells(rowtext: str) -> list[str]:
    """Cells of one wikitable row, attribute prefixes stripped."""
    return [_strip_cell_attrs(c) for c in _split_table_cells_raw(rowtext)]


def _grid_rows(rows: list[str]) -> list[list[str]]:
    """Data rows as a rowspan-resolved grid: a cell with rowspan=N repeats
    into the next N-1 rows at the same column index. Without this, a merged
    date cell shifts every later column (fee lands on Ref — the Guendouzi
    class). Header rows (containing 'Player') are excluded."""
    grid: list[list[str]] = []
    carry: dict[int, tuple[int, str]] = {}
    for row in rows:
        raw = _split_table_cells_raw(row)
        if not raw:
            continue
        stripped_probe = [_strip_cell_attrs(c) for c in raw]
        if _is_header_row(stripped_probe):
            carry = {}
            continue
        out_row: list[str] = []
        it = iter(raw)
        col = 0
        pending = dict(carry)
        while True:
            if col in pending:
                remaining, val = pending.pop(col)
                out_row.append(val)
                if remaining > 1:
                    carry[col] = (remaining - 1, val)
                else:
                    carry.pop(col, None)
                col += 1
                continue
            nxt = next(it, None)
            if nxt is None:
                break
            m = _ROWSPAN_RE.search(nxt)
            val = _strip_cell_attrs(nxt)
            if m and int(m.group(1)) > 1:
                carry[col] = (int(m.group(1)) - 1, val)
            out_row.append(val)
            col += 1
        if out_row:
            grid.append(out_row)
    return grid


_DIR_IN_RE = re.compile(
    r"\b(in|transfers? in|loans? in|loan returns?|arrivals|signings)\b", re.I)
_DIR_OUT_RE = re.compile(
    r"\b(out|transfers? out|loans? out|released|departures)\b", re.I)


def _classify_direction(label: str) -> str | None:
    if _DIR_OUT_RE.search(label):
        return "out"
    if _DIR_IN_RE.search(label):
        return "in"
    return None


def _parse_wikitables(wikitext: str) -> dict:
    """Wikitable path, all eras: walk EVERY wikitable in the article whose
    header row carries Player + Transferred from/to columns; classify
    direction from the nearest preceding heading or '''In'''/'''Out''' bold
    marker; record the heading chain per record (lets review filter
    first-team vs scholar sections). Columns located by header names."""
    records = {"in": [], "out": [], "problems": []}

    markers = [(m.start(), m.group(1)) for m in
               re.finditer(r"'''(In|Out)'''", wikitext)]

    for tm in re.finditer(r"^\{\|", wikitext, re.MULTILINE):
        start = tm.start()
        end = wikitext.find("\n|}", start)
        table = wikitext[start:end if end != -1 else len(wikitext)]
        rows = re.split(r"^\|-.*$", table, flags=re.MULTILINE)

        # locate header row + column map. Priority order matters: exact
        # 'from'/'to' tests run before the date test so 'Date from'
        # (2018-19 class) maps to date, not counterparty — while an
        # Injuries table ('Player' + 'Date from', no counterparty) still
        # yields no cpty and is skipped.
        header, col = [], {}
        for row in rows:
            cells = _split_table_cells(row)
            if not cells or not _is_header_row(cells):
                continue
            cand_header = [re.sub(r'scope="(col|row)"\s*\|', "", c).strip()
                           for c in cells]
            cand_col: dict = {}
            for i, h in enumerate(cand_header):
                hl = re.sub(r"\{\{abbr\|([^|}]*)\|[^}]*\}\}", r"\1", h)
                hl = " ".join(hl.lower().split())
                if hl in ("player", "name") or "player" in hl:
                    cand_col.setdefault("player", i)
                elif hl in ("from", "to") or re.search(
                        r"transferred (from|to)|previous club|new club", hl):
                    cand_col.setdefault("cpty", i)
                elif "fee" in hl:
                    cand_col.setdefault("fee", i)
                elif "date" in hl:
                    cand_col.setdefault("date", i)
                elif "ref" in hl:
                    cand_col.setdefault("ref", i)
                elif hl == "team":
                    cand_col.setdefault("scope", i)
            if "player" in cand_col and "cpty" in cand_col:
                header, col = cand_header, cand_col
                break
        if "player" not in col or "cpty" not in col:
            continue  # not a transfer table (squad stats, injuries, ...)

        chain = heading_chain(wikitext, start)
        chain_str = " / ".join(chain)
        # direction priority: table caption ('|+ Transfers in', 2014-15
        # class) > most specific classifying heading > nearest preceding
        # '''In'''/'''Out''' bold marker.
        caption_m = re.search(r"^\|\+\s*(.+)$", table, re.MULTILINE)
        caption = caption_m.group(1).strip() if caption_m else None
        direction = _classify_direction(caption) if caption else None
        if direction is None:
            for h in reversed(chain):
                direction = _classify_direction(h)
                if direction:
                    break
        if direction is None:
            prior = [d for off, d in markers if off < start]
            direction = prior[-1].lower() if prior else None
        if caption:
            chain_str = f"{chain_str} / {caption}"

        # Silent-drop guard (B005 lesson — the 2025-26 richer-format table
        # dropped Gyökeres/Mosquera with no problem flag): count candidate
        # data rows (a [[player link]] in the player column) and compare to
        # records emitted for THIS table. A shortfall = grid walker skipped
        # rows; surfaced loudly, never silent.
        cand_player_rows = sum(
            1 for cells in _grid_rows(rows)
            if len(cells) > col["player"] and _LINK_RE.search(cells[col["player"]]))
        emitted_before = len(records[direction or "in"]) + len(records["problems"])
        if direction is None:
            records["problems"].append({
                "direction": "?", "error": "transfer table with no In/Out context",
                "snippet": chain_str[:160]})
            continue

        for cells in _grid_rows(rows):
            if len(cells) < max(col.values()) + 1 and len(cells) < len(header) - 1:
                continue
            try:
                player = _wikilink(cells[col["player"]])
                if not player["display"]:
                    raise ValueError("no player name")
                fee = parse_wiki_fee(cells[col["fee"]]) if "fee" in col \
                    and col["fee"] < len(cells) else \
                    {"kind": "none", "amount": None, "currency": None, "raw": None}
                if fee["kind"] == "unparsed":
                    raise ValueError(f"unparsed fee {cells[col['fee']]!r}")
                feelow = (cells[col["fee"]] if "fee" in col
                          and col["fee"] < len(cells) else "").lower()
                low_chain = chain_str.lower()
                mtype = ("loan" if "loan" in feelow or "loan" in low_chain
                         else "free transfer" if fee["kind"] in ("free", "swap_free")
                         else "transferred")
                records[direction].append({
                    "player": player,
                    "counterparty": _wikilink(cells[col["cpty"]])
                    if col["cpty"] < len(cells) else {"target": None, "display": None},
                    "movement_type": mtype, "fee": fee,
                    "birth_date": None,
                    "transfer_date": _parse_date_cell(cells[col["date"]])
                    if "date" in col and col["date"] < len(cells) else None,
                    "window": None,
                    "citations": _URL_RE.findall(cells[col["ref"]])
                    if "ref" in col and col["ref"] < len(cells) else [],
                    "section": chain_str,
                    "scope": _wikilink(cells[col["scope"]])["display"]
                    if "scope" in col and col["scope"] < len(cells) else None,
                })
            except Exception as exc:  # noqa: BLE001
                records["problems"].append({
                    "direction": direction, "error": str(exc),
                    "snippet": (chain_str + " :: " + " | ".join(cells[:6]))[:220]})
        emitted = (len(records[direction or "in"]) + len(records["problems"])
                   - emitted_before)
        if emitted < cand_player_rows:
            records["problems"].append({
                "direction": direction,
                "error": f"SILENT-DROP guard: table has {cand_player_rows}"
                         f" player-link rows but only {emitted} emitted —"
                         f" grid walker skipped {cand_player_rows - emitted}",
                "snippet": chain_str[:160]})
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
