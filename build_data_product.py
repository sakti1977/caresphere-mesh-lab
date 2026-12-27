"""CareSphere Lab - Build 01: From a raw table to a data product.

Creates a synthetic operational source (SQLite), then builds the
'clinical-discharge-events' data product as one architectural quantum:

    extract -> transform -> QUALITY GATE -> publish (data + manifest)

Discipline enforced: the pipeline may NOT publish unless every
quality check passes. Data must earn its way out of the domain.

Zero external dependencies: stdlib only (sqlite3, csv, json, re).
Synthetic data only - no real patient data anywhere in this lab.
"""
import csv
import json
import os
import random
import re
import sqlite3
import sys
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "operational.sqlite")
PDIR = os.path.join(BASE, "products", "clinical_discharge_events")
DATA_DIR = os.path.join(PDIR, "data")
CONTRACT_PATH = os.path.join(PDIR, "contract.json")

os.makedirs(DATA_DIR, exist_ok=True)

# --------------------------------------------------------------------------
# 1. SYNTHETIC OPERATIONAL SOURCE (the Clinical domain's OLTP system)
# --------------------------------------------------------------------------
conn = sqlite3.connect(DB)
cur = conn.cursor()
cur.executescript(
    """
    DROP TABLE IF EXISTS Admissions;
    CREATE TABLE Admissions (
      AdmissionID     TEXT PRIMARY KEY,
      PatientID       TEXT NOT NULL,
      Department      TEXT NOT NULL,
      AdmittedAt      TEXT NOT NULL,
      DischargeStatus TEXT NOT NULL,
      DischargedAt    TEXT,
      LastModified    TEXT NOT NULL
    );
    """
)

random.seed(42)  # reproducible lab data
departments = ["Cardiology", "Orthopaedics", "Neurology", "General Medicine"]
start = datetime(2026, 1, 1)
rows = []
for i in range(200):
    admitted = start + timedelta(days=random.randint(0, 89),
                                 hours=random.randint(7, 20))
    is_discharged = random.random() < 0.65
    if is_discharged:
        discharged_at = admitted + timedelta(days=random.randint(1, 10),
                                             hours=random.randint(1, 12))
        status, dchg, modified = "DISCHARGED", discharged_at.isoformat(), discharged_at.isoformat()
    else:
        status, dchg, modified = "ADMITTED", None, admitted.isoformat()
    rows.append((f"ADM-{i + 1:04d}",
                 f"EP-{random.randint(1, 120):05d}",
                 random.choice(departments),
                 admitted.isoformat(),
                 status,
                 dchg,
                 modified))
cur.executemany("INSERT INTO Admissions VALUES (?,?,?,?,?,?,?)", rows)
conn.commit()

# --------------------------------------------------------------------------
# 2. THE CONTRACT - authored by the product owner BEFORE the pipeline runs
# --------------------------------------------------------------------------
with open(CONTRACT_PATH) as f:
    contract = json.load(f)
contract_fields = [field["name"] for field in contract["schema"]]

# --------------------------------------------------------------------------
# 3. EXTRACT + TRANSFORM (the quantum's CODE component)
# --------------------------------------------------------------------------
extracted = cur.execute(
    """
    SELECT AdmissionID, PatientID, Department, AdmittedAt, DischargedAt, LastModified
    FROM Admissions
    WHERE DischargeStatus = 'DISCHARGED'
    ORDER BY AdmittedAt
    """
).fetchall()
conn.close()

events = [{
    "encounter_id": r[0],
    "enterprise_patient_id": r[1],
    "department": r[2],
    "admitted_at": r[3],
    "clinical_discharge_at": r[4],
} for r in extracted]

# --------------------------------------------------------------------------
# 4. QUALITY GATE - the inverted responsibility, in code
# --------------------------------------------------------------------------
patient_re = re.compile(r"^EP-\d{5}$")
allowed_departments = set(
    next(f for f in contract["schema"] if f["name"] == "department")["allowed"]
)
required = [f["name"] for f in contract["schema"] if f.get("required")]

checks = []

ids = {e["encounter_id"] for e in events}
checks.append(("PASS" if len(ids) == len(events) else "FAIL",
               "grain: one event per encounter (encounter_id unique)",
               f"{len(events)} events, {len(ids)} unique ids"))

checks.append(("PASS" if all(patient_re.match(e["enterprise_patient_id"]) for e in events) else "FAIL",
               "validity: enterprise_patient_id matches EMPI format EP-#####",
               "checked all records"))

bad_dept = {e["department"] for e in events} - allowed_departments
checks.append(("PASS" if not bad_dept else "FAIL",
               "validity: department within allowed values",
               f"unexpected values: {sorted(bad_dept) or 'none'}"))

checks.append(("PASS" if all(all(e[f] is not None for f in required) for e in events) else "FAIL",
               "completeness: no nulls in required fields",
               f"required: {required}"))

checks.append(("PASS" if all(e["clinical_discharge_at"] > e["admitted_at"] for e in events) else "FAIL",
               "temporal integrity: clinical_discharge_at > admitted_at",
               "checked all records"))

checks.append(("PASS" if (events and set(events[0].keys()) == set(contract_fields)) else "FAIL",
               "contract conformance: output columns match contract schema",
               f"contract: {contract_fields}"))

all_pass = all(status == "PASS" for status, _, _ in checks)

print("=" * 72)
print(f"DATA PRODUCT BUILD: {contract['data_product']} v{contract['version']}")
print(f"Source: {len(rows)} synthetic admissions -> {len(events)} discharge events")
print("=" * 72)
print("\nQUALITY GATE (publish is blocked if any check fails)")
for status, name, detail in checks:
    print(f"  [{status}] {name}")
    print(f"         {detail}")

# --------------------------------------------------------------------------
# 5. PUBLISH (data + metadata + manifest) - only if the gate passes
# --------------------------------------------------------------------------
if not all_pass:
    print("\nPUBLISH BLOCKED: quality gate failed. Nothing left the domain.")
    sys.exit(1)

csv_path = os.path.join(DATA_DIR, "discharge_events_v1.csv")
with open(csv_path, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=contract_fields)
    writer.writeheader()
    writer.writerows(events)

source_watermark = max(r[5] for r in extracted)  # highest LastModified seen
manifest = {
    "data_product": contract["data_product"],
    "version": contract["version"],
    "domain": contract["domain"],
    "generated_at": datetime.now().isoformat(timespec="seconds"),
    "grain": contract["grain"],
    "row_count": len(events),
    "source_watermark": source_watermark,
    "quality_gate": {
        "all_passed": all_pass,
        "checks_run": len(checks),
    },
    "freshness_slo": contract["freshness_slo"],
    "owner": contract["owner"],
    "security": contract["security"],
}
manifest_path = os.path.join(PDIR, "manifest.json")
with open(manifest_path, "w") as f:
    json.dump(manifest, f, indent=2)

print(f"\nPUBLISHED: {csv_path}")
print(f"PUBLISHED: {manifest_path}")
print("\nMANIFEST (the receipt a consumer can hold us to)")
print(json.dumps(manifest, indent=2))
print("\nAll quality checks passed. The data earned its way out of the domain.")
