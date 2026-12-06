import csv
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from fia import checks, claims
from tests import helpers as h

D = Decimal


def finding(check="FIA003", inv="INV-A", line=1, claim="5.00"):
    return checks.Finding(check, inv, line, "TRK-1", "BASE", "Demo Parcel",
                          D("10.00"), D("5.00"), D(claim), "reason")


class ClaimTests(unittest.TestCase):
    def test_min_claim_filter(self):
        fs = [finding(claim="0.49"), finding(line=2, claim="0.50")]
        cs = claims.build_claims(fs, "0.50")
        self.assertEqual([f.line for f in cs.rows], [2])
        self.assertEqual([f.line for f in cs.below_min], [1])

    def test_sort_order(self):
        fs = [finding(inv="INV-B", line=1), finding(inv="INV-A", line=10),
              finding(inv="INV-A", line=2)]
        cs = claims.build_claims(fs, "0.50")
        self.assertEqual([(f.invoice_id, f.line) for f in cs.rows],
                         [("INV-A", 2), ("INV-A", 10), ("INV-B", 1)])

    def test_invoice_totals(self):
        fs = [finding(inv="INV-A", line=1, claim="1.10"), finding(inv="INV-A", line=2, claim="2.20"),
              finding(inv="INV-B", line=1, claim="4.00")]
        cs = claims.build_claims(fs, "0.50")
        self.assertEqual(cs.invoice_totals, {"INV-A": D("3.30"), "INV-B": D("4.00")})

    def test_grand_total_equals_sum_of_rows_and_csv(self):
        fs = [finding(line=1, claim="1.10"), finding(line=2, claim="2.20"), finding(line=3, claim="0.30")]
        cs = claims.build_claims(fs, "0.50")
        self.assertEqual(cs.grand_total, sum(f.claim for f in cs.rows))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.csv"
            claims.write_csv(path, cs.rows)
            with open(path, newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
        self.assertEqual(list(rows[0]), claims.COLUMNS)
        self.assertEqual(sum(D(r["claim"]) for r in rows), cs.grand_total)

    def test_fia011_never_in_claim_file(self):
        cs = claims.build_claims([finding(check="FIA011", claim="9.00"),
                                  finding(check="FIA010", line=2, claim="9.00")], "0.50")
        self.assertEqual(cs.rows, [])
        self.assertEqual(cs.below_min, [])

    def test_reconcile_detects_double_claim_on_one_line(self):
        a, b = finding(check="FIA003", claim="2.00"), finding(check="FIA004", claim="2.00")
        by_finding, by_line = claims.reconcile([a, b])
        self.assertEqual((by_finding, by_line), (D("4.00"), D("2.00")))

    def test_no_line_claimed_twice_in_sample_data(self):
        from fia import load
        res = checks.run_audit(load.load_shipments(h.SAMPLES / "shipments.csv"),
                               load.load_invoices(h.SAMPLES / "invoices.csv"),
                               load.load_rates(h.SAMPLES / "rates.json"))
        seen = [(f.invoice_id, f.line) for f in res.findings if f.claim > 0]
        self.assertEqual(len(seen), len(set(seen)))
        by_finding, by_line = claims.reconcile(res.findings)
        self.assertEqual(by_finding, by_line)


if __name__ == "__main__":
    unittest.main()
