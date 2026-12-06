"""Run checks FIA001 to FIA012 over invoice lines."""
from dataclasses import dataclass
from decimal import Decimal

from . import rating as rt

ZERO = Decimal("0.00")
ACCESSORIAL = ("RESI", "LIFT", "SIG", "DAS", "OVERSIZE")
KNOWN_CODES = ("BASE", "FUEL", "ADDR") + ACCESSORIAL
INFO_CHECKS = ("FIA010", "FIA011", "FIA012")


@dataclass(frozen=True)
class Finding:
    check_id: str
    invoice_id: str
    line: int
    tracking_id: str
    charge_code: str
    carrier: str
    billed: Decimal
    expected: Decimal
    claim: Decimal
    reason: str


@dataclass
class AuditResult:
    lines_read: int
    lines_checked: int
    findings: list


def num(d):
    """Plain text for a Decimal without exponent or trailing zeros."""
    return format(Decimal(d).normalize(), "f")


def _check_line(inv, ship, rates, first, rating_for, out, unrated):
    """Append findings for one invoice line. A line gets at most one claim."""
    tol = rates.tol_amount

    def add(check, expected, claim, reason):
        out.append(Finding(check, inv.invoice_id, inv.line, inv.tracking_id,
                           inv.charge_code, inv.carrier, inv.amount, expected,
                           max(claim, ZERO), reason))

    if first is not inv:
        add("FIA001", ZERO, inv.amount, f"duplicate of {first.invoice_id}:{first.line}")
        return
    if ship is None:
        add("FIA002", ZERO, inv.amount, "tracking ID not in shipments")
        return
    if inv.carrier != rates.carrier:
        add("FIA010", ZERO, ZERO, f"carrier {inv.carrier} not in rates file")
        return
    if inv.charge_code not in KNOWN_CODES:
        add("FIA010", ZERO, ZERO, f"charge code {inv.charge_code} not in list")
        return
    if inv.charge_code == "ADDR":
        add("FIA010", ZERO, ZERO, "address correction charge, review")
        return

    code = inv.charge_code
    if code in ACCESSORIAL:
        if code not in rt.causes(rates, ship):
            add("FIA007", ZERO, inv.amount, f"{code} billed with no cause on the shipment")
            return
        table = rates.accessorials[code]
        diff = inv.amount - table
        if diff > tol:
            add("FIA008", table, diff, f"{code} billed {inv.amount}, rate table {table}")
        elif -diff > tol:
            add("FIA011", table, ZERO, f"{code} billed {inv.amount}, rate table {table} (under)")
        return

    rating = rating_for(ship)
    if rating.error:
        if rating.zone is None and ship.tracking_id not in unrated:
            unrated.add(ship.tracking_id)
            add("FIA012", ZERO, ZERO, rating.error)
        add("FIA010", ZERO, ZERO, f"not rated: {rating.error}")
        return

    if code == "BASE":
        _check_base(inv, ship, rates, rating, add)
    else:
        diff = inv.amount - rating.fuel
        if diff > tol:
            add("FIA006", rating.fuel, diff,
                f"FUEL billed {inv.amount}, expected {rating.fuel} "
                f"({num(rates.fuel_pct)}% of base {rating.base})")
        elif -diff > tol:
            add("FIA011", rating.fuel, ZERO, f"FUEL billed {inv.amount}, expected {rating.fuel} (under)")


def _check_base(inv, ship, rates, rating, add):
    tol = rates.tol_amount
    expected = rating.base
    fired = []
    if inv.billed_weight_lb > rating.billable_lb + rates.tol_weight:
        fired.append(("FIA003", f"billed {num(inv.billed_weight_lb)} lb, expected {rating.billable_lb} lb"))
    if inv.zone != str(rating.zone):
        fired.append(("FIA004", f"billed zone {inv.zone}, expected {rating.zone}"))
    if inv.service != ship.service:
        fired.append(("FIA009", f"billed service {inv.service}, shipped {ship.service}"))
    if fired:
        # One claim per line: the first fired check carries it.
        claim = inv.amount - expected
        lead = fired[0][0]
        for i, (cid, why) in enumerate(fired):
            if i == 0:
                add(cid, expected, claim, why)
            else:
                add(cid, expected, ZERO, f"{why}; claimed under {lead}")
        return
    diff = inv.amount - expected
    if diff > tol:
        add("FIA005", expected, diff, f"BASE billed {inv.amount}, expected {expected} (rate table)")
    elif -diff > tol:
        add("FIA011", expected, ZERO, f"BASE billed {inv.amount}, expected {expected} (under)")


def run_audit(shipments, invoices, rates):
    """Check every invoice line. Return an AuditResult with sorted findings."""
    ordered = sorted(invoices, key=lambda i: (i.invoice_date, i.invoice_id, i.line))
    originals, cache, unrated, out = {}, {}, set(), []

    def rating_for(ship):
        if ship.tracking_id not in cache:
            cache[ship.tracking_id] = rt.rate_shipment(rates, ship)
        return cache[ship.tracking_id]

    checked = 0
    for inv in ordered:
        first = originals.setdefault((inv.tracking_id, inv.charge_code), inv)
        _check_line(inv, shipments.get(inv.tracking_id), rates, first, rating_for, out, unrated)
        checked += 1
    out.sort(key=lambda f: (f.invoice_id, f.line, f.check_id))
    return AuditResult(len(invoices), checked, out)
