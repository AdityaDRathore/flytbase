# Feature spec — Coverage-Aware Site Daybook

**Product:** a docked-drone security analyst for one fixed property.  
**User:** a property owner or remote operator who cannot watch every patrol.  
**Thesis:** the useful unit is not a caption. It is a **visit**, a **dwell**, a **re-entry**, and an honest record of **where the drone actually looked**. Unobserved or docked is not the same as clear.

## Value to the property owner

A day of docked-drone patrols produces more footage than anyone will watch. The owner needs three things: to be told immediately when something needs a person, to ask later what happened, and to trust that a quiet log means the relevant zone was actually observed. The Daybook turns telemetry plus frames into a site memory: what entered, how long it stayed, whether it came back, which alerts fired, and which zones were blind.

The assignment examples are memory problems, not detection problems. “A blue Ford F150 entered twice today” requires identity across the day. “Person loitering near the main gate at midnight” requires place, time, and duration.

## Stack (locked)

**Python FastAPI + React, later deployed on Hugging Face Spaces.** The agent, SQLite frame index, ablation script, and tests stay in one language. Spaces can keep a long-lived demo up without a GPU. Vision and language use a cloud Gemini API through an env var. No LangChain. No local model weights.

## Key requirements

**R1. Memory, not frame spam.**  
The agent fuses each frame with telemetry, resolves entities across drifted descriptions, and stores visits.  
*Test:* `blue pickup` at 09:12 and `blue Ford F150` at 12:00 merge and upgrade one entity; `dark blue F-150` at 17:40 is visit 2 of that same vehicle. A red pickup at 10:41 stays a separate entity. The operator log still includes `Blue Ford F150 spotted at garage, 12:00.`

**R2. Rules decide hard alerts; the LLM only explains.**  
Loitering, after-hours presence, repeat re-entry, low battery, and coverage-gap warnings are deterministic. Gemini may write the one-sentence day summary, operator recommendations, and follow-up answers. Every answer cites clickable `frame_id`s. If the API key or quota is missing, a cached/deterministic fallback still answers from the index.  
*Test:* a daytime worker dwelling at the main gate for more than 90 seconds is logged and does **not** raise a loiter alert. A person remaining at the main gate from 00:01 **does** raise `Person loitering at main gate, 00:01.`, escalated from the earlier medium after-hours alert on the same incident. Low battery at 16:10 raises a safety alert and forces return-to-dock.

**R3. Coverage honesty.**  
Each zone has a coverage ledger. A zone that was never seen, or not seen recently, is reported as unobserved or stale, never as clear.  
*Test:* south fence is never patrolled. A query “was the south fence clear?” returns unobserved. North fence last seen clear at 12:05 is **stale**, not currently clear, at 13:00.

## Also in scope

- Frame-by-frame index, queryable by time or object, e.g. “show all truck events.”
- Primary demo: the 24-hour simulated day in `docs/story-24h.md`.
- Secondary path: Live Frame / Image Mode. A real uploaded or extracted frame goes through the same pipeline after cloud VLM extraction, with the same fallback if the API is unavailable.
- A/B evaluation on the same 24-hour dataset: Baseline = stateless frame-by-frame keyword matching. Daybook = delta-gated, telemetry-fused, coverage-aware entity memory. Metrics: alert precision/recall, daytime-vs-midnight false-positive behaviour, re-entry accuracy under drift, blind-spot honesty, frame-processing savings.

## Out of scope for the prototype

License-plate OCR, autonomous dispatch, multi-site tenancy, and claiming that simulated text frames are real vision. Live Frame Mode is labelled as real-image extraction when the VLM runs, and labelled as fallback when it does not.

## Success on the reviewer’s first open

The deployed app can run the day, show the 12:00 F150 log, show the 00:01 loiter alert, answer a follow-up with frame citations, query truck frames, and show at least one honest coverage gap.
