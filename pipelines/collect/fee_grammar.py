"""Fee-string grammar for Transfermarkt ceapi transfer histories (ARS-005).

Spike ARS-006 documented the wire formats: '€116.00m', 'free transfer',
'loan transfer', 'End of loan', '-', '?', and embedded HTML like
'Loan fee:<br /><i>€12.70m</i>'. TM's single figure is a BASELINE only —
guaranteed-vs-package attribution and structured deals come from the outlet
layer (precedence: filing > outlet > TM estimate), never from this parser.

parse_fee() returns a dict:
  kind   ∈ {'amount','loan_fee','free','loan_no_fee','end_of_loan',
            'undisclosed','none','unparsed'}
  amount float | None   (raw units of the stated currency)
  currency 'EUR'|'GBP'|'USD' | None
'unparsed' is a loud category — collectors must surface it, never coerce.
"""
from __future__ import annotations

import re

_CURRENCIES = {"€": "EUR", "£": "GBP", "$": "USD"}
_MULTIPLIERS = {"bn": 1e9, "m": 1e6, "k": 1e3, "th.": 1e3, "th": 1e3, "": 1.0}

_AMOUNT_RE = re.compile(
    r"(?P<cur>[€£$])\s*(?P<num>\d+(?:[.,]\d+)?)\s*(?P<mult>bn|m|k|Th\.?|)",
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(s: str) -> str:
    return _TAG_RE.sub(" ", s)


def parse_fee(raw: str | None) -> dict:
    out = {"kind": "unparsed", "amount": None, "currency": None, "raw": raw}
    if raw is None:
        out["kind"] = "none"
        return out
    txt = _strip_html(str(raw)).strip()
    low = txt.lower()

    if txt in ("-", "", "—"):
        out["kind"] = "none"
        return out
    if txt == "?":
        out["kind"] = "undisclosed"
        return out
    if "free transfer" in low or low == "free":
        out["kind"] = "free"
        return out
    if "end of loan" in low:
        out["kind"] = "end_of_loan"
        return out

    m = _AMOUNT_RE.search(txt)
    is_loan_fee = "loan fee" in low
    is_loan = "loan transfer" in low or (low.startswith("loan") and not is_loan_fee)

    if m:
        num = float(m.group("num").replace(",", "."))
        mult = _MULTIPLIERS[m.group("mult").lower().rstrip()
                            if m.group("mult") else ""]
        out["amount"] = num * mult
        out["currency"] = _CURRENCIES[m.group("cur")]
        out["kind"] = "loan_fee" if is_loan_fee else "amount"
        return out

    if is_loan:
        out["kind"] = "loan_no_fee"
        return out
    return out  # unparsed — surfaced, never coerced


# ---------------- self-test (spike ARS-006 wire formats) ----------------

_CASES = [
    ("€116.00m", {"kind": "amount", "amount": 116_000_000.0, "currency": "EUR"}),
    ("€180.00m", {"kind": "amount", "amount": 180_000_000.0, "currency": "EUR"}),
    ("free transfer", {"kind": "free", "amount": None, "currency": None}),
    ("loan transfer", {"kind": "loan_no_fee", "amount": None, "currency": None}),
    ("End of loan", {"kind": "end_of_loan", "amount": None, "currency": None}),
    ("-", {"kind": "none", "amount": None, "currency": None}),
    ("?", {"kind": "undisclosed", "amount": None, "currency": None}),
    ("Loan fee:<br /><i>€12.70m</i>",
     {"kind": "loan_fee", "amount": 12_700_000.0, "currency": "EUR"}),
    ("£5.00m", {"kind": "amount", "amount": 5_000_000.0, "currency": "GBP"}),
    ("€950Th.", {"kind": "amount", "amount": 950_000.0, "currency": "EUR"}),
    ("€800k", {"kind": "amount", "amount": 800_000.0, "currency": "EUR"}),
    ("€1.5bn", {"kind": "amount", "amount": 1_500_000_000.0, "currency": "EUR"}),
    ("gibberish 42", {"kind": "unparsed", "amount": None, "currency": None}),
    (None, {"kind": "none", "amount": None, "currency": None}),
]

if __name__ == "__main__":
    failures = 0
    for raw, expect in _CASES:
        got = parse_fee(raw)
        ok = all(got[k] == v for k, v in expect.items())
        if not ok:
            failures += 1
            print(f"FAIL {raw!r}: expected {expect}, got "
                  f"{ {k: got[k] for k in expect} }")
    print(f"{len(_CASES) - failures}/{len(_CASES)} fee-grammar cases pass")
    raise SystemExit(1 if failures else 0)
