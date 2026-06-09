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
    The fee VALUE is first lifted OUT of value-bearing wrappers by
    _unwrap_fee_tpls, so scrubbing only removes annotation templates."""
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


# Sortable-column wrappers that carry the FEE VALUE as their display text — a
# blanket template scrub would delete the fee with the wrapper. Lift the display
# out FIRST. {{sort|sortkey|£12 million}} -> '£12 million' (Meireles, +64 other
# cohort cells); {{nowrap|£8m}} -> '£8m'; {{ntsh|0.0}}£75m already passes (ntsh
# is a hidden sort key with no display, scrubbed safely).
_SORT_FEE_RE = re.compile(r"\{\{\s*sort\s*\|[^|{}]*\|\s*([^{}]*?)\s*\}\}", re.I)
_NOWRAP_FEE_RE = re.compile(r"\{\{\s*nowrap\s*\|\s*([^{}]*?)\s*\}\}", re.I)


def _unwrap_fee_tpls(text: str) -> str:
    """Lift the fee value out of value-bearing display wrappers before scrub."""
    prev = None
    while prev != text:                        # nested wrappers, innermost first
        prev = text
        text = _SORT_FEE_RE.sub(r"\1", text)
        text = _NOWRAP_FEE_RE.sub(r"\1", text)
    return text


def parse_wiki_fee(raw: str | None) -> dict:
    """Wikipedia fee cell -> {kind, amount, currency, raw}.
    kind ∈ {'amount','undisclosed','free','swap_free','loan_na',
    'end_of_contract','training_compensation','none','unparsed'}."""
    out = {"kind": "unparsed", "amount": None, "currency": None, "raw": raw}
    if raw is None:
        out["kind"] = "none"
        return out
    txt = _scrub_templates(_unwrap_fee_tpls(
        _TAG_RE.sub(" ", _REF_RE.sub(" ", str(raw)))))
    # resolve wikilinks so a linked currency symbol sits adjacent to its digits:
    # '[[Pound sterling|£]]8 million' -> '£8 million' (else the ]] split the
    # symbol from the number and the amount regex missed it — a disclosed-fee
    # drop class: Meireles £8m, Matić £21m, De Bruyne £16.5m, ...)
    txt = re.sub(r"\[\[[^\]|]*\|([^\]]+)\]\]", r"\1", txt)   # [[X|Y]] -> Y
    txt = re.sub(r"\[\[([^\]]+)\]\]", r"\1", txt)            # [[X]] -> X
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
               "retired", "mutual consent", "mutual agreement",
               "mutual termination", "by mutual consent") or low.startswith(
                   "released") or low.startswith("mutual"):
        # fee-column vocabulary for no-fee departures (2018-21 class; Chelsea
        # 2009-10/2022-23 add 'mutual agreement'/'mutual termination')
        out["kind"] = "end_of_contract"
        return out
    if low.startswith("training compensation"):
        out["kind"] = "training_compensation"   # mandated youth payment,
        return out                              # amount unstated by source
    if low.startswith("tribunal") or "compensation fee" in low or low == "compensation":
        # Out-of-contract under-24 move whose fee a tribunal (PFCC) sets — the
        # cell states the MECHANISM, not a cash figure (Pogba->Juventus 2012).
        # A real compensation fee exists but this source does not quantify it:
        # recognized kind, amount unstated; staging maps to fee_status and
        # flags for historian. Additive — only reclassifies a former 'unparsed'.
        out["kind"] = "tribunal"
        return out
    if low.startswith("swap"):
        out["kind"] = "swap"                    # player exchange, no cash fee
        return out                              # stated (Mkhitaryan/Sánchez)
    if low == "none":                           # cell literally 'None' = no fee
        out["kind"] = "none"
        return out
    if low in ("unknown", "undisc", "undisc.", "n/k", "nk", "?"):
        out["kind"] = "undisclosed"
        return out
    if low in ("p/x", "px", "p/ex", "part exchange", "part-exchange", "exchange",
               "part deal", "part-deal", "part of deal", "part of a deal"):
        out["kind"] = "swap"                    # part-exchange, no cash fee
        return out
    if "loan" in low and not re.search(r"[£€$]\s*\d", txt):
        # 'Loan' / 'Six-month loan' / 'Season-long loan' / 'Loan return' /
        # 'Loan cancelled' — a loan with no cash fee stated in this cell. A
        # cell that DOES carry an amount ('Loan fee £5m') falls through to the
        # amount branch below (the no-digit guard).
        out["kind"] = "loan_na"
        return out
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
        # A multi-player COMBINED/total fee ('£30m (combined)' for Anderson +
        # Nani) must NOT be attributed in full to each player — that double-
        # counts spend. The amount is kept for reference but flagged non-
        # attributable; splitting to individuals would be inference (rule 5).
        if re.search(r"combined|in total|\(total\)|for both|for the (two|pair)", low):
            out["kind"] = "amount_combined"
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
    'style="..." data-sort-value="X" | content' — keep the content. Also strips a
    bare EMPTY leading attribute segment ('| Released' -> 'Released', a Chelsea
    2022-23 split artifact) so its content parses (else it fell to unparsed)."""
    parts = _split_depth0(cell, ("|",))
    if len(parts) > 1 and ("=" in parts[0] or parts[0].strip() == "") \
            and "[[" not in parts[0]:
        return "|".join(parts[1:]).strip()
    return cell


