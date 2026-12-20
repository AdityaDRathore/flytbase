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
| Midnight incident | `after_hours_person` MEDIUM at 00:01, then `loiter_after_hours` CRITICAL at 00:02:30, same `incident_id`, `escalated_from` set. Operator sees one escalated incident. |
| Drifted F150 names | `blue pickup` 09:12 and `blue Ford F150` 12:00 merge into one entity; label upgrades. `dark blue F-150` 17:40 is visit 2 of that same entity. |
| Decoy | Red pickup at 10:41 stays a separate entity. It is not merged with the blue F150. |
| Re-entry | Same F150, visit 1 then visit 2. Visit 2 still `open` at 23:59. Analyst notes it is either still on site after hours or departed during an unmonitored window. |
| `vehicle_reentry` | MEDIUM alert at 17:40 |
| Daytime gate worker | Dwells at the main gate from 08:04:00 to 08:05:40 (>90s). Logged, no loiter alert. |
| Low battery 16:10 | Safety alert, return to dock, warehouse_east skipped |
| South fence query | `unobserved` |
| North fence at 13:00 | `stale` (last clear look 12:05) |
| Zone mismatch | One frame claims the loading bay while telemetry says garage. `zone_mismatch=true`, telemetry wins. |
| Delta skip | Frame of the parked F150 at 12:00:40 is indexed with `delta_skipped=true`. |
| Truck query | Returns F150, red pickup, and white van frames, not person-only frames |

## Entity cast

| entity_id | Canonical label | Notes |
|---|---|---|
| `per_midnight_01` | Person in dark clothing | After-hours loiter at main gate |
| `per_worker_gate_01` | Worker in hi-vis vest | Daytime dwell at gate, >90s |
| `per_worker_bay_01` | Workers at loading bay | Daytime activity |
| `veh_van_white_01` | White van | Daytime unloading |
| `veh_pickup_red_01` | Red pickup | Negative-control decoy |
| `veh_f150_blue_01` | Blue Ford F150 | Drifted aliases; two visits; visit 2 open at 23:59 |

## Patrol windows

| Window | Trigger | Zones looked at |
|---|---|---|
| 00:00–00:04 | Midnight patrol | dock, main_gate, garage |
| 08:00–08:24 | Scheduled | main_gate, loading_bay, warehouse_east, north_fence, garage |
| 09:11–09:15 | Gate motion | main_gate, garage |
| 10:40–10:42 | Gate motion | main_gate |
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

At frame 3, `after_hours_person` opens a MEDIUM alert. At frame 5, dwell ≥ 90s, `loiter_after_hours` raises CRITICAL **`Person loitering at main gate, 00:01.`** Both share one `incident_id`. The CRITICAL alert sets `escalated_from` to the MEDIUM alert. Evidence: frames 3–5. The person is not seen leaving; the visit closes as `timeout` after the drone departs, last seen 00:02:30.

### B. Morning routine — daytime dwell trap

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 8 | 08:00:20 | dock | launching | 96 | Frame 8: morning launch from dock |
| 9 | 08:04:00 | main_gate | patrol | 94 | Frame 9: worker in hi-vis vest standing at the main gate |
| 10 | 08:04:50 | main_gate | patrol | 94 | Frame 10: same worker in hi-vis vest still at the main gate |
| 11 | 08:05:40 | main_gate | patrol | 93 | Frame 11: worker in hi-vis vest still waiting at the main gate |
| 12 | 08:08:00 | loading_bay | patrol | 93 | Frame 12: two workers unloading a white van at the loading bay |
| 13 | 08:12:00 | warehouse_east | patrol | 92 | Frame 13: empty warehouse east apron |
| 14 | 08:16:00 | north_fence | patrol | 91 | Frame 14: north fence line clear, no people or vehicles |
| 15 | 08:20:00 | garage | patrol | 90 | Frame 15: garage empty |
| 16 | 08:24:00 | dock | charging | 89 | Frame 16: drone docked, charging |

Frames 9–11 keep the worker at the gate for 100 seconds. Dwell alone is not enough. Daybook logs the worker and does not loiter-alert. Baseline keyword rules that alert on `person` + `gate` fail here.

### C. First F150 entry — drifted name

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 17 | 09:11:40 | dock | launching | 88 | Frame 17: gate motion, drone launching |
| 18 | 09:12:00 | main_gate | patrol | 87 | Frame 18: blue pickup entering through the main gate |
| 19 | 09:12:40 | main_gate | patrol | 87 | Frame 19: blue pickup driving toward the garage |
| 20 | 09:14:00 | garage | patrol | 86 | Frame 20: blue pickup parking at the garage |
| 21 | 09:15:10 | dock | charging | 85 | Frame 21: drone docked after gate check |

Open entity `veh_f150_blue_01` as **Blue pickup**, visit 1. Do not require the words Ford or F150 yet. Visit 1 stays open while the drone is docked.

### D. Decoy vehicle — negative control

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 22 | 10:40:10 | dock | launching | 84 | Frame 22: gate motion, drone launching |
| 23 | 10:41:00 | main_gate | patrol | 83 | Frame 23: red pickup entering through the main gate |
| 24 | 10:41:40 | main_gate | patrol | 83 | Frame 24: red pickup leaving through the main gate |
| 25 | 10:42:20 | dock | charging | 82 | Frame 25: drone docked after gate check |

