"""Text, JSON and Markdown output. All output is deterministic."""
import json
from decimal import Decimal

from .claims import reconcile

NOTE = ("This list shows differences between the bill and the rate table you supplied. "
        "It does not state that any amount is owed.")


def money(d):
    return f"{d:.2f}"


def finding_line(f):
    return (f"{f.check_id} {f.invoice_id}:{f.line}  {f.tracking_id}  {f.reason}  "
            f"claim {money(f.claim)}")


def check_table(findings, claimset):
    """Rows (check_id, finding lines, filed claim) sorted by check ID."""
    lines, claims = {}, {}
    for f in findings:
        lines[f.check_id] = lines.get(f.check_id, 0) + 1
    for f in claimset.rows:
        claims[f.check_id] = claims.get(f.check_id, Decimal("0.00")) + f.claim
    return [(c, lines[c], claims.get(c, Decimal("0.00"))) for c in sorted(lines)]


def group_table(findings, claimset, by):
    """Rows (key, finding lines, filed claim) grouped by carrier, check or invoice."""
    if by == "check":
        return check_table(findings, claimset)
    attr = "carrier" if by == "carrier" else "invoice_id"
    lines, claims = {}, {}
    for f in findings:
        k = getattr(f, attr)
        lines[k] = lines.get(k, 0) + 1
    for f in claimset.rows:
        k = getattr(f, attr)
        claims[k] = claims.get(k, Decimal("0.00")) + f.claim
    return [(k, lines[k], claims.get(k, Decimal("0.00"))) for k in sorted(lines)]


def _table_text(head, rows):
    width = max([len(head)] + [len(str(r[0])) for r in rows])
    out = [f"{head:<{width}}  {'lines':>5}  {'claim':>10}"]
    out += [f"{str(k):<{width}}  {n:>5}  {money(c):>10}" for k, n, c in rows]
    return out


def audit_text(result, cs, currency, claims_path=None):
    by_finding, by_line = reconcile(result.findings)
    out = [f"lines read {result.lines_read}, lines checked {result.lines_checked}"]
    out += [finding_line(f) for f in result.findings]
    out += _table_text("check", check_table(result.findings, cs))
    out.append(f"reconcile: claim sum by finding {money(by_finding)}, by invoice line {money(by_line)}")
    if cs.below_min:
        out.append(f"below min-claim: {len(cs.below_min)} lines, total {currency} "
                   f"{money(sum((f.claim for f in cs.below_min), Decimal('0.00')))} (not in claim file)")
    out.append(f"claims: {len(cs.rows)} lines, total {currency} {money(cs.grand_total)}")
    if claims_path:
        out.append(f"wrote {claims_path}")
    return "\n".join(out) + "\n"


def _finding_dict(f):
    return {"check_id": f.check_id, "invoice_id": f.invoice_id, "line": f.line,
            "tracking_id": f.tracking_id, "charge_code": f.charge_code,
            "billed": money(f.billed), "expected": money(f.expected),
            "claim": money(f.claim), "reason": f.reason}


def dump_json(obj):
    return json.dumps(obj, sort_keys=True, indent=2) + "\n"


def audit_json(result, cs, currency):
    by_finding, by_line = reconcile(result.findings)
    return dump_json({
        "currency": currency,
        "lines_read": result.lines_read,
        "lines_checked": result.lines_checked,
        "reconcile": {"by_finding": money(by_finding), "by_line": money(by_line)},
        "findings": [_finding_dict(f) for f in result.findings],
        "checks": [{"check_id": c, "lines": n, "claim": money(a)}
                   for c, n, a in check_table(result.findings, cs)],
        "invoice_totals": {k: money(v) for k, v in cs.invoice_totals.items()},
        "claim_lines": len(cs.rows),
        "claim_total": money(cs.grand_total),
        "below_min": [_finding_dict(f) for f in cs.below_min],
    })


