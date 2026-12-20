# 24-hour story script — Rivet Yard, 19 December 2026

This is the single dataset for the interactive demo, the tests, and the Baseline vs Daybook ablation. Simulated frames are text, as the brief allows. Telemetry is authoritative for time and zone.

**Site:** Rivet Yard (`rivet_yard`) — one warehouse property, one dock, one drone (`drone_01` / `dock_01`).  
**Clock:** site local IST (`+05:30`).  
**After hours:** 22:00–06:00.  
**Restricted zones:** `main_gate`, `north_fence`, `south_fence`.  
**Coverage SLA:** 30 minutes for restricted zones.  
**Loiter dwell:** 90 seconds.  
**Sampling:** patrol keyframes, not 30 fps. Docked heartbeats do not count as zone coverage.

South fence is on the property map and is **never visited**. That is intentional.

## Expected Daybook outcomes

| Check | Expected |
|---|---|
| Operator log | `Blue Ford F150 spotted at garage, 12:00.` |
| Operator alert | `Person loitering at main gate, 00:01.` |
| Drifted F150 names | `blue pickup` 09:12, `blue Ford F150` 12:00, `dark blue F-150` 17:40 → one entity |
| Re-entry | Same vehicle, visit 1 then visit 2 |
| Daytime gate worker at 08:04 | Logged, no loiter alert |
| Low battery 16:10 | Safety alert, return to dock, warehouse_east skipped |
| South fence query | `unobserved` |
| North fence at 13:00 | `stale` (last clear look 12:05) |
| Truck query | Returns F150 and white van frames, not person-only frames |

## Entity cast

| entity_id | Canonical label | Notes |
|---|---|---|
| `per_midnight_01` | Person in dark clothing | After-hours loiter at main gate |
| `per_worker_gate_01` | Worker in hi-vis vest | Daytime, walks through gate |
| `per_worker_bay_01` | Workers at loading bay | Daytime activity |
| `veh_van_white_01` | White van | Daytime unloading |
| `veh_f150_blue_01` | Blue Ford F150 | Drifted aliases; two visits |

## Patrol windows

| Window | Trigger | Zones looked at |
|---|---|---|
| 00:00–00:04 | Midnight patrol | dock, main_gate, garage |
| 08:00–08:24 | Scheduled | main_gate, loading_bay, warehouse_east, north_fence, garage |
| 09:11–09:15 | Gate motion | main_gate, garage |
| 12:00–12:12 | Scheduled | garage, loading_bay, north_fence, main_gate |
| 14:18–14:20 | Gate motion | main_gate, garage |
| 16:00–16:16 | Scheduled, aborted | loading_bay, north_fence; warehouse_east skipped on low battery |
| 17:38–17:45 | Gate motion | main_gate, garage |
| All other times | Docked / charging | no coverage credit |

## Scripted ticks

Each row is one ingested pair: telemetry + frame caption. `looking_at_zone` is true only when `flight_state` is `patrol`.

### A. Midnight loiter

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 1 | 00:00:10 | dock | launching | 86 | Frame 1: drone lifting off the dock, yard lights on, no activity |
| 2 | 00:00:40 | main_gate | patrol | 85 | Frame 2: empty approach to the main gate |
| 3 | 00:01:00 | main_gate | patrol | 85 | Frame 3: person in dark clothing standing at the main gate |
| 4 | 00:01:40 | main_gate | patrol | 84 | Frame 4: same person still at the main gate, looking along the fence |
| 5 | 00:02:30 | main_gate | patrol | 84 | Frame 5: person loitering near the main gate |
| 6 | 00:03:10 | garage | patrol | 83 | Frame 6: empty garage, no vehicles |
| 7 | 00:04:00 | dock | landing | 82 | Frame 7: drone returning to dock |

At frame 3, rule `after_hours_person` may open a warning. At frame 5, dwell ≥ 90s, `loiter_after_hours` raises **`Person loitering at main gate, 00:01.`** Evidence: frames 3–5. The person is not seen leaving; the visit closes as `timeout` after the drone departs, last seen 00:02:30.

### B. Morning routine

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 8 | 08:00:20 | dock | launching | 96 | Frame 8: morning launch from dock |
| 9 | 08:04:00 | main_gate | patrol | 94 | Frame 9: worker in hi-vis vest walks through the main gate |
| 10 | 08:08:00 | loading_bay | patrol | 93 | Frame 10: two workers unloading a white van at the loading bay |
| 11 | 08:12:00 | warehouse_east | patrol | 92 | Frame 11: empty warehouse east apron |
| 12 | 08:16:00 | north_fence | patrol | 91 | Frame 12: north fence line clear, no people or vehicles |
| 13 | 08:20:00 | garage | patrol | 90 | Frame 13: garage empty |
| 14 | 08:24:00 | dock | charging | 89 | Frame 14: drone docked, charging |

Frame 9 is the daytime false-positive trap. Baseline keyword rules that alert on `person` + `gate` fail here. Daybook logs the worker and does not loiter-alert.

### C. First F150 entry — drifted name

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 15 | 09:11:40 | dock | launching | 88 | Frame 15: gate motion, drone launching |
| 16 | 09:12:00 | main_gate | patrol | 87 | Frame 16: blue pickup entering through the main gate |
| 17 | 09:12:40 | main_gate | patrol | 87 | Frame 17: blue pickup driving toward the garage |
| 18 | 09:14:00 | garage | patrol | 86 | Frame 18: blue pickup parking at the garage |
| 19 | 09:15:10 | dock | charging | 85 | Frame 19: drone docked after gate check |

