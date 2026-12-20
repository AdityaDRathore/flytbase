from datetime import time
from zoneinfo import ZoneInfo

SITE_ID = "rivet_yard"
SITE_NAME = "Rivet Yard"
DRONE_ID = "drone_01"
DOCK_ID = "dock_01"
SITE_TZ = ZoneInfo("Asia/Kolkata")
STORY_DATE = "2026-12-19"

AFTER_HOURS_START = time(22, 0)
AFTER_HOURS_END = time(6, 0)
LOITER_DWELL_SECONDS = 90
COVERAGE_SLA_SECONDS = 1800
LOW_BATTERY_PCT = 20

RESTRICTED_ZONES = {"main_gate", "north_fence", "south_fence"}
ALL_ZONES = [
    "dock",
    "main_gate",
    "garage",
    "loading_bay",
    "warehouse_east",
    "north_fence",
    "south_fence",
]

ZONE_LABELS = {
    "dock": "dock",
    "main_gate": "main gate",
    "garage": "garage",
    "loading_bay": "loading bay",
    "warehouse_east": "warehouse east",
    "north_fence": "north fence",
    "south_fence": "south fence",
}

ZONE_POSE = {
    "dock": (18.52040, 73.85670, 0.0),
    "main_gate": (18.52085, 73.85710, 24.0),
    "garage": (18.52110, 73.85640, 22.0),
    "loading_bay": (18.52140, 73.85690, 20.0),
    "warehouse_east": (18.52170, 73.85740, 26.0),
    "north_fence": (18.52200, 73.85620, 28.0),
    "south_fence": (18.51980, 73.85610, 28.0),
}

TRUCK_TOKENS = {"truck", "pickup", "f150", "van"}
