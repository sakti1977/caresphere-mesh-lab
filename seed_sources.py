"""CareSphere Lab - seed two new synthetic operational sources.

BedOccupancy: completed bed occupancy events (Bed Management domain)
LabResults:   resulted laboratory orders (Laboratory domain)

Three LabResults rows carry a deliberate data-quality defect
(resulted BEFORE ordered - a clock/config problem) so we can watch
the platform's quality gate block a real publish.
"""
import os
import random
import sqlite3
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "operational.sqlite")

conn = sqlite3.connect(DB)
cur = conn.cursor()
cur.executescript(
    """
    DROP TABLE IF EXISTS BedOccupancy;
    CREATE TABLE BedOccupancy (
      OccupancyID  TEXT PRIMARY KEY,
      BedID        TEXT NOT NULL,
      PatientID    TEXT NOT NULL,
      Department   TEXT NOT NULL,
      OccupiedFrom TEXT NOT NULL,
      VacatedAt    TEXT NOT NULL,
      LastModified TEXT NOT NULL
    );
    DROP TABLE IF EXISTS LabResults;
    CREATE TABLE LabResults (
      OrderID      TEXT PRIMARY KEY,
      PatientID    TEXT NOT NULL,
      Department   TEXT NOT NULL,
      OrderedAt    TEXT NOT NULL,
      ResultedAt   TEXT,
      LastModified TEXT NOT NULL
    );
    """
)

random.seed(43)
departments = ["Cardiology", "Orthopaedics", "Neurology", "General Medicine"]
beds = [f"B{str(i).zfill(3)}" for i in range(1, 41)]
start = datetime(2026, 1, 1)

for i in range(300):
    occupied = start + timedelta(days=random.randint(0, 88),
                                 hours=random.randint(0, 23))
    vacated = occupied + timedelta(hours=random.randint(6, 72))
    cur.execute(
        "INSERT INTO BedOccupancy VALUES (?,?,?,?,?,?,?)",
        (f"BED-EVT-{i + 1:04d}", random.choice(beds),
         f"EP-{random.randint(1, 120):05d}", random.choice(departments),
         occupied.isoformat(), vacated.isoformat(), vacated.isoformat()))

for i in range(250):
    ordered = start + timedelta(days=random.randint(0, 88),
                                 hours=random.randint(6, 22))
    # 3 rows with a deliberate clock defect: result recorded BEFORE the order
    if i in (57, 133, 201):
        resulted = ordered - timedelta(hours=2)
    else:
        resulted = ordered + timedelta(hours=random.randint(1, 24))
    cur.execute(
        "INSERT INTO LabResults VALUES (?,?,?,?,?,?)",
        (f"LR-{i + 1:04d}", f"EP-{random.randint(1, 120):05d}",
         random.choice(departments), ordered.isoformat(),
         resulted.isoformat(), resulted.isoformat()))

conn.commit()
counts = cur.execute(
    "SELECT (SELECT COUNT(*) FROM BedOccupancy), (SELECT COUNT(*) FROM LabResults)"
).fetchone()
conn.close()
print(f"Seeded sources: {counts[0]} bed occupancy events, "
      f"{counts[1]} lab results (3 lab rows carry a deliberate clock defect).")
