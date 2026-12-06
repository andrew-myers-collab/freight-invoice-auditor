import importlib.util
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from fia import checks, claims, load
from tests import helpers as h


class SampleTests(unittest.TestCase):
    def test_audit_matches_expected_json(self):
        expected = json.loads((h.SAMPLES / "expected.json").read_text(encoding="utf-8"))
        res = checks.run_audit(load.load_shipments(h.SAMPLES / "shipments.csv"),
                               load.load_invoices(h.SAMPLES / "invoices.csv"),
                               load.load_rates(h.SAMPLES / "rates.json"))
        counts = {}
        for f in res.findings:
            counts[f.check_id] = counts.get(f.check_id, 0) + 1
        cs = claims.build_claims(res.findings, "0.50")
        self.assertEqual(counts, expected["counts"])
        self.assertEqual(res.lines_read, expected["lines_read"])
        self.assertEqual(len(cs.rows), expected["claim_lines"])
        self.assertEqual(cs.grand_total, Decimal(expected["claim_total"]))

    def test_generator_reproduces_committed_samples(self):
        spec = importlib.util.spec_from_file_location("gen_samples", h.ROOT / "tools" / "gen_samples.py")
        gen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gen)
        with tempfile.TemporaryDirectory() as tmp:
            gen.build(tmp)
            for name in ("rates.json", "shipments.csv", "invoices.csv", "expected.json"):
                new = (Path(tmp) / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                old = (h.SAMPLES / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                self.assertEqual(new, old, name)

    def test_sample_has_dim_weight_shipment(self):
        ships = load.load_shipments(h.SAMPLES / "shipments.csv")
        from fia import rating
        r = rating.rate_shipment(load.load_rates(h.SAMPLES / "rates.json"), ships["TRK-000102"])
        self.assertGreater(r.dim_weight, r.actual_lb)
        self.assertEqual(r.billable_lb, r.dim_weight)


if __name__ == "__main__":
    unittest.main()