def audit_markdown(result, cs, currency):
    by_finding, by_line = reconcile(result.findings)
    out = ["# Freight invoice claim list", "", NOTE, "",
           f"Lines read {result.lines_read}, lines checked {result.lines_checked}. "
           f"Claim sum by finding {money(by_finding)}, by invoice line {money(by_line)}.", "",
           "## Totals", "", f"| Invoice | Claim lines | Claim ({currency}) |", "| --- | ---: | ---: |"]
    counts = {}
    for f in cs.rows:
        counts[f.invoice_id] = counts.get(f.invoice_id, 0) + 1
    for inv, total in cs.invoice_totals.items():
        out.append(f"| {inv} | {counts[inv]} | {money(total)} |")
    out.append(f"| **Total** | **{len(cs.rows)}** | **{money(cs.grand_total)}** |")
    out += ["", "## By check", "", "| Check | Lines | Claim |", "| --- | ---: | ---: |"]
    out += [f"| {c} | {n} | {money(a)} |" for c, n, a in check_table(result.findings, cs)]
    out += ["", "## Claims", "", "| Invoice:line | Tracking | Code | Check | Billed | Expected | Claim | Reason |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | --- |"]
    out += [f"| {f.invoice_id}:{f.line} | {f.tracking_id} | {f.charge_code} | {f.check_id} | "
            f"{money(f.billed)} | {money(f.expected)} | {money(f.claim)} | {f.reason} |" for f in cs.rows]
    if cs.below_min:
        out += ["", "## Below minimum claim (not in claim file)", ""]
        out += [f"- {finding_line(f)}" for f in cs.below_min]
    return "\n".join(out) + "\n"


def summary_text(findings, cs, by, currency):
    rows = group_table(findings, cs, by)
    out = _table_text(by, rows)
    out.append(f"claims: {len(cs.rows)} lines, total {currency} {money(cs.grand_total)}")
    return "\n".join(out) + "\n"


def summary_json(findings, cs, by, currency):
    return dump_json({
        "by": by, "currency": currency,
        "rows": [{"key": k, "lines": n, "claim": money(c)} for k, n, c in group_table(findings, cs, by)],
        "claim_lines": len(cs.rows), "claim_total": money(cs.grand_total)})


def _rate_steps(ship, r, rates):
    """Return (label, value) steps for the rate command."""
    steps = [("tracking", ship.tracking_id), ("service", r.service),
             ("dimensions", f"{r.dims[0]} x {r.dims[1]} x {r.dims[2]} in (whole inches, half up)"),
             ("dim weight", f"ceil({r.dims[0] * r.dims[1] * r.dims[2]} / {rates.dim_divisor}) = {r.dim_weight} lb"),
             ("actual", f"ceil({ship.weight_lb}) = {r.actual_lb} lb"),
             ("billable", f"max({r.actual_lb}, {r.dim_weight}) = {r.billable_lb} lb")]
    if r.zone is None:
        steps.append(("zone", "not found (FIA012)"))
        return steps
    steps.append(("zone", f"{r.zone} (origin {ship.origin_zip[:3]}, destination {ship.dest_zip[:3]})"))
    if r.base is None:
        steps.append(("base", f"not rated: {r.error}"))
        return steps
    steps.append(("base", f"{money(r.base)} ({r.service}, zone {r.zone}, {r.billable_lb} lb)"))
    steps.append(("fuel", f"{money(r.fuel)} ({num_pct(rates.fuel_pct)}% of base)"))
    total = r.base + r.fuel
    for code, amt in r.accessorials.items():
        steps.append((code, f"{money(amt)} (cause flag on shipment)"))
        total += amt
    if not r.accessorials:
        steps.append(("accessorials", "none"))
    steps.append(("total", money(total)))
    return steps


def num_pct(d):
    return format(Decimal(d).normalize(), "f")


def rate_text(ship, r, rates):
    steps = _rate_steps(ship, r, rates)
    return "\n".join(f"{k:<13}{v}" for k, v in steps) + "\n"


def rate_json(ship, r, rates):
    return dump_json({
        "tracking_id": ship.tracking_id, "service": r.service, "dims_in": list(r.dims),
        "dim_weight_lb": r.dim_weight, "actual_lb": r.actual_lb, "billable_lb": r.billable_lb,
        "zone": r.zone, "base": None if r.base is None else money(r.base),
        "fuel": None if r.fuel is None else money(r.fuel),
        "accessorials": {k: money(v) for k, v in r.accessorials.items()},
        "error": r.error})
