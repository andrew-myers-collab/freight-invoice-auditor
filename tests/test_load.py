import contextlib
import io
import tempfile
import unittest
from decimal import Decimal

from fia import cli, load
from tests import helpers as h


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rates = h.write(self.tmp.name, "rates.json", h.RATES_JSON)

    def audit(self, ships, invoices):
        s = h.write(self.tmp.name, "s.csv", ships)
        i = h.write(self.tmp.name, "i.csv", invoices)
        return run_cli("audit", "--shipments", s, "--invoices", i, "--rates", self.rates)

    def test_missing_column_exits_2(self):
        bad = h.SHIP_HEADER.replace("dest_area", "area") + h.SHIP_ROW
        code, _, err = self.audit(bad, h.INV_HEADER + h.INV_ROW)
        self.assertEqual(code, 2)
        self.assertIn("missing column", err)
        self.assertIn("dest_area", err)

    def test_bad_number_exits_2_with_row(self):
        bad = h.SHIP_HEADER + h.SHIP_ROW + h.SHIP_ROW.replace("TRK-T1", "TRK-T2").replace("30301,5,", "30301,abc,")
        code, _, err = self.audit(bad, h.INV_HEADER + h.INV_ROW)
        self.assertEqual(code, 2)
        self.assertIn("row 3", err)
        self.assertIn("weight_lb", err)

    def test_flags_accept_only_y_or_n(self):
        bad = h.SHIP_HEADER + h.SHIP_ROW.replace(",N,N,N,std", ",yes,N,N,std")
        code, _, err = self.audit(bad, h.INV_HEADER + h.INV_ROW)
        self.assertEqual(code, 2)
        self.assertIn("must be Y or N", err)
        ok = h.SHIP_HEADER + h.SHIP_ROW.replace(",N,N,N,std", ",Y,N,N,remote")
        ships = load.load_shipments(h.write(self.tmp.name, "ok.csv", ok))
        self.assertTrue(ships["TRK-T1"].residential)

    def test_decimal_parse(self):
        inv = h.INV_HEADER + h.INV_ROW.replace("12.20", "14.2")
        lines = load.load_invoices(h.write(self.tmp.name, "i.csv", inv))
        self.assertEqual(lines[0].amount, Decimal("14.2"))
        self.assertIsInstance(lines[0].amount, Decimal)

    def test_missing_file_exits_2(self):
        code, _, err = run_cli("summary", "--shipments", "nope.csv", "--invoices", "nope2.csv",
                               "--rates", self.rates)
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_rates_missing_field_exits_2(self):
        bad = h.write(self.tmp.name, "bad.json", '{"carrier": "Demo Parcel"}')
        s = h.write(self.tmp.name, "s.csv", h.SHIP_HEADER + h.SHIP_ROW)
        code, _, _ = run_cli("rate", "--shipments", s, "--rates", bad, "--tracking", "TRK-T1")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
