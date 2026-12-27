"""CareSphere self-serve data platform (miniature) - with computational governance.

The platform provides CAPABILITY, not labor. A domain engineer declares
a data product (contract.json + pipeline.json) and runs:

    mesh publish <product_dir>   -> pipeline, quality gate, publish, catalogue
    mesh catalog                 -> mesh-wide discovery (supervision plane)
    mesh status                  -> monitoring across published products

Computational governance (council decides, platform enforces):

  - structural failures (contract conformance, uniqueness) ALWAYS block
    publish - they can never be quarantined
  - record-level failures (completeness, validity, temporal integrity)
    are quarantined ONLY under the Federated Governance Council's policy
    (threshold, retention, disclosure) - never by DPO discretion alone
  - quarantined records are retained with reason + timestamp for source
    correction and replay (detect and recover, not prevent)
  - every manifest must disclose quarantine counts to consumers
"""
import argparse
import csv
import json
import os
import sqlite3
import sys
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, "operational.sqlite")
CATALOG_PATH = os.path.join(BASE, "catalog.json")
POLICY_PATH = os.path.join(BASE, "platform", "policies", "quarantine_policy.json")
STRUCTURAL_PREFIXES = ("contract conformance", "uniqueness")


def load_json(path):
    with open(path) as f:
        return json.load(f)


def save_json(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)


def load_catalog():
    if os.path.exists(CATALOG_PATH):
        return load_json(CATALOG_PATH)
    return {"products": []}


def load_policy():
    if os.path.exists(POLICY_PATH):
        return load_json(POLICY_PATH)
    return None


# ---------------------------------------------------------------- pipeline
def run_pipeline(spec):
    """Developer-experience plane: run a DECLARED pipeline (no domain code)."""
    src = spec["source"]
    mapping = spec["mapping"]
    wm_col = spec.get("watermark", {}).get("column", "LastModified")
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cols = ", ".join(f"{v} AS {k}" for k, v in mapping.items())
    cols += f", {wm_col} AS __wm"
    sql = f"SELECT {cols} FROM {src['table']}"
    if src.get("where"):
        sql += f" WHERE {src['where']}"
    if src.get("order_by"):
        sql += f" ORDER BY {src['order_by']}"
    rows = [dict(r) for r in conn.execute(sql)]
    conn.close()
    watermark = max((r.pop("__wm") for r in rows), default=None)
    return rows, watermark


# ------------------------------------------------------------- quality gate
def evaluate(contract, records):
    """Aggregate + per-record evaluation. Rules live in the CONTRACT;
    machinery lives in the platform.

    Returns (aggregate_results, record_failures) where record_failures
    maps record index -> list of failed record-level check names.
    """
    schema = {f["name"]: f for f in contract["schema"]}
    pk = contract.get("primary_key", [])
    required = [n for n, f in schema.items() if f.get("required")]

    results = []

    def add(name, ok, detail):
        results.append((("PASS" if ok else "FAIL"), name, detail))

    # --- structural checks: never quarantineable ---
    add("contract conformance: output columns match schema",
        bool(records) and set(records[0].keys()) == set(schema.keys()),
        f"expected {sorted(schema.keys())}")

    if pk:
        keys = [tuple(r[k] for k in pk) for r in records]
        add(f"uniqueness: primary key {pk} unique per grain",
            len(set(keys)) == len(keys),
            f"{len(records)} records, {len(set(keys))} unique keys")

    # --- record-level checks: quarantineable under council policy ---
    fail = {}
    for i, r in enumerate(records):
        checks = []
        if any(r.get(n) in (None, "") for n in required):
            checks.append("completeness")
        for n, f in schema.items():
            if f.get("allowed") and r.get(n) not in f["allowed"]:
                checks.append("validity")
        for rule in contract.get("temporal_rules", []):
            if not (r[rule["left"]] > r[rule["right"]]):
                checks.append("temporal_integrity")
        if checks:
            fail[i] = checks

    n_comp = sum(1 for c in fail.values() if "completeness" in c)
    add("completeness: no nulls in required fields",
        n_comp == 0, f"{n_comp} violating records")

    n_val = sum(1 for c in fail.values() if "validity" in c)
    add("validity: allowed values respected",
        n_val == 0, f"{n_val} violating records")

    for rule in contract.get("temporal_rules", []):
        n_tmp = sum(1 for c in fail.values() if "temporal_integrity" in c)
        add(f"temporal integrity: {rule['left']} > {rule['right']}",
            n_tmp == 0, f"{n_tmp} violating records")

    return results, fail


