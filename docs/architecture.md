# Architecture — Coverage-Aware Site Daybook

One site, one dock, one drone in the prototype. The same pipeline is the unit we would stamp out per dock at fleet scale.

## Pipeline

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

## What each stage does

1. **Ingest.** A `TelemetryFrame` arrives with every observation: time, pose, battery, flight state, zone. The matching frame is either a simulated caption (`Frame 12: blue truck at gate`) or a real image in Live Frame Mode.

2. **Perception.** Simulated text uses a deterministic parser: object class, colour, make, model, action, zone words. Live images go to Gemini with a strict JSON observation schema. If the key is absent or the call fails, Live Frame Mode uses a cached extraction for the sample clip, or asks the operator for a caption. The demo never depends on a live model call.

3. **Fusion.** Zone and time come from telemetry when present. Caption location is kept as a claim. A mismatch is stored, not silently overwritten. Battery and `flight_state=docked` feed safety and coverage, not object labels.

4. **Delta gate.** If zone, objects, and attributes are unchanged from the previous observation of that view, the frame is still indexed with `delta_skipped=true`. Dwell clocks still advance, but the frame does not mint a new entity or emit a new operator log. This is the main processing saving versus a stateless baseline.

5. **Entity resolution.** Attributes are normalised (`F-150` / `F150`, `pickup` / `truck`, `dark blue` / `blue`). Vehicles match on class plus compatible colour/make/model, with a time-and-zone prior. People match on continuity first; clothing colour is a weak cue. Drifted names update the canonical label; they do not mint a new entity by default.

6. **Memory.** An `EntityVisit` opens on arrival or first sighting, accumulates dwell, and closes on departure or timeout. A later compatible sighting after close is a re-entry, which is how “entered twice today” is stored.

7. **Coverage ledger.** A zone is observed only while the drone is airborne and looking at it. Docked time does not count. Each `ZoneCoverage` record can answer observed-clear, observed-activity, stale, or unobserved.

8. **Rules.** Hard alerts are pure functions over memory + coverage + telemetry. The LLM never raises or suppresses these alerts. Each `SecurityAlert` stores evidence frame ids and a rule id.

9. **Index.** Every frame is stored in SQLite with timestamp, zone, caption, normalised objects, entity ids, and coverage zone. Queries by time range or object hit this table. Visit and alert tables sit beside it.

10. **Analyst.** On demand only: one-sentence day summary, recommendation text, follow-up Q&A. Retrieval is the index and the daybook, not free recall. Citations are `frame_id`s the UI can open. Fallback templates answer the same questions from SQL when Gemini is unavailable.

## Alert rules (prototype)

| Rule | Severity | Fires when | Does not fire when |
|---|---|---|---|
| `after_hours_person` | medium | Person observed in a restricted zone after hours | Daytime presence, even if dwell exceeds 90s |
| `loiter_after_hours` | critical | Person dwell at a restricted zone ≥ 90s during 22:00–06:00 | Daytime worker dwelling at the gate |
| `vehicle_reentry` | medium | Same resolved vehicle opens visit 2+ in the day | Same visit still open; drifted rename of the parked vehicle |
| `low_battery` | medium | Airborne battery ≤ 20% | Docked charging |
| `coverage_gap` | medium | Query or end-of-patrol: restricted zone unobserved or stale beyond the site SLA | Zone observed inside the SLA window |

The 00:01 presence alert and the 00:02:30 loiter alert share one `incident_id`. The critical alert sets `escalated_from` to the medium alert, so the operator sees one escalated incident. The displayed loiter time is the **start** of the dwell (`00:01`), even if the rule fires after 90 seconds.

## Storage (prototype)

- `telemetry_frames`
- `indexed_frames` with time and object indexes
- `entities` and `entity_visits`
- `zone_coverage`
- `security_alerts`
- `daybook_events` — operator logs such as the 12:00 garage sighting

SQLite is enough for one drone and a review demo. It is not the fleet store.

## Live Frame Mode

Upload or sample-clip frame → VLM extract → **the same** fusion, memory, rules, and index. The 24-hour day remains the primary interactive demo. Live mode is a second ingress, not a second brain.

## Scaling to 100+ docked drones

Treat each dock as a shard. Do not build one global caption stream.

**Edge / dock.** Sample video, do not caption 30 fps. Run a cheap change detector. Attach telemetry at the edge so a late cloud caption can still be fused. Drop or summarise frames while docked.

**Per-site workers.** One memory + coverage + rules process per `site_id`. 100 docks is 100 small daybooks, not one model with 100 cameras in context. Horizontal scale is adding site workers.

**Perception budget.** Delta-gate first, then VLM. Unchanged views reuse the last observation and still write an index row. At 1 caption/sec/drone, 100 drones is 100 captions/sec peak; gating and patrol-only sampling should cut that sharply. Measure the saving in the ablation rather than asserting it.

**Storage.** Frames and clips in object storage. `IndexedFrame` metadata in Postgres, partitioned by `site_id` and day. Object search in OpenSearch or Postgres FTS. Coverage and open visits in Redis or the site worker’s memory, snapshotted to Postgres.

**Alerts.** Rules stay local to the site worker so a cloud LLM outage cannot swallow a midnight loiter. Fan-out is a queue to the operator console. The LLM writes recommendations after the rule fires.

**Analyst.** Summaries and Q&A are pull-based. They retrieve that site’s daybook. No cross-site prompt stuffing.

**Failure and honesty.** If a dock stops sending frames, coverage for its zones goes stale, then unobserved. Fleet dashboards must show blind sites as blind. A missing drone is a coverage incident, not a quiet property.

**What we would not do at 100 docks.** Per-frame LLM alerts. One shared SQLite file. Asking a model “is the site clear?” without a coverage ledger.

## Evaluation harness

`eval` replays `docs/story-24h.md` twice: Baseline vs Daybook. Same frames, same telemetry. Writes metrics JSON for the dashboard Benchmark tab: alert precision/recall, daytime worker vs midnight loiter outcomes, re-entry under drift, blind-spot honesty, frames processed vs frames ingested.
