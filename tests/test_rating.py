import unittest
from decimal import Decimal

from fia import rating as rt
from tests import helpers as h

D = Decimal


class RatingTests(unittest.TestCase):
    def setUp(self):
        self.rates = h.rates()

    def test_dim_rounding_half_up(self):
        self.assertEqual(rt.round_dim(D("10.5")), 11)
        self.assertEqual(rt.round_dim(D("10.49")), 10)
        self.assertEqual(rt.round_dim(D("0.5")), 1)

    def test_dim_weight_ceil(self):
        self.assertEqual(rt.dim_weight(16, 12, 10, 139), 14)  # 1920 / 139 = 13.8
        self.assertEqual(rt.dim_weight(139, 1, 1, 139), 1)    # exact division, no round up

    def test_billable_is_max_of_actual_and_dim(self):
        light = h.ship(weight_lb=D("2.1"), length_in=D("20"), width_in=D("20"), height_in=D("20"))
        r = rt.rate_shipment(self.rates, light)
        self.assertEqual((r.actual_lb, r.dim_weight, r.billable_lb), (3, 58, 58))
        heavy = rt.rate_shipment(self.rates, h.ship(weight_lb=D("30.2")))
        self.assertEqual((heavy.actual_lb, heavy.dim_weight, heavy.billable_lb), (31, 1, 31))

    def test_zone_inside_range(self):
        self.assertEqual(rt.find_zone(self.rates, "75001", "30901"), 5)

    def test_zone_at_range_edges(self):
        self.assertEqual(rt.find_zone(self.rates, "75001", "30000"), 5)
        self.assertEqual(rt.find_zone(self.rates, "75001", "31999"), 5)
        self.assertIsNone(rt.find_zone(self.rates, "75001", "32000"))
        self.assertIsNone(rt.find_zone(self.rates, "75001", "29999"))

    def test_zone_not_found(self):
        r = rt.rate_shipment(self.rates, h.ship(dest_zip="99901"))
        self.assertIsNone(r.zone)
        self.assertIn("no zone row", r.error)
        self.assertIsNone(rt.find_zone(self.rates, "10001", "30301"))  # unknown origin

    def test_price_inside_list(self):
        self.assertEqual(rt.price(self.rates, "GROUND", 5, 2), D("10.40"))
        self.assertEqual(rt.price(self.rates, "GROUND", 5, 3), D("11.10"))

    def test_price_over_list(self):
        self.assertEqual(rt.price(self.rates, "GROUND", 5, 5), D("12.20"))  # 11.10 + 2 x 0.55
        self.assertIsNone(rt.price(self.rates, "GROUND", 5, 71))
        self.assertIsNone(rt.price(self.rates, "GROUND", 9, 3))

    def test_fuel_half_up(self):
        self.assertEqual(rt.fuel_amount(self.rates, D("10.40")), D("1.30"))
        self.assertEqual(rt.fuel_amount(self.rates, D("10.36")), D("1.30"))  # 1.295 rounds up
        self.assertEqual(rt.fuel_amount(self.rates, D("10.28")), D("1.29"))  # 1.285 rounds up

    def test_oversize_by_length(self):
        self.assertTrue(rt.is_oversize(self.rates, (97, 5, 5)))
        self.assertFalse(rt.is_oversize(self.rates, (96, 5, 5)))

    def test_oversize_by_girth(self):
        self.assertTrue(rt.is_oversize(self.rates, (60, 36, 3)))   # 60 + 78 = 138
        self.assertFalse(rt.is_oversize(self.rates, (60, 30, 5)))  # 60 + 70 = 130


if __name__ == "__main__":
    unittest.main()
