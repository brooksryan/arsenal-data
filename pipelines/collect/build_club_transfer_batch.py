"""ARS-008 ph1 — stage a cohort club's window Transfer Events (the B012
builder, generalized) with INTER-COHORT SHARED-EVENT dedup.

Usage:
    python build_club_transfer_batch.py <batch_id>   # B013-manutd-transfer-events

Source = wikipedia (event skeleton + DOB identity + disclosed fee cell);
disclosed-only per Brooks's ruling (undisclosed -> fee_status, fee NULL;
package parsed ONLY where the cell says 'rising to'/'up to'/'+ add-ons').
TM ceapi is a later corroboration layer, never a value source here (confirm a).

SHARED-EVENT DEDUP (team-lead correctness flag). ADR-0002 grain = one movement
between two clubs = ONE row, keyed by ux_transfers_natural
(player_id, to_club_id, agreement_date|'', season-if-dateless, transfer_type).
A Chelsea->City deal appears in both clubs' enumerations; an Arsenal<->Big-Six
deal already lives in root. A plain INSERT would HARD-FAIL the unique index at
commit — so we collapse at STAGING time, LOUDLY (every collapse logged), across
three scopes, and NEVER silently:
  1. within this batch      — cross-season article repeats
  2. vs sibling staged      — another Big-Six batch staged this phase
  3. vs root                — Arsenal / a prior-committed Big-Six batch
A collapsed event still counts toward THIS club's reconciliation (it involves
this club in root/staging). Attribute conflicts (fee/from_club differs on an
identical key) and date-drift near-duplicates (same player+pair+type, date
within 14 d but different key) are surfaced for football-historian — never
auto-resolved.

Outputs (data/raw/<batch_id>/): stages into staging.sqlite; writes
build_report.md (every staged row + every collapse/skip/conflict, for the
accuracy gate) and shared_events.json (the dedup ledger).
"""
import json
import re
import sys
from datetime import date as _date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (CONFIG_DIR, RAW_DIR, ROOT_DB, STAGING_DB,
                        clear_staged_batch, connect, create_batch,
                        ensure_entity, ensure_source, slugify, utc_now_iso)

