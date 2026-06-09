"""ARS-008 ph1 — identity resolution for a cohort club's enumerated movements.

The CC0-FREE direct resolver (b005_resolve_direct), generalized from the
absent-class supplement to the PRIMARY path for a whole club: every enumerated
player resolves from its Wikipedia wiki_target article (the unambiguous
identity — one article = one person, no namesake risk) + the DOB parsed there,
gated by the standing age-plausibility rule. The CC0 dump is not used; root's
existing players spine IS used, as an accelerant AND to honour write-once ids.

Usage:
    python resolve_club_identities.py <batch_id>     # B013-manutd-transfer-events

WRITE-ONCE / SHARED-IDENTITY (the linchpin for shared-event dedup): player_id
is deterministic = slug(name)-birthyear. A player already in root (van Persie,
collected with Arsenal) MUST resolve to the SAME id here, or the transfer
natural key won't collapse and the shared event double-inserts. The resolver
constructs the id, then checks root.players: a hit -> status 'spine', id reused,
DOB verified identical (a mismatch is a LOUD conflict, never an overwrite).

Status classes (per distinct player):
  spine      — constructed id already in root.players (reuse, DOB verified)
  wiki-dob   — DOB (full or year) parsed from the wiki_target article
  no-article — no wikilink target (plain-text youth) -> waiver candidate, LOUD
  no-dob     — article exists but no parseable DOB, or age-gate fail -> LOUD

D-019 HARD-GATE (root-cause fix, generalized cohort-wide): a fee-bearing
in-window movement whose player does NOT resolve and is NOT explicitly waived
is FATAL — never silently excluded from the stage population.

Outputs (data/raw/<batch_id>/):
  identity_resolution.json   per distinct player
  dob_cache.json             {wiki_target: [dob|null, year|null]} (resumable)
  unresolved_in_window.json  every in-window movement that failed resolution
  resolution_report.md
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect.b005_resolve_direct import is_real_article, wiki_article_dob
from lib.common import CONFIG_DIR, RAW_DIR, ROOT_DB, connect, slugify

WINDOW_LO, WINDOW_HI = "2003-07-01", "2026-06-01"
_FLAG_RE = re.compile(r"\{\{\s*flag(?:icon|country)?\s*\|[^}]*\}\}", re.I)
_PAREN_RE = re.compile(r"\s*\(.*?\)\s*")
_NOWRAP_RE = re.compile(r"\{\{\s*nowrap\s*\|\s*([^{}|]*?)\s*\}\}", re.I)
_SORTNAME_RE = re.compile(
    r"\{\{\s*sortname\s*\|\s*([^|{}]+?)\s*\|\s*([^|{}]+?)\s*"
    r"(?:\|\s*([^|{}]*?)\s*)?\}\}", re.I)
_SORT_RE = re.compile(r"\{\{\s*sort\s*\|[^|{}]*\|\s*([^{}]*?)\s*\}\}", re.I)


def clean_name(s: str | None) -> str:
    # MUST match build_club_transfer_batch.clean_name byte-for-byte (waiver
    # matching depends on it). Unwrap name-bearing templates to text, strip
    # flags + any remaining templates + tags. {{sortname}} hid 5 marquee
    # Liverpool 2004-05 fees (Cissé/Alonso/Morientes) — chart-critical, not
    # cosmetic.
    if not s:
        return ""
    s = _FLAG_RE.sub(" ", s)        # strip flags FIRST (may nest inside nowrap)
    s = _NOWRAP_RE.sub(r"\1", s)
    s = _SORTNAME_RE.sub(lambda m: (m.group(3) or f"{m.group(1)} {m.group(2)}"), s)
    s = _SORT_RE.sub(r"\1", s)
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\{\{[^{}]*\}\}", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    return " ".join(s.split())


def _in_window(date: str | None) -> bool:
    if date and len(date) >= 10:
        return WINDOW_LO <= date[:10] <= WINDOW_HI
    return True  # date-less enumerated movement: its season is in-window


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: resolve_club_identities.py <batch_id>")
    batch_id = sys.argv[1]
    out_dir = RAW_DIR / batch_id
    enum = json.loads((out_dir / "enumeration.json").read_text())
    overrides_path = CONFIG_DIR / f"{batch_id}_overrides.json"
    overrides = json.loads(overrides_path.read_text()) if overrides_path.exists() else {}
    # normalize waiver strings through clean_name so a collector's literal-
    # template waiver ('{{nowrap| George Murray-Jones}}') still matches the now-
    # unwrapped display ('George Murray-Jones') — robust to the clean_name change
    waivers = {clean_name(w) for w in overrides.get("identity_waivers", [])}
    oowe = set(overrides.get("out_of_window_excluded", []))

    dob_cache_path = out_dir / "dob_cache.json"
    dob_cache = json.loads(dob_cache_path.read_text()) if dob_cache_path.exists() else {}
    # central DOB overrides for vandalized/wrong infobox birth templates
    # (Ziyech: infobox shows fake 2010 → age-gate would silently drop his £36m)
    dob_overrides = {k: v for k, v in
                     json.loads((CONFIG_DIR / "dob_overrides.json").read_text()).items()
                     if not k.startswith("_")}

    # ---- gather distinct players keyed by wiki_target (identity), else display ----
    players: dict[str, dict] = {}
    for season, data in enum.items():
        year = int(season[:4])
        for direction in ("in", "out"):
            for r in data[direction]:
                tgt = r["player"].get("target")
                disp = clean_name(r["player"].get("display"))
                key = tgt or disp
                p = players.setdefault(key, {
                    "target": tgt, "displays": set(), "movements": 0,
                    "fee_bearing": False, "fb_in_window": False,
                    "earliest_year": 9999})
                # UPGRADE a None target if a later movement of the SAME player
                # (same display-key) carries a real wikilink — an unlinked
                # {{sortname}} IN row + a linked OUT row group under one key, and
                # setdefault kept the first (None) target, mis-marking a real
                # article 'no-article' and FATAL'ing a fee-bearing move (B016
                # Dossena/Riera/N'Gog/Flora: linked OUT row present, fee-bearing).
                if p["target"] is None and tgt:
                    p["target"] = tgt
                p["displays"].add(disp)
                p["movements"] += 1
                p["earliest_year"] = min(p["earliest_year"], year)
                feeb = r["fee"]["kind"] in ("amount", "amount_combined", "undisclosed", "tribunal")
                if feeb:
                    p["fee_bearing"] = True
                    if _in_window(r.get("transfer_date")):
                        p["fb_in_window"] = True

    # ---- spine from root: deterministic-id reuse + DOB verification ----
    root = connect(ROOT_DB)
    spine_ids = {row["player_id"]: (row["full_name"], row["birth_date"])
                 for row in root.execute(
                     "SELECT player_id, full_name, birth_date FROM players")}

    resolution: dict[str, dict] = {}
    counts = {"spine": 0, "wiki-dob": 0, "no-article": 0, "no-dob": 0, "override": 0}
    conflicts = []
    fetches = 0
    for key, p in sorted(players.items()):
        disp = sorted(p["displays"])[0]
        entry = {"target": p["target"], "displays": sorted(p["displays"]),
                 "movements": p["movements"], "fee_bearing": p["fee_bearing"],
                 "fb_in_window": p["fb_in_window"],
                 "earliest_year": p["earliest_year"]}
        disp_name = _PAREN_RE.sub(" ", disp).strip()
        if not is_real_article(p["target"]):
            # display-keyed DOB override: an UNLINKED cell (sortname, no
            # wikilink) for a NAMED player verified to a real article — resolve
            # only when an explicit, historian-verifiable DOB is supplied
            # (never an unguarded display-name guess; the Vieira/Edu rule holds).
            if disp_name in dob_overrides:
                dob = dob_overrides[disp_name]
                yr = int(dob[:4])
                if p["earliest_year"] - yr >= 14:
                    pid = f"{slugify(disp_name)}-{yr}"
                    entry.update(dob=dob, dob_year=yr, player_id=pid,
                                 status=("spine" if pid in spine_ids else "override"))
                else:
                    entry["status"] = "no-article"
            else:
                entry["status"] = "no-article"
        else:
            name = _PAREN_RE.sub(" ", p["target"]).strip()
            if p["target"] in dob_overrides:
                dob = dob_overrides[p["target"]]
                yr = int(dob[:4])
            elif p["target"] in dob_cache:
                dob, yr = dob_cache[p["target"]]
            else:
                try:
                    dob, yr = wiki_article_dob(p["target"])
                except Exception as exc:  # noqa: BLE001 — recorded, never silent
                    dob, yr = None, None
                    entry["error"] = str(exc)[:120]
                dob_cache[p["target"]] = [dob, yr]
                fetches += 1
                if fetches % 25 == 0:
                    dob_cache_path.write_text(json.dumps(dob_cache, ensure_ascii=False))
                    print(f"  ...{fetches} DOB fetches", file=sys.stderr)
                # spacing handled by the shared wikipedia throttle in wiki_article_dob
            if yr is None:
                entry["status"] = "no-dob"
            elif p["earliest_year"] - yr < 14:   # age-plausibility gate
                entry["status"] = "no-dob"
                entry["age_gate_fail"] = f"{p['earliest_year']}-{yr}"
            else:
                pid = f"{slugify(name)}-{yr}"
                entry.update(dob=dob, dob_year=yr, player_id=pid)
                if pid in spine_ids:
                    sname, sdob = spine_ids[pid]
                    if dob and sdob and dob != sdob:
                        conflicts.append(f"{pid}: wiki dob {dob} != root {sdob}")
                    entry["status"] = "spine"
                else:
                    entry["status"] = "wiki-dob"
        counts[entry["status"]] += 1
        resolution[key] = entry

    dob_cache_path.write_text(json.dumps(dob_cache, ensure_ascii=False))
    (out_dir / "identity_resolution.json").write_text(
        json.dumps(resolution, indent=1, ensure_ascii=False))

    # ---- D-019 LOUD guard at identity-resolution stage ----
    resolved = {"spine", "wiki-dob", "override"}
    status_by_disp = {}
    for key, v in resolution.items():
        for d in v["displays"]:
            status_by_disp[d] = v["status"]
    dropped = []
    for season, data in enum.items():
        for direction in ("in", "out"):
            for r in data[direction]:
                if not _in_window(r.get("transfer_date")):
                    continue
                disp = clean_name(r["player"].get("display"))
                if disp in oowe:
                    continue
                st = status_by_disp.get(disp)
                if st not in resolved:
                    dropped.append({
                        "season": season, "direction": direction,
                        "player_display": disp,
                        "wiki_target": r["player"].get("target"),
                        "movement_type": r.get("movement_type"),
                        "fee_kind": r["fee"]["kind"], "fee_raw": r["fee"].get("raw"),
                        "counterparty": (r.get("counterparty") or {}).get("display"),
                        "transfer_date": r.get("transfer_date"), "status": st})
    (out_dir / "unresolved_in_window.json").write_text(
        json.dumps(dropped, indent=1, ensure_ascii=False))

    fee_bearing_unresolved = [
        d for d in dropped
        if d["fee_kind"] in ("amount", "amount_combined", "undisclosed", "tribunal")
        and d["player_display"] not in waivers]

    report = [f"# {batch_id} identity resolution", "",
              f"distinct players: {len(resolution)}", f"counts: {counts}",
              f"DOB fetches this run: {fetches}",
              f"in-window unresolved movements: {len(dropped)}"
              f" ({len(fee_bearing_unresolved)} fee-bearing & unwaived)", ""]
    if conflicts:
        report.append("## DOB CONFLICTS vs root (historian):")
        report += [f"- {c}" for c in conflicts]
        report.append("")
    report.append("## fee-bearing unresolved in-window (must waive or resolve):")
    for d in fee_bearing_unresolved:
        report.append(f"- [{d['season']}] {d['player_display']} ({d['fee_kind']},"
                      f" {d['status']}, target={d['wiki_target']!r})")
    report.append("\n## no-article / no-dob (waiver/historian candidates):")
    for key, v in sorted(resolution.items()):
        if v["status"] in ("no-article", "no-dob"):
            report.append(f"- {sorted(v['displays'])[0]} ({v['status']};"
                          f" target={v['target']!r}; fee_bearing={v['fee_bearing']};"
                          f" {v['movements']} movement(s))")
    (out_dir / "resolution_report.md").write_text("\n".join(report))

    print(f"distinct players: {len(resolution)}; counts: {counts}")
    print(f"DOB conflicts vs root: {len(conflicts)}")
    print(f"D-019 GUARD: {len(dropped)} in-window unresolved;"
          f" {len(fee_bearing_unresolved)} fee-bearing & unwaived", file=sys.stderr)
    print(f"report -> {out_dir / 'resolution_report.md'}")
    if conflicts:
        raise SystemExit(f"FATAL: {len(conflicts)} player DOB conflicts vs root —"
                         " write-once id would be violated; historian must rule")
    if fee_bearing_unresolved:
        lines = "\n".join(
            f"  - [{d['season']}] {d['player_display']} -> {d['wiki_target']}"
            f" ({d['fee_kind']}, {d['movement_type']})"
            for d in fee_bearing_unresolved)
        raise SystemExit(
            f"FATAL (D-019 identity silent-drop guard): {len(fee_bearing_unresolved)}"
            f" fee-bearing in-window {batch_id} movements failed identity resolution"
            f" and would be SILENTLY DROPPED. Resolve each, or add its player_display"
            f" to {overrides_path.name} 'identity_waivers' with a reason."
            f"\n{lines}")


if __name__ == "__main__":
    main()
