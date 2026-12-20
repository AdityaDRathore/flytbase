import { useEffect, useMemo, useRef, useState } from "react";
import LiveFeed from "./LiveFeed.jsx";

const PROMPTS = [
  "What objects were in the video?",
  "Was the south fence clear today?",
  "How many times did the blue Ford F150 enter?",
  "Why was Warehouse East missed?",
];

const ZONE_LAYOUT = {
  north_fence: { x: 36, y: 22, w: 648, h: 40, label: "NORTH FENCE" },
  warehouse_east: { x: 448, y: 86, w: 236, h: 148, label: "WH EAST" },
  loading_bay: { x: 248, y: 102, w: 176, h: 118, label: "BAY" },
  garage: { x: 36, y: 102, w: 188, h: 118, label: "GARAGE" },
  dock: { x: 36, y: 248, w: 168, h: 96, label: "DOCK" },
  main_gate: { x: 248, y: 248, w: 176, h: 96, label: "GATE" },
  south_fence: { x: 36, y: 372, w: 648, h: 40, label: "SOUTH FENCE" },
};

const ZONE_NAME = {
  dock: "Dock",
  main_gate: "Main Gate",
  garage: "Garage",
  loading_bay: "Loading Bay",
  warehouse_east: "Warehouse East",
  north_fence: "North Fence",
  south_fence: "South Fence",
};

const TONE = {
  fresh: { fill: "rgba(62, 224, 160, 0.16)", stroke: "#3ee0a0", label: "Fresh" },
  stale: { fill: "rgba(240, 180, 41, 0.16)", stroke: "#f0b429", label: "Stale >30m" },
  blind: { fill: "rgba(255, 93, 108, 0.18)", stroke: "#ff5d6c", label: "Unobserved" },
  missed: { fill: "rgba(255, 138, 76, 0.18)", stroke: "#ff8a4c", label: "Missed abort" },
};

function hhmm(ts) {
  return ts ? ts.slice(11, 16) : "--:--";
}

function minutesOf(ts) {
  if (!ts) return 0;
  return Number(ts.slice(11, 13)) * 60 + Number(ts.slice(14, 16)) + Number(ts.slice(17, 19) || 0) / 60;
}

function coverageTone(zone, currentTs) {
  if (!zone) return "blind";
  if (zone.zone_id === "warehouse_east" && currentTs && currentTs >= "2026-12-19T16:10:00+05:30") {
    const last = zone.last_observed_ts || "";
    if (last.startsWith("2026-12-19T08:12")) return "missed";
  }
  if (zone.status === "unobserved") return "blind";
  if (zone.status === "stale") return "stale";
  return "fresh";
}

function coverageLabel(zone, tone) {
  if (tone === "missed") return "MISSED · BATTERY ABORT";
  if (tone === "blind") return "UNOBSERVED";
  if (tone === "stale") return "STALE >30M";
  return (zone?.status || "unobserved").replaceAll("_", " ").toUpperCase();
}

function coverageMapLabel(zone, tone) {
  if (tone === "missed") return "MISSED ABORT";
  if (tone === "blind") return "UNOBSERVED";
  if (tone === "stale") return "STALE";
  return (zone?.status || "unobserved").replaceAll("_", " ").toUpperCase();
}

function zoneCenter(id) {
  const box = ZONE_LAYOUT[id] || ZONE_LAYOUT.dock;
  return [box.x + box.w / 2, box.y + box.h / 2];
}