# ------------------------------------------------------------------ publish
def publish(product_dir):
    product_dir = os.path.abspath(product_dir)
    contract = load_json(os.path.join(product_dir, "contract.json"))
    spec = load_json(os.path.join(product_dir, "pipeline.json"))
    name = contract["data_product"]
    policy = load_policy()

    print("=" * 72)
    print(f"PUBLISHING {name} v{contract['version']} (domain: {contract['domain']})")
    print("=" * 72)

    records, watermark = run_pipeline(spec)
    print(f"pipeline: extracted {len(records)} records; source watermark: {watermark}")

    results, fail = evaluate(contract, records)
    print("\nquality gate (rules from the domain's contract):")
    for status, check, detail in results:
        print(f"  [{status}] {check}")
        print(f"         {detail}")

    # --- governance decision: the platform applies the council's policy ---
    structural = [r for r in results
                 if r[0] == "FAIL" and r[1].startswith(STRUCTURAL_PREFIXES)]
    if structural:
        print("\nPUBLISH BLOCKED: STRUCTURAL failure - quarantine can never apply.")
        print("The domain must fix the product structure or its source.")
        return 1

    q_count = len(fail)
    q_pct = (100.0 * q_count / len(records)) if records else 0.0

    if q_count == 0:
        clean = records
        quarantine_summary = {"count": 0, "percent": 0.0}
    elif policy and q_pct <= policy["rules"]["max_quarantine_percent"]:
        now = datetime.now().isoformat(timespec="seconds")
        q_dir = os.path.join(product_dir, "data", "quarantine")
        os.makedirs(q_dir, exist_ok=True)
        q_path = os.path.join(q_dir, "quarantined_records.csv")
        q_rows = [{**records[i],
                   "_quarantine_reason": ",".join(fail[i]),
                   "_quarantined_at": now} for i in sorted(fail)]
        with open(q_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(q_rows[0].keys()))
            w.writeheader()
            w.writerows(q_rows)
        print(f"\n*** ALERT: COUNCIL POLICY APPLIED - quarantined {q_count} records "
              f"({q_pct:.1f}% <= threshold {policy['rules']['max_quarantine_percent']}%) ***")
        print(f"*** retained for source correction and replay: {q_path} ***")
        clean = [r for i, r in enumerate(records) if i not in fail]
        quarantine_summary = {
            "count": q_count,
            "percent": round(q_pct, 1),
            "policy": f"{policy['policy']} v{policy['version']}",
            "decided_by": policy["decided_by"],
            "follow_up": "retained for vendor correction at source, then replay",
        }
    elif not policy:
        print("\nPUBLISH BLOCKED: record-level failures, and NO council policy "
              "permits quarantine. The platform enforces; the domain fixes.")
        return 1
    else:
        print(f"\nPUBLISH BLOCKED: failure rate {q_pct:.1f}% EXCEEDS council "
              f"threshold {policy['rules']['max_quarantine_percent']}%. "
              "Escalate to the governance council.")
        return 1

    # --- publish the clean records ---
    data_dir = os.path.join(product_dir, "data")
    os.makedirs(data_dir, exist_ok=True)
    fields = [f["name"] for f in contract["schema"]]
    major = contract["version"].split(".")[0]
    csv_path = os.path.join(data_dir, f"{name}_v{major}.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(clean)

    manifest = {
        "data_product": name,
        "version": contract["version"],
        "domain": contract["domain"],
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "grain": contract["grain"],
        "row_count": len(clean),
        "source_watermark": watermark,
        "quality_gate": {"all_passed": True, "checks_run": len(results)},
        "quarantine": quarantine_summary,
        "freshness_slo": contract["freshness_slo"],
        "owner": contract["owner"],
    }
    save_json(os.path.join(product_dir, "manifest.json"), manifest)

    catalog = load_catalog()
    catalog["products"] = [p for p in catalog["products"]
                           if p["data_product"] != name]
    catalog["products"].append({
        "data_product": name,
        "version": contract["version"],
        "domain": contract["domain"],
        "owner": contract["owner"]["team"],
        "grain": contract["grain"],
        "published_at": manifest["generated_at"],
        "row_count": len(clean),
        "quarantined_count": q_count,
        "quality_gate_passed": True,
    })
    save_json(CATALOG_PATH, catalog)

    print(f"\nPUBLISHED: {csv_path} ({len(clean)} clean records, {q_count} quarantined)")
    print(f"manifest discloses quarantine to every consumer: count={q_count}")
    print(f"catalogued: {CATALOG_PATH}")
    return 0


# ------------------------------------------------------------- supervision
def show_catalog():
    catalog = load_catalog()
    print("MESH CATALOGUE (supervision plane - what Priya searches)")
    print("-" * 78)
    print(f"{'PRODUCT':28} {'VER':6} {'DOMAIN':16} {'ROWS':>5} {'QRTD':>4}  OWNER")
    for p in catalog["products"]:
        print(f"{p['data_product']:28} {p['version']:6} {p['domain']:16} "
              f"{p['row_count']:>5} {p.get('quarantined_count', 0):>4}  {p['owner']}")


def show_status():
    print("MESH STATUS (supervision plane - monitoring across the mesh)")
    print("-" * 78)
    for p in load_catalog()["products"]:
        d = os.path.join(BASE, "products",
                         p["data_product"].replace("-", "_"), "manifest.json")
        m = load_json(d)
        q = m.get("quarantine", {})
        if q.get("count"):
            qtxt = f"quarantined {q['count']} ({q.get('policy')})"
        else:
            qtxt = "quarantine: none"
        print(f"{p['data_product']}: last publish {p['published_at']}, "
              f"rows {m['row_count']}, {qtxt}, "
              f"freshness SLO {m['freshness_slo']['target_minutes']} min")


def main():
    parser = argparse.ArgumentParser(prog="mesh")
    sub = parser.add_subparsers(dest="command", required=True)
    p_pub = sub.add_parser("publish")
    p_pub.add_argument("product_dir")
    sub.add_parser("catalog")
    sub.add_parser("status")
    args = parser.parse_args()

    if args.command == "publish":
        sys.exit(publish(args.product_dir))
    if args.command == "catalog":
        show_catalog()
    if args.command == "status":
        show_status()


if __name__ == "__main__":
    main()