_OPEN_REF_RE = re.compile(r"<ref(?![^>]*/>)[^>]*>", re.I)


def _join_open_spans(text: str) -> str:
    """Join physical lines while a <ref>...</ref> or {{...}} is unclosed, so a
    multi-line cite ref INSIDE a cell isn't mis-split into phantom cells that
    shift every later column (the de Jong->Milan £3.1m drop: the ref's
    continuation line '| url=...' was read as a new cell, pushing the fee out)."""
    out, buf = [], ""
    for line in text.splitlines():
        buf = f"{buf} {line}" if buf else line
        open_ref = len(_OPEN_REF_RE.findall(buf)) - buf.count("</ref>")
        open_tpl = buf.count("{{") - buf.count("}}")
        if open_ref <= 0 and open_tpl <= 0:
            out.append(buf)
            buf = ""
    if buf:
        out.append(buf)
    return "\n".join(out)


def _split_table_cells_raw(rowtext: str) -> list[str]:
    """Cells of one wikitable row, attribute prefixes RETAINED (rowspan
    detection needs them). Caption lines ('|+ ...') are table metadata,
    not cells — counting one shifted every column index by +1 (the
    2014-15 dts-in-fee class). Multi-line cite refs are pre-joined so they
    stay within their own cell (the de Jong column-shift class)."""
    cells = []
    for line in _join_open_spans(rowtext).splitlines():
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
    r"\b(in|transfers? in|loans? in|loaned in|loan returns?|arrivals|signings)\b",
    re.I)
_DIR_OUT_RE = re.compile(
    r"\b(out|transfers? out|loans? out|loaned out|completed loans|loans completed"
    r"|returned loans|loan departures|released|departures)\b", re.I)
