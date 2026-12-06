"""Small fixtures shared by the tests."""
import json
from decimal import Decimal
from pathlib import Path

from fia import load

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"

RATES_JSON = """
{"carrier":"Demo Parcel","currency":"USD","dim_divisor":139,"fuel_pct":12.5,
 "zones":[{"origin3":"750","dest3_from":"300","dest3_to":"319","zone":5},
          {"origin3":"750","dest3_from":"400","dest3_to":"499","zone":6}],
 "services":{"GROUND":{"max_lb":70,"zones":{"5":[9.80,10.40,11.10],"6":[10.50,11.20,12.00]},"over_per_lb":0.55},
             "EXPRESS":{"max_lb":70,"zones":{"5":[20.00,21.00,22.00],"6":[22.00,23.00,24.00]},"over_per_lb":1.00}},
 "accessorials":{"RESI":4.95,"LIFT":45.00,"ADDR":19.00,"DAS":5.50,"SIG":6.75,"OVERSIZE":95.00},
 "oversize":{"length_in":96,"girth_plus_length_in":130},
 "tolerance":{"amount":0.01,"weight_lb":0}}
"""


def rates():
    return load.parse_rates(json.loads(RATES_JSON, parse_float=Decimal))


def ship(**kw):
    """Shipment 5 lb, 5x5x5 in, zone 5. Base for 5 lb = 11.10 + 2 x 0.55 = 12.20."""
    d = dict(tracking_id="TRK-T1", ship_date="2026-11-02", carrier="Demo Parcel",
             service="GROUND", origin_zip="75001", dest_zip="30301", weight_lb=Decimal("5"),
             length_in=Decimal("5"), width_in=Decimal("5"), height_in=Decimal("5"),
             residential=False, liftgate=False, signature=False, dest_area="std")
    d.update(kw)
    return load.Shipment(**d)


def line(**kw):
    """Invoice line that matches ship(): BASE 12.20, 5 lb, zone 5."""
    d = dict(invoice_id="INV-T1", invoice_date="2026-11-09", line=1, carrier="Demo Parcel",
             tracking_id="TRK-T1", service="GROUND", billed_weight_lb=Decimal("5"), zone="5",
             charge_code="BASE", amount=Decimal("12.20"))
    d.update(kw)
    if not isinstance(d["amount"], Decimal):
        d["amount"] = Decimal(str(d["amount"]))
    return load.InvoiceLine(**d)


def write(directory, name, text):
    path = Path(directory) / name
    path.write_text(text, encoding="utf-8", newline="\n")
    return str(path)


SHIP_HEADER = ("tracking_id,ship_date,carrier,service,origin_zip,dest_zip,weight_lb,length_in,"
               "width_in,height_in,residential,liftgate,signature,dest_area\n")
INV_HEADER = ("invoice_id,invoice_date,line,carrier,tracking_id,service,billed_weight_lb,zone,"
              "charge_code,amount\n")
SHIP_ROW = "TRK-T1,2026-11-02,Demo Parcel,GROUND,75001,30301,5,5,5,5,N,N,N,std\n"
INV_ROW = "INV-T1,2026-11-09,1,Demo Parcel,TRK-T1,GROUND,5,5,BASE,12.20\n"
