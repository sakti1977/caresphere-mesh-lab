"""CareSphere mesh insight dashboard.

Measures the mesh by OUTCOMES, not volume:
  - questions asked, by type
  - answers produced and verified (accuracy rate)
  - false insights: count, error type, root cause, time to resolve
  - blocked questions: strategic questions with no data product yet
    -> a DEMAND SIGNAL for domain data product roadmaps

Owned by the Governance Enablement Team: the health-of-the-mesh number.
This is the board slide.
"""
import json
import os
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(BASE, "insights_registry.json")

with open(REGISTRY) as f:
    reg = json.load(f)

insights = reg["insights"]

types = Counter(i["question_type"] for i in insights)
answered = [i for i in insights if i.get("answer")]
verified = [i for i in insights if i.get("status") == "verified"]
false_insights = [i for i in insights if i.get("false_insight")]
blocked = [i for i in insights if i.get("status") == "blocked"]

accuracy = (100.0 * len(verified) / len(answered)) if answered else 0.0
mttr = (sum(i["time_to_resolve_hours"] for i in false_insights) / len(false_insights)
        if false_insights else 0)

print("=" * 78)
print("MESH INSIGHT DASHBOARD - outcome metrics for the board")
print(f"registry: v{reg['registry_version']} | owned by: {reg['owned_by']}")
print(f"NOTE: {reg['data_note']}")
print("=" * 78)

print("\nQUESTIONS ASKED (by type)")
for t, n in sorted(types.items()):
    print(f"  {t:14} {n}")

print(f"\nANSWERS PRODUCED: {len(answered)} of {len(insights)} questions")
print(f"VERIFIED ACCURATE: {len(verified)}  ->  accuracy {accuracy:.0f}%")

print(f"\nFALSE INSIGHTS THIS PERIOD: {len(false_insights)}")
for i in false_insights:
    print(f"  {i['insight_id']} [{i['error_type']}] root cause: "
          f"{i['root_cause_category']}")
    print(f"      detected via: {i['detected_via']}")
    print(f"      resolved in {i['time_to_resolve_hours']}h: {i['resolution']}")
    print(f"      prevention -> {i['prevention']}")
if false_insights:
    print(f"  mean time to resolve: {mttr:.0f}h")

print(f"\nBLOCKED QUESTIONS (demand signal for domain roadmaps): {len(blocked)}")
for i in blocked:
    print(f"  {i['insight_id']} - {i['question']}")
    print(f"      waiting on: {i['missing_product']}")

print("\n" + "-" * 78)
print("GOVERNANCE ENABLEMENT TEAM - health-of-the-mesh targets")
print(f"  insight accuracy (verified / answered):        {accuracy:.0f}%   target: > 90%")
print(f"  false insight rate:                           "
      f"{len(false_insights)}/{len(answered)} answered   target: < 5%")
print(f"  mean time to root-cause and resolve:           {mttr:.0f}h    target: < 48h")
print(f"  every false insight produces a prevention:    "
      f"{'YES' if all(i.get('prevention') for i in false_insights) else 'NO'}")
