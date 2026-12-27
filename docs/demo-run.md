# Demo run — what you should see

Real output from a full run of the lab (Python 3.10+, no dependencies).
The Laboratory source deliberately contains 3 records with a clock defect
(`resulted_at` before `ordered_at`) so the governance cycle can be observed.

---

### 1. Publish `lab-results-events` — the platform quarantines under the council's policy

```
========================================================================
PUBLISHING lab-results-events v1.0.0 (domain: Laboratory)
========================================================================
pipeline: extracted 250 records; source watermark: 2026-03-30T22:00:00

quality gate (rules from the domain's contract):
  [PASS] contract conformance: output columns match schema
  [PASS] uniqueness: primary key ['order_id'] unique per grain
         250 records, 250 unique keys
  [PASS] completeness: no nulls in required fields
  [PASS] validity: allowed values respected
  [FAIL] temporal integrity: resulted_at > ordered_at
         3 violating records

*** ALERT: COUNCIL POLICY APPLIED - quarantined 3 records (1.2% <= threshold 5.0%) ***
*** retained for source correction and replay: products/lab_results_events/data/quarantine/quarantined_records.csv ***

PUBLISHED: ...data/lab-results-events_v1.csv (247 clean records, 3 quarantined)
manifest discloses quarantine to every consumer: count=3
```

The quarantined records are retained with a reason and a timestamp —
the quarantine log *is* the vendor ticket:

```
LR-0134: ordered_at=2026-02-14T14:00:00, resulted_at=2026-02-14T12:00:00
   reason=temporal_integrity
LR-0202: ordered_at=2026-02-21T07:00:00, resulted_at=2026-02-21T05:00:00
   reason=temporal_integrity
LR-0058: ordered_at=2026-03-29T15:00:00, resulted_at=2026-03-29T13:00:00
   reason=temporal_integrity
```

### 2. Vendor fixes the source, replay — detect and recover

```
Vendor correction applied at source: 3 records fixed
(exactly the records flagged in the platform's quarantine log).

PUBLISHING lab-results-events v1.0.0 (domain: Laboratory)
  ...all checks PASS...
PUBLISHED: ...data/lab-results-events_v1.csv (250 clean records, 0 quarantined)
```

### 3. Supervision plane — what the analyst sees

```
MESH CATALOGUE (supervision plane - what Priya searches)
PRODUCT                      VER    DOMAIN            ROWS QRTD  OWNER
bed-occupancy-events         1.0.0  Bed Management     300    0  Hospital Operations Team
lab-results-events           1.0.0  Laboratory         250    0  Laboratory Team

MESH STATUS (supervision plane - monitoring across the mesh)
bed-occupancy-events: freshness SLO 5 min,  quarantine: none
lab-results-events:   freshness SLO 30 min, quarantine: none
```

### 4. Outcome layer — the board slide

The registry entries behind this dashboard are illustrative samples written by
hand, not results computed from the lab data. Output below is condensed.

```
MESH INSIGHT DASHBOARD - outcome metrics for the board
ANSWERS PRODUCED: 2 of 3 questions
VERIFIED ACCURATE: 1  ->  accuracy 50%
FALSE INSIGHTS THIS PERIOD: 1 [false_positive]
  root cause: incomplete_product_due_to_quarantine
  detected via: manifest quarantine disclosure (count=3)
  resolved in 38h: vendor correction at source + platform replay
  prevention -> council rule proposal: analyses on quarantined products
                must carry a quarantine-impact note
BLOCKED QUESTIONS (demand signal): 1 - waiting on Billing's first data product
```
