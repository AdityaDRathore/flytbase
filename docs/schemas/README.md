# JSON schemas

Prototype records for the Coverage-Aware Site Daybook.

| Schema | Role |
|---|---|
| `TelemetryFrame.json` | Authoritative time, pose, battery, flight state, zone |
| `IndexedFrame.json` | One stored frame after perception and fusion |
| `EntityVisit.json` | One continuous presence of a resolved entity |
| `ZoneCoverage.json` | What was actually observed in a zone |
| `SecurityAlert.json` | Rule-engine alert with evidence frames |

Story ticks that instantiate these records: `docs/story-24h.md`.
