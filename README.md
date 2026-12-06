# freight-invoice-auditor

[![ci](https://github.com/andrew-myers-collab/freight-invoice-auditor/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/freight-invoice-auditor/actions/workflows/ci.yml)

Parcel carrier invoices contain duplicate bills, billed weights and zones that differ from what was shipped, and accessorial charges with no cause. A manual check of thousands of lines misses most of them. This tool compares each invoice line with the rated shipment and a rate table, labels each difference with a check ID, and writes a claim list with the amount to recover. It lists differences between the bill and the rate table you supply. It does not state that any amount is owed.

## Quick start

Python 3.12 or later. Standard library only. No install step.

```
python tools/gen_samples.py
python -m fia audit --shipments samples/shipments.csv --invoices samples/invoices.csv --rates samples/rates.json --out-claims claims.csv
python -m unittest discover -s tests -t .
```

Commands:

- `audit --shipments S.csv --invoices I.csv --rates R.json [--out-claims CLAIMS.csv] [--md CLAIMS.md] [--format text|json] [--min-claim 0.50]`. Exit 0: no claimable line. Exit 1: at least one claim. Exit 2: usage or input error.
- `rate --shipments S.csv --rates R.json --tracking ID [--format text|json]`. Prints the rating steps. Exit 2 if the ID is unknown.
- `summary --shipments S.csv --invoices I.csv --rates R.json [--by carrier|check|invoice]`. Prints counts and amounts.

## Input files

`shipments.csv` (one row per tracking ID, totals for all packages):

```
tracking_id,ship_date,carrier,service,origin_zip,dest_zip,weight_lb,length_in,width_in,height_in,residential,liftgate,signature,dest_area
TRK-000101,2026-11-02,Demo Parcel,GROUND,75001,30301,11.4,16,12,10,N,N,N,std
```

`residential`, `liftgate` and `signature` are `Y` or `N`. `dest_area` is `std` or `remote`.

`invoices.csv`:

```
invoice_id,invoice_date,line,carrier,tracking_id,service,billed_weight_lb,zone,charge_code,amount
INV-DEMO-0001,2026-11-09,1,Demo Parcel,TRK-000101,GROUND,14,5,BASE,18.40
```

Charge codes: BASE, FUEL, RESI, LIFT, ADDR, DAS, SIG, OVERSIZE.

`rates.json` holds the carrier name, currency, dim divisor, fuel percent, the ZIP3 zone chart, prices by service, zone and weight, fixed accessorial amounts, oversize limits, and tolerances. See `samples/rates.json`. In each zone, the list gives the price for 1 lb, 2 lb, and so on. Above the list, `price = last + (w - len) x over_per_lb`.

## Rating steps

1. Round each dimension to the nearest whole inch (half up). Dim weight is `ceil(L x W x H / dim_divisor)`.
2. Billable weight is `max(ceil(weight_lb), dim weight)`.
3. Zone: the first chart row where `origin3` matches the first 3 digits of the origin ZIP and the destination ZIP3 is inside `dest3_from` to `dest3_to`. No row gives FIA012.
4. Base is the table price for service, zone and billable weight. Fuel is `base x fuel_pct / 100`, half up to 2 places.
5. Accessorials come from cause flags: RESI (`residential=Y`), LIFT (`liftgate=Y`), SIG (`signature=Y`), DAS (`dest_area=remote`), OVERSIZE (longest side above `length_in`, or longest + 2 x the other two sides above `girth_plus_length_in`). ADDR has no cause flag. It is always listed for review.

## Checks

One finding line per check and invoice line. A line carries at most one claim. Info checks are never claimed.

| ID | Applies to | Fires when | Claim |
| --- | --- | --- | --- |
| FIA001 | any line | same tracking ID and charge code billed again; the first by date, invoice, line is the original | the full amount of each later copy |
| FIA002 | any line | tracking ID not in shipments | the full amount |
| FIA003 | BASE | billed weight above billable weight (plus tolerance) | billed base minus expected base |
| FIA004 | BASE | invoice zone differs from the rated zone | as FIA003 |
| FIA005 | BASE | weight, zone and service agree, but the amount is above the table by more than the tolerance | the difference |
| FIA006 | FUEL | amount above `fuel_pct` of the expected base by more than the tolerance | the difference |
| FIA007 | RESI, LIFT, SIG, DAS, OVERSIZE | billed with no cause flag | the full amount |
| FIA008 | the same codes | cause present, amount above the table by more than the tolerance | the difference |
| FIA009 | BASE | invoice service differs from shipment service | billed base minus expected base of the shipped service |
| FIA010 | any line | ADDR charge, unknown charge code, carrier not in `rates.json`, or shipment not rated (info) | none |
| FIA011 | priced lines | billed below expected by more than the tolerance (info) | none, never claimed |
| FIA012 | shipment | no zone row for the shipment (error); its lines get FIA010 | none |

When FIA003, FIA004 or FIA009 fire on the same line, the expected base is computed once with the expected weight, zone and service. The first fired check carries the one claim. The other findings show a claim of 0.00. They still count in the lines column of the check table.

Claims below `--min-claim` are listed in the report but not in the claim file.

## Claim list format

CSV, one row per claimed line, sorted by invoice and line: `invoice_id,line,tracking_id,charge_code,check_id,billed,expected,claim,reason`. The CSV has no total row, so its claim column sums to the grand total. The text, JSON and Markdown reports show one total per invoice and a grand total. Before output, the tool checks that lines read equal lines checked, and that the claim sum over findings equals the claim sum over invoice lines. It prints both numbers.

## Sample output

From `python -m fia audit ...` on the generated samples (363 invoice lines):

```
lines read 363, lines checked 363
FIA007 INV-DEMO-0001:54  TRK-000118  LIFT billed with no cause on the shipment  claim 45.00
FIA008 INV-DEMO-0001:101  TRK-000133  SIG billed 8.75, rate table 6.75  claim 2.00
FIA003 INV-DEMO-0001:102  TRK-000134  billed 13 lb, expected 10 lb  claim 3.70
FIA004 INV-DEMO-0001:102  TRK-000134  billed zone 7, expected 6; claimed under FIA003  claim 0.00
FIA005 INV-DEMO-0001:104  TRK-000135  BASE billed 37.99, expected 36.64 (rate table)  claim 1.35
...
check   lines       claim
FIA001      2       36.80
FIA002      1       18.40
FIA003      4       10.00
FIA004      3        4.42
FIA005      1        1.35
FIA006      1        0.78
FIA007      3       54.90
FIA008      1        2.00
FIA009      1       23.62
FIA010      1        0.00
FIA011      1        0.00
reconcile: claim sum by finding 152.27, by invoice line 152.27
claims: 16 lines, total USD 152.27
wrote claims.csv
```

The command exits with code 1 because it found claims. `rate --tracking TRK-000101` prints:

```
tracking     TRK-000101
service      GROUND
dimensions   16 x 12 x 10 in (whole inches, half up)
dim weight   ceil(1920 / 139) = 14 lb
actual       ceil(11.4) = 12 lb
billable     max(12, 14) = 14 lb
zone         5 (origin 750, destination 303)
base         18.40 (GROUND, zone 5, 14 lb)
fuel         2.30 (12.5% of base)
accessorials none
total        20.70
```

## Design notes

- Money uses `decimal.Decimal` and rounds half up to 2 places. There is no float in money code.
- One claim per line. A duplicate or an unknown tracking ID is claimed in full, and no other check runs on that line. This stops the same dollars from being claimed twice.
- ADDR is review only. Shipments have no cause flag for an address correction, so the tool cannot tell a valid charge from an invalid one.
- Undercharges (FIA011) are reported and never claimed.
- The sample generator prices lines with its own integer-cent code, not with the `fia` package. `samples/expected.json` is therefore an independent check of the checks. Sample fuel lines on defective BASE lines are billed on the rated base, so each planted defect shows once.
- Output is deterministic. The same input gives the same bytes.

## Limits

- Parcel only. No LTL class rating or NMFC, no EDI 210 parsing (CSV input only), no international shipments.
- One currency, no tax, no contract discounts by tier or by date.
- One carrier per `rates.json`. Lines for another carrier get FIA010.
- Weight above the service `max_lb` has no price. The shipment gets FIA010.
- Dimensional weight and the divisor are general carrier practice. The divisor is a config value, not a tariff. `currency` uses ISO 4217 codes.
- No carrier API and no dispute portal.

All data is synthetic. Carrier names and rates are invented.
