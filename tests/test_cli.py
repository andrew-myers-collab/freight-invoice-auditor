import json
import tempfile
import unittest

from tests import helpers as h
from tests.test_load import run_cli

GOOD_SHIP = h.SHIP_HEADER + h.SHIP_ROW


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rates = h.write(self.tmp.name, "rates.json", h.RATES_JSON)
        self.ships = h.write(self.tmp.name, "s.csv", GOOD_SHIP)

    def audit(self, invoice_rows, *extra):
        inv = h.write(self.tmp.name, "i.csv", h.INV_HEADER + invoice_rows)
        return run_cli("audit", "--shipments", self.ships, "--invoices", inv,
                       "--rates", self.rates, *extra)

    def test_exit_0_without_claims(self):
        code, out, _ = self.audit(h.INV_ROW)
        self.assertEqual(code, 0)
        self.assertIn("lines read 1, lines checked 1", out)
        self.assertIn("claims: 0 lines, total USD 0.00", out)

    def test_exit_1_with_claim(self):
        dup = "INV-T2,2026-11-16,1,Demo Parcel,TRK-T1,GROUND,5,5,BASE,12.20\n"
        code, out, _ = self.audit(h.INV_ROW + dup)
        self.assertEqual(code, 1)
        self.assertIn("FIA001 INV-T2:1  TRK-T1  duplicate of INV-T1:1  claim 12.20", out)

    def test_exit_2_for_usage_and_unknown_tracking(self):
        self.assertEqual(run_cli("audit")[0], 2)
        self.assertEqual(run_cli("nonsense")[0], 2)
        code, _, err = run_cli("rate", "--shipments", self.ships, "--rates", self.rates,
                               "--tracking", "TRK-NONE")
        self.assertEqual(code, 2)
        self.assertIn("unknown tracking ID", err)

    def test_json_parses_with_sorted_keys(self):
        dup = "INV-T2,2026-11-16,1,Demo Parcel,TRK-T1,GROUND,5,5,BASE,12.20\n"
        code, out, _ = self.audit(h.INV_ROW + dup, "--format", "json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(out, json.dumps(data, sort_keys=True, indent=2) + "\n")
        self.assertEqual(data["claim_total"], "12.20")
        self.assertEqual(data["lines_read"], data["lines_checked"])

    def test_markdown_has_totals_table(self):
        dup = "INV-T2,2026-11-16,1,Demo Parcel,TRK-T1,GROUND,5,5,BASE,12.20\n"
        md = self.tmp.name + "/c.md"
        self.audit(h.INV_ROW + dup, "--md", md)
        with open(md, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("| Invoice | Claim lines | Claim (USD) |", text)
        self.assertIn("| INV-T2 | 1 | 12.20 |", text)
        self.assertIn("| **Total** | **1** | **12.20** |", text)

    def test_same_input_gives_identical_output(self):
        dup = "INV-T2,2026-11-16,1,Demo Parcel,TRK-T1,GROUND,5,5,BASE,12.20\n"
        first = self.audit(h.INV_ROW + dup)
        second = self.audit(h.INV_ROW + dup)
        self.assertEqual(first, second)
        csv1, csv2 = self.tmp.name + "/a.csv", self.tmp.name + "/b.csv"
        self.audit(h.INV_ROW + dup, "--out-claims", csv1)
        self.audit(h.INV_ROW + dup, "--out-claims", csv2)
        with open(csv1, "rb") as a, open(csv2, "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_rate_prints_each_step(self):
        code, out, _ = run_cli("rate", "--shipments", self.ships, "--rates", self.rates,
                               "--tracking", "TRK-T1")
        self.assertEqual(code, 0)
        for label in ("dimensions", "dim weight", "actual", "billable", "zone", "base", "fuel",
                      "accessorials"):
            self.assertIn(label, out)
        self.assertIn("12.20", out)

    def test_min_claim_option(self):
        dup = "INV-T2,2026-11-16,1,Demo Parcel,TRK-T1,GROUND,5,5,BASE,12.20\n"
        code, out, _ = self.audit(h.INV_ROW + dup, "--min-claim", "20")
        self.assertEqual(code, 0)
        self.assertIn("below min-claim: 1 lines", out)

    def test_summary_by_check_carrier_invoice(self):
        dup = "INV-T2,2026-11-16,1,Demo Parcel,TRK-T1,GROUND,5,5,BASE,12.20\n"
        inv = h.write(self.tmp.name, "i.csv", h.INV_HEADER + h.INV_ROW + dup)
        for by, key in (("check", "FIA001"), ("carrier", "Demo Parcel"), ("invoice", "INV-T2")):
            code, out, _ = run_cli("summary", "--shipments", self.ships, "--invoices", inv,
                                   "--rates", self.rates, "--by", by)
            self.assertEqual(code, 0)
            self.assertIn(key, out)


if __name__ == "__main__":
    unittest.main()