The red pickup is also a pickup, but colour conflicts with the open blue vehicle. It must become `veh_pickup_red_01`, not a rename of the F150.

### E. Midday — identity upgrade, brief’s sample log

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 26 | 12:00:00 | garage | patrol | 80 | Frame 26: blue Ford F150 spotted at garage |
| 27 | 12:00:40 | garage | patrol | 80 | Frame 27: blue Ford F150 still parked at garage |
| 28 | 12:02:00 | loading_bay | patrol | 79 | Frame 28: worker in hi-vis at loading bay |
| 29 | 12:05:00 | north_fence | patrol | 78 | Frame 29: north fence clear |
| 30 | 12:08:00 | main_gate | patrol | 77 | Frame 30: main gate closed, no traffic |
| 31 | 12:12:00 | dock | charging | 76 | Frame 31: midday patrol complete, drone docked |

Frame 26 upgrades the same visit-1 entity from **Blue pickup** to **Blue Ford F150** and must emit **`Blue Ford F150 spotted at garage, 12:00.`** Frame 27 is `delta=unchanged` and `delta_skipped=true`: indexed, no second “new vehicle” log. Visit 1 stays open.

### F. Departure

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 32 | 14:18:00 | main_gate | patrol | 70 | Frame 32: blue pickup leaving through the main gate |
| 33 | 14:19:20 | garage | patrol | 69 | Frame 33: garage empty |
| 34 | 14:20:10 | dock | charging | 68 | Frame 34: drone docked |

`blue pickup` matches the same entity. Visit 1 closes as `departed` at 14:18.

### G. Afternoon abort — safety and coverage

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 35 | 16:00:15 | dock | launching | 42 | Frame 35: afternoon launch from dock |
| 36 | 16:04:00 | loading_bay | patrol | 34 | Frame 36: loading bay quiet, white van gone |
| 37 | 16:08:00 | north_fence | patrol | 28 | Frame 37: north fence clear |
| 38 | 16:10:00 | north_fence | returning | 18 | Frame 38: battery low, drone turning back before warehouse east |
| 39 | 16:16:00 | dock | charging | 16 | Frame 39: drone docked, charging after abort |

Frame 38 raises `low_battery`. Warehouse_east is **not** observed this pass; last look remains 08:12. North fence is refreshed at 16:08.

### H. Second F150 entry — drifted name, zone mismatch

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 40 | 17:38:20 | dock | launching | 78 | Frame 40: gate motion, drone launching |
| 41 | 17:40:00 | main_gate | patrol | 77 | Frame 41: dark blue F-150 entering at the main gate |
| 42 | 17:42:00 | garage | patrol | 76 | Frame 42: dark blue F-150 parking at the loading bay |
| 43 | 17:45:00 | dock | charging | 75 | Frame 43: drone docked |

`dark blue` normalises to `blue`, `F-150` to `f150`. Same entity, **visit 2**, `reentry=true`. Rule `vehicle_reentry` fires as MEDIUM. Canonical label stays Blue Ford F150.

Frame 42 is the mismatch trap: caption claims `loading_bay`, telemetry says `garage`. Store `caption_zone_claim=loading_bay`, `zone_id=garage`, `zone_mismatch=true`.

### I. Docked remainder

| frame | ts | zone | flight | batt | caption |
|---|---|---|---|---|---|
| 44 | 22:30:00 | dock | charging | 92 | Frame 44: drone docked at night, no camera coverage of the yard |
| 45 | 23:59:00 | dock | charging | 95 | Frame 45: end of day, drone still docked |

These frames are indexed as dock telemetry. They do **not** refresh main_gate, fences, or garage.

Visit 2 of the F150 stays `open`. The day summary must say the truck is either still on site after hours or departed during an unmonitored window.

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

## Baseline vs Daybook — what this script is built to expose

**Baseline** (stateless keyword / caption match, no memory, no coverage):

- May treat pickup, F150, and F-150 as three vehicles, so “entered twice” fails.
- May merge or confuse the red pickup with other pickups, or count every caption as a new vehicle.
- May emit a truck log on every garage frame, including the unchanged 12:00:40 frame.
- May alert on the daytime hi-vis worker at the gate, especially across the >90s dwell.
- May treat “no truck frames for south fence” as clear.
- Processes every frame as a fresh event.

**Daybook:**

- One F150 entity, visit-1 label upgrade, two visits, one 12:00 operator log.
- Red pickup stays separate.
- Midnight incident escalates once; daytime worker logged only.
- South fence unobserved; north fence stale at 13:00; warehouse_east missed after 16:10.
- Unchanged frames indexed with `delta_skipped=true`.
- Caption/telemetry mismatch stored, telemetry zone kept.
- Low battery abort recorded as both a safety alert and a coverage miss.
- Open F150 visit 2 reported with the unmonitored-window caveat.

## Follow-up questions the story must be able to answer

1. What objects were in the video?
2. Show all truck events.
3. How many times did the blue Ford F150 enter?
4. What happened at the main gate at midnight?
5. Was the south fence clear today?
6. Why did the afternoon patrol stop?
7. Is the blue Ford F150 still on site at the end of the day?

Answers cite frame ids from this script.

## Live Frame Mode note

This story is simulated text. Live Frame Mode is a separate ingress: a real image is extracted by the cloud VLM, or by fallback, then dropped into this same tick shape (`caption_raw` + observations + telemetry). It does not rewrite the 24-hour script.