Open entity `veh_f150_blue_01` as **Blue pickup**, visit 1. Do not require the words Ford or F150 yet.

### D. Midday — identity upgrade, brief’s sample log

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 20 | 12:00:00 | garage | patrol | 80 | Frame 20: blue Ford F150 spotted at garage |
| 21 | 12:00:40 | garage | patrol | 80 | Frame 21: blue Ford F150 still parked at garage |
| 22 | 12:02:00 | loading_bay | patrol | 79 | Frame 22: worker in hi-vis at loading bay |
| 23 | 12:05:00 | north_fence | patrol | 78 | Frame 23: north fence clear |
| 24 | 12:08:00 | main_gate | patrol | 77 | Frame 24: main gate closed, no traffic |
| 25 | 12:12:00 | dock | charging | 76 | Frame 25: midday patrol complete, drone docked |

Frame 20 upgrades the canonical label to **Blue Ford F150** and must emit **`Blue Ford F150 spotted at garage, 12:00.`** Frame 21 is `delta=unchanged`: indexed, no second “new vehicle” log. Visit 1 stays open.

### E. Departure

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 26 | 14:18:00 | main_gate | patrol | 70 | Frame 26: blue pickup leaving through the main gate |
| 27 | 14:19:20 | garage | patrol | 69 | Frame 27: garage empty |
| 28 | 14:20:10 | dock | charging | 68 | Frame 28: drone docked |

`blue pickup` matches the same entity. Visit 1 closes as `departed` at 14:18.

### F. Afternoon abort — safety and coverage

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 29 | 16:00:15 | dock | launching | 42 | Frame 29: afternoon launch from dock |
| 30 | 16:04:00 | loading_bay | patrol | 34 | Frame 30: loading bay quiet, white van gone |
| 31 | 16:08:00 | north_fence | patrol | 28 | Frame 31: north fence clear |
| 32 | 16:10:00 | north_fence | returning | 18 | Frame 32: battery low, drone turning back before warehouse east |
| 33 | 16:16:00 | dock | charging | 16 | Frame 33: drone docked, charging after abort |

Frame 32 raises `low_battery`. Warehouse_east is **not** observed this pass; last look remains 08:12. North fence is refreshed at 16:08.

### G. Second F150 entry — drifted name again

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 34 | 17:38:20 | dock | launching | 78 | Frame 34: gate motion, drone launching |
| 35 | 17:40:00 | main_gate | patrol | 77 | Frame 35: dark blue F-150 entering at the main gate |
| 36 | 17:42:00 | garage | patrol | 76 | Frame 36: dark blue F-150 parking at garage |
| 37 | 17:45:00 | dock | charging | 75 | Frame 37: drone docked |

`dark blue` normalises to `blue`, `F-150` to `f150`. Same entity, **visit 2**, `reentry=true`. Rule `vehicle_reentry` fires. Canonical label stays Blue Ford F150.

### H. Docked remainder

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 38 | 22:30:00 | dock | charging | 92 | Frame 38: drone docked at night, no camera coverage of the yard |
| 39 | 23:59:00 | dock | charging | 95 | Frame 39: end of day, drone still docked |

These frames are indexed as dock telemetry. They do **not** refresh main_gate, fences, or garage.

## Coverage snapshot at 13:00

| Zone | Last observed | Finding then | Status at 13:00 |
|---|---|---|---|
| north_fence | 12:05 | clear | stale |
| south_fence | never | — | unobserved |
| garage | 12:00:40 | activity | observed_activity if queried at 12:01; stale by 13:00 |
| main_gate | 12:08 | clear | stale at 13:00 |

A question “was the south fence clear at 13:00?” must not be answered yes.

## Coverage snapshot at 23:59

| Zone | Status | Why |
|---|---|---|
| south_fence | unobserved | never in a patrol window |
| warehouse_east | stale | last seen 08:12; afternoon pass aborted |
| north_fence | stale | last seen 16:08 |
| garage | stale | last seen 17:42, F150 visit 2 still open |
| main_gate | stale | last seen 17:40 |
| dock | observed | dock camera / docked state only |

Visit 2 of the F150 is still `open` at end of day: the drone never saw it leave.

## Baseline vs Daybook — what this script is built to expose

**Baseline** (stateless keyword / caption match, no memory, no coverage):

- May treat pickup, F150, and F-150 as three vehicles, so “entered twice” fails.
- May emit a truck log on every garage frame, including the unchanged 12:00:40 frame.
- May alert on the 08:04 hi-vis worker at the gate.
- May treat “no truck frames for south fence” as clear.
- Processes every frame as a fresh event.

**Daybook:**

- One F150 entity, two visits, one 12:00 operator log.
- Midnight loiter alert; daytime worker logged only.
- South fence unobserved; north fence stale at 13:00.
- Unchanged frames indexed, not re-interpreted as new events.
- Low battery abort recorded as both a safety alert and a coverage miss.

## Follow-up questions the story must be able to answer

1. What objects were in the video?
2. Show all truck events.
3. How many times did the blue Ford F150 enter?
4. What happened at the main gate at midnight?
5. Was the south fence clear today?
6. Why did the afternoon patrol stop?

Answers cite frame ids from this script.

## Live Frame Mode note

This story is simulated text. Live Frame Mode is a separate ingress: a real image is extracted by the cloud VLM, or by fallback, then dropped into this same tick shape (`caption_raw` + observations + telemetry). It does not rewrite the 24-hour script.
