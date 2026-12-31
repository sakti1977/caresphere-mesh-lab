# CareSphere Mesh Lab

A miniature, runnable model of Data Mesh — built as a learning artifact.

This lab implements all four Data Mesh principles (Zhamak Dehghani,
https://martinfowler.com/articles/data-mesh-principles.html) in a small,
dependency-free Python project, using a fictional healthcare enterprise
("CareSphere Health") and **100% synthetic data**.

It is not a production framework and not tied to any vendor stack. It is a
teaching model: small enough to read end-to-end in an afternoon, complete
enough to demonstrate the real mechanics.

## Read the story

[My data platform could refuse bad data. It could not refuse a bad conclusion.](https://medium.com/@sakti.bagchi/my-data-platform-could-refuse-bad-data-it-could-not-refuse-a-bad-conclusion-72afa6a37333)
tells how this lab was built, and why the hand-written "verified" insight in it
could not be supported by the lab's own data.

## What it demonstrates

| Data Mesh principle | Where it lives in this lab |
|---|---|
| 1. Domain ownership | `products/<domain>/` — each domain declares its own data product |
| 2. Data as a product | `contract.json` (schema, grain, semantics, SLOs, owner) + quality gate + `manifest.json` |
| 3. Self-serve platform | `platform/mesh.py` — declare & publish; the platform runs pipelines, gates, catalogue, monitoring |
| 4. Federated computational governance | `platform/policies/quarantine_policy.json` — a council policy enforced by the platform, not by memos |
| (extension) Outcome layer | `insights_registry.json` + `platform/insights.py` — measure the mesh by questions answered correctly |

Key behaviors you can observe:

- **Publish is blocked** if data violates the product's own contract — quality shifts upstream.
- **Quarantine, detect and recover**: record-level failures are quarantined under the council's policy (threshold, retention, disclosure); quarantined records carry reasons and timestamps and drive source correction + replay.
- **Consumer transparency**: manifests disclose quarantine counts; a blocked or quarantined product can never be silently incomplete.
- **Discovery & monitoring**: one mesh-wide catalogue and status view (the supervision plane).

## Layout

    caresphere-lab/
    ├── operational.sqlite               # synthetic OLTP sources (3 domains)
    ├── build_data_product.py             # Build 01: one data product as an architectural quantum
    ├── seed_sources.py                   # seeds Bed Management + Laboratory (incl. 3 deliberate defects)
    ├── vendor_fix_simulation.py         # simulates upstream source correction + replay
    ├── insights_registry.json           # outcome layer: questions, answers, false insights
    ├── catalog.json                     # mesh catalogue (generated)
    ├── platform/
    │   ├── mesh.py                      # self-serve platform: publish / catalog / status
    │   ├── insights.py                 # insight dashboard
    │   └── policies/quarantine_policy.json   # council policy, enforced as code
    └── products/
        ├── clinical_discharge_events/   # contract + data + manifest
        ├── bed_occupancy_events/        # contract + pipeline declaration
        └── lab_results_events/          # contract + pipeline declaration

## Run it

Python 3.10+, standard library only. No installs.

    python build_data_product.py                      # 1. hand-built quantum (the lesson)
    python seed_sources.py                            # 2. seed new sources (3 defects included)
    python platform/mesh.py publish products/bed_occupancy_events     # 3. clean publish
    python platform/mesh.py publish products/lab_results_events       # 4. 3 records quarantined
    python vendor_fix_simulation.py                  # 5. source corrected
    python platform/mesh.py publish products/lab_results_events       # 6. replay: all clean
    python platform/mesh.py catalog                  # 7. discovery
    python platform/mesh.py status                   # 8. monitoring
    python platform/insights.py                      # 9. outcome dashboard

## Design decisions worth reading in the code

- The quality gate is **generic and contract-driven** — rules live in each
  domain's contract; machinery lives in the platform.
- Governance rules (what may be quarantined, thresholds, disclosure) come
  from the policy file; a domain cannot override them.
- Structural failures (contract conformance, grain/uniqueness) can never be
  quarantined — only record-level failures can.
- The manifest is the consumer-facing receipt: provenance, watermark,
  quality results, quarantine disclosure.

## Honest scope

The entries in `insights_registry.json` are **illustrative samples written by
hand**. Their answers, "verified" statuses and resolution times are not computed
from the lab data; the dashboard only summarizes the registry. The publish,
quarantine and replay results are produced by running the code.

This is an educational simulation of the *concepts*: it deliberately uses a
single SQLite database, the filesystem, and CSVs instead of real storage,
compute, orchestration, CDC, or catalog technology. For production
implementations, the same design maps onto real platform capabilities —
but the organizational decisions (ownership, contracts, policies,
accountability) are the parts this lab is really about.

## Provenance

Built as part of a structured learning journey ("Learn. Build. Share.")
through the Data Mesh principles, with an AI tutor, by Sakti Prasad Bagchi.
All data is synthetic. No real patient data is present anywhere in this
repository.
