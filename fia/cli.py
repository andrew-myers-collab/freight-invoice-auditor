"""Command line entry. Exit codes: 0 ok, 1 claims found, 2 usage or input error."""
import argparse
import sys
from decimal import Decimal, InvalidOperation

from . import checks, claims, load, rating, report


def _parser():
    p = argparse.ArgumentParser(prog="fia", description="Audit parcel carrier invoices.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, invoices=True):
        sp.add_argument("--shipments", required=True)
        if invoices:
            sp.add_argument("--invoices", required=True)
        sp.add_argument("--rates", required=True)

    a = sub.add_parser("audit", help="run all checks and write a claim list")
    common(a)
    a.add_argument("--out-claims")
    a.add_argument("--md")
    a.add_argument("--format", choices=["text", "json"], default="text")
    a.add_argument("--min-claim", default="0.50")

    r = sub.add_parser("rate", help="show the rating steps for one shipment")
    common(r, invoices=False)
    r.add_argument("--tracking", required=True)
    r.add_argument("--format", choices=["text", "json"], default="text")

    s = sub.add_parser("summary", help="counts and amounts by carrier, check or invoice")
    common(s)
    s.add_argument("--by", choices=["carrier", "check", "invoice"], default="check")
    s.add_argument("--format", choices=["text", "json"], default="text")
    s.add_argument("--min-claim", default="0.50")
    return p


def _min_claim(text):
    try:
        value = Decimal(text)
    except InvalidOperation:
        value = None
    if value is None or not value.is_finite() or value < 0:
        raise load.LoadError(f"bad --min-claim: {text!r}")
    return value


def _audit(args):
    min_claim = _min_claim(args.min_claim)
    rates = load.load_rates(args.rates)
    result = checks.run_audit(load.load_shipments(args.shipments),
                              load.load_invoices(args.invoices), rates)
    by_finding, by_line = claims.reconcile(result.findings)
    if by_finding != by_line or result.lines_read != result.lines_checked:
        print("error: reconciliation failed", file=sys.stderr)
        return 2
    cs = claims.build_claims(result.findings, min_claim)
    if args.out_claims:
        claims.write_csv(args.out_claims, cs.rows)
    if args.md:
        with open(args.md, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(report.audit_markdown(result, cs, rates.currency))
    if args.format == "json":
        sys.stdout.write(report.audit_json(result, cs, rates.currency))
        if args.out_claims:
            print(f"wrote {args.out_claims}", file=sys.stderr)
    else:
        sys.stdout.write(report.audit_text(result, cs, rates.currency, args.out_claims))
    return 1 if cs.rows else 0


def _rate(args):
    rates = load.load_rates(args.rates)
    ships = load.load_shipments(args.shipments)
    ship = ships.get(args.tracking)
    if ship is None:
        print(f"error: unknown tracking ID {args.tracking}", file=sys.stderr)
        return 2
    r = rating.rate_shipment(rates, ship)
    out = report.rate_json if args.format == "json" else report.rate_text
    sys.stdout.write(out(ship, r, rates))
    return 0


def _summary(args):
    min_claim = _min_claim(args.min_claim)
    rates = load.load_rates(args.rates)
    result = checks.run_audit(load.load_shipments(args.shipments),
                              load.load_invoices(args.invoices), rates)
    cs = claims.build_claims(result.findings, min_claim)
    out = report.summary_json if args.format == "json" else report.summary_text
    sys.stdout.write(out(result.findings, cs, args.by, rates.currency))
    return 0


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code not in (0, None) else 0
    try:
        return {"audit": _audit, "rate": _rate, "summary": _summary}[args.cmd](args)
    except load.LoadError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc.strerror}: {exc.filename}", file=sys.stderr)
        return 2
