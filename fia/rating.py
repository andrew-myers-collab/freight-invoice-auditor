"""Rate one shipment: dimensions, dim weight, billable weight, zone, base, fuel, accessorials."""
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Optional

CENT = Decimal("0.01")


def round_money(x):
    """Round half up to 2 places."""
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def round_dim(x):
    """Round to the nearest whole inch, half up."""
    return int((Decimal(x) + Decimal("0.5")).to_integral_value(ROUND_FLOOR))


def ceil_int(x):
    return int(Decimal(x).to_integral_value(ROUND_CEILING))


def dim_weight(length, width, height, divisor):
    return ceil_int(Decimal(length * width * height) / Decimal(divisor))


def find_zone(rates, origin_zip, dest_zip):
    """Return the zone from the first matching chart row, or None."""
    o3, d3 = origin_zip[:3], dest_zip[:3]
    for row in rates.zones:
        if row.origin3 == o3 and row.dest3_from <= d3 <= row.dest3_to:
            return row.zone
    return None


def price(rates, service, zone, lb):
    """Base price for a service, zone and whole pounds. None when the table has no price."""
    svc = rates.services.get(service)
    if svc is None or zone not in svc.zones or lb < 1 or lb > svc.max_lb:
        return None
    prices = svc.zones[zone]
    if not prices:
        return None
    if lb <= len(prices):
        return round_money(prices[lb - 1])
    return round_money(prices[-1] + (lb - len(prices)) * svc.over_per_lb)


def fuel_amount(rates, base):
    return round_money(base * rates.fuel_pct / 100)


def is_oversize(rates, dims):
    longest, mid, short = sorted(dims, reverse=True)
    return longest > rates.oversize_length or longest + 2 * (mid + short) > rates.oversize_girth


def rounded_dims(ship):
    return tuple(round_dim(d) for d in (ship.length_in, ship.width_in, ship.height_in))


def causes(rates, ship):
    """Accessorial codes whose cause flag is present on the shipment."""
    codes = []
    if ship.residential:
        codes.append("RESI")
    if ship.liftgate:
        codes.append("LIFT")
    if ship.signature:
        codes.append("SIG")
    if ship.dest_area == "remote":
        codes.append("DAS")
    if is_oversize(rates, rounded_dims(ship)):
        codes.append("OVERSIZE")
    return codes


@dataclass(frozen=True)
class Rating:
    service: str
    dims: tuple
    dim_weight: int
    actual_lb: int
    billable_lb: int
    zone: Optional[int]
    base: Optional[Decimal]
    fuel: Optional[Decimal]
    accessorials: dict
    error: Optional[str]


def rate_shipment(rates, ship, service=None):
    """Rate a shipment. Use `service` to price another service on the same parcel."""
    service = service or ship.service
    dims = rounded_dims(ship)
    dimw = dim_weight(*dims, rates.dim_divisor)
    actual = ceil_int(ship.weight_lb)
    billable = max(actual, dimw)
    zone = find_zone(rates, ship.origin_zip, ship.dest_zip)
    acc = {c: rates.accessorials[c] for c in causes(rates, ship)}
    base = fuel = error = None
    if zone is None:
        error = f"no zone row for {ship.origin_zip[:3]} -> {ship.dest_zip[:3]}"
    else:
        base = price(rates, service, zone, billable)
        if base is None:
            error = f"no price for {service} zone {zone} at {billable} lb"
        else:
            fuel = fuel_amount(rates, base)
    return Rating(service, dims, dimw, actual, billable, zone, base, fuel, acc, error)
