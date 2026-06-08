"""B005 step 1 — merge TM ceapi skeletons with the wiki outlet layer into
Arsenal Transfer Event candidates. PREVIEW ONLY: stages nothing.

Outputs (data/raw/B005-ars-fees/):
  merged_events.json       — every event candidate with full merge trace
  counterparty_worklist.json — distinct counterparty clubs needing entity
                             curation (tm verein id + display names + wiki
                             targets + inferred-country hints, hint ≠ value)
  merge_preview.md         — per-season counts, fee-source mix, disputes,
                             coverage gaps. The historian-preview artifact.

Merge rules (ADR-0004 precedence; spike ARS-006 conditions):
- skeleton: ceapi events touching the Arsenal FAMILY (senior 11, Res. 9249,
  U18 5679, Youth 50683 → club 'arsenal'); end-of-loan rows already skipped
  by the parser; special pseudo-clubs (from) → unattached (NULL).
- wiki match: same player + direction, |date delta| ≤ 60 days OR same
  July-June year-frame when a side is date-less.
- agreement_date: TM's (skeleton); differing wiki date recorded in notes.
- fees: wiki outlet layer wins (fee_source='wikipedia' + citation);
  TM amount recorded as baseline in notes; BOTH amounts materially
  differing → dispute entry. TM-only amounts → fee carried with
  'TM baseline, no outlet cross-check' note (harness will WARN).
- 'U'/undisclosed from wiki → fee_status='undisclosed', amounts NULL.
- loan→permanent same player+club pairs get linked_transfer_id + note.
"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect.tm_history import baseline_transfer_type, parse_history
from lib.common import RAW_DIR

OUT = RAW_DIR / "B005-ars-fees"
ENUM = RAW_DIR / "B004-ars-enumeration-wiki" / "enumeration.json"
ARSENAL_FAMILY = {"11", "9249", "5679", "50683"}
EXCLUDED_TM_IDS = {"224852"}   # Vieira namesake — twice-caught, never staged


def _d(s):
    return date.fromisoformat(s) if s else None


def main() -> None:
    resolution = json.loads((OUT / "identity_resolution.json").read_text())
    enum = json.loads(ENUM.read_text())

    # ---- wiki movements flattened, keyed by resolved player ----
    wiki_by_player: dict = {}
    wiki_unresolved = []
    name_to_res = {}
    for name, v in resolution.items():
        name_to_res[name] = v
        for alias in v.get("wiki_names", []):
            name_to_res.setdefault(alias, v)
    for season, data in enum.items():
        for direction in ("in", "out"):
            for r in data[direction]:
                nm = r["player"]["display"]
                v = name_to_res.get(nm)
                rec = {**r, "direction": direction, "season": season,
                       "revid": data["revid"]}
                if v and v.get("tm_id") and v["tm_id"] not in EXCLUDED_TM_IDS \
                        and v["status"] in ("spine", "dump-dob", "dump-unique"):
                    wiki_by_player.setdefault(v["tm_id"], []).append(rec)
                else:
                    wiki_unresolved.append(rec)

    # ---- ceapi skeleton events ----
    events, counterparties = [], {}
    for f in sorted((OUT / "ceapi").glob("*.json")):
        tm_id = f.stem
        if tm_id in EXCLUDED_TM_IDS:
            continue
        parsed = parse_history(json.loads(f.read_text()))
        for e in parsed["events"]:
            fids = {e["from_club"]["tm_club_id"], e["to_club"]["tm_club_id"]}
            if not (fids & ARSENAL_FAMILY):
                continue
            internal = fids <= ARSENAL_FAMILY   # youth->senior promotion class
            direction = ("in" if e["to_club"]["tm_club_id"] in ARSENAL_FAMILY
                         else "out")
            cpty = e["from_club"] if direction == "in" else e["to_club"]
            is_external_cpty = (not internal and not cpty["special"]
                                and cpty["tm_club_id"] not in ARSENAL_FAMILY)
            if is_external_cpty:
                c = counterparties.setdefault(cpty["tm_club_id"],
                                              {"names": set(), "wiki_targets": set()})
                c["names"].add(cpty["name"])
            events.append({
                "tm_player_id": tm_id, "direction": direction,
                "date": e["date"], "season_label": e["season_label"],
                "cpty_tm": cpty["tm_club_id"] if is_external_cpty else None,
                "cpty_name": cpty["name"] if is_external_cpty else None,
                "unattached": cpty["special"],
                "internal_promotion": internal,
                "tm_fee": e["fee"],
                "tm_type": ("academy-promotion" if internal
                            else baseline_transfer_type(e)),
                "tm_transfer_id": e["tm_transfer_id"],
                "wiki": None, "notes": [], "fee_plan": None,
            })

    # ---- merge wiki rows onto skeleton ----
    disputes, wiki_only = [], []
    for tm_id, rows in wiki_by_player.items():
        cand = [e for e in events if e["tm_player_id"] == tm_id]
        for r in rows:
            best, best_delta = None, None
            for e in cand:
                if e["direction"] != r["direction"] or e["wiki"]:
                    continue
                d1, d2 = _d(e["date"]), _d(r["transfer_date"])
                if d1 and d2:
                    delta = abs((d1 - d2).days)
                    if delta <= 60 and (best_delta is None or delta < best_delta):
                        best, best_delta = e, delta
                elif d1 or d2:
                    yr = (d1 or d2).year
                    season_start = int(r["season"][:4])
                    if yr in (season_start, season_start + 1):
                        if best is None:
                            best, best_delta = e, 9999
            if best is None:
                wiki_only.append(r)
                continue
            best["wiki"] = r
            if best_delta and best_delta not in (0, 9999):
                best["notes"].append(
                    f"wiki date {r['transfer_date']} differs from TM"
                    f" agreement date by {best_delta}d")
            wk, tk = r["fee"], best["tm_fee"]
            if wk["kind"] == "amount":
                best["fee_plan"] = {"status": "disclosed",
                                    "amount": wk["amount"], "currency": wk["currency"],
                                    "source": "wikipedia",
                                    "citation": (r["citations"] or [None])[0],
                                    "revid": r["revid"]}
                if tk["kind"] == "amount":
                    if wk["currency"] == tk["currency"]:
                        ratio = (max(wk["amount"], tk["amount"])
                                 / max(1.0, min(wk["amount"], tk["amount"])))
                        note = (f"TM baseline {tk['raw']!r}"
                                + (" MATERIALLY DIFFERS" if ratio > 1.15 else ""))
                        best["notes"].append(note)
                        if ratio > 1.15:
                            disputes.append(
                                f"{r['player']['display']} {r['season']}"
                                f" {r['direction']}: wiki {wk['amount']:.0f}"
                                f" {wk['currency']} vs TM {tk['raw']!r}")
                    else:
                        # root never converts (R8): cross-currency pairs are
                        # not comparable here — FX-aware comparison is the
                        # historian's / derived layer's, with the named rule
                        best["notes"].append(
                            f"TM baseline {tk['raw']!r} (cross-currency,"
                            " not compared at root)")
            elif wk["kind"] == "undisclosed":
                best["fee_plan"] = {"status": "undisclosed", "amount": None,
                                    "currency": None, "source": "wikipedia",
                                    "citation": (r["citations"] or [None])[0],
                                    "revid": r["revid"]}
                if tk["kind"] == "amount":
                    best["notes"].append(
                        f"officially undisclosed; TM baseline {tk['raw']!r}"
                        " (Walcott class — never promoted to a value)")
            elif wk["kind"] in ("free", "swap_free", "end_of_contract"):
                best["fee_plan"] = {"status": "free", "amount": 0,
                                    "currency": None, "source": "wikipedia",
                                    "citation": (r["citations"] or [None])[0],
                                    "revid": r["revid"]}
            elif wk["kind"] in ("loan_na", "none", "training_compensation", "swap"):
                best["fee_plan"] = None   # falls through to TM baseline below
                best["notes"].append(f"wiki fee cell: {wk['kind']}")

    # TM-only fee plans
    tm_only_amounts = 0
    for e in events:
        if e["fee_plan"] is None:
            tk = e["tm_fee"]
            if tk["kind"] == "amount":
                e["fee_plan"] = {"status": "disclosed", "amount": tk["amount"],
                                 "currency": tk["currency"], "source": "tm-baseline",
                                 "citation": None, "revid": None}
                e["notes"].append("TM baseline, no outlet cross-check")
                tm_only_amounts += 1
            elif tk["kind"] == "loan_fee":
                e["fee_plan"] = {"status": "disclosed", "amount": None,
                                 "currency": None, "loan_fee": tk["amount"],
                                 "loan_fee_currency": tk["currency"],
                                 "source": "tm-baseline", "citation": None,
                                 "revid": None}
                e["notes"].append("TM loan fee, no outlet cross-check")
            elif tk["kind"] == "undisclosed":
                e["fee_plan"] = {"status": "undisclosed", "amount": None,
                                 "currency": None, "source": "tm-baseline",
                                 "citation": None, "revid": None}
            elif tk["kind"] == "free":
                e["fee_plan"] = {"status": "free", "amount": 0, "currency": None,
                                 "source": "tm-baseline", "citation": None,
                                 "revid": None}
            else:
                e["fee_plan"] = {"status": "not_stated", "amount": None,
                                 "currency": None, "source": None,
                                 "citation": None, "revid": None}

    # loan -> permanent linking (same player + counterparty)
    linked = 0
    by_pc: dict = {}
    for e in events:
        by_pc.setdefault((e["tm_player_id"], e["cpty_tm"], e["direction"]),
                         []).append(e)
    for group in by_pc.values():
        loans = [e for e in group if e["tm_type"] == "loan"]
        perms = [e for e in group if e["tm_type"] == "permanent"]
        for ln in loans:
            later = [p for p in perms if p["date"] and ln["date"]
                     and p["date"] > ln["date"]]
            if later:
                ln["linked_to"] = later[0]["tm_transfer_id"]
                ln["notes"].append("loan linked to later permanent"
                                   " (R7 two-event structure)")
                linked += 1

    # wiki targets enrich the counterparty worklist
    for e in events:
        if e["wiki"] and e["cpty_tm"]:
            t = e["wiki"]["counterparty"].get("target")
            if t:
                counterparties[e["cpty_tm"]]["wiki_targets"].add(t)

    # ---- emit ----
    (OUT / "merged_events.json").write_text(json.dumps(
        events, indent=1, ensure_ascii=False, default=sorted))
    (OUT / "counterparty_worklist.json").write_text(json.dumps(
        {tm: {"names": sorted(v["names"]), "wiki_targets": sorted(v["wiki_targets"])}
         for tm, v in sorted(counterparties.items())},
        indent=1, ensure_ascii=False))

    by_season: dict = {}
    for e in events:
        yr = (e["date"] or "????")[:4]
        s = by_season.setdefault(yr, {"in": 0, "out": 0})
        s[e["direction"]] += 1
    fee_mix: dict = {}
    for e in events:
        fee_mix[e["fee_plan"]["source"] or "none"] = \
            fee_mix.get(e["fee_plan"]["source"] or "none", 0) + 1
    report = ["# B005 merge preview (NOTHING STAGED)", "",
              f"skeleton events (Arsenal family): {len(events)}",
              f"wiki-matched: {sum(1 for e in events if e['wiki'])}"
              f"  wiki-only (no TM event): {len(wiki_only)}"
              f"  wiki-unresolved-player: {len(wiki_unresolved)}",
              f"fee source mix: {fee_mix}",
              f"TM-only amounts (outlet research needed): {tm_only_amounts}",
              f"loan->permanent links: {linked}",
              f"fee disputes (wiki vs TM material): {len(disputes)}",
              f"counterparty clubs needing curation: {len(counterparties)}", ""]
    if disputes:
        report.append("## FEE DISPUTES (historian)")
        report.extend(f"- {d}" for d in disputes)
    report.append("\n## per-year event counts")
    for yr in sorted(by_season):
        report.append(f"- {yr}: {by_season[yr]}")
    report.append("\n## wiki-only movements (first 30 — TM lacks the event)")
    for r in wiki_only[:30]:
        report.append(f"- {r['season']} {r['direction']}"
                      f" {r['player']['display']} ({r['fee']['kind']})")
    (OUT / "merge_preview.md").write_text("\n".join(report))
    print("\n".join(report[:12]))
    print(f"artifacts -> {OUT}")


if __name__ == "__main__":
    main()
