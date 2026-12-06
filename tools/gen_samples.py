"""Write synthetic sample files with planted defects. Standard library only.

Usage: python tools/gen_samples.py [output_dir]   (default: samples)
The generator prices lines with its own integer-cent code, not with the fia package,
so the expected counts in expected.json are an independent check.
"""
import csv
import json
import random
import re
import sys
from datetime import date, timedelta
from pathlib import Path

CARRIER = "Demo Parcel"
DIVISOR = 139
ZONE_CHART = [("000", "199", 8), ("200", "299", 7), ("300", "319", 5), ("320", "399", 6),
              ("400", "499", 5), ("500", "599", 4), ("600", "699", 4), ("700", "749", 3),
              ("750", "759", 2), ("760", "799", 3), ("800", "899", 6), ("900", "999", 8)]
ACC = {"RESI": 495, "LIFT": 4500, "ADDR": 1900, "DAS": 550, "SIG": 675, "OVERSIZE": 9500}
FUEL_PCT_X10 = 125  # 12.5 percent
INVOICES = [("INV-DEMO-0001", "2026-11-09"), ("INV-DEMO-0002", "2026-11-16"),
            ("INV-DEMO-0003", "2026-11-23")]


def cents(c):
    return f"{c // 100}.{c % 100:02d}"


def zone_of(dest_zip):
    for lo, hi, z in ZONE_CHART:
        if lo <= dest_zip[:3] <= hi:
            return z
    raise ValueError(dest_zip)


def ground_cents(zone, lb):
    return 600 + 40 * zone + (lb - 1) * (50 + 6 * zone)


def price_cents(service, zone, lb):
    g = ground_cents(zone, lb)
    return g if service == "GROUND" else g * 16 // 10 + 250


def fuel_cents(base):
    return (base * FUEL_PCT_X10 + 500) // 1000


def make_rates():
    services = {}
    for name in ("GROUND", "EXPRESS"):
        zones = {str(z): [f"@{cents(price_cents(name, z, lb))}@" for lb in range(1, 71)]
                 for z in range(2, 9)}
        services[name] = {"max_lb": 70, "zones": zones, "over_per_lb": "@0.55@"}
    obj = {"carrier": CARRIER, "currency": "USD", "dim_divisor": DIVISOR, "fuel_pct": "@12.5@",
           "zones": [{"origin3": "750", "dest3_from": lo, "dest3_to": hi, "zone": z}
                     for lo, hi, z in ZONE_CHART],
           "services": services,
           "accessorials": {k: f"@{cents(v)}@" for k, v in ACC.items()},
           "oversize": {"length_in": 96, "girth_plus_length_in": 130},
           "tolerance": {"amount": "@0.01@", "weight_lb": 0}}
    text = json.dumps(obj, sort_keys=True, indent=1)
    return re.sub(r'"@([^@]+)@"', r"\1", text) + "\n"


def make_shipments(rng):
    ships = []
    for i in range(120):
        week = i * 3 // 120
        d = date(2026, 11, 2) + timedelta(days=7 * week + rng.randint(0, 4))
        s = {"tracking_id": f"TRK-{101 + i:06d}", "ship_date": d.isoformat(), "carrier": CARRIER,
             "service": "GROUND" if rng.random() < 0.8 else "EXPRESS", "origin_zip": "75001",
             "dest_zip": f"{rng.randint(100, 999)}{rng.randint(0, 99):02d}",
             "wt10": rng.randint(5, 400), "dims": [rng.randint(6, 20) for _ in range(3)],
             "residential": rng.random() < 0.55, "liftgate": rng.random() < 0.08,
             "signature": rng.random() < 0.30, "remote": rng.random() < 0.15, "week": week}
        ships.append(s)
    # Fixed shipment 0: the example row from the README.
    ships[0].update(ship_date="2026-11-02", service="GROUND", dest_zip="30301", wt10=114,
                    dims=[16, 12, 10], residential=False, liftgate=False, signature=False,
                    remote=False)
    # Shipment 1: a large light box. Dim weight wins. No defect.
    ships[1].update(wt10=120, dims=[24, 18, 16], residential=False, liftgate=False,
                    signature=False, remote=False, service="GROUND")
    return ships


