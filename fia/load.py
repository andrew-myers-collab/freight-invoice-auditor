"""Load shipments, invoices and rates. Every input error raises LoadError."""
import csv
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation


class LoadError(Exception):
    """Input file is missing, malformed or has a bad value."""


SHIP_COLS = ["tracking_id", "ship_date", "carrier", "service", "origin_zip", "dest_zip",
             "weight_lb", "length_in", "width_in", "height_in", "residential",
             "liftgate", "signature", "dest_area"]
INV_COLS = ["invoice_id", "invoice_date", "line", "carrier", "tracking_id", "service",
            "billed_weight_lb", "zone", "charge_code", "amount"]
ACC_CODES = ["RESI", "LIFT", "ADDR", "DAS", "SIG", "OVERSIZE"]


@dataclass(frozen=True)
class Shipment:
    tracking_id: str
    ship_date: str
    carrier: str
    service: str
    origin_zip: str
    dest_zip: str
    weight_lb: Decimal
    length_in: Decimal
    width_in: Decimal
    height_in: Decimal
    residential: bool
    liftgate: bool
    signature: bool
    dest_area: str


@dataclass(frozen=True)
class InvoiceLine:
    invoice_id: str
    invoice_date: str
    line: int
    carrier: str
    tracking_id: str
    service: str
    billed_weight_lb: Decimal
    zone: str
    charge_code: str
    amount: Decimal


@dataclass(frozen=True)
class ZoneRow:
    origin3: str
    dest3_from: str
    dest3_to: str
    zone: int


@dataclass(frozen=True)
class Service:
    max_lb: int
    zones: dict  # zone number -> list of prices for 1 lb, 2 lb, ...
    over_per_lb: Decimal


@dataclass(frozen=True)
class Rates:
    carrier: str
    currency: str
    dim_divisor: Decimal
    fuel_pct: Decimal
    zones: list
    services: dict
    accessorials: dict
    oversize_length: Decimal
    oversize_girth: Decimal
    tol_amount: Decimal
    tol_weight: Decimal


def _read(path, cols):
    """Return (row number, clean row dict) pairs. Row 1 is the header."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            names = reader.fieldnames or []
            missing = [c for c in cols if c not in names]
            if missing:
                raise LoadError(f"{path}: missing column(s): {', '.join(missing)}")
            return [(n, {c: (row.get(c) or "").strip() for c in cols})
                    for n, row in enumerate(reader, start=2)]
    except OSError as exc:
        raise LoadError(f"cannot read {path}: {exc.strerror}") from exc
    except csv.Error as exc:
        raise LoadError(f"{path}: bad CSV: {exc}") from exc


def _dec(path, n, col, val):
    try:
        out = Decimal(val)
    except InvalidOperation:
        out = None
    if out is None or not out.is_finite():
        raise LoadError(f"{path} row {n}: bad number in '{col}': {val!r}")
    return out


def _yn(path, n, col, val):
    if val not in ("Y", "N"):
        raise LoadError(f"{path} row {n}: '{col}' must be Y or N, got {val!r}")
    return val == "Y"


def _date(path, n, col, val):
    try:
        date.fromisoformat(val)
    except ValueError:
        raise LoadError(f"{path} row {n}: bad date in '{col}': {val!r}") from None
    return val


def _zip(path, n, col, val):
    if not (val.isdigit() and len(val) >= 3):
        raise LoadError(f"{path} row {n}: bad ZIP in '{col}': {val!r}")
    return val


def load_shipments(path):
    """Return a dict tracking_id -> Shipment."""
    out = {}
    for n, r in _read(path, SHIP_COLS):
        if not r["tracking_id"]:
            raise LoadError(f"{path} row {n}: empty tracking_id")
        if r["tracking_id"] in out:
            raise LoadError(f"{path} row {n}: duplicate tracking_id {r['tracking_id']}")
        if r["dest_area"] not in ("std", "remote"):
            raise LoadError(f"{path} row {n}: 'dest_area' must be std or remote, got {r['dest_area']!r}")
        weight = _dec(path, n, "weight_lb", r["weight_lb"])
        dims = [_dec(path, n, c, r[c]) for c in ("length_in", "width_in", "height_in")]
        if weight <= 0 or min(dims) <= 0:
            raise LoadError(f"{path} row {n}: weight and dimensions must be above zero")
        out[r["tracking_id"]] = Shipment(
            r["tracking_id"], _date(path, n, "ship_date", r["ship_date"]), r["carrier"],
            r["service"], _zip(path, n, "origin_zip", r["origin_zip"]),
            _zip(path, n, "dest_zip", r["dest_zip"]), weight, *dims,
            _yn(path, n, "residential", r["residential"]),
            _yn(path, n, "liftgate", r["liftgate"]),
            _yn(path, n, "signature", r["signature"]), r["dest_area"])
    return out


def load_invoices(path):
    """Return a list of InvoiceLine in file order."""
    out, seen = [], set()
    for n, r in _read(path, INV_COLS):
        try:
            line = int(r["line"])
        except ValueError:
            raise LoadError(f"{path} row {n}: bad number in 'line': {r['line']!r}") from None
        key = (r["invoice_id"], line)
        if key in seen:
            raise LoadError(f"{path} row {n}: duplicate line {r['invoice_id']}:{line}")
        seen.add(key)
        out.append(InvoiceLine(
            r["invoice_id"], _date(path, n, "invoice_date", r["invoice_date"]), line,
            r["carrier"], r["tracking_id"], r["service"],
            _dec(path, n, "billed_weight_lb", r["billed_weight_lb"]), r["zone"],
            r["charge_code"], _dec(path, n, "amount", r["amount"])))
    return out


def parse_rates(obj, where="rates"):
    """Build Rates from a parsed JSON object (floats already Decimal)."""
    try:
        zones = [ZoneRow(str(z["origin3"]), str(z["dest3_from"]), str(z["dest3_to"]),
                         int(z["zone"])) for z in obj["zones"]]
        services = {}
        for name, s in obj["services"].items():
            services[name] = Service(
                int(s["max_lb"]),
                {int(k): [Decimal(str(p)) for p in v] for k, v in s["zones"].items()},
                Decimal(str(s["over_per_lb"])))
        acc = {k: Decimal(str(v)) for k, v in obj["accessorials"].items()}
        for code in ACC_CODES:
            if code not in acc:
                raise LoadError(f"{where}: accessorials is missing {code}")
        rates = Rates(
            str(obj["carrier"]), str(obj["currency"]), Decimal(str(obj["dim_divisor"])),
            Decimal(str(obj["fuel_pct"])), zones, services, acc,
            Decimal(str(obj["oversize"]["length_in"])),
            Decimal(str(obj["oversize"]["girth_plus_length_in"])),
            Decimal(str(obj["tolerance"]["amount"])),
            Decimal(str(obj["tolerance"]["weight_lb"])))
    except (KeyError, TypeError, ValueError, AttributeError, InvalidOperation) as exc:
        raise LoadError(f"{where}: missing or invalid field ({type(exc).__name__}: {exc})") from exc
    if rates.dim_divisor <= 0:
        raise LoadError(f"{where}: dim_divisor must be above zero")
    return rates


def load_rates(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            obj = json.load(fh, parse_float=Decimal)
    except OSError as exc:
        raise LoadError(f"cannot read {path}: {exc.strerror}") from exc
    except json.JSONDecodeError as exc:
        raise LoadError(f"{path}: bad JSON: {exc}") from exc
    return parse_rates(obj, str(path))
