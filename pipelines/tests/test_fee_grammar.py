"""Fee-package grammar regression (D-023 / D-026 / D-027 fixed as a CLASS).

The unified package grammar (build_club_transfer_batch.parse_package_grammar,
parse_efn_structure, parse_package) must resolve guaranteed BASE + contingent
PACKAGE across EVERY phrasing form found in the B013-B017 corpus. This test pins
the exemplar of each form so a future parser change cannot silently regress one.

Run: python pipelines/tests/test_fee_grammar.py   (exit 0 = green, 1 = a failure)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect.build_club_transfer_batch import (parse_efn_structure,  # noqa: E402
                                               parse_package)

# (label, raw, headline, headline_currency, expect_guaranteed, expect_package)
EFN_CASES = [
    # ---- D-023 (B013): base + add-on / rising-to inside an efn footnote ----
    ("D023 reported-as plus add-on",
     "Fee reported as £35 million, plus £5 million in add-ons.",
     None, None, 35e6, 40e6),
    ("D023 reported-as rising-to",
     "Fee reported as £45 million, rising to £50 million in add-ons.",
     None, None, 45e6, 50e6),
    ("D023 rising big",
     "Fee reported as £47 million, rising to £67.7 million in add-ons.",
     None, None, 47e6, 67.7e6),
    ("D023 small comma-base rising",
     "Reported as £420,600, rising to £7.6 million with potential add-ons",
     None, None, 420600.0, 7.6e6),
    # ---- D-026 (B014): inverted headline (headline IS the package) ----
    ("D026 Alvarez inverted",
     "£81,500,000{{efn|Fee widely reported as £64,400,000 initially, with up to "
     "£17,100,000 in add-ons.}}", 81.5e6, "GBP", 64.4e6, 81.5e6),
    ("D026 Torres mixed-currency",
     "£55,600,000{{efn|reported to be €55 million (£46.3 m) with up to €10 "
     "million (£9.3 m) in add ons.}}", 55.6e6, "GBP", 46.3e6, 55.6e6),
    # ---- D-027 (B015): 'Initial £BASE plus £ADDON' ----
    ("D027 Initial plus reported add-ons",
     "Initial £25 million plus reported £5 million add-ons",
     None, None, 25e6, 30e6),
    ("D027 Initial 55 plus 5",
     "Initial £55 million plus reported £5 million add-ons",
     None, None, 55e6, 60e6),
    # ---- de Ligt class (B013): headline + SAME-currency add-on -> precise sum,
    #      NOT the rounded headline (£38.5m + £4.3m = £42.8m, not £42m) ----
    ("deLigt headline+addon precise",
     "£42 m{{efn|Reported as £38.5 million with £4.3 million in add-ons}}",
     42e6, "GBP", 38.5e6, 42.8e6),
    ("Mazraoui headline+addon precise",
     "£15 m{{efn|Reported as £12.8 million with £4.3 million in add-ons}}",
     15e6, "GBP", 12.8e6, 17.1e6),
    ("Ugarte headline+addon precise",
     "£51 m{{efn|Reported as £42.1 million with £8.4 million in add-ons}}",
     51e6, "GBP", 42.1e6, 50.5e6),
    ("plus bonuses (non-obligation)",
     "Reported as £20 million plus £7 million bonuses.",
     None, None, 20e6, 27e6),
    # base-only footnote -> no package
    ("base-only no package",
     "Fee reported as £30 million.", None, None, 30e6, None),
]

# (label, raw, guaranteed, expect_package) — flat-cell path (efn carries no base)
FLAT_CASES = [
    ("Coutinho may eventually rise to",
     "£105,000,000{{efn-ua|Fee may eventually rise to £142,000,000.}}",
     105e6, 142e6),
    ("Alisson may eventually rise to",
     "£55,500,000{{efn-ua|Fee may eventually rise to £64,400,000.}}",
     55.5e6, 64.4e6),
    ("rising-to flat", "£47m rising to £55m", 47e6, 55e6),
    ("up-to flat", "£42m up to £50m", 42e6, 50e6),
    ("no package signal", "£30m", 30e6, None),
]


def main() -> int:
    fails = []
    for label, raw, hl, hc, eg, ep in EFN_CASES:
        g, p, _ = parse_efn_structure(raw, headline=hl, headline_currency=hc)
        if g != eg or p != ep:
            fails.append(f"EFN  {label}: got g={g} p={p}, expect g={eg} p={ep}")
    for label, raw, g, ep in FLAT_CASES:
        p, _ = parse_package(raw, g, "GBP")
        if p != ep:
            fails.append(f"FLAT {label}: got pkg={p}, expect {ep}")
    # obligation-to-buy is a future permanent (D-013), never a package
    o, _ = parse_package(
        "Includes an obligation to buy for £28 million plus £7 million bonuses.",
        3e6, "GBP")
    if o is not None:
        fails.append(f"obligation-to-buy: got pkg={o}, expect None")

    total = len(EFN_CASES) + len(FLAT_CASES) + 1
    if fails:
        print(f"fee_grammar: {len(fails)}/{total} FAILED")
        for f in fails:
            print(f"  FAIL {f}")
        return 1
    print(f"fee_grammar: {total}/{total} PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
