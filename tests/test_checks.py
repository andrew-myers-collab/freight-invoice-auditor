import unittest
from decimal import Decimal

from fia import checks, claims
from tests import helpers as h

D = Decimal


def run(lines, ships=None):
    ships = ships if ships is not None else {"TRK-T1": h.ship()}
    return checks.run_audit(ships, lines, h.rates())


def ids(result):
    return [f.check_id for f in result.findings]


class CheckTests(unittest.TestCase):
    def test_clean_line_is_quiet(self):
        res = run([h.line(), h.line(line=2, charge_code="FUEL", amount="1.53")])
        self.assertEqual(res.findings, [])
        self.assertEqual((res.lines_read, res.lines_checked), (2, 2))

    def test_fia001_across_two_invoices(self):
        res = run([h.line(), h.line(invoice_id="INV-T2", invoice_date="2026-11-16")])
        self.assertEqual(ids(res), ["FIA001"])
        self.assertEqual(res.findings[0].invoice_id, "INV-T2")  # the later copy
        self.assertEqual(res.findings[0].claim, D("12.20"))

    def test_fia001_inside_one_invoice(self):
        res = run([h.line(), h.line(line=2)])
        self.assertEqual([(f.check_id, f.line) for f in res.findings], [("FIA001", 2)])

    def test_fia001_original_is_first_by_date_even_if_listed_last(self):
        late = h.line(invoice_id="INV-T2", invoice_date="2026-11-16")
        res = run([late, h.line()])
        self.assertEqual([f.invoice_id for f in res.findings], ["INV-T2"])

    def test_fia001_quiet_for_different_codes(self):
        res = run([h.line(), h.line(line=2, charge_code="FUEL", amount="1.53")])
        self.assertNotIn("FIA001", ids(res))

    def test_fia002_fires_for_unknown_tracking_id(self):
        res = run([h.line(tracking_id="TRK-NONE")])
        self.assertEqual(ids(res), ["FIA002"])
        self.assertEqual(res.findings[0].claim, D("12.20"))

    def test_fia002_quiet_for_known_tracking_id(self):
        self.assertNotIn("FIA002", ids(run([h.line()])))

    def test_fia003_fires_for_weight_above_billable(self):
        res = run([h.line(billed_weight_lb=D("8"), amount="13.85")])
        self.assertEqual(ids(res), ["FIA003"])
        self.assertEqual(res.findings[0].claim, D("1.65"))
        self.assertEqual(res.findings[0].reason, "billed 8 lb, expected 5 lb")

    def test_fia003_quiet_at_billable_weight(self):
        self.assertNotIn("FIA003", ids(run([h.line()])))

    def test_fia004_fires_for_wrong_zone(self):
        res = run([h.line(zone="6", amount="13.10")])
        self.assertEqual(ids(res), ["FIA004"])
        self.assertEqual(res.findings[0].claim, D("0.90"))

    def test_fia004_quiet_for_right_zone(self):
        self.assertNotIn("FIA004", ids(run([h.line()])))

    def test_fia005_fires_for_wrong_base_price(self):
        res = run([h.line(amount="13.20")])
        self.assertEqual(ids(res), ["FIA005"])
        self.assertEqual(res.findings[0].claim, D("1.00"))

    def test_fia005_quiet_within_tolerance(self):
        self.assertEqual(ids(run([h.line(amount="12.21")])), [])

    def test_fia006_fires_for_wrong_fuel(self):
        res = run([h.line(charge_code="FUEL", amount="2.00")])
        self.assertEqual(ids(res), ["FIA006"])
        self.assertEqual(res.findings[0].claim, D("0.47"))

    def test_fia006_quiet_for_right_fuel(self):
        self.assertEqual(ids(run([h.line(charge_code="FUEL", amount="1.53")])), [])

    def test_fia007_fires_without_cause_flag(self):
        res = run([h.line(charge_code="RESI", amount="4.95")])
        self.assertEqual(ids(res), ["FIA007"])
        self.assertEqual(res.findings[0].claim, D("4.95"))

    def test_fia007_quiet_with_cause_flag(self):
        res = run([h.line(charge_code="RESI", amount="4.95")],
                  {"TRK-T1": h.ship(residential=True)})
        self.assertEqual(ids(res), [])

    def test_fia008_fires_for_wrong_accessorial_amount(self):
        res = run([h.line(charge_code="SIG", amount="8.75")], {"TRK-T1": h.ship(signature=True)})
        self.assertEqual(ids(res), ["FIA008"])
        self.assertEqual(res.findings[0].claim, D("2.00"))

    def test_fia008_quiet_for_table_amount(self):
        res = run([h.line(charge_code="SIG", amount="6.75")], {"TRK-T1": h.ship(signature=True)})
        self.assertEqual(ids(res), [])

    def test_fia009_fires_for_other_service(self):
        res = run([h.line(service="EXPRESS", amount="24.00")])
        self.assertEqual(ids(res), ["FIA009"])
        self.assertEqual(res.findings[0].claim, D("11.80"))

    def test_fia009_quiet_for_same_service(self):
        self.assertNotIn("FIA009", ids(run([h.line()])))

    def test_weight_and_zone_together_claim_once(self):
        res = run([h.line(billed_weight_lb=D("8"), zone="6", amount="14.75")])
        self.assertEqual(sorted(ids(res)), ["FIA003", "FIA004"])
        self.assertEqual(sum(f.claim for f in res.findings), D("2.55"))
        self.assertEqual([f.claim for f in res.findings if f.claim > 0], [D("2.55")])

    def test_fia010_addr_unknown_code_and_unknown_carrier(self):
        res = run([h.line(charge_code="ADDR", amount="19.00"),
                   h.line(line=2, charge_code="XYZ", amount="3.00"),
                   h.line(line=3, carrier="Other Carrier", charge_code="FUEL", amount="3.00")])
        self.assertEqual(ids(res), ["FIA010"] * 3)
        self.assertEqual(sum(f.claim for f in res.findings), D("0.00"))

    def test_fia011_undercharge_is_info_only(self):
        res = run([h.line(amount="11.20")])
        self.assertEqual(ids(res), ["FIA011"])
        self.assertEqual(res.findings[0].claim, D("0.00"))

    def test_fia012_unrated_shipment_gets_fia010(self):
        res = run([h.line(), h.line(line=2, charge_code="FUEL", amount="1.53")],
                  {"TRK-T1": h.ship(dest_zip="99901")})
        self.assertEqual(sorted(ids(res)), ["FIA010", "FIA010", "FIA012"])
        self.assertEqual(claims.reconcile(res.findings)[0], D("0.00"))


if __name__ == "__main__":
    unittest.main()