def billable(s):
    dimw = -(-(s["dims"][0] * s["dims"][1] * s["dims"][2]) // DIVISOR)
    return max(-(-s["wt10"] // 10), dimw)


def line_set(s, inv_service=None):
    """Clean lines for one shipment as dicts without a line number."""
    z, bill = zone_of(s["dest_zip"]), billable(s)
    base = price_cents(s["service"], z, bill)
    svc = inv_service or s["service"]
    rows = [("BASE", base), ("FUEL", fuel_cents(base))]
    for code, flag in (("RESI", s["residential"]), ("LIFT", s["liftgate"]),
                       ("SIG", s["signature"]), ("DAS", s["remote"])):
        if flag:
            rows.append((code, ACC[code]))
    return [{"tracking_id": s["tracking_id"], "service": svc, "weight": bill, "zone": z,
             "code": c, "amount": a} for c, a in rows]


def build(out_dir, seed=2026):
    rng = random.Random(seed)
    ships = make_shipments(rng)
    pool = list(range(2, 120))
    rng.shuffle(pool)

    def take(pred=lambda s: True, week=None):
        for idx in pool:
            s = ships[idx]
            if (week is None or s["week"] == week) and pred(s):
                pool.remove(idx)
                return idx
        raise RuntimeError("no candidate")

    heavy = lambda s: billable(s) >= 6 and zone_of(s["dest_zip"]) <= 7
    roles = {"dup1": take(week=0), "dup2": take(week=1),
             "w1": take(heavy), "w2": take(heavy), "w3": take(heavy),
             "z1": take(heavy), "z2": take(heavy), "both": take(heavy),
             "f5": take(), "f6": take(), "r1": take(), "r2": take(), "l1": take(),
             "s1": take(), "e1": take(), "a1": take(), "u1": take()}
    # Force the shipment attributes that each planted defect needs.
    ships[roles["f6"]].update(dest_zip="10345", wt10=450, service="GROUND")
    ships[roles["r1"]]["residential"] = False
    ships[roles["r2"]]["residential"] = False
    ships[roles["l1"]]["liftgate"] = False
    ships[roles["s1"]]["signature"] = True
    ships[roles["e1"]]["service"] = "GROUND"

    counts, claims = {}, []

    def planted(check, claim=None):
        counts[check] = counts.get(check, 0) + 1
        if claim:
            claims.append(claim)

    by_trk = {i: line_set(s) for i, s in enumerate(ships)}

    def base_line(idx):
        return by_trk[idx][0]

    def edit(idx, code, **kw):
        for ln in by_trk[idx]:
            if ln["code"] == code:
                ln.update(kw)
                return ln

    for key in ("w1", "w2", "w3"):
        idx = roles[key]
        s, z, bill = ships[idx], zone_of(ships[idx]["dest_zip"]), billable(ships[idx])
        new = price_cents(s["service"], z, bill + 3)
        edit(idx, "BASE", weight=bill + 3, amount=new)
        planted("FIA003", new - price_cents(s["service"], z, bill))
    for key in ("z1", "z2"):
        idx = roles[key]
        s, z, bill = ships[idx], zone_of(ships[idx]["dest_zip"]), billable(ships[idx])
        new = price_cents(s["service"], z + 1, bill)
        edit(idx, "BASE", zone=z + 1, amount=new)
        planted("FIA004", new - price_cents(s["service"], z, bill))
    idx = roles["both"]
    s, z, bill = ships[idx], zone_of(ships[idx]["dest_zip"]), billable(ships[idx])
    new = price_cents(s["service"], z + 1, bill + 3)
    edit(idx, "BASE", weight=bill + 3, zone=z + 1, amount=new)
    planted("FIA003")
    planted("FIA004", new - price_cents(s["service"], z, bill))  # one claim for both
    idx = roles["f5"]
    edit(idx, "BASE", amount=base_line(idx)["amount"] + 135)
    planted("FIA005", 135)
    idx = roles["f6"]
    base = base_line(idx)["amount"]
    wrong = (base * 14 + 50) // 100
    edit(idx, "FUEL", amount=wrong)
    planted("FIA006", wrong - fuel_cents(base))
    for key in ("r1", "r2"):
        idx = roles[key]
        by_trk[idx].append({**base_line(idx), "code": "RESI", "amount": ACC["RESI"]})
        planted("FIA007", ACC["RESI"])
    idx = roles["l1"]
    by_trk[idx].append({**base_line(idx), "code": "LIFT", "amount": ACC["LIFT"]})
    planted("FIA007", ACC["LIFT"])
    idx = roles["s1"]
    edit(idx, "SIG", amount=875)
    planted("FIA008", 875 - ACC["SIG"])
    idx = roles["e1"]
    s, z, bill = ships[idx], zone_of(ships[idx]["dest_zip"]), billable(ships[idx])
    new = price_cents("EXPRESS", z, bill)
    for ln in by_trk[idx]:
        ln["service"] = "EXPRESS"
    edit(idx, "BASE", amount=new)
    planted("FIA009", new - price_cents("GROUND", z, bill))
    idx = roles["a1"]
    by_trk[idx].append({**base_line(idx), "code": "ADDR", "amount": ACC["ADDR"]})
    planted("FIA010")
    idx = roles["u1"]
    edit(idx, "BASE", amount=base_line(idx)["amount"] - 100)
    planted("FIA011")

    # Group lines by invoice (ship week), then append re-bills and the unknown tracking ID.
    inv_lines = [[], [], []]
    for i, s in enumerate(ships):
        inv_lines[s["week"]].extend(by_trk[i])
    inv_lines[1].append(dict(base_line(roles["dup1"])))
    planted("FIA001", base_line(roles["dup1"])["amount"])
    inv_lines[2].append(dict(base_line(roles["dup2"])))
    planted("FIA001", base_line(roles["dup2"])["amount"])
    inv_lines[1].append({"tracking_id": "TRK-999999", "service": "GROUND", "weight": 9,
                         "zone": 5, "code": "BASE", "amount": 1840})
    planted("FIA002", 1840)

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "rates.json").write_text(make_rates(), encoding="utf-8", newline="\n")
    with open(out / "shipments.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["tracking_id", "ship_date", "carrier", "service", "origin_zip", "dest_zip",
                    "weight_lb", "length_in", "width_in", "height_in", "residential",
                    "liftgate", "signature", "dest_area"])
        yn = lambda b: "Y" if b else "N"
        for s in ships:
            w.writerow([s["tracking_id"], s["ship_date"], s["carrier"], s["service"],
                        s["origin_zip"], s["dest_zip"], f"{s['wt10'] // 10}.{s['wt10'] % 10}",
                        *s["dims"], yn(s["residential"]), yn(s["liftgate"]),
                        yn(s["signature"]), "remote" if s["remote"] else "std"])
    total_lines = 0
    with open(out / "invoices.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["invoice_id", "invoice_date", "line", "carrier", "tracking_id", "service",
                    "billed_weight_lb", "zone", "charge_code", "amount"])
        for (inv_id, inv_date), lines in zip(INVOICES, inv_lines):
            for n, ln in enumerate(lines, start=1):
                w.writerow([inv_id, inv_date, n, CARRIER, ln["tracking_id"], ln["service"],
                            ln["weight"], ln["zone"], ln["code"], cents(ln["amount"])])
                total_lines += 1
    expected = {"claim_lines": len(claims), "claim_total": cents(sum(claims)),
                "counts": dict(sorted(counts.items())), "lines_read": total_lines}
    (out / "expected.json").write_text(json.dumps(expected, sort_keys=True, indent=2) + "\n",
                                       encoding="utf-8", newline="\n")
    return expected


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "samples"
    info = build(target)
    print(f"wrote {target}: {info['lines_read']} invoice lines, {len(info['counts'])} check IDs planted")
