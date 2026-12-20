# Rivet Yard Daybook — report draft

This is a working draft for the FlytBase take-home. Numbers below come from `docs/eval_results.json`. Edit the voice, shorten sections, and drop anything you do not want in the final PDF.

**Site:** Rivet Yard  
**Day:** 19 December 2026, IST  
**Prototype:** one dock, one drone, 45 story frames  
**Demo thesis:** a quiet log is not a clear site. The useful unit is a visit, a dwell, a re-entry, and an honest record of where the drone actually looked.

## 1. Problem

The brief examples are memory problems. “A blue Ford F150 entered twice today” needs identity across drifted captions. “Person loitering near the main gate at midnight” needs place, time, and duration. A frame-by-frame caption list can repeat the same person four times and still miss the second truck visit. It can also call an unseen fence clear.

The operator needs three things:

1. An immediate alert when a person must act.
2. A later answer grounded in frames.
3. Trust that “nothing happened” means the zone was observed.

## 2. Approach

Coverage-Aware Site Daybook.

Each observation is fused with telemetry. Captions may claim a zone; telemetry wins, and a disagreement is stored as `zone_mismatch`. Unchanged views are still indexed with `delta_skipped=true`, but they do not mint a new entity or a new operator log. Vehicles and people become entities. Compatible sightings open, extend, or reopen visits. Restricted zones keep a coverage ledger with a 30-minute stale window. Hard alerts are deterministic rules. Gemini, when available, writes the day summary, recommendations, and follow-up answers. If the key is missing or the call fails, the same questions are answered from SQLite with `mode: deterministic_fallback`.

Hard rules never depend on the model. A daytime hi-vis worker can dwell at the main gate for more than 90 seconds and still not raise a loiter alert. After hours, the same dwell escalates.

## 3. Architecture

```mermaid
flowchart LR
  subgraph ingest [Ingest]
    TEL[TelemetryFrame]
    FR[Frame: text caption or image]
  end

  subgraph perceive [Perception]
    TXT[Deterministic caption parser]
    VLM[Cloud VLM JSON extract]
    FB[Cached / deterministic fallback]
  end

  FUSE[Telemetry fusion]
  DELTA[Delta gate]
  RES[Entity resolution]
  MEM[Visit and dwell memory]
  COV[Zone coverage ledger]
  RULES[Deterministic rule engine]
  IDX[(SQLite frame index)]
  LLM[Gemini analyst]
  FALL[Grounded template fallback]
  UI[React dashboard]

  TEL --> FUSE
  FR --> TXT
  FR --> VLM
  VLM -->|no key or quota| FB
  TXT --> FUSE
  VLM --> FUSE
  FB --> FUSE
  FUSE --> DELTA
  FUSE --> IDX
  DELTA -->|changed| RES
  DELTA -->|unchanged: still index frame| IDX
  RES --> MEM
  FUSE --> COV
  MEM --> RULES
  COV --> RULES
  RULES --> IDX
  MEM --> IDX
  COV --> IDX
  IDX --> LLM
  IDX --> FALL
  LLM -->|API fail| FALL
  LLM --> UI
  FALL --> UI
  IDX --> UI
```

Pipeline stages, in order: ingest, perception, telemetry fusion, delta gate, entity resolution, visit memory, coverage ledger, rules, SQLite index, analyst. Live image inspection uses the same path after a VLM extract. The 24-hour story remains the primary demo.

Storage in the prototype: `telemetry_frames`, `indexed_frames`, `entities`, `entity_visits`, `zone_coverage`, `security_alerts`, `daybook_events`. SQLite is enough for one drone and a review demo. It is not the fleet store.

## 4. What the story day is built to prove

| Check | Daybook result |
|---|---|
| Operator log | `Blue Ford F150 spotted at garage, 12:00.` |
| Operator alert | `Person loitering at main gate, 00:01.` |
| Midnight incident | Medium after-hours presence, then critical loiter, same `incident_id`, `escalated_from` set |
| Caption drift | `blue pickup` 09:12, `blue Ford F150` 12:00, `dark blue F-150` 17:40 stay one entity |
| Decoy | Red pickup at 10:41 stays separate |
| Re-entry | F150 visit count = 2; visit 2 still open at 23:59 |
| Daytime worker | Dwell > 90s at the gate; logged; no loiter alert |
| Low battery | 16:10 abort; warehouse east last observed 08:12 |
| South fence | Never observed |
| North fence at 13:00 | Stale |
| Zone mismatch | Caption claim kept; telemetry zone wins |

Visit 2 remaining open is intentional. At 23:59 the truck is either still on site after hours, or it left while the drone was docked.

## 5. Experiment: Baseline vs Daybook

Baseline is a stateless caption matcher. Same 45 frames, same telemetry file, no entity memory, no coverage ledger, no telemetry override. Both systems were scored on the same four expected events.

| Metric | Daybook | Baseline |
|---|---|---|
| True positives | 4 | 3 |
| False positives | 0 | 7 |
| False negatives | 0 | 1 |
| Precision | 1.0 | 0.30 |
| Recall | 1.0 | 0.75 |
| Daytime worker false positive | false | true |
| Re-entry correct | true | false |
| Blind-spot honesty | true | false |
| F150 visit count | 2 | not tracked |
| Frames ingested | 45 | 45 |
| Delta skipped | 6 | 0 |
| Processing savings | 13.3% | 0% |