WINDOW_LO, WINDOW_HI = "2003-07-01", "2026-06-01"
_FLAG_RE = re.compile(r"\{\{\s*flag(?:icon|country)?\s*\|[^}]*\}\}", re.I)
_PAREN_RE = re.compile(r"\s*\(.*?\)\s*")
_CUR = {"£": "GBP", "€": "EUR", "$": "USD"}
_MULT = {"m": 1e6, "million": 1e6, "k": 1e3, None: 1e6}
_REF_STRIP_RE = re.compile(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>", re.DOTALL | re.I)

# ===========================================================================
# UNIFIED PACKAGE GRAMMAR (D-023 / D-026 / D-027 — fixed as a CLASS, not per
# phrasing). A transfer fee can be quoted as a guaranteed BASE plus a contingent
# top-up; Wikipedia states this in the flat cell OR an {{efn|...}}/{{efn-ua|...}}
# footnote, in two computational shapes that recur across the corpus:
#   A. TOTAL-stated  — 'rising to / rise(s) to / may eventually rise to £TOTAL'
#                      and the inverted-headline form (cell headline IS the
#                      package, footnote names the lower base): package = TOTAL.
#   B. ADD-ON-stated — '£BASE plus/with [up to] £ADDON [in] add-ons/bonuses'
#                      and 'Initial £BASE plus £ADDON': package = BASE + ADDON.
# The corpus scan (B013–B017) found: 'may eventually rise to' (58), 'Initial X
# plus Y' (41), 'plus X add-ons' (20), 'with X add-ons' (11), 'rising to' (6),
# 'plus X bonuses' (1), 'rise(s) to … if clauses met' — all reduce to A or B.
# A money amount is million-suffix ('£82m','€55 million') OR comma-grouped
# ('£64,400,000'). 'Initial' as a LOAN-DURATION ('initial six-month deal') is NOT
# a fee tier — only an 'initial £AMOUNT' counts. An 'obligation to buy' footnote
# is a future permanent (D-013), never the current row's package.
# ===========================================================================
_AMT = (r"(?P<c>[£€$])\s*(?P<n>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
        r"\s*(?P<mult>million|m\b|k\b)?")


def _money(c, n, mult):
    """(currency symbol, number, mult) -> (absolute_value, currency_code)."""
    if "," in n:                              # comma-grouped absolute
        val = float(n.replace(",", ""))
    elif mult and mult.lower().startswith("k"):
        val = float(n) * 1e3
    else:                                     # million / m suffix, or bare->millions
        val = float(n) * 1e6
    return round(val, 2), _CUR.get(c)


# lead-in for a footnote BASE figure: 'reported as/to be £X', 'Initial £X'
_BASE_RE = re.compile(r"(?:reported (?:as|to be)|initial(?:ly)?)\s*" + _AMT, re.I)
# a GBP base inside a mixed-currency footnote ('€55m (£46.3m)') — ADR-0004: chart
# in the headline's GBP, never silently FX the EUR figure into a GBP package.
_BASE_GBP_RE = re.compile(
    r"(?:reported (?:as|to be)|initial(?:ly)?)\b.*?\(?\s*£\s*"
    r"(?P<n>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?P<mult>million|m\b)?\s*\)?",
    re.I | re.DOTALL)
# Type A: a TOTAL the fee rises to. 'rising/rise(s) to', 'may eventually rise to',
# 'up to £TOTAL' (a stated ceiling, when NOT phrased as an add-on amount).
_TOTAL_RE = re.compile(
    r"(?:(?:may\s+)?(?:eventually\s+)?ris(?:ing|es?|e)\s+to|up to)\s*[£€$]?\s*"
    r"(?P<n>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?P<mult>million|m\b|k\b)?", re.I)
# Type B: an ADD-ON summing onto the base. 'plus/with [up to] [reported] £ADDON …
# add-ons/bonuses', '+ £ADDON', 'Initial £BASE plus [reported] £ADDON add-ons'.
# Filler words ('reported', 'possible', 'a further') may sit before the amount.
_ADDON_RE = re.compile(
    r"(?:plus|with|and|\+)(?:\s+up\s+to)?(?:\s+(?:a\s+further|reported|possible|"
    r"potential|an?\s+additional|in))*\s*(?P<c>[£€$])\s*"
    r"(?P<n>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?P<mult>million|m\b|k\b)?"
    r"(?:[^.]*?(?:add[-\s]?ons?|bonus(?:es)?))?", re.I)
_OBLIGATION_RE = re.compile(r"obligation to buy", re.I)


def parse_package_grammar(text, base, base_currency, headline=None,
                          headline_currency=None):
    """THE unified package resolver. Given a free-text fee context (a flat cell
    or an efn footnote body) and the guaranteed BASE already determined, return
    (package_fee, package_currency) or (None, None). Covers every package form:
      A. 'rising/rise to / may eventually rise to £TOTAL' -> package = TOTAL
      B. '£BASE plus/with [up to] £ADDON add-ons/bonuses' -> package = BASE+ADDON
      INVERTED (D-026): a supplied headline above the base IS the package total.
    An 'obligation to buy' clause is a future permanent (D-013), never a package
    on the current row. package is only returned when it strictly exceeds base."""
    if base is None or not text:
        return None, None
    txt = _REF_STRIP_RE.sub(" ", text.replace("&nbsp;", " "))
    if _OBLIGATION_RE.search(txt):
        return None, None
    # Resolve the EXPLICIT package figure. Type B (BASE + add-on) is checked
    # FIRST because the 'add-ons/bonuses' keyword is the disambiguator: 'up to
    # £17.1m IN ADD-ONS' is an add-on amount, not a Type-A ceiling — checking
    # Type A first would mis-read £17.1m as the (sub-base) total. Type B sums a
    # SAME-CURRENCY add-on ('£38.5m with £4.3m in add-ons' -> £42.8m); a cross-
    # currency add-on (Torres '£46.3m … with €10m add ons') is FX-ambiguous.
    pkg = None
    cross_currency_addon = False
    ma = _ADDON_RE.search(txt)
    has_addon_kw = bool(re.search(r"add[-\s]?ons?|bonus(?:es)?", txt, re.I))
    if ma and has_addon_kw:                    # Type B: base + add-on
        addon, addon_cur = _money(ma.group("c"), ma.group("n"), ma.group("mult"))
        if addon_cur == base_currency or addon_cur is None:
            pkg = round(base + addon, 2)
        else:
            cross_currency_addon = True
    else:
        mt = _TOTAL_RE.search(txt)
        if mt:                                 # Type A: stated TOTAL
            pkg, _ = _money("£", mt.group("n"), mt.group("mult"))
    # INVERTED / fallback (D-026): when the text gave no clean same-currency
    # package but a HEADLINE above the base is supplied, the cell headline IS the
    # as-sourced package total (Torres £55.6m headline over the FX-ambiguous
    # €10m add-on; Álvarez £81.5m headline with only a base in the footnote).
    if (pkg is None or cross_currency_addon) and headline is not None \
            and base < headline:
        pkg = round(headline, 2)
    if pkg is None or pkg <= base:
        return None, None
    return pkg, base_currency


def parse_efn_structure(raw, headline=None, headline_currency=None):
    """-> (guaranteed, package, currency) from a footnote that NAMES a base
    ('reported as/to be £BASE', 'Initial £BASE …'); else (None, None, None).
    Package via the unified parse_package_grammar over the whole footnote body.
    The efn currency is authoritative, EXCEPT a mixed-currency footnote
    ('€55m (£46.3m)') whose GBP figure matches a GBP headline — then GBP is base
    (Álvarez £64.4m pure GBP; Ferran Torres £46.3m from the conversion)."""
    if not raw or not re.search(r"reported (?:as|to be)|initial", raw, re.I):
        return None, None, None
    txt = _REF_STRIP_RE.sub(" ", raw.replace("&nbsp;", " "))
    mb = _BASE_RE.search(txt)
    if not mb:
        return None, None, None
    base, cur = _money(mb.group("c"), mb.group("n"), mb.group("mult"))
    if (cur != "GBP" and (headline_currency == "GBP"
                          or (headline is not None and cur != headline_currency))):
        mg = _BASE_GBP_RE.search(txt)
        if mg:
            base, cur = _money("£", mg.group("n"), mg.group("mult"))
    pkg, _ = parse_package_grammar(txt, base, cur, headline=headline,
                                   headline_currency=headline_currency)
    return base, pkg, cur


def parse_efn_backfill(raw):
    """D-020 Walcott backfill (Team-Lead ruling): the figure to promote to
    guaranteed on an OFFICIALLY-UNDISCLOSED row carrying an efn footnote. Two-
    figure structure wins (base + package); else the single base. -> (guaranteed,
    package|None, currency) or (None, None, None). NEVER applied to combined
    figures (splitting to a player = inference, R5)."""
    g, pkg, cur = parse_efn_structure(raw)
    if g is not None:
        return g, pkg, cur
    if not raw or not re.search(r"reported (?:as|to be)|initial", raw, re.I):
        return None, None, None
    txt = _REF_STRIP_RE.sub(" ", raw.replace("&nbsp;", " "))
    m = _BASE_RE.search(txt)
    if not m:
        return None, None, None
    amt, acur = _money(m.group("c"), m.group("n"), m.group("mult"))
    return amt, None, acur


def strip_templates(s):
    """Remove all {{...}} wiki templates (flagicon/fbaicon/cite...), innermost
    first, so a name never carries template junk into a slug."""
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\{\{[^{}]*\}\}", " ", s)
    return s


_NOWRAP_RE = re.compile(r"\{\{\s*nowrap\s*\|\s*([^{}|]*?)\s*\}\}", re.I)
_SORTNAME_RE = re.compile(
    r"\{\{\s*sortname\s*\|\s*([^|{}]+?)\s*\|\s*([^|{}]+?)\s*"
    r"(?:\|\s*([^|{}]*?)\s*)?\}\}", re.I)
_SORT_RE = re.compile(r"\{\{\s*sort\s*\|[^|{}]*\|\s*([^{}]*?)\s*\}\}", re.I)
# {{ill|Article Title|lt=display|lang|...}} — interlanguage link for an entity
# with no en.wiki article (a foreign club). The first param is the canonical
# TITLE (the real club name); take it so the club resolves instead of vanishing
# (Liverpool 2025-26: Amitié FC, Senegal, a £1m signing held out as 'no cpty').
_ILL_RE = re.compile(r"\{\{\s*ill\s*\|\s*([^|{}]+?)\s*(?:\|[^{}]*)?\}\}", re.I)


def _unwrap_name_tpls(s):
    """Unwrap name-bearing templates to their TEXT before any blanket template
    strip (else the player name vanishes): {{nowrap|X}}->X, {{sort|key|X}}->X,
    {{sortname|First|Last|display?}}->display or 'First Last'; {{ill|Title|...}}
    ->Title. The 2004-05 sortname layout hid 5 marquee Liverpool fees
    (Cissé/Alonso/Morientes...); {{ill}} hid the Amitié FC counterparty."""
    s = _NOWRAP_RE.sub(r"\1", s)
    s = _SORTNAME_RE.sub(lambda m: (m.group(3) or f"{m.group(1)} {m.group(2)}"), s)
    s = _SORT_RE.sub(r"\1", s)
    s = _ILL_RE.sub(r"\1", s)
    return s


def clean_name(s):
    if not s:
        return ""
    s = _FLAG_RE.sub(" ", s)       # strip flags FIRST (may nest inside nowrap:
    s = _unwrap_name_tpls(s)       # '{{nowrap|{{flagicon|ENG}} Name}}')
    return " ".join(re.sub(r"<[^>]+>", " ", strip_templates(s)).split())


# Counterparty cells that name a DEPARTURE REASON, not a destination club — a
# release/retirement/death/free-agency has no to_club, so the movement is not a
# representable Transfer Event (schema: to_club NOT NULL). Skipped LOUD, never
# minted as a bogus club (the 'Released {{cite...}}' garbage class).
_NO_DESTINATION = {"released", "retired", "deceased", "unattached", "free agent",
                   "free", "n/a", "na", "none", "contract terminated",
                   "mutual consent", "withdrew", "loan return"}
_RESERVE_SUFFIX_RE = re.compile(
    r"\s+(Under[- ]?23s?(?: and Academy)?|Under[- ]?21s?|Reserves(?: and Academy)?"
    r"|Academy|Development squad|U23s?|U21s?|B team|II)$", re.I)


def _in_window(date):
    if date and len(date) >= 10:
        return WINDOW_LO <= date[:10] <= WINDOW_HI
    return True


def parse_package(raw, guaranteed, currency):
    """Disclosed-only package from a FLAT cell (no efn base) — delegates to the
    unified package grammar so the flat-cell and footnote paths share one
    definition. Returns (package_fee, currency) or (None, None)."""
    return parse_package_grammar(raw, guaranteed, currency)


def nat_key(t):
    """ux_transfers_natural tuple."""
    date = t["agreement_date"]
    return (t["player_id"], t["to_club_id"], date or "",
            (t["source_season_label"] or "") if date is None else "",
            t["transfer_type"])


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: build_club_transfer_batch.py <batch_id>")
    batch_id = sys.argv[1]
    out = RAW_DIR / batch_id
    cfg = json.loads((CONFIG_DIR / "cohort_clubs.json").read_text())
    this_club = cfg["phase_batches"][batch_id]
    enum = json.loads((out / "enumeration.json").read_text())
    res = json.loads((out / "identity_resolution.json").read_text())
    cm = json.loads((CONFIG_DIR / "club_map.json").read_text())
    sources = json.loads((CONFIG_DIR / "sources.json").read_text())["sources"]
    ov = json.loads((CONFIG_DIR / f"{batch_id}_overrides.json").read_text())
    waivers = {clean_name(w) for w in ov.get("identity_waivers", [])}  # normalized
    oowe = set(ov.get("out_of_window_excluded", []))
    # historian near-dupe ruling: {this-batch transfer_id -> owning root transfer_id}.
    # a date-drift duplicate of a root event (Fraizer Campbell 09-02 vs B013's
    # 09-01) is collapsed to root rather than staged. Mapped to the ROOT id so
    # reconcile's dual-club integrity check finds the involving row.
    force_collapse = ov.get("force_collapse_vs_root", {})
    fc_path = out / "fee_corrections.json"
    fee_corrections = ({k: v for k, v in json.loads(fc_path.read_text()).items()
                        if not k.startswith("_")} if fc_path.exists() else {})
    cr = json.loads((CONFIG_DIR / "club_resolution.json").read_text())
    cr_alias, cr_defs = dict(cr["alias"]), dict(cr["new_club_defs"])
    # per-batch additions (a fan-out collector's own researched countries/aliases)
    # merge ON TOP of central — no shared-file race across parallel collectors
    add_path = RAW_DIR / batch_id / "club_resolution_additions.json"
    if add_path.exists():
        add = json.loads(add_path.read_text())
        cr_alias.update(add.get("alias", {}))
        cr_defs.update(add.get("new_club_defs", {}))
    wiki_alias = cm["aliases"].get("wikipedia", {})

    root = connect(ROOT_DB)
    root_by_name = {r["canonical_name"]: r["club_id"]
                    for r in root.execute("SELECT canonical_name, club_id FROM clubs")}

    def suffix_strip(s):
        return re.sub(r"\s+", " ", re.sub(
            r"\s*\b(F\.?C\.?|A\.?F\.?C\.?|S\.?K\.?|C\.?F\.?)\b\.?\s*$", "", s or "")).strip()
    root_by_norm = {suffix_strip(r["canonical_name"]): r["club_id"]
                    for r in root.execute("SELECT canonical_name, club_id FROM clubs")}
    new_clubs = {}
    uncovered_clubs = {}   # cid -> source name: new club with NO researched
                           # country/alias decision — held out, LOUD (no silent ENG)

    root_club_ids = {r["club_id"] for r in root.execute("SELECT club_id FROM clubs")}

    def resolve_club(target, display):
        # clean template junk; a wikilink target may anchor a sub-team section
        # ('Salford City F.C.#Development squad') — keep the article before '#'
        raw = (target or display) or ""
        # strip Wikipedia disambiguation parens ('Galatasaray S.K. (football)',
        # 'NEC (football club)') — never part of the club's real name
        name = _PAREN_RE.sub(" ", clean_name(raw).split("#")[0]).strip()
        if not name:
            return None
        # departure-reason cell -> no destination club (LOUD skip upstream)
        if name.lower() in _NO_DESTINATION:
            return None
        # explicit alias first (root duplicates under a different spelling +
        # chosen canonicals — A.C. Milan->ac-milan, Inter Milan->inter, ...)
        parent = _RESERVE_SUFFIX_RE.sub("", name).strip()
        cid = None
        for cand in (name, parent):
            if cand in cr_alias:
                cid = cr_alias[cand]; break
            if cand in wiki_alias:
                cid = wiki_alias[cand]; break
            if cand in root_by_name:
                cid = root_by_name[cand]; break
            st = suffix_strip(cand)
            if st in root_by_norm:
                cid = root_by_norm[st]; break
        if cid is None:
            cid = slugify(_PAREN_RE.sub(" ", parent).strip())
        if cid in root_club_ids:
            return cid
        # new club: must carry a RESEARCHED name+country (ADR-0005). Absence is
        # flagged loud and the row held out — never a silent ENG default, never
        # a non-club (the MSI/TPO 'Media Sport Investment' case) minted as a club.
        if cid in cr_defs:
            new_clubs[cid] = (cr_defs[cid]["name"], cr_defs[cid]["country"])
            return cid
        uncovered_clubs[cid] = name
        return None

    # resolution lookup by display (cleaned) -> entry
    res_by_disp = {}
    for v in res.values():
        for d in v["displays"]:
            res_by_disp[d] = v

    # ---- build candidate rows from resolved, in-window movements ----
    # Per-movement disposition keyed by a STABLE id (season|direction|index):
    # a player can hold several out-rows in one season (loan + loan + release),
    # so a name-based bucket key is NOT unique — the disposition map is the
    # airtight accounting the reconciliation gate consumes.
    candidates, players, skipped_no_cpty, deferred_oow = [], {}, [], []
    backfilled = []     # D-020 Walcott rows: (player_id, guaranteed, currency)
    dispositions = {}   # mid -> {"d": <bucket>, "tid": <transfer_id?>, "detail": ...}
    for season, data in enum.items():
        revid = data.get("revid")
        for direction in ("in", "out"):
            for i, m in enumerate(data[direction]):
                if not _in_window(m.get("transfer_date")):
                    continue  # truly out-of-window: not in the in-window census
                mid = f"{season}|{direction}|{i}"
                disp = clean_name(m["player"].get("display"))
                if disp in oowe:
                    deferred_oow.append(f"{disp} {season}/{direction}")
                    dispositions[mid] = {"d": "oow_excluded", "disp": disp}
                    continue
                if disp in waivers:
                    dispositions[mid] = {"d": "waived", "disp": disp}
                    continue  # explicit loud waiver (resolution_report)
                rv = res_by_disp.get(disp)
                if not rv or rv["status"] not in ("spine", "wiki-dob", "override"):
                    # fee-bearing unresolved already FATAL'd in the resolver;
                    # these are non-fee no-article youths — excluded, accounted.
                    # 'override' IS resolved (a dob_overrides.json entry for an
                    # unlinked {{sortname}} marquee — Owen £8m sale, Cissé/Alonso/
                    # Morientes; the resolver note says 'counts as resolved'). It
                    # was missing from this allowlist, silently dropping those
                    # fee-bearing rows — the exact D-019 class the guard exists for.
                    dispositions[mid] = {"d": "unresolved_non_fee", "disp": disp}
                    continue
                pid = rv["player_id"]
                # override entries carry target=None (no en.wiki article); fall
                # back to the cleaned display for the full_name.
                name = _PAREN_RE.sub(" ", rv["target"] or disp).strip()
                players[pid] = {"full_name": name, "birth_date": rv.get("dob")}

                cpty = m.get("counterparty") or {}
                cpty_id = resolve_club(cpty.get("target"), clean_name(cpty.get("display")))
                if cpty_id is None:
                    skipped_no_cpty.append(f"{disp} {season}/{direction}"
                                           f" ({m['fee']['kind']}) — no counterparty club")
                    dispositions[mid] = {"d": "skipped_no_cpty", "disp": disp}
                    continue
                from_id, to_id = ((cpty_id, this_club) if direction == "in"
                                  else (this_club, cpty_id))
                mt = (m.get("movement_type") or "").lower()
                ttype = "loan" if "loan" in mt else "permanent"
                fee = m.get("fee", {})
                kind, raw = fee.get("kind"), fee.get("raw")
                g = gc = pkg = pkgc = None
                combined_note = ""
                if kind == "amount":
                    g, gc, status = fee.get("amount"), fee.get("currency"), "disclosed"
                    # footnoted base/add-on structure overrides the headline
                    # (guaranteed = efn base, package = base+addon, efn currency).
                    # Pass the headline so the INVERTED form (D-026: headline IS
                    # the package, footnote names the lower base) resolves to
                    # guaranteed=base / package=headline (Álvarez, Ferran Torres).
                    eg, epkg, ecur = parse_efn_structure(
                        raw, headline=g, headline_currency=gc)
                    if eg is not None:
                        g, gc = eg, (ecur or gc)
                        if epkg is not None:   # currency only with a package value
                            pkg, pkgc = epkg, (ecur or gc)
                    else:
                        pkg, pkgc = parse_package(raw, g, gc)
                elif kind == "amount_combined":
                    # multi-player combined fee: individual amount NOT disclosed
                    # (splitting = inference). Fee held undisclosed; figure kept.
                    status = "undisclosed"
                    combined_note = (f"; COMBINED multi-player fee {fee.get('amount')}"
                                     f"{fee.get('currency') or ''} not attributable to one"
                                     " player (gaps stay gaps); historian/ARS-016")
                elif kind == "undisclosed":
                    status = "undisclosed"
                    # D-020 Walcott backfill (Team-Lead ruling i): promote the
                    # Wikipedia efn outlet figure to guaranteed; fee_status STAYS
                    # undisclosed (officially undisclosed, outlet-estimated).
                    bg, bpkg, bcur = parse_efn_backfill(raw)
                    if bg is not None:
                        g, gc = bg, bcur
                        if bpkg is not None:
                            pkg, pkgc = bpkg, bcur
                        combined_note = (f"; D-020 Walcott backfill: Wikipedia efn"
                                         f" outlet figure {bg/1e6:g}{bcur} -> guaranteed,"
                                         f" fee_status stays undisclosed")
                        backfilled.append((pid, bg, bcur))
                elif kind in ("free", "swap_free", "end_of_contract"):
                    status = "free"
                elif kind == "unparsed_gap":
                    # The source has a figure the parser could not safely read
                    # (e.g. a bare '10,000,000' with no currency symbol — Pizarro
                    # 2009). The MOVEMENT is staged; the fee is a GAP (value NULL,
                    # no currency assumed — R5). Raw preserved loudly for the
                    # historian to rule the figure/currency (no silent promotion).
                    status = "not_stated"
                    combined_note = (f"; UNPARSED-FEE gap: source cell {raw!r} not"
                                     " safely parseable (likely missing currency"
                                     " symbol); value NULL, historian to rule")
                else:  # tribunal / training_compensation / loan_na / swap / none
                    status = "not_stated"
                date = m.get("transfer_date")
                cite = (m.get("citations") or [None])[0]
                tid = f"{pid}~{to_id}~{date or season}~{ttype}"
                fee_src_id = "wikipedia"
                fee_src_detail = (f"B-wiki enumeration revid {revid}"
                                  + (f"; cites {cite}" if cite else ""))
                corr_note = ""
                # outlet-backfill fee correction (D-011/D-022 class): a flat
                # headline cell that is actually the PACKAGE, guaranteed only in
                # a historian-verified outlet/register. Keyed by transfer_id;
                # carries its own field-level provenance.
                corr = fee_corrections.get(tid)
                if corr:
                    g = corr.get("guaranteed_fee", g)
                    pkg = corr.get("package_fee", pkg)
                    gc = pkgc = corr.get("currency", gc)
                    status = corr.get("fee_status", status)
                    fee_src_id = corr.get("fee_source_id", fee_src_id)
                    fee_src_detail = corr.get("fee_source_detail", fee_src_detail)
                    corr_note = f"; FEE CORRECTION: {corr.get('note', '')}"
                # LOAN-FEE placement (shared, all clubs): a disclosed cash amount
                # on a LOAN row is a LOAN FEE, not a permanent guaranteed/package
                # fee — it belongs in loan_fee, never guaranteed_fee. Chelsea's
                # modern loans carry real disclosed loan fees (João Félix £9.7m,
                # Lukaku→Inter £7m, Bakayoko, Saúl …); the kind=='amount' branch
                # defaults every amount to guaranteed, so relocate it here. This is
                # the field the structural type<->fee validator enforces — a loan
                # carrying a guaranteed/package fee is the impossible state. The
                # amount stays AS-SOURCED, only the column is corrected.
                lf = lfc = None
                if ttype == "loan" and (g is not None or pkg is not None):
                    lf, lfc = (g if g is not None else pkg), (gc or pkgc)
                    g = gc = pkg = pkgc = None
                    corr_note += ("; loan cash fee placed in loan_fee"
                                  " (as-sourced; not a permanent guaranteed fee)")
                candidates.append({
                    "transfer_id": tid, "player_id": pid, "from_club_id": from_id,
                    "to_club_id": to_id, "agreement_date": date,
                    "source_season_label": season, "transfer_type": ttype,
                    "guaranteed_fee": g, "guaranteed_fee_currency": gc,
                    "package_fee": pkg, "package_fee_currency": pkgc,
                    "loan_fee": lf, "loan_fee_currency": lfc, "fee_status": status,
                    "linked_transfer_id": None, "tpo": 0, "payee": None,
                    "accounting_valuation": 0, "fee_source_id": fee_src_id,
                    "fee_source_detail": fee_src_detail,
                    "notes": (f"{batch_id}: wiki-enumerated {direction} event;"
                              f" fee as-sourced ({raw!r}, kind={kind})"
                              + ("; TRIBUNAL fee — amount not stated by source,"
                                 " historian: outlet figure deferred ARS-016"
                                 if kind == "tribunal" else "") + combined_note
                              + corr_note),
                    "_kind": kind, "_dir": direction, "_mid": mid})

    # ---- dedup scope 1: within this batch (cross-season article repeats) ----
    seen, deduped, within_dupes = {}, [], []
    for t in candidates:
        nk = nat_key(t)
        if nk in seen:
            within_dupes.append(t["transfer_id"])
            dispositions[t["_mid"]] = {"d": "within_dupe", "tid": t["transfer_id"]}
            continue
        seen[nk] = t
        deduped.append(t)

    # ---- dedup scopes 2 & 3: vs sibling staging + vs root (LOUD) ----
    stg = connect(STAGING_DB)
    NK_SQL = ("player_id=? AND to_club_id=? AND COALESCE(agreement_date,'')=?"
              " AND (CASE WHEN agreement_date IS NULL"
              "      THEN COALESCE(source_season_label,'') ELSE '' END)=?"
              " AND transfer_type=?")

    def find_nk(conn, t):
        return conn.execute(f"SELECT * FROM transfers WHERE {NK_SQL}", nat_key(t)).fetchone()

    def near_dupes(conn, t):
        # same player + type, same unordered club pair, date within 14 d but
        # DIFFERENT exact key — possible same event with date/key drift
        rows = conn.execute(
            "SELECT transfer_id, from_club_id, to_club_id, agreement_date,"
            " transfer_type, batch_id FROM transfers"
            " WHERE player_id=? AND transfer_type=?",
            (t["player_id"], t["transfer_type"])).fetchall()
        hits = []
        pair = {t["from_club_id"], t["to_club_id"]}
        for r in rows:
            if {r["from_club_id"], r["to_club_id"]} != pair:
                continue
            d1, d2 = t["agreement_date"], r["agreement_date"]
            if d1 and d2 and d1 != d2:
                try:
                    delta = abs((_date.fromisoformat(d1) - _date.fromisoformat(d2)).days)
                except ValueError:
                    delta = 999
                if delta <= 14:
                    hits.append((r["transfer_id"], r["batch_id"], delta))
        return hits

    def attr_conflict(existing, t):
        diffs = []
        if (existing["fee_status"] != t["fee_status"]):
            diffs.append(f"fee_status {existing['fee_status']}!={t['fee_status']}")
        if (existing["guaranteed_fee"] or 0) != (t["guaranteed_fee"] or 0):
            diffs.append(f"guaranteed {existing['guaranteed_fee']}!={t['guaranteed_fee']}")
        if existing["from_club_id"] != t["from_club_id"]:
            diffs.append(f"from {existing['from_club_id']}!={t['from_club_id']}")
        return diffs

    to_stage, shared_root, shared_sibling, near = [], [], [], []
    for t in deduped:
        if t["transfer_id"] in force_collapse:   # historian near-dupe ruling
            shared_root.append({"transfer_id": force_collapse[t["transfer_id"]],
                                "root_batch": "force-collapse (historian near-dupe)",
                                "conflict": []})
            dispositions[t["_mid"]] = {"d": "shared_root",
                                       "tid": force_collapse[t["transfer_id"]]}
            continue
        r_root = find_nk(root, t)
        r_stg = find_nk(stg, t)
        if r_root is not None:
            shared_root.append({"transfer_id": t["transfer_id"],
                                "root_batch": r_root["batch_id"],
                                "conflict": attr_conflict(r_root, t)})
            dispositions[t["_mid"]] = {"d": "shared_root", "tid": t["transfer_id"]}
            continue
        if r_stg is not None and r_stg["batch_id"] != batch_id:
            shared_sibling.append({"transfer_id": t["transfer_id"],
                                   "sibling_batch": r_stg["batch_id"],
                                   "conflict": attr_conflict(r_stg, t)})
            dispositions[t["_mid"]] = {"d": "shared_sibling", "tid": t["transfer_id"]}
            continue
        nd = near_dupes(root, t) + near_dupes(stg, t)
        if nd:
            near.append({"transfer_id": t["transfer_id"], "near": nd})
        dispositions[t["_mid"]] = {"d": "staged", "tid": t["transfer_id"]}
        to_stage.append(t)

    # ---- structural type<->fee invariant (DEF-006, shared across all clubs) ----
    # DELTA-0 row-presence reconciliation and a correct disclosed-fee count are
    # BOTH blind to a corrupt transfer_type field — every row is present, one
    # field value is wrong (the D-006 retro axis). So enforce the field invariant
    # up front, LOUD, symmetric, and club-agnostic:
    #   (1) a 'loan' row carrying a guaranteed_fee or package_fee is a permanent-
    #       fee-bearing move mistyped loan  (the B014 Man City corruption);
    #   (2) a 'permanent' row carrying a loan_fee is the inverse mistype.
    # A genuine loan WITH a cash fee belongs in loan_fee, never guaranteed/package,
    # so (1) has no legitimate exception. Any hit aborts the stage — a structural
    # anomaly is a PROBLEM, never a silent pass into root.
    type_fee_violations = []
    for t in to_stage:
        if t["transfer_type"] == "loan" and (
                t["guaranteed_fee"] is not None or t["package_fee"] is not None):
            type_fee_violations.append(
                f"{t['transfer_id']} ({t['_dir']} {t['source_season_label']}): "
                f"transfer_type='loan' but guaranteed_fee={t['guaranteed_fee']} "
                f"package_fee={t['package_fee']} — permanent fee on a loan row")
        if t["transfer_type"] == "permanent" and t["loan_fee"] is not None:
            type_fee_violations.append(
                f"{t['transfer_id']} ({t['_dir']} {t['source_season_label']}): "
                f"transfer_type='permanent' but loan_fee={t['loan_fee']} — "
                "loan fee on a permanent row")
    if type_fee_violations:
        msg = (f"STRUCTURAL type<->fee invariant FAILED ({len(type_fee_violations)} "
               f"rows) in {batch_id} — fee class contradicts transfer_type. "
               "This is the DEF-006 corruption class (a type field wrong on a "
               "present row); refusing to stage.\n  "
               + "\n  ".join(type_fee_violations[:30])
               + (f"\n  ... +{len(type_fee_violations) - 30} more"
                  if len(type_fee_violations) > 30 else ""))
        raise SystemExit("FATAL: " + msg)

    # ---- stage ----
    with stg:
        clear_staged_batch(stg, batch_id)
        ensure_source(stg, {"source_id": "wikipedia", **sources["wikipedia"]})
        # field-level fee-provenance sources referenced by corrections (bbc-sport
        # etc.) must exist for the fee_source_id FK — ensure each from the register
        for fsid in {t["fee_source_id"] for t in to_stage
                     if t["fee_source_id"] and t["fee_source_id"] != "wikipedia"}:
            if fsid in sources:
                ensure_source(stg, {"source_id": fsid, **sources[fsid]})
        # idempotent on re-build: clear_staged_batch retains the registry row
        # when this batch's entities are still referenced by a SIBLING staged
        # batch (shared clubs) — so create only if absent.
        if stg.execute("SELECT 1 FROM collection_batches WHERE batch_id=?",
                       (batch_id,)).fetchone() is None:
            create_batch(stg, {"batch_id": batch_id, "source_id": "wikipedia",
                               "purpose_ref": "chart-intent-4",
                               "source_detail": f"ARS-008 ph1 {this_club} window Transfer"
                               " Events; Wikipedia season-article enumeration (skeleton +"
                               " DOB identity + disclosed fee cell), disclosed-only.",
                               "collected_at": utc_now_iso(), "collected_by": "data-curator"})

        def hydrate(table, pk, val):
            r = root.execute(f"SELECT * FROM {table} WHERE {pk}=?", (val,)).fetchone()
            if r is None:
                return False
            ensure_entity(stg, table, pk, {**{k: r[k] for k in r.keys()}, "batch_id": batch_id})
            return True

        # this club must exist
        if not hydrate("clubs", "club_id", this_club):
            raise SystemExit(f"FATAL: {this_club} missing from root.clubs")
        for cid, (name, country) in new_clubs.items():
            if not hydrate("clubs", "club_id", cid):
                ensure_entity(stg, "clubs", "club_id",
                              {"club_id": cid, "canonical_name": name,
                               "country": country, "batch_id": batch_id})
        needed = ({t["from_club_id"] for t in to_stage if t["from_club_id"]}
                  | {t["to_club_id"] for t in to_stage})
        for cid in sorted(needed):
            hydrate("clubs", "club_id", cid)
        used_players = {t["player_id"] for t in to_stage}
        for pid in sorted(used_players):
            if not hydrate("players", "player_id", pid):
                p = players[pid]
                ensure_entity(stg, "players", "player_id",
                              {"player_id": pid, "full_name": p["full_name"],
                               "birth_date": p["birth_date"], "batch_id": batch_id})
        for t in to_stage:
            cols = [c for c in t if not c.startswith("_")]
            stg.execute(f"INSERT INTO transfers ({', '.join(cols)}, batch_id)"
                        f" VALUES ({', '.join('?' for _ in cols)}, ?)",
                        tuple(t[c] for c in cols) + (batch_id,))

    # ---- ledger + report ----
    conflicts = ([s for s in shared_root if s["conflict"]]
                 + [s for s in shared_sibling if s["conflict"]])
    ledger = {"staged": len(to_stage), "shared_root": shared_root,
              "shared_sibling": shared_sibling, "within_dupes": within_dupes,
              "near_dupes": near, "skipped_no_counterparty": skipped_no_cpty,
              "deferred_out_of_window": deferred_oow,
              "new_clubs": {k: v for k, v in new_clubs.items()},
              "uncovered_clubs": uncovered_clubs,
              "d020_backfilled": [{"player_id": p, "guaranteed": g, "currency": c}
                                  for (p, g, c) in backfilled],
              "attribute_conflicts": conflicts}
    (out / "shared_events.json").write_text(json.dumps(ledger, indent=1, ensure_ascii=False))
    # Per-movement disposition map: EVERY in-window enumerated movement -> exactly
    # one bucket. The reconciliation gate consumes this (no fuzzy name keys).
    (out / "dispositions.json").write_text(json.dumps(dispositions, indent=1, ensure_ascii=False))

    disclosed = sum(1 for t in to_stage if t["fee_status"] == "disclosed")
    rep = [f"# {batch_id} build report — {this_club}", "",
           f"candidates(in-window,resolved)={len(candidates)}"
           f" within-batch-dupes={len(within_dupes)}"
           f" shared-vs-root={len(shared_root)} shared-vs-sibling={len(shared_sibling)}"
           f" STAGED={len(to_stage)} (disclosed-fee={disclosed}"
           f", d020-backfilled={len(backfilled)})",
           f"skipped-no-counterparty={len(skipped_no_cpty)}"
           f" near-dupes(historian)={len(near)} new-clubs={len(new_clubs)}"
           f" attribute-conflicts={len(conflicts)}", ""]
    if conflicts:
        rep.append("## ATTRIBUTE CONFLICTS on shared events (historian rules per ADR-0004):")
        rep += [f"- {c['transfer_id']} vs {c.get('root_batch') or c.get('sibling_batch')}:"
                f" {c['conflict']}" for c in conflicts]
        rep.append("")
    rep.append("## shared events collapsed vs ROOT (already collected; corroborated, not re-inserted):")
    rep += [f"- {s['transfer_id']} (in root from {s['root_batch']})" for s in shared_root]
    if shared_sibling:
        rep.append("\n## shared events collapsed vs SIBLING staged batch:")
        rep += [f"- {s['transfer_id']} (staged by {s['sibling_batch']})" for s in shared_sibling]
    if near:
        rep.append("\n## near-duplicates — date/key drift, possible same event (historian):")
        rep += [f"- {n['transfer_id']} ~ {n['near']}" for n in near]
    if skipped_no_cpty:
        rep.append("\n## skipped — release/departure with no destination club (no to_club):")
        rep += [f"- {s}" for s in skipped_no_cpty]
    if backfilled:
        rep.append(f"\n## D-020 Walcott backfill — {len(backfilled)} undisclosed rows"
                   " promoted to guaranteed from Wikipedia efn (historian: re-gate"
                   " these figures; fee_status stays undisclosed):")
        rep += [f"- {p}: {g/1e6:g} {c}" for (p, g, c) in
                sorted(backfilled, key=lambda x: -x[1])]
    if new_clubs:
        rep.append("\n## new counterparty clubs created (historian: verify country):")
        rep += [f"- {cid}: {nm} ({co})" for cid, (nm, co) in sorted(new_clubs.items())]
    if uncovered_clubs:
        rep.append("\n## UNCOVERED counterparties — held out, NO country/alias decision"
                   " (rows skipped; resolve in club_resolution.json):")
        rep += [f"- {cid} <- {nm!r}" for cid, nm in sorted(uncovered_clubs.items())]
    (out / "build_report.md").write_text("\n".join(rep))

    print("\n".join(rep[:6]))
    if conflicts:
        print(f"\nWARN: {len(conflicts)} attribute conflicts on shared events"
              " — routed to historian (NOT auto-resolved)")
    print(f"report -> {out / 'build_report.md'}")


if __name__ == "__main__":
    main()
