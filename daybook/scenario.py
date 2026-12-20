from __future__ import annotations

from daybook.config import DOCK_ID, DRONE_ID, SITE_ID, STORY_DATE, ZONE_POSE

# frame, time, zone, flight_state, battery, caption
TICKS: list[tuple[int, str, str, str, float, str]] = [
    (1, "00:00:10", "dock", "launching", 86, "Frame 1: drone lifting off the dock, yard lights on, no activity"),
    (2, "00:00:40", "main_gate", "patrol", 85, "Frame 2: empty approach to the main gate"),
    (3, "00:01:00", "main_gate", "patrol", 85, "Frame 3: person in dark clothing standing at the main gate"),
    (4, "00:01:40", "main_gate", "patrol", 84, "Frame 4: same person still at the main gate, looking along the fence"),
    (5, "00:02:30", "main_gate", "patrol", 84, "Frame 5: person loitering near the main gate"),
    (6, "00:03:10", "garage", "patrol", 83, "Frame 6: empty garage, no vehicles"),
    (7, "00:04:00", "dock", "landing", 82, "Frame 7: drone returning to dock"),
    (8, "08:00:20", "dock", "launching", 96, "Frame 8: morning launch from dock"),
    (9, "08:04:00", "main_gate", "patrol", 94, "Frame 9: worker in hi-vis vest standing at the main gate"),
    (10, "08:04:50", "main_gate", "patrol", 94, "Frame 10: same worker in hi-vis vest still at the main gate"),
    (11, "08:05:40", "main_gate", "patrol", 93, "Frame 11: worker in hi-vis vest still waiting at the main gate"),
    (12, "08:08:00", "loading_bay", "patrol", 93, "Frame 12: two workers unloading a white van at the loading bay"),
    (13, "08:12:00", "warehouse_east", "patrol", 92, "Frame 13: empty warehouse east apron"),
    (14, "08:16:00", "north_fence", "patrol", 91, "Frame 14: north fence line clear, no people or vehicles"),
    (15, "08:20:00", "garage", "patrol", 90, "Frame 15: garage empty"),
    (16, "08:24:00", "dock", "charging", 89, "Frame 16: drone docked, charging"),
    (17, "09:11:40", "dock", "launching", 88, "Frame 17: gate motion, drone launching"),
    (18, "09:12:00", "main_gate", "patrol", 87, "Frame 18: blue pickup entering through the main gate"),
    (19, "09:12:40", "main_gate", "patrol", 87, "Frame 19: blue pickup driving toward the garage"),
    (20, "09:14:00", "garage", "patrol", 86, "Frame 20: blue pickup parking at the garage"),
    (21, "09:15:10", "dock", "charging", 85, "Frame 21: drone docked after gate check"),
    (22, "10:40:10", "dock", "launching", 84, "Frame 22: gate motion, drone launching"),
    (23, "10:41:00", "main_gate", "patrol", 83, "Frame 23: red pickup entering through the main gate"),
    (24, "10:41:40", "main_gate", "patrol", 83, "Frame 24: red pickup leaving through the main gate"),
    (25, "10:42:20", "dock", "charging", 82, "Frame 25: drone docked after gate check"),
    (26, "12:00:00", "garage", "patrol", 80, "Frame 26: blue Ford F150 spotted at garage"),
    (27, "12:00:40", "garage", "patrol", 80, "Frame 27: blue Ford F150 still parked at garage"),
    (28, "12:02:00", "loading_bay", "patrol", 79, "Frame 28: worker in hi-vis at loading bay"),
    (29, "12:05:00", "north_fence", "patrol", 78, "Frame 29: north fence clear"),
    (30, "12:08:00", "main_gate", "patrol", 77, "Frame 30: main gate closed, no traffic"),
    (31, "12:12:00", "dock", "charging", 76, "Frame 31: midday patrol complete, drone docked"),
    (32, "14:18:00", "main_gate", "patrol", 70, "Frame 32: blue pickup leaving through the main gate"),
    (33, "14:19:20", "garage", "patrol", 69, "Frame 33: garage empty"),
    (34, "14:20:10", "dock", "charging", 68, "Frame 34: drone docked"),
    (35, "16:00:15", "dock", "launching", 42, "Frame 35: afternoon launch from dock"),
    (36, "16:04:00", "loading_bay", "patrol", 34, "Frame 36: loading bay quiet, white van gone"),
    (37, "16:08:00", "north_fence", "patrol", 28, "Frame 37: north fence clear"),
    (38, "16:10:00", "north_fence", "returning", 18, "Frame 38: battery low, drone turning back before warehouse east"),
    (39, "16:16:00", "dock", "charging", 16, "Frame 39: drone docked, charging after abort"),
    (40, "17:38:20", "dock", "launching", 78, "Frame 40: gate motion, drone launching"),
    (41, "17:40:00", "main_gate", "patrol", 77, "Frame 41: dark blue F-150 entering at the main gate"),
    (42, "17:42:00", "garage", "patrol", 76, "Frame 42: dark blue F-150 parking at the loading bay"),
    (43, "17:45:00", "dock", "charging", 75, "Frame 43: drone docked"),
    (44, "22:30:00", "dock", "charging", 92, "Frame 44: drone docked at night, no camera coverage of the yard"),
    (45, "23:59:00", "dock", "charging", 95, "Frame 45: end of day, drone still docked"),
]


def iso_ts(clock: str, date: str = STORY_DATE) -> str:
    return f"{date}T{clock}+05:30"


def build_tick(row: tuple[int, str, str, str, float, str], date: str = STORY_DATE) -> dict:
    frame_index, clock, zone_id, flight_state, battery, caption = row
    lat, lon, alt = ZONE_POSE[zone_id]
    looking = flight_state == "patrol"
    ts = iso_ts(clock, date)
    telemetry = {
        "telemetry_id": f"tel_{date}_{frame_index:03d}",
        "site_id": SITE_ID,
        "drone_id": DRONE_ID,
        "dock_id": DOCK_ID,
        "ts": ts,
        "lat": lat,
        "lon": lon,
        "alt_m": alt if looking or flight_state in {"launching", "returning", "landing"} else 0.0,
        "heading_deg": 90.0,
        "battery_pct": battery,
        "flight_state": flight_state,
        "zone_id": zone_id,
        "waypoint_id": zone_id,
        "gps_ok": True,
        "looking_at_zone": looking,
    }
    return {
        "frame_index": frame_index,
        "ts": ts,
        "caption": caption,
        "telemetry": telemetry,
        "source": "simulated_text",
    }


def day_ticks(date: str = STORY_DATE) -> list[dict]:
    return [build_tick(row, date) for row in TICKS]


def scaled_ticks(days: int = 10) -> list[list[dict]]:
    streams = []
    for offset in range(days):
        date = f"2026-12-{19 + offset:02d}"
        streams.append(day_ticks(date))
    return streams