Baseline titles show the failure mode: duplicate midnight alerts, daytime gate-worker alerts, a low-battery line, and no re-entry. South fence is assumed clear because the matcher never saw a problem there.

Expected Daybook alerts in the review demo:

- `Person at main gate after hours, 00:01.` MEDIUM
- `Person loitering at main gate, 00:01.` CRITICAL
- `Low battery, returning to dock, 16:10.` HIGH in the UI
- `Blue Ford F150 entered again, 17:40.` MEDIUM

## 6. Latency: local pipeline vs VLM budget

These two measurements answer different questions. They should stay side by side.

**Local wall clock, this machine, no cloud model.**

| | Daybook | Baseline |
|---|---|---|
| One story day | 0.0868 s | 0.0035 s |
| 10 replayed days | 1.2251 s / 450 frames | 0.0173 s / 450 frames |
| 10x ms per frame | 2.722 | 0.039 |

Daybook is slower than regex because it writes memory, coverage, and SQLite. The saving is work skipped, not a claim that the richer pipeline is cheaper than keyword matching. On the sampled story day only 6 of 45 frames are unchanged, so the local skip rate is modest.

**VLM projection, not a measured cloud bill.** Assumption: 1-hour patrol, 1 FPS, 85% static frames, about 600 ms per analysed frame.

| Policy | VLM calls | Estimated VLM time |
|---|---|---|
| Naive 1 FPS | 3600 | ~2160 s |
| Delta-gated | 540 | ~324 s |
| Calls avoided | 3060 | |

This is the scaling argument. Cloud vision dominates cost and latency. Gating still indexes every frame, but it does not pay for a model call on a view that did not change.

## 7. Decisions and tradeoffs

From `docs/process-log.md`:

- Thesis locked first: coverage-aware memory, not a caption dashboard.
- Stack: FastAPI + React + SQLite. One language for ingest, rules, eval, and tests. No GPU. No LangChain.
- Rules decide alerts. The model explains. An API outage cannot swallow a midnight loiter.
- Telemetry is authoritative. Caption location is a claim.
- Drift upgrades a label; it does not mint a second F150. The red pickup stops the resolver from merging on “pickup” alone.
- Open visit 2 is reported as uncertainty, not as a confident departure.
- Live Frame Mode is a second ingress, not a second brain. Sample images let a reviewer test `/api/analyze-image` without bringing a file.
- Hugging Face Spaces Docker now needs a paid plan, so the deploy target moved to one container on Render, with Fly.io or Railway as fallbacks.
- Honest ablation: Daybook lost the local speed contest and still won the operator contest.

## 8. Scaling to 100+ docked drones

Treat each dock as a shard. Do not build one global caption stream.

**Edge / dock.** Sample video. Do not caption 30 fps. Run a cheap change detector. Attach telemetry at the edge so a late cloud caption can still be fused. Drop or summarise frames while docked.

**Per-site workers.** One memory + coverage + rules process per `site_id`. 100 docks is 100 small daybooks. Horizontal scale is adding site workers.

**Perception budget.** Delta-gate first, then VLM. Unchanged views reuse the last observation and still write an index row. At 1 caption/sec/drone, 100 drones is 100 captions/sec peak. Gating and patrol-only sampling should cut that sharply. The 1-hour projection above is the unit to multiply, then re-measure.

**Storage.** Frames and clips in object storage. `IndexedFrame` metadata in Postgres, partitioned by `site_id` and day. Object search in OpenSearch or Postgres FTS. Coverage and open visits in Redis or the site worker’s memory, snapshotted to Postgres.

**Alerts.** Rules stay local to the site worker. Fan-out is a queue to the operator console. The LLM writes recommendations after the rule fires.

**Analyst.** Summaries and Q&A are pull-based. They retrieve that site’s daybook. No cross-site prompt stuffing.

**Failure and honesty.** If a dock stops sending frames, coverage for its zones goes stale, then unobserved. Fleet dashboards must show blind sites as blind. A missing drone is a coverage incident, not a quiet property.

**What not to do at 100 docks.** Per-frame LLM alerts. One shared SQLite file. Asking a model “is the site clear?” without a coverage ledger.

## 9. Demo path for a reviewer

1. Open the dashboard. Confirm the day summary: F150 entered twice, visit 2 still open, south fence never observed.
2. Read the coverage map: south fence unobserved, warehouse east missed after the battery abort, other zones stale by end of day.
3. Open the critical loiter card and the 12:00 garage log.
4. Ask: “Was the south fence clear today?” and “How many times did the blue Ford F150 enter?”
5. Filter frames by `truck`.
6. On Live Simulator, inject the emergency caption that claims the loading bay while telemetry says south fence.
7. On Image Inspector, click a bundled sample frame.
8. Open Ablation & Scale for the Baseline comparison and the VLM projection.

## 10. Limits of this prototype

- Story frames are captions, as the brief allows. They are not a real overnight video.
- Live vision depends on `GEMINI_API_KEY`. Without it, sample inspection falls back to the bundled caption and the same parser.
- SQLite and an in-process daybook are review-scale.
- No plate OCR, no autonomous dispatch, no multi-site tenancy.
- VLM numbers in the ablation file are a projection.

## 11. Suggested close

The Daybook is useful because it remembers identity, measures dwell, and refuses to treat an unseen zone as clear. The ablation shows the cost of forgetting those three things. The fleet plan is the same unit, stamped once per dock, with rules kept local and vision gated before it is paid for.
