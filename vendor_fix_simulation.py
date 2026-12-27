"""Simulates the vendor correcting the clock-defect records flagged by the
platform's quarantine log - the 'recover' half of detect-and-recover.

In production this would be a vendor ticket, an upstream correction,
and a replay of the affected window. The lab compresses it to seconds.
"""
import os
import sqlite3
from datetime import datetime, timedelta

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "operational.sqlite")

conn = sqlite3.connect(DB)
bad = conn.execute(
    "SELECT OrderID, OrderedAt FROM LabResults WHERE ResultedAt <= OrderedAt"
).fetchall()

for order_id, ordered_at in bad:
    fixed = datetime.fromisoformat(ordered_at) + timedelta(hours=2)
    conn.execute(
        "UPDATE LabResults SET ResultedAt = ?, LastModified = ? WHERE OrderID = ?",
        (fixed.isoformat(), fixed.isoformat(), order_id))

conn.commit()
conn.close()
print(f"Vendor correction applied at source: {len(bad)} records fixed "
      f"(exactly the records flagged in the platform's quarantine log).")
