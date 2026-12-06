"""Build the claim list from findings."""
import csv
from dataclasses import dataclass
from decimal import Decimal

from .checks import INFO_CHECKS

COLUMNS = ["invoice_id", "line", "tracking_id", "charge_code", "check_id",
           "billed", "expected", "claim", "reason"]


@dataclass
class ClaimSet:
    rows: list          # claimed findings, sorted by invoice then line
    below_min: list     # claim above zero but under --min-claim
    invoice_totals: dict
    grand_total: Decimal


def build_claims(findings, min_claim):
    """Keep one row per claimed line. Info checks never become claims."""
    min_claim = Decimal(str(min_claim))
    claimable = [f for f in findings if f.claim > 0 and f.check_id not in INFO_CHECKS]
    key = lambda f: (f.invoice_id, f.line)
    rows = sorted((f for f in claimable if f.claim >= min_claim), key=key)
    below = sorted((f for f in claimable if f.claim < min_claim), key=key)
    totals = {}
    for f in rows:
        totals[f.invoice_id] = totals.get(f.invoice_id, Decimal("0.00")) + f.claim
    return ClaimSet(rows, below, dict(sorted(totals.items())), sum((f.claim for f in rows), Decimal("0.00")))


def reconcile(findings):
    """Return (sum over findings, sum over lines). They differ if a line is claimed twice."""
    by_finding = sum((f.claim for f in findings), Decimal("0.00"))
    per_line = {}
    for f in findings:
        k = (f.invoice_id, f.line)
        per_line[k] = max(per_line.get(k, Decimal("0.00")), f.claim)
    return by_finding, sum(per_line.values(), Decimal("0.00"))


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(COLUMNS)
        for f in rows:
            w.writerow([f.invoice_id, f.line, f.tracking_id, f.charge_code, f.check_id,
                        f"{f.billed:.2f}", f"{f.expected:.2f}", f"{f.claim:.2f}", f.reason])