# 'Completed loans' / 'Returned loans' (Spurs 2010-11 class) are loans-OUT whose
# spell has ended — the player returns FROM an outward loan; they carry a 'Club'
# + 'Return Date' layout. Classed OUT + loan (verified against the data: 24/24
# rows are squad players sent out, e.g. Townsend->Ipswich, Bostock->Hull).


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
        player_only_header = None   # a Player-bearing header whose cpty col we
                                    # could NOT classify — fuels the loud guard
        for row in rows:
            cells = _split_table_cells(row)
            if not cells or not _is_header_row(cells):
                continue
            cand_header = [re.sub(r'scope="(col|row)"\s*\|', "", c).strip()
                           for c in cells]
            cand_col: dict = {}
            for i, h in enumerate(cand_header):
                hl = re.sub(r"\{\{abbr\|([^|}]*)\|[^}]*\}\}", r"\1", h)
                hl = re.sub(r"'{2,}", "", hl)     # strip bold/italic markup
                                                  # ('''From''' / ''To'' -> From/To)
                hl = " ".join(hl.lower().split())
                if hl in ("player", "name") or "player" in hl:
                    cand_col.setdefault("player", i)
                elif re.fullmatch(
                        r"(?:(?:from|to|old|new|subsequent|parent|previous|former)\s+)?club",
                        hl) or re.fullmatch(r"from|to", hl) or re.search(
                        r"transferred (from|to)|moving (from|to)|loaned (to|from)"
                        r"|loan(ed)? (to|from)|on loan (to|from)", hl):
                    # the '...club' family — From/To/Old/New/Subsequent/Parent/
                    # Previous/Former club + bare 'Club' (loan-table form) — plus
                    # bare From/To, Loaned to/from, Transferred from/to. Each was a
                    # silent-table-drop until recognized; the loud guard backstops
                    # any spelling still unseen.
                    cand_col.setdefault("cpty", i)
                elif "fee" in hl or hl in ("cost", "transfer fee", "price"):
                    # 'Cost' is the 2004-06 / 2010-11 Spurs-table fee header
                    # (Van der Vaart £8M, Pienaar £3M sat under it and dropped).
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
            if "player" in cand_col:
                player_only_header = cand_header
        if "player" not in col or "cpty" not in col:
            # LOUD silent-table-drop guard (B016/B014 defect): a table with a
            # Player column under a Transfers/Loans heading that we could NOT
            # fully classify (counterparty header unrecognized) must surface as
            # a PROBLEM, never vanish — an unforeseen header variant dropping a
            # whole table is the exact silent-completeness failure this catches.
            if player_only_header:
                chain_l = " / ".join(heading_chain(wikitext, start)).lower()
                if re.search(r"transfer|loan|signing|departur|arrival|incoming",
                             chain_l):
                    records["problems"].append({
                        "direction": "?",
                        "error": "SILENT-TABLE-DROP guard: transfers-section table"
                                 " has a Player column but no recognized"
                                 f" counterparty header — headers {player_only_header}",
                        "snippet": chain_l[:200]})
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
        if direction is None:
            records["problems"].append({
                "direction": "?", "error": "transfer table with no In/Out context",
                "snippet": chain_str[:160]})
            continue

        for cells in _grid_rows(rows):
            if len(cells) < max(col.values()) + 1 and len(cells) < len(header) - 1:
                # Silent-drop guard (B005 lesson): a row carrying a [[player
                # link]] in the player column that the length guard skips is
                # a genuine row-walk drop — surface it loudly. Group-divider
                # rows (a club self-link, no person) and short non-data rows
                # do NOT trip this because they lack a player-position link.
                if (col["player"] < len(cells)
                        and _LINK_RE.search(cells[col["player"]])):
                    records["problems"].append({
                        "direction": direction,
                        "error": "SILENT-DROP guard: player-link row skipped by"
                                 f" length guard ({len(cells)} cells <"
                                 f" {max(col.values()) + 1} needed)",
                        "snippet": (chain_str + " :: " + cells[col["player"]])[:200]})
                continue
            try:
                player = _wikilink(cells[col["player"]])
                if not player["display"]:
                    # Aggregate FOOTER row (Spurs 2010-11 class): a spend-total
                    # line ('| || || ||'''''£18.5 million +''''') has an empty
                    # player cell and no player link anywhere — table chrome, not
                    # a movement. Skip quietly; a player-less row that DOES carry a
                    # [[link]] is still a loud drop below.
                    joined = " ".join(cells)
                    if "[[" not in joined and re.search(
                            r"total|^\s*$|[£€$]\s*[\d,.]+\s*(million|m|k)?\s*\+?",
                            joined, re.I):
                        continue
                    raise ValueError("no player name")
                fee = parse_wiki_fee(cells[col["fee"]]) if "fee" in col \
                    and col["fee"] < len(cells) else \
                    {"kind": "none", "amount": None, "currency": None, "raw": None}
                if fee["kind"] == "unparsed":
                    # An unparseable fee cell must NOT silently drop the whole
                    # MOVEMENT (Pizarro 2009: a bare '10,000,000' with no currency
                    # symbol vanished player+move, leaving only a fee 'problem' —
                    # a silent movement drop masquerading as a fee problem). The
                    # player+counterparty parsed cleanly here, so the movement is
                    # real; degrade the fee to a NULL GAP (raw preserved for the
                    # historian) and STILL record the loud problem. Gaps stay gaps,
                    # the row survives. A structurally-broken row (bad player) is
                    # still hard-dropped below via the 'no player name' path.
                    records["problems"].append({
                        "direction": direction,
                        "error": f"UNPARSED-FEE kept-as-gap: {cells[col['fee']]!r}"
                                 " — movement staged, fee NULL (historian: rule"
                                 " the figure/currency)",
                        "snippet": (chain_str + " :: " + " | ".join(cells[:6]))[:220]})
                    fee = {"kind": "unparsed_gap", "amount": None,
                           "currency": None, "raw": cells[col["fee"]]}
                feelow = (cells[col["fee"]] if "fee" in col
                          and col["fee"] < len(cells) else "").lower()
                # DEF-006 type mis-default: the loan signal must come from the
                # fee cell or a CLASSIFYING heading segment, NEVER a CONTAINER
                # heading that groups permanent AND loan subsections under one
                # title. Man City's pre-2020 articles wrap both under a single
                # '== Transfers and loans ==' (also '== Transfers and contracts =='),
                # so matching 'loan' anywhere in the full chain mistyped every
                # permanent buy/SALE under it as 'loan' while still parsing its
                # guaranteed_fee (£1.89bn / 169 rows, both directions). A
                # classifying segment ('Loans out' / 'Loaned out') carries the
                # real signal and is inherited by its deeper buckets ('Loans out /
                # First team'); the container is excluded so its 'Transfers in/out'
                # siblings stay permanent. fee-cell 'loan'/loan_na still rescues a
                # genuine loan listed under a general Transfers subsection.
                _CONTAINER_HEADINGS = {"transfers and loans", "transfers and contracts"}
                heading_loan = any(
                    "loan" in seg.strip().lower()
                    and seg.strip().lower() not in _CONTAINER_HEADINGS
                    for seg in chain_str.split("/"))
                mtype = ("loan" if "loan" in feelow
                         or fee["kind"] == "loan_na" or heading_loan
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
    return records


# Bullet-list transfers format (2003-06 era, cohort-wide: B015 Chelsea / B016
# Liverpool / B017 Spurs / European cohort hit the same). DEF-004 added a LOUD
# guard for this format but never an EXTRACTOR — this is that extractor. A row:
#   * {{flag}} [[Player|disp]] <–|-> {{flag}} [[Club|disp]], <date>, <fee/term>
# The post-separator head is a destination club UNLESS it is a departure-reason
# word (retired/released → no to_club, recorded as a no-counterparty out). Date
# and fee occupy the trailing comma fields in EITHER order; both are detected by
# content (parse_wiki_fee / _parse_date_cell), never by position. Parentheticals
# ('(later joined ...)', '(est. £2.5m)', '(rising to £2m)') are not field
# separators — only top-level commas split.
_BULLET_SEP_RE = re.compile(r"\s+[–—-]\s+")   # en/em dash or spaced hyphen
_TERM_LOAN_RE = re.compile(
    r"\bloan\b|season[- ]long|\d+[- ]month|\bmonths?\b|half[- ]season", re.I)


def _split_top_commas(text: str) -> list[str]:
    """Split on commas at depth 0 of [[ ]] / {{ }} / ( ) so a comma inside a
    wikilink, template, or parenthetical aside is NOT a field separator."""
    parts, cur, dl, dt, dp = [], [], 0, 0, 0
    i = 0
    while i < len(text):
        two = text[i:i + 2]
        if two == "[[":
            dl += 1; cur.append(two); i += 2; continue
        if two == "]]":
            dl -= 1; cur.append(two); i += 2; continue
        if two == "{{":
            dt += 1; cur.append(two); i += 2; continue
        if two == "}}":
            dt -= 1; cur.append(two); i += 2; continue
        ch = text[i]
        if ch == "(":
            dp += 1
        elif ch == ")":
            dp = max(0, dp - 1)
        # a comma BETWEEN digits is a thousands separator (£1,250,000), NEVER a
        # field separator — splitting it shattered the fee ('£1' / '250' / '000')
        # and undercut Routledge £1.25m to £1m. Only a non-numeric-flanked comma
        # at depth 0 splits fields.
        is_thousands = (ch == "," and i > 0 and i + 1 < len(text)
                        and text[i - 1].isdigit() and text[i + 1].isdigit())
        if ch == "," and not is_thousands and dl == 0 and dt == 0 and dp == 0:
            parts.append("".join(cur)); cur = []
        else:
            cur.append(ch)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _parse_bullet_transfers(wikitext: str) -> dict:
    """Parse bullet-list transfer sections. Walks each heading; classifies its
    direction; reads every '*' row under it. LOUD: a row with a player link the
    parser cannot resolve to a fee/club lands in problems, never dropped."""
    records: dict = {"in": [], "out": [], "problems": []}
    # iterate headings and the bullet block that follows each, capturing the
    # heading chain so direction + section provenance match the wikitable path.
    heads = list(re.finditer(r"^(=+)\s*([^=\n]+?)\s*=+\s*$", wikitext, re.M))
    for idx, hm in enumerate(heads):
        name = hm.group(2).strip()
        direction = _classify_direction(name)
        if direction is None:
            continue
        block_start = hm.end()
        block_end = heads[idx + 1].start() if idx + 1 < len(heads) else len(wikitext)
        block = wikitext[block_start:block_end]
        # heading_chain(off) returns the chain of the heading PRECEDING off — so
        # probe just INSIDE the block to get THIS heading's own chain, not its
        # previous sibling's (the 'Loan out' rows were mis-tagged 'Loan in').
        chain = heading_chain(wikitext, block_start + 1)
        chain_str = " / ".join(chain) or name
        heading_loan = any(
            "loan" in seg.strip().lower()
            and seg.strip().lower() not in {"transfers and loans",
                                            "transfers and contracts"}
            for seg in chain_str.split("/")) or bool(_classify_direction(name)
                                                     and "loan" in name.lower())
        for line in block.splitlines():
            s = line.strip()
            if not s.startswith("*"):
                continue
            row = s.lstrip("*").strip()
            row = _REF_RE.sub(" ", row)        # drop full cite refs first
            sep = _BULLET_SEP_RE.split(row, maxsplit=1)
            head = sep[0]
            tail = sep[1] if len(sep) > 1 else ""
            player = _wikilink(head)
            if not player["display"]:
                # a non-player bullet (a note, an aggregate '£Xm' line) — skip
                # quietly only if it carries NO player link; a player-link row we
                # can't parse must be loud (handled below).
                if "[[" in head:
                    records["problems"].append({
                        "direction": direction,
                        "error": "BULLET-DROP guard: player-link bullet with no"
                                 " resolvable player name",
                        "snippet": (chain_str + " :: " + row)[:200]})
                continue
            fields = _split_top_commas(tail)
            # first field = destination club OR a departure-reason head
            cpty_field = fields[0] if fields else ""
            cpty = _wikilink(cpty_field)
            cpty_low = re.sub(r"<[^>]+>", " ", cpty_field).strip().lower()
            is_departure = (cpty["target"] is None and any(
                w in cpty_low for w in ("retired", "released", "free agent",
                                        "unattached", "mutual consent",
                                        "contract", "deceased")))
            # fee + date scanned over the trailing fields (either order); a term
            # field ('season-long loan', '18 months') sets the loan signal.
            fee = {"kind": "none", "amount": None, "currency": None, "raw": None}
            tdate = None
            term_loan = False
            scan_fields = fields[1:] if not is_departure else fields
            for f in scan_fields:
                d = _parse_date_cell(f)
                if d and not tdate:
                    tdate = d
                    continue
                if _TERM_LOAN_RE.search(f):
                    term_loan = True
                    cand = parse_wiki_fee(f)
                    if cand["kind"] == "amount" and fee["kind"] != "amount":
                        fee = cand
                    continue
                cand = parse_wiki_fee(f)
                if cand["kind"] not in ("none", "unparsed") and fee["kind"] in (
                        "none", "unparsed"):
                    fee = cand
            mtype = ("loan" if heading_loan or term_loan
                     or "loan" in (fee.get("raw") or "").lower()
                     or fee["kind"] == "loan_na"
                     else "free transfer" if fee["kind"] in ("free", "swap_free")
                     else "transferred")
            records[direction].append({
                "player": player,
                "counterparty": ({"target": None, "display": None}
                                 if is_departure else cpty),
                "movement_type": mtype, "fee": fee,
                "birth_date": None, "transfer_date": tdate, "window": None,
                "citations": _URL_RE.findall(line),
                "section": chain_str, "scope": None,
            })
    return records


def _partial_section_guard(records: dict, wikitext: str) -> None:
    """Structural completeness check (historian D-023b): a cohort club-season
    with ins but ZERO outs, or with loan activity yet ZERO loan-out rows, is a
    probable PARTIAL-section silent drop — the 2004-05 missing-outs / 2010-11
    missing-loans-out class the WHOLE-season guard masks because the season
    still 'produced movements'. The structural complement to count-vs-source:
    flag loud rather than let half a season vanish silently."""
    n_in, n_out = len(records["in"]), len(records["out"])
    loan_out = sum(1 for m in records["out"]
                   if "loan" in (m.get("movement_type") or "").lower())
    loan_in = sum(1 for m in records["in"]
                  if "loan" in (m.get("movement_type") or "").lower())
    if n_in >= 1 and n_out == 0:
        records["problems"].append({
            "direction": "out",
            "error": "PARTIAL-SEASON guard: ins present but 0 outs — probable"
                     " missing out-section (a format the table parser missed)",
            "snippet": f"in={n_in} out=0"})
    has_loanout_section = re.search(
        r"==+[^=]*\b(out on loan|loaned out|loans? out|loan departures)\b",
        wikitext, re.I)
    if loan_out == 0 and (loan_in >= 1 or has_loanout_section):
        records["problems"].append({
            "direction": "out",
            "error": "PARTIAL-SEASON guard: loan activity present (loan-ins or a"
                     " loans-out section) but 0 loan-out rows — probable missing"
                     " loans-out section",
            "snippet": f"loan_in={loan_in} loan_out=0"})


def _merge_key(m: dict) -> tuple:
    """Cross-path dedup key (player, counterparty, type) — NOT player alone: a
    player can hold several distinct moves in one season (Keller 2004-05: a
    permanent exit AND a separate loan-out). Counterparty is the link target
    where present, else display. Used to merge the wikitable and bullet paths
    into the template path without double-counting a row present in two."""
    p = m.get("player") or {}
    c = m.get("counterparty") or {}
    pk = (p.get("target") or p.get("display") or "").strip().lower()
    ck = (c.get("target") or c.get("display") or "").strip().lower()
    t = "loan" if "loan" in (m.get("movement_type") or "").lower() else "perm"
    return (pk, ck, t)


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
        result = _parse_wikitables(wikitext)
    else:
        result = records
        # WIKITABLE MERGE (B016 Liverpool 2009-12 class): a season can use
        # {{fb in/out player}} templates for In/Out but a SEPARATE wikitable for
        # 'Loaned out' (a '# | Pos | Nat | Player | To | Start | End' loan roster).
        # The template path succeeds, so _parse_wikitables never ran and that
        # loans-out table was silently dropped (the exact DEF-004 partial-drop the
        # guard flagged). Run the wikitable path too and merge any movement the
        # template path did not produce.
        wt_rows = _parse_wikitables(wikitext)
        if wt_rows["in"] or wt_rows["out"]:
            for direction in ("in", "out"):
                seen = {_merge_key(m) for m in result[direction]}
                for m in wt_rows[direction]:
                    if _merge_key(m) not in seen:
                        result[direction].append(m)
                        seen.add(_merge_key(m))
            # only carry wikitable problems if they surfaced NEW context (the
            # template path already records its own); de-dupe by error+snippet
            seen_p = {(p["error"], p["snippet"]) for p in result["problems"]}
            for p in wt_rows["problems"]:
                if (p["error"], p["snippet"]) not in seen_p:
                    result["problems"].append(p)

    # Bullet-list MERGE (B017 Spurs 2004-06 class): a season can mix a wikitable
    # for one sub-section and a bullet list for another (2004-05: wikitable In +
    # bullet-list Out/Loan), or be entirely bullet-list (2005-06). Run the bullet
    # extractor and merge any movement it found that the table/template path did
    # not — keyed by (direction, player_id-ish) so a row present in both is not
    # double-counted. This converts the former silent drop into recovered rows.
    bullets = _parse_bullet_transfers(wikitext)
    if bullets["in"] or bullets["out"] or bullets["problems"]:
        for direction in ("in", "out"):
            seen = {_merge_key(m) for m in result[direction]}
            for m in bullets[direction]:
                if _merge_key(m) not in seen:
                    result[direction].append(m)
                    seen.add(_merge_key(m))
        result["problems"].extend(bullets["problems"])

    # SEASON-LEVEL loud guard: an article with a Transfers/Loans SECTION but ZERO
    # movements parsed by ANY path is a silent SEASON drop (a prose format neither
    # the table nor the bullet extractor reads). Loud, never silent.
    if (not result["in"] and not result["out"]
            and re.search(r"==+\s*(transfers?|loans?|ins? and outs?)\b",
                          wikitext, re.I)):
        result["problems"].append({
            "direction": "?",
            "error": "SILENT-SEASON-DROP guard: article has a Transfers/Loans"
                     " section but 0 movements parsed — unreadable format"
                     " (likely prose, neither a wikitable nor a bullet list)",
            "snippet": "season-level: no rows extracted from a transfers section"})
    _partial_section_guard(result, wikitext)
    return result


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