function severityOf(alert) {
  if (alert?.rule_id === "low_battery") return "HIGH";
  if (alert?.severity === "critical") return "CRITICAL";
  return "MEDIUM";
}

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export default function App() {
  const [health, setHealth] = useState({ mode: "deterministic_fallback" });
  const [state, setState] = useState(null);
  const [coverage, setCoverage] = useState([]);
  const [evalData, setEvalData] = useState(null);
  const [tab, setTab] = useState("frames");
  const [zoneFilter, setZoneFilter] = useState("");
  const [objectFilter, setObjectFilter] = useState("");
  const [keyword, setKeyword] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [selectedFrame, setSelectedFrame] = useState(null);
  const [openIncident, setOpenIncident] = useState(null);
  const [chat, setChat] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const [inject, setInject] = useState({
    caption: "Emergency: person climbing at the loading bay",
    zone_id: "south_fence",
    ts: "2026-12-19T18:12:00+05:30",
  });
  const [inspect, setInspect] = useState(null);
  const [playIndex, setPlayIndex] = useState(null);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(4);
  const [dronePos, setDronePos] = useState(zoneCenter("dock"));
  const [droneHeading, setDroneHeading] = useState(90);
  const dronePosRef = useRef(zoneCenter("dock"));
  const droneHeadingRef = useRef(90);

  const frames = state?.frames || [];
  const logs = state?.logs || [];
  const current = frames[frames.length - 1];
  const playhead = playIndex == null ? Math.max(frames.length - 1, 0) : playIndex;
  const focus = frames[playhead] || frames.find((f) => f.frame_id === selectedFrame) || current;
  const currentTs = focus?.ts || current?.ts || "2026-12-19T13:00:00+05:30";
  const telemetry = state?.telemetry || [];
  const tel =
    telemetry.find((t) => t.telemetry_id === focus?.telemetry_id) ||
    telemetry.find((t) => t.telemetry_id === current?.telemetry_id) ||
    telemetry[telemetry.length - 1];
  const focusTel = tel;

  async function refresh(at) {
    const [h, s] = await Promise.all([api("/api/health"), api("/api/state")]);
    const lastTs = at || s.frames?.[s.frames.length - 1]?.ts || "2026-12-19T23:59:00+05:30";
    const c = await api(`/api/coverage?at=${encodeURIComponent(lastTs)}`);
    setHealth({ ...h, mode: s.summary?.mode || h.mode });
    setState(s);
    setCoverage(c.zones || []);
  }

  useEffect(() => {
    refresh().catch(console.error);
    api("/api/eval").then(setEvalData).catch(() => setEvalData(null));
  }, []);

  useEffect(() => {
    if (!focus?.ts) return undefined;
    let cancelled = false;
    api(`/api/coverage?at=${encodeURIComponent(focus.ts)}`)
      .then((payload) => {
        if (!cancelled) setCoverage(payload.zones || []);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [focus?.ts]);

  useEffect(() => {
    if (!playing || frames.length === 0) return undefined;
    const id = setInterval(() => {
      setPlayIndex((idx) => {
        const next = (idx ?? 0) + 1;
        if (next >= frames.length) {
          setPlaying(false);
          return frames.length - 1;
        }
        return next;
      });
    }, Math.max(120, 900 / speed));
    return () => clearInterval(id);
  }, [playing, speed, frames.length]);

  useEffect(() => {
    const target = zoneCenter(focus?.zone_id || "dock");
    let raf = 0;
    const tick = () => {
      const [x, y] = dronePosRef.current;
      const dx = target[0] - x;
      const dy = target[1] - y;
      const nx = x + dx * 0.14;
      const ny = y + dy * 0.14;
      const arrived = Math.hypot(target[0] - nx, target[1] - ny) < 0.35;
      const next = arrived ? target : [nx, ny];
      if (Math.hypot(dx, dy) > 1.2) {
        droneHeadingRef.current = (Math.atan2(dy, dx) * 180) / Math.PI;
        setDroneHeading(droneHeadingRef.current);
      }
      dronePosRef.current = next;
      setDronePos(next);
      if (!arrived) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [focus?.zone_id]);

  useEffect(() => {
    function onKey(event) {
      if (event.target.matches("input, textarea, select")) return;
      if (event.code === "Space") {
        event.preventDefault();
        togglePlay();
      }
      if (event.code === "ArrowRight") stepPlay(1);
      if (event.code === "ArrowLeft") stepPlay(-1);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const filtered = useMemo(() => {
    return frames.filter((f) => {
      if (zoneFilter && f.zone_id !== zoneFilter) return false;
      if (objectFilter && !(f.indexed_objects || []).includes(objectFilter) && !f.caption_raw.toLowerCase().includes(objectFilter)) return false;
      if (keyword && !f.caption_raw.toLowerCase().includes(keyword.toLowerCase())) return false;
      if (start && f.ts < start) return false;
      if (end && f.ts > end) return false;
      return true;
    });
  }, [frames, zoneFilter, objectFilter, keyword, start, end]);

  const incidents = useMemo(() => {
    const alerts = state?.alerts || [];
    const byId = Object.fromEntries(alerts.map((a) => [a.alert_id, a]));
    if (state?.incidents?.length) {
      return state.incidents.map((inc) => {
        const chain = (inc.alert_ids || []).map((id) => byId[id]).filter(Boolean);
        const latest = chain[chain.length - 1] || {};
        return { ...latest, ...inc, chain };
      });
    }
    return alerts.map((alert) => ({ ...alert, chain: [alert] }));
  }, [state]);

  async function run(path) {
    setBusy(true);
    try {
      await api(path, { method: "POST" });
      setSelectedFrame(null);
      setPlaying(false);
      setPlayIndex(null);
      await refresh();
    } finally {
      setBusy(false);
    }
  }

  async function ask(text) {
    const q = text || question;
    if (!q.trim()) return;
    setAsking(true);
    try {
      const ans = await api("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
      });
      setChat((prev) => [...prev, ans]);
      setQuestion("");
      setTab("ask");
      if (ans.mode) setHealth((prev) => ({ ...prev, mode: ans.mode }));
    } finally {
      setAsking(false);
    }
  }

  async function sendInject(e) {
    e.preventDefault();
    const res = await api("/api/inject", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(inject),
    });
    setSelectedFrame(res.frame.frame_id);
    setPlaying(false);
    setPlayIndex(null);
    await refresh(res.frame.ts);
  }

  async function inspectFile(file, caption) {
    const body = new FormData();
    body.append("file", file);
    if (caption) body.append("caption", caption);
    const res = await fetch("/api/analyze-image", { method: "POST", body });
    const payload = await res.json();
    setInspect(payload);
    if (payload.mode) setHealth((prev) => ({ ...prev, mode: payload.mode }));
  }

  async function inspectSample(sample) {
    const blob = await fetch(sample.file).then((r) => r.blob());
    const file = new File([blob], sample.file.split("/").pop(), { type: "image/png" });
    await inspectFile(file, sample.caption);
  }

  function selectZone(id) {
    setZoneFilter(id);
    setTab("frames");
  }

  function selectFrame(frameId) {
    const idx = frames.findIndex((frame) => frame.frame_id === frameId);
    if (idx >= 0) setPlayIndex(idx);
    setSelectedFrame(frameId);
    setPlaying(false);
    setTab("frames");
  }

  function stepPlay(delta) {
    if (!frames.length) return;
    setPlaying(false);
    setPlayIndex((idx) => {
      const currentIdx = idx ?? frames.length - 1;
      return Math.min(frames.length - 1, Math.max(0, currentIdx + delta));
    });
  }

  function togglePlay() {
    if (!frames.length) return;
    if (playing) {
      setPlaying(false);
      return;
    }
    setPlayIndex((idx) => (idx == null || idx >= frames.length - 1 ? 0 : idx));
    setPlaying(true);
  }

  const coverageById = Object.fromEntries(coverage.map((z) => [z.zone_id, z]));
  const [droneX, droneY] = dronePos;
  const visibleIncidents = incidents.filter((incident) => {
    const startTs = incident.chain?.[0]?.ts_event_start || incident.ts_event_start;
    return !focus?.ts || !startTs || startTs <= focus.ts;
  });
  const summary = state?.summary?.summary;
  const liveMode = health.mode;
  const blindCount = coverage.filter((z) => coverageTone(z, currentTs) === "blind").length;
  const openVisits = (state?.visits || []).filter((v) => v.status === "open").length;
  const battery = tel?.battery_pct;
  const batteryTone = battery == null ? "#8ea0b3" : battery <= 20 ? "#ff5d6c" : battery <= 40 ? "#f0b429" : "#3ee0a0";
  const path = [];
  for (const frame of frames.slice(0, playhead + 1)) {
    const pt = zoneCenter(frame.zone_id);
    if (!path.length || path[path.length - 1][0] !== pt[0] || path[path.length - 1][1] !== pt[1]) path.push(pt);
  }
  const featuredLog = logs.find((log) => log.text?.includes("Blue Ford F150 spotted at garage")) || logs[logs.length - 1];

  return (
    <div className="ops">
      <header className="cmdbar">
        <div className="brand">
          <div className="mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" width="28" height="28">
              <circle cx="16" cy="16" r="3.2" fill="#3ec8ff" />
              <path d="M16 5.5v6M16 20.5v6M5.5 16h6M20.5 16h6" stroke="#3ec8ff" strokeWidth="1.6" />
              <circle cx="16" cy="5.5" r="2.3" fill="none" stroke="#d7f6ff" />
              <circle cx="16" cy="26.5" r="2.3" fill="none" stroke="#d7f6ff" />
              <circle cx="5.5" cy="16" r="2.3" fill="none" stroke="#d7f6ff" />
              <circle cx="26.5" cy="16" r="2.3" fill="none" stroke="#d7f6ff" />
            </svg>
          </div>
          <div>
            <div className="kicker">DAYBOOK · SITE INTELLIGENCE CONSOLE</div>
            <h1 className="site-name">RIVET YARD</h1>
            <div className="meta">19 DEC 2026 · IST · DRONE_01 PINNED · DOCK_01 · BVLOS REPLAY</div>
          </div>
        </div>
        <div className="cmd-actions">
          <button disabled={busy || !frames.length} onClick={togglePlay} className="btn btn-primary">{playing ? "Pause Replay" : "Play Replay"}</button>
          <button disabled={busy} onClick={() => run("/api/run-day")} className="btn">Run Full Day</button>
          <button disabled={busy} onClick={() => run("/api/step")} className="btn">Step Frame</button>
          <button disabled={busy} onClick={() => run("/api/reset")} className="btn">Reset</button>
          <div className={`link-pill ${liveMode === "live_ai" ? "link-live" : "link-fallback"}`}>
            <span className={liveMode === "live_ai" ? "pulse-dot" : "status-dot"} style={liveMode === "live_ai" ? undefined : { background: "#f0b429" }} />
            {liveMode === "live_ai" ? "LIVE AI LINK" : "FALLBACK CORE"}
          </div>
        </div>
      </header>

      <div className="stat-row">
        <Stat label="SITE CLOCK" value={hhmm(focus?.ts)} />
        <Stat label="AIRFRAME" value={(tel?.flight_state || "standby").toUpperCase()} />
        <Stat label="BATTERY" value={battery != null ? `${battery}%` : "—"} />
        <Stat label="REPLAY" value={frames.length ? `${String(playhead + 1).padStart(2, "0")}/${String(frames.length).padStart(2, "0")}` : "00/00"} />
        <Stat label="INCIDENTS" value={String(visibleIncidents.length).padStart(2, "0")} />
        <Stat label="BLIND ZONES" value={String(blindCount).padStart(2, "0")} />
      </div>

      {summary && (
        <section className="panel brief">
          <div className="map-head">
            <div className="panel-title">Daybook brief</div>
            <div className="mono">UNOBSERVED ≠ CLEAR · OPEN VISITS {String(openVisits).padStart(2, "0")}</div>
          </div>
          <p>{summary}</p>
        </section>
      )}

      <section className="workspace">
        <aside className="panel rail">
          <div className="panel-title">Fleet rail</div>
          <div className="device pinned">
            <div className="device-head">
              <div>
                <div className="mono">PINNED AIRCRAFT</div>
                <div className="device-name">DRONE_01</div>
              </div>
              <div className="mono" style={{ color: tel?.looking_at_zone ? "#3ee0a0" : "#8ea0b3" }}>
                <i className="status-dot" style={{ background: tel?.looking_at_zone ? "#3ee0a0" : "#7aa2ff" }} />
                {tel?.looking_at_zone ? "ON STATION" : "DOCKED"}
              </div>
            </div>
            <div className="batt-wrap">
              <div className="batt-ring" style={{ "--p": battery || 0, "--ring": batteryTone }}>
                <strong>{battery != null ? `${battery}%` : "—"}</strong>
              </div>
              <div>
                <div className="mono">BATTERY / LINK</div>
                <div>{(tel?.flight_state || "standby").toUpperCase()}</div>
                <div className="mono">GPS {tel?.gps_ok ? "LOCK" : "NO LOCK"}</div>
              </div>
            </div>
            <div className="kv">
              <div><span>ZONE</span><b>{(ZONE_NAME[tel?.zone_id] || tel?.zone_id || "DOCK").toUpperCase()}</b></div>
              <div><span>ALT</span><b>{tel ? `${tel.alt_m} M` : "—"}</b></div>
              <div><span>HDG</span><b>{tel ? `${tel.heading_deg}°` : "—"}</b></div>
              <div><span>TIME</span><b>{hhmm(tel?.ts || current?.ts)}</b></div>
            </div>
          </div>
          <div className="device">
            <div className="device-head">
              <div>
                <div className="mono">HOME DOCK</div>
                <div className="device-name">DOCK_01</div>
              </div>
              <div className="mono" style={{ color: "#7aa2ff" }}>
                <i className="status-dot" style={{ background: "#7aa2ff" }} />
                READY
              </div>
            </div>
            <p className="mono" style={{ margin: "10px 0 0" }}>Docked heartbeats do not count as zone coverage.</p>
          </div>
          <div className="honesty">
            <div className="panel-title">Coverage honesty</div>
            {coverage.map((zone) => {
              const toneKey = coverageTone(zone, currentTs);
              return (
                <button key={zone.zone_id} onClick={() => selectZone(zone.zone_id)}>
                  <span>
                    {ZONE_NAME[zone.zone_id] || zone.zone_id}
                    <div className="mono">{zone.last_observed_ts ? `LAST ${hhmm(zone.last_observed_ts)}` : "NEVER OBSERVED"}</div>
                  </span>
                  <span className="mono honesty-status" style={{ color: TONE[toneKey].stroke }}>{toneKey === "missed" ? "MISSED ABORT" : coverageLabel(zone, toneKey)}</span>
                </button>
              );
            })}
          </div>
        </aside>

        <section className="panel map-panel">
          <div className="map-head">
            <div>
              <div className="panel-title">Rivet Yard site map</div>
              <div className="mono">Replay moves the airframe. Click a zone to filter the flight recorder.</div>
            </div>
            <div className="legend">
              {Object.entries(TONE).map(([k, v]) => (
                <span key={k}><i style={{ background: v.stroke }} />{v.label}</span>
              ))}
            </div>
          </div>
          <div className="map-stage">
            <svg viewBox="0 0 720 430" role="img" aria-label="Rivet Yard coverage map">
              <defs>
                <pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
                  <line x1="0" y1="0" x2="0" y2="8" stroke="#ff5d6c" strokeOpacity="0.28" />
                </pattern>
                <pattern id="roof" width="10" height="10" patternUnits="userSpaceOnUse">
                  <path d="M0 10 L10 0" stroke="#1d3344" strokeWidth="1" />
                </pattern>
                <linearGradient id="asphalt" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#101a24" />
                  <stop offset="100%" stopColor="#0a1218" />
                </linearGradient>
              </defs>
              <rect width="720" height="430" fill="url(#asphalt)" />
              <rect x="18" y="12" width="684" height="406" fill="none" stroke="#2a4154" strokeDasharray="5 6" />
              <path d="M118 296 C170 296, 200 296, 248 296" stroke="#243646" strokeWidth="14" fill="none" />
              <path d="M336 220 L336 248" stroke="#243646" strokeWidth="12" fill="none" />
              <rect x="456" y="96" width="220" height="128" fill="#13202b" stroke="#31485c" />
              <rect x="456" y="96" width="220" height="128" fill="url(#roof)" opacity="0.55" />
              <rect x="258" y="112" width="156" height="98" fill="#14222e" stroke="#31485c" />
              <rect x="48" y="112" width="164" height="98" fill="#14222e" stroke="#31485c" />
              <rect x="78" y="168" width="48" height="28" fill="#0c161e" stroke="#3a5368" />
              <rect x="108" y="268" width="54" height="36" rx="2" fill="#10202a" stroke="#7aa2ff" />
              <text x="135" y="290" textAnchor="middle" fill="#7aa2ff" fontSize="12" fontFamily="Barlow Condensed, sans-serif">H</text>
              {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
                <rect key={`n${i}`} x={48 + i * 80} y="18" width="6" height="10" fill="#355066" />
              ))}
              {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
                <rect key={`s${i}`} x={48 + i * 80} y="402" width="6" height="10" fill="#355066" />
              ))}
              {path.length > 1 && (
                <polyline
                  points={path.map((p) => p.join(",")).join(" ")}
                  fill="none"
                  stroke="#3ec8ff"
                  strokeOpacity="0.55"
                  strokeWidth="1.6"
                  strokeDasharray="4 5"
                />
              )}
              {Object.entries(ZONE_LAYOUT).map(([id, box]) => {
                const zone = coverageById[id];
                const toneKey = coverageTone(zone, currentTs);
                const tone = TONE[toneKey];
                return (
                  <g
                    key={id}
                    role="button"
                    tabIndex={0}
                    aria-label={`Filter frames for ${ZONE_NAME[id]}`}
                    onClick={() => selectZone(id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        selectZone(id);
                      }
                    }}
                    className="cursor-pointer"
                  >
                    <rect
                      x={box.x}
                      y={box.y}
                      width={box.w}
                      height={box.h}
                      fill={tone.fill}
                      stroke={zoneFilter === id ? "#e7eef6" : tone.stroke}
                      strokeWidth={zoneFilter === id ? 2.4 : 1.4}
                    />
                    {toneKey === "blind" && <rect x={box.x} y={box.y} width={box.w} height={box.h} fill="url(#hatch)" />}
                    <text x={box.x + 8} y={box.y + 16} fill="#e7eef6" fontSize="12" fontFamily="Barlow Condensed, sans-serif" letterSpacing="1.2">
                      {box.label}
                    </text>
                    <text x={box.x + 8} y={box.y + 30} fill="#b7c6d4" fontSize="10" fontFamily="IBM Plex Mono, monospace">
                      {coverageMapLabel(zone, toneKey)}
                    </text>
                  </g>
                );
              })}
              <g transform={`translate(${droneX} ${droneY}) rotate(${droneHeading})`}>
                <path d="M8 0 L46 -18 A50 50 0 0 1 46 18 Z" fill="rgba(62, 200, 255, 0.14)" stroke="rgba(62, 200, 255, 0.28)" />
              </g>
              <g transform={`translate(${droneX} ${droneY})`}>
                <circle className="drone-pulse" r="16" fill="none" stroke="#3ec8ff" />
                <circle r="3" fill="#3ec8ff" />
                <g className={tel?.looking_at_zone || playing ? "rotor-spin" : ""}>
                  <path d="M0 -9 V9 M-9 0 H9" stroke="#d7f6ff" strokeWidth="1.4" />
                  <circle cx="0" cy="-9" r="2.2" fill="none" stroke="#e7eef6" />
                  <circle cx="0" cy="9" r="2.2" fill="none" stroke="#e7eef6" />
                  <circle cx="-9" cy="0" r="2.2" fill="none" stroke="#e7eef6" />
                  <circle cx="9" cy="0" r="2.2" fill="none" stroke="#e7eef6" />
                </g>
              </g>
              <text x="688" y="28" fill="#3ec8ff" fontSize="11" fontFamily="IBM Plex Mono, monospace">N</text>
            </svg>
          </div>
          <div className="hud-row">
            <Hud label="TIME" value={hhmm(focus?.ts)} />
            <Hud label="ZONE" value={(ZONE_NAME[focus?.zone_id] || focus?.zone_id || "DOCK").toUpperCase()} />
            <Hud label="ALT" value={tel ? `${tel.alt_m} M` : "—"} />
            <Hud label="BATTERY" value={battery != null ? `${battery}%` : "—"} accent={batteryTone} />
            <Hud label="STATE" value={(tel?.flight_state || "—").toUpperCase()} />
          </div>
          <div className="batt-bar">
            <div style={{ width: `${battery || 0}%`, height: "100%", background: batteryTone }} />
          </div>
        </section>

        <aside className="panel alarms">
          <div className="alarm-head">
            <div className="panel-title">Alarm queue</div>
            <div className="mono">{visibleIncidents.length} INCIDENTS</div>
          </div>
          {visibleIncidents.length === 0 && <div className="empty">No incidents on the current replay.</div>}
          {visibleIncidents.map((incident) => {
            const latest = incident.chain?.[incident.chain.length - 1] || incident;
            const sev = severityOf(latest.rule_id === "low_battery" ? latest : { ...latest, severity: incident.severity });
            const frame = (latest.evidence_frame_ids || [])[0];
            const sevClass = sev === "CRITICAL" ? "sev-critical" : sev === "HIGH" ? "sev-high" : "sev-medium";
            return (
              <article key={incident.incident_id} className={`alarm ${sevClass} ${selectedFrame && latest.evidence_frame_ids?.includes(selectedFrame) ? "selected" : ""}`}>
                <button
                  className="w-full text-left"
                  style={{ background: "transparent", border: 0, color: "inherit", padding: 0, cursor: "pointer" }}
                  onClick={() => {
                    setOpenIncident(openIncident === incident.incident_id ? null : incident.incident_id);
                    if (frame) selectFrame(frame);
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <span className="mono" style={{ color: sev === "CRITICAL" ? "#ff5d6c" : sev === "HIGH" ? "#f0b429" : "#d6c27a" }}>
                      {sev}{incident.chain?.length > 1 ? " · ESCALATED" : ""}
                    </span>
                    <span className="mono">{hhmm(latest.ts_event_start)}</span>
                  </div>
                  <div style={{ marginTop: 4, fontWeight: 600 }}>{incident.title || latest.title}</div>
                  <p style={{ margin: "6px 0 0", color: "#b7c6d4", fontSize: 14 }}>{latest.recommendation || "Review cited frames before acting."}</p>
                </button>
                {openIncident === incident.incident_id && (
                  <div className="trace">
                    {(incident.chain || []).map((step) => (
                      <div key={step.alert_id}>{step.alert_id} · {step.rule_id} · {step.severity}</div>
                    ))}
                    <div>decided_by: {latest.decided_by}</div>
                    <div>rule_id: {latest.rule_id}</div>
                    <div>incident_id: {incident.incident_id}</div>
                    <div>escalated_from: {latest.escalated_from || "null"}</div>
                    <div>evidence: {(latest.evidence_frame_ids || []).join(", ")}</div>
                    <div>drone action: hold feed on {latest.zone_id || incident.zone_id || "dock"} · operator remains in command</div>
                  </div>
                )}
              </article>
            );
          })}
        </aside>
      </section>

      <section className="stage-bottom">
        <div className="panel" style={{ padding: 14 }}>
          <div className="feed-head">
            <div className="panel-title">Reconstructed FPV · {ZONE_NAME[focus?.zone_id] || "Standby"}</div>
            <div className={`mono ${playing ? "rec" : ""}`}>{playing ? "REC REPLAY" : focus ? "HOLD" : "NO FEED"}</div>
          </div>
          <div className="camera">
            <LiveFeed frame={focus} telemetry={focusTel} playing={playing} />
            <div className="cam-cross" />
            <div className="cam-osd" style={{ top: 12, left: 12 }}>DRONE_01 · {focus?.frame_id || "----"}</div>
            <div className="cam-osd" style={{ top: 12, right: 12 }}>{hhmm(focus?.ts)} IST</div>
            <div className="cam-osd" style={{ top: 32, left: 12 }}>ALT {focusTel ? `${focusTel.alt_m}M` : "—"} · BAT {focusTel?.battery_pct != null ? `${focusTel.battery_pct}%` : "—"} · {(focusTel?.flight_state || "standby").toUpperCase()}</div>
            <div className="cam-osd" style={{ top: 52, left: 12 }}>HDG {Math.round(droneHeading)}° · {focusTel?.looking_at_zone ? "ON STATION" : "NO COVERAGE CREDIT"}</div>
            <div className="cam-caption">
              <div className="mono">{focus?.zone_mismatch ? "ZONE MISMATCH · TELEMETRY WINS" : focus?.delta_skipped ? "DELTA SKIP · STATIC SCENE" : "RECONSTRUCTED FROM CAPTION + TELEMETRY"}</div>
              <div style={{ marginTop: 4 }}>{focus?.caption_raw || "No frame on the current replay. Run the day or step a frame."}</div>
            </div>
          </div>
          <div className="transport">
            <button className="btn" disabled={!frames.length} onClick={() => stepPlay(-1)}>Prev</button>
            <button className="btn btn-primary" disabled={!frames.length} onClick={togglePlay}>{playing ? "Pause" : "Play"}</button>
            <button className="btn" disabled={!frames.length} onClick={() => stepPlay(1)}>Next</button>
            <input
              className="scrubber"
              type="range"
              min="0"
              max={Math.max(frames.length - 1, 0)}
              value={frames.length ? playhead : 0}
              onChange={(e) => {
                setPlaying(false);
                setPlayIndex(Number(e.target.value));
              }}
              aria-label="Replay scrubber"
            />
            {[1, 4, 8].map((value) => (
              <button key={value} className={`btn ${speed === value ? "btn-primary" : ""}`} onClick={() => setSpeed(value)}>{value}x</button>
            ))}
          </div>
          <div className="filmstrip">
            {frames.slice(Math.max(0, playhead - 4), playhead + 5).map((frame) => (
              <button
                key={frame.frame_id}
                className={`film ${frame.frame_id === focus?.frame_id ? "film-active" : ""}`}
                onClick={() => selectFrame(frame.frame_id)}
              >
                <span>{hhmm(frame.ts)}</span>
                <b>{ZONE_NAME[frame.zone_id] || frame.zone_id}</b>
              </button>
            ))}
          </div>
          <p className="mono" style={{ margin: "8px 0 0" }}>Space plays or pauses. Arrow keys step frames. The feed is reconstructed from the day captions and telemetry.</p>
        </div>

        <div className="panel timeline-panel">
          <div className="feed-head">
            <div className="panel-title">24h coverage timeline</div>
            <div className="mono">SOUTH FENCE NEVER OBSERVED</div>
          </div>
          <div className="timeline" aria-label="Day timeline">
            <div className="after-hours" style={{ left: 0, width: "25%" }} />
            <div className="after-hours" style={{ left: "91.66%", width: "8.34%" }} />
            {frames.map((frame) => (
              <button
                key={frame.frame_id}
                className="tick"
                title={`${frame.frame_id} ${hhmm(frame.ts)}`}
                style={{ left: `${(minutesOf(frame.ts) / 1440) * 100}%`, background: frame.zone_id === "dock" ? "#7aa2ff" : "#3ec8ff", border: 0, padding: 0, cursor: "pointer" }}
                onClick={() => selectFrame(frame.frame_id)}
              />
            ))}
            {incidents.map((incident) => {
              const latest = incident.chain?.[incident.chain.length - 1] || incident;
              const sev = severityOf(latest.rule_id === "low_battery" ? latest : { ...latest, severity: incident.severity });
              return (
                <button
                  key={incident.incident_id}
                  className="alert-mark"
                  title={incident.title}
                  style={{ left: `${(minutesOf(latest.ts_event_start) / 1440) * 100}%`, background: sev === "CRITICAL" ? "#ff5d6c" : "#f0b429" }}
                  onClick={() => {
                    setOpenIncident(incident.incident_id);
                    if (latest.evidence_frame_ids?.[0]) selectFrame(latest.evidence_frame_ids[0]);
                  }}
                />
              );
            })}
            <div className="playhead" style={{ left: `${(minutesOf(focus?.ts || currentTs) / 1440) * 100}%` }} />
            <div className="south-gap" title="South fence unobserved all day" />
          </div>
          <div className="hours">
            <span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span>
          </div>
          <p className="mono" style={{ margin: "10px 0 0" }}>
            After-hours bands at both ends. Blue ticks are dock events. Cyan ticks are patrol looks. The hatched bar is the unobserved south fence.
          </p>
        </div>
      </section>

      <section className="workspace-tabs">
        <div className="tabs">
          {[
            ["frames", "Flight Recorder"],
            ["daybook", "Entity Daybook"],
            ["ask", "Ask Daybook"],
            ["live", "Live Inject / Vision"],
            ["ablation", "Ablation & Scale"],
          ].map(([id, label]) => (
            <button key={id} onClick={() => setTab(id)} className={`tab ${tab === id ? "tab-active" : ""}`}>
              {label}
            </button>
          ))}
        </div>

        {tab === "frames" && (
          <div className="panel" style={{ padding: 14 }}>
            <div className="map-head">
              <div>
                <div className="panel-title">Flight recorder</div>
                <div className="mono">{featuredLog?.text || "Operator log appears after the first spotted entity."}</div>
              </div>
              {zoneFilter && (
                <button className="btn" onClick={() => setZoneFilter("")}>
                  Clear zone · {ZONE_NAME[zoneFilter] || zoneFilter}
                </button>
              )}
            </div>
            <div className="recorder-grid">
              <div>
                <div className="panel-title" style={{ marginBottom: 8 }}>Operator log</div>
                <div style={{ maxHeight: 420, overflow: "auto" }}>
                  {logs.length === 0 && <div className="empty">No operator log events yet.</div>}
                  {logs.map((log) => (
                    <button key={log.event_id} className="log-row" onClick={() => selectFrame(log.frame_id)}>
                      <div className="frame-meta">{hhmm(log.ts)} · {log.frame_id} · {log.zone_id}</div>
                      <div>{log.text}</div>
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <div className="filters">
                  <input value={start} onChange={(e) => setStart(e.target.value)} placeholder="start ISO" />
                  <input value={end} onChange={(e) => setEnd(e.target.value)} placeholder="end ISO" />
                  <input value={zoneFilter} onChange={(e) => setZoneFilter(e.target.value)} placeholder="zone" />
                  <input value={objectFilter} onChange={(e) => setObjectFilter(e.target.value)} placeholder="object, e.g. truck" />
                  <input value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="keyword" />
                </div>
                <div style={{ maxHeight: 420, overflow: "auto" }}>
                  {filtered.length === 0 && <div className="empty">No frames match this filter. An empty south-fence list means the zone was never observed.</div>}
                  {filtered.map((f) => (
                    <button key={f.frame_id} onClick={() => selectFrame(f.frame_id)} className={`frame ${focus?.frame_id === f.frame_id ? "selected" : ""}`}>
                      <div className="frame-meta" style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                        <span>{f.frame_id}</span>
                        <span>{hhmm(f.ts)}</span>
                        <span>{f.zone_id}</span>
                        {f.delta_skipped && <span style={{ color: "#f0b429" }}>DELTA SKIP</span>}
                        {f.zone_mismatch && <span style={{ color: "#ff5d6c" }}>ZONE MISMATCH</span>}
                      </div>
                      <div style={{ marginTop: 4 }}>{f.caption_raw}</div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {tab === "daybook" && (
          <div className="cards">
            {(state?.entities || []).map((entity) => {
              const visits = (state.visits || []).filter((v) => v.entity_id === entity.entity_id);
              const open = visits.some((v) => v.status === "open");
              return (
                <article key={entity.entity_id} className="panel entity">
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <div>
                      <div className="mono">{entity.entity_id} · {entity.object_class}</div>
                      <h3 className="site-name" style={{ fontSize: 28 }}>{entity.canonical_label}</h3>
                    </div>
                    <span className="mono" style={{ color: open ? "#f0b429" : "#3ee0a0", border: `1px solid ${open ? "#f0b429" : "#1f6b4d"}`, padding: "4px 8px", height: "fit-content" }}>
                      {open ? "OPEN" : "CLOSED"}
                    </span>
                  </div>
                  <p style={{ color: "#b7c6d4", margin: "8px 0" }}>{(entity.aliases_seen || []).filter((a) => a.length < 40).join(" → ")}</p>
                  <p>{visits.length} {visits.length === 1 ? "visit" : "visits"} · last seen {hhmm(entity.last_seen_ts)} · {ZONE_NAME[entity.last_zone] || entity.last_zone}</p>
                  {visits.map((v) => (
                    <div key={v.visit_id} style={{ marginTop: 8 }}>
                      <div className="mono">
                        VISIT {v.visit_index_today} · {v.status.toUpperCase()} · {hhmm(v.entry_ts)}–{v.exit_ts ? hhmm(v.exit_ts) : "OPEN"} · DWELL {Math.round(v.dwell_seconds || 0)}s
                      </div>
                      <div className="visit-bar">
                        <span style={{ left: `${(minutesOf(v.entry_ts) / 1440) * 100}%`, width: `${Math.max(1.2, ((minutesOf(v.exit_ts || v.last_seen_ts) - minutesOf(v.entry_ts)) / 1440) * 100)}%` }} />
                      </div>
                      {v.end_of_day_note && <div className="mono" style={{ marginTop: 4 }}>{v.end_of_day_note}</div>}
                    </div>
                  ))}
                </article>
              );
            })}
          </div>
        )}

        {tab === "ask" && (
          <div className="panel" style={{ padding: 14 }}>
            <div className="panel-title" style={{ marginBottom: 12 }}>Grounded Q&A</div>
            <div className="prompt-row">
              {PROMPTS.map((p) => (
                <button key={p} onClick={() => ask(p)} className="btn" style={{ textTransform: "none", letterSpacing: 0, fontFamily: "Outfit, sans-serif" }}>
                  {p}
                </button>
              ))}
            </div>
            <div className="ask-row">
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && ask()}
                placeholder="Ask a follow-up from the daybook"
              />
              <button onClick={() => ask()} disabled={asking} className="btn btn-primary">{asking ? "Querying" : "Ask"}</button>
            </div>
            <div>
              {chat.map((item, idx) => (
                <div key={idx} className="chat">
                  <div className="mono">{item.question}</div>
                  <p style={{ margin: "6px 0 0" }}>{item.answer}</p>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 8 }}>
                    {(item.citations || []).map((c) => (
                      <button key={c.frame_id} className="cite" onClick={() => selectFrame(c.frame_id)}>
                        [{c.frame_id} | {hhmm(c.ts)}]
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === "live" && (
          <div className="live-grid">
            <form onSubmit={sendInject} className="panel" style={{ padding: 14, display: "grid", gap: 10 }}>
              <div className="panel-title">Emergency inject</div>
              <textarea value={inject.caption} onChange={(e) => setInject({ ...inject, caption: e.target.value })} rows="3" />
              <select value={inject.zone_id} onChange={(e) => setInject({ ...inject, zone_id: e.target.value })}>
                {Object.keys(ZONE_LAYOUT).map((z) => (
                  <option key={z}>{z}</option>
                ))}
              </select>
              <input value={inject.ts} onChange={(e) => setInject({ ...inject, ts: e.target.value })} />
              <button className="btn btn-primary">Inject into live daybook</button>
              <p className="mono">Preset caption claims the loading bay; telemetry zone is south_fence, so the frame should store zone_mismatch.</p>
            </form>
            <div className="panel" style={{ padding: 14, display: "grid", gap: 10 }}>
              <div className="panel-title">Vision inspector</div>
              <div className="inspect-grid">
                {[
                  { file: "/samples/main-gate.png", caption: "person in dark clothing standing at the main gate", label: "Main gate" },
                  { file: "/samples/garage-apron.png", caption: "blue Ford F150 spotted at garage", label: "Garage apron" },
                ].map((sample) => (
                  <button key={sample.file} onClick={() => inspectSample(sample)} className="sample">
                    <img src={sample.file} alt={sample.label} />
                    <div>Sample: {sample.label}</div>
                  </button>
                ))}
              </div>
              <input type="file" accept="image/*" onChange={(e) => e.target.files?.[0] && inspectFile(e.target.files[0])} />
              {inspect && (
                <div className="chat">
                  <div className="mono">{inspect.mode}</div>
                  <p>{inspect.caption || inspect.detail}</p>
                  <div className="mono">objects: {(inspect.objects || []).join(", ") || "none"}</div>
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "ablation" && evalData && (
          <div className="panel" style={{ padding: 14, overflow: "auto" }}>
            <div className="panel-title" style={{ marginBottom: 12 }}>Baseline vs Daybook</div>
            <div className="score-row">
              <ScoreCard label="DAYBOOK PRECISION" value={evalData.daybook.alerts.precision} />
              <ScoreCard label="BASELINE PRECISION" value={evalData.baseline.alerts.precision} warn />
              <ScoreCard label="VLM CALLS AVOIDED" value={evalData.vlm_scalability.delta_gated.calls_avoided} />
            </div>
            <table>
              <thead className="mono">
                <tr>
                  <th>METRIC</th>
                  <th>DAYBOOK</th>
                  <th>BASELINE</th>
                </tr>
              </thead>
              <tbody>
                <Row label="Alert precision" a={evalData.daybook.alerts.precision} b={evalData.baseline.alerts.precision} />
                <Row label="Alert recall" a={evalData.daybook.alerts.recall} b={evalData.baseline.alerts.recall} />
                <Row label="TP / FP / FN" a={`${evalData.daybook.alerts.tp}/${evalData.daybook.alerts.fp}/${evalData.daybook.alerts.fn}`} b={`${evalData.baseline.alerts.tp}/${evalData.baseline.alerts.fp}/${evalData.baseline.alerts.fn}`} />
                <Row label="Daytime worker FP" a={String(evalData.daybook.daytime_worker_false_positive)} b={String(evalData.baseline.daytime_worker_false_positive)} />
                <Row label="Re-entry correct" a={String(evalData.daybook.reentry_correct)} b={String(evalData.baseline.reentry_correct)} />
                <Row label="Blind-spot honesty" a={String(evalData.daybook.blind_spot_honesty)} b={String(evalData.baseline.blind_spot_honesty)} />
                <Row label="Local seconds / day" a={evalData.local_wall_clock.daybook_seconds_one_day} b={evalData.local_wall_clock.baseline_seconds_one_day} />
              </tbody>
            </table>
            <div style={{ marginTop: 14, color: "#b7c6d4" }}>
              <p>{evalData.vlm_scalability.assumption}</p>
              <p>Naive 1 FPS: {evalData.vlm_scalability.naive_1fps.vlm_calls} calls, ~{evalData.vlm_scalability.naive_1fps.estimated_vlm_seconds}s VLM time.</p>
              <p>Delta-gated: {evalData.vlm_scalability.delta_gated.vlm_calls} calls, ~{evalData.vlm_scalability.delta_gated.estimated_vlm_seconds}s VLM time.</p>
              <p>{evalData.local_wall_clock.note}</p>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

function Stat({ label, value }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
    </div>
  );
}

function Hud({ label, value, accent }) {
  return (
    <div className="hud">
      <div className="hud-label">{label}</div>
      <div className="mono" style={accent ? { color: accent } : undefined}>{value}</div>
    </div>
  );
}

function ScoreCard({ label, value, warn }) {
  return (
    <div className="hud">
      <div className="hud-label">{label}</div>
      <strong style={{ color: warn ? "#f0b429" : "#3ee0a0" }}>{String(value)}</strong>
    </div>
  );
}

function Row({ label, a, b }) {
  return (
    <tr>
      <td>{label}</td>
      <td style={{ color: "#3ee0a0" }}>{String(a)}</td>
      <td>{String(b)}</td>
    </tr>
  );
}
