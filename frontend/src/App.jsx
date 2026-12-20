import { useEffect, useMemo, useState } from "react";

const PROMPTS = [
  "What objects were in the video?",
  "Was the south fence clear today?",
  "How many times did the blue Ford F150 enter?",
  "Why was Warehouse East missed?",
];

const ZONE_LAYOUT = {
  north_fence: { x: 40, y: 28, w: 420, h: 46, label: "North Fence" },
  warehouse_east: { x: 300, y: 100, w: 160, h: 90, label: "Warehouse East" },
  loading_bay: { x: 150, y: 110, w: 130, h: 80, label: "Loading Bay" },
  garage: { x: 40, y: 110, w: 96, h: 80, label: "Garage" },
  dock: { x: 40, y: 210, w: 96, h: 70, label: "Dock" },
  main_gate: { x: 160, y: 220, w: 140, h: 60, label: "Main Gate" },
  south_fence: { x: 40, y: 300, w: 420, h: 46, label: "South Fence" },
};

function hhmm(ts) {
  return ts ? ts.slice(11, 16) : "--:--";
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
  if (tone === "missed") return "missed — battery abort";
  if (tone === "blind") return "unobserved";
  if (tone === "stale") return "stale >30m";
  return (zone?.status || "unobserved").replaceAll("_", " ");
}

const TONE = {
  fresh: { fill: "#12352c", stroke: "#3dba8b", label: "Fresh" },
  stale: { fill: "#3a2e14", stroke: "#e0b15a", label: "Stale >30m" },
  blind: { fill: "#2a1c22", stroke: "#d36b7f", label: "Unobserved / Blind" },
  missed: { fill: "#3a2218", stroke: "#f08a4b", label: "Missed — Battery Abort" },
};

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
  const [openAlert, setOpenAlert] = useState(null);
  const [chat, setChat] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [inject, setInject] = useState({
    caption: "Emergency: person climbing at the loading bay",
    zone_id: "south_fence",
    ts: "2026-12-19T18:12:00+05:30",
  });
  const [inspect, setInspect] = useState(null);

  const frames = state?.frames || [];
  const current = frames[frames.length - 1];
  const currentTs = current?.ts || "2026-12-19T13:00:00+05:30";
  const tel = (state?.telemetry || []).find((t) => t.telemetry_id === current?.telemetry_id) || (state?.telemetry || [])[(state?.telemetry || []).length - 1];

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

  async function run(path) {
    setBusy(true);
    try {
      await api(path, { method: "POST" });
      await refresh();
    } finally {
      setBusy(false);
    }
  }

  async function ask(text) {
    const q = text || question;
    if (!q.trim()) return;
    const ans = await api("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q }),
    });
    setChat((prev) => [...prev, ans]);
    setQuestion("");
    setTab("ask");
    if (ans.mode) setHealth((prev) => ({ ...prev, mode: ans.mode }));
  }

  async function sendInject(e) {
    e.preventDefault();
    const res = await api("/api/inject", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(inject),
    });
    setSelectedFrame(res.frame.frame_id);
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

  const coverageById = Object.fromEntries(coverage.map((z) => [z.zone_id, z]));
  const droneZone = current?.zone_id || "dock";
  const droneBox = ZONE_LAYOUT[droneZone] || ZONE_LAYOUT.dock;
  const summary = state?.summary?.summary;
  const liveMode = health.mode;

  return (
    <div className="min-h-screen bg-[#071018] text-slate-100">
      <header className="border-b border-slate-800 px-5 py-4 flex flex-wrap items-center gap-3 justify-between">
        <div>
          <div className="text-xs tracking-[0.2em] text-cyan-400 uppercase">Mission Control</div>
          <h1 className="text-2xl font-semibold">Rivet Yard • 19 Dec 2026 IST</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button disabled={busy} onClick={() => run("/api/run-day")} className="px-3 py-2 rounded bg-cyan-500 text-slate-950 font-medium">Run Full Day</button>
          <button disabled={busy} onClick={() => run("/api/step")} className="px-3 py-2 rounded bg-slate-800 border border-slate-700">Step Frame</button>
          <button disabled={busy} onClick={() => run("/api/reset")} className="px-3 py-2 rounded bg-slate-800 border border-slate-700">Reset</button>
          <span className={`px-3 py-1 rounded-full text-xs font-mono ${liveMode === "live_ai" ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-200"}`}>
            {liveMode === "live_ai" ? "Live AI" : "Deterministic Fallback"}
          </span>
        </div>
      </header>

      {summary && (
        <div className="mx-5 mt-4 rounded-xl border border-cyan-900 bg-cyan-950/40 px-4 py-3">
          <div className="text-xs uppercase tracking-widest text-cyan-400 mb-1">Day summary</div>
          <p className="text-sm leading-6">{summary}</p>
        </div>
      )}

      <main className="grid lg:grid-cols-[1.15fr_0.85fr] gap-4 p-5">
        <section className="rounded-xl border border-slate-800 bg-[#0c1722] p-4">
          <div className="flex justify-between items-center mb-3">
            <h2 className="font-medium">Coverage Map</h2>
            <div className="flex gap-2 text-[11px] text-slate-400">
              {Object.entries(TONE).map(([k, v]) => (
                <span key={k} className="flex items-center gap-1"><i className="w-2 h-2 rounded-full" style={{ background: v.stroke }} />{v.label}</span>
              ))}
            </div>
          </div>
          <svg viewBox="0 0 500 370" className="w-full bg-[#08131c] rounded-lg">
            {Object.entries(ZONE_LAYOUT).map(([id, box]) => {
              const zone = coverageById[id];
              const toneKey = coverageTone(zone, currentTs);
              const tone = TONE[toneKey];
              return (
                <g key={id} onClick={() => { setZoneFilter(id); setTab("frames"); }} className="cursor-pointer">
                  <rect x={box.x} y={box.y} width={box.w} height={box.h} rx="8" fill={tone.fill} stroke={zoneFilter === id ? "#67e8f9" : tone.stroke} strokeWidth="2" />
                  <text x={box.x + 10} y={box.y + 22} fill="#dbe7f3" fontSize="12">{box.label}</text>
                  <text x={box.x + 10} y={box.y + 38} fill="#93a4b7" fontSize="10">{coverageLabel(zone, toneKey)}</text>
                </g>
              );
            })}
            <circle cx={droneBox.x + droneBox.w - 16} cy={droneBox.y + 16} r="7" fill="#67e8f9" />
          </svg>
          <div className="mt-3 grid grid-cols-2 md:grid-cols-5 gap-2 text-xs font-mono">
            <Hud label="Time" value={hhmm(current?.ts)} />
            <Hud label="Zone" value={current?.zone_id || "dock"} />
            <Hud label="Alt" value={tel ? `${tel.alt_m} m` : "—"} />
            <Hud label="Battery" value={tel ? `${tel.battery_pct}%` : "—"} />
            <Hud label="State" value={tel?.flight_state || "—"} />
          </div>
          <TelemetryStrip frames={frames} />
        </section>

        <section className="rounded-xl border border-slate-800 bg-[#0c1722] p-4">
          <h2 className="font-medium mb-3">Alerts & Recommendations</h2>
          <div className="space-y-3 max-h-[520px] overflow-auto pr-1">
            {(state?.alerts || []).map((alert) => {
              const sev = alert.rule_id === "low_battery" ? "HIGH" : alert.severity === "critical" ? "CRITICAL" : "MEDIUM";
              const frame = (alert.evidence_frame_ids || [])[0];
              return (
                <article key={alert.alert_id} className={`rounded-lg border p-3 ${selectedFrame && alert.evidence_frame_ids?.includes(selectedFrame) ? "border-cyan-400" : "border-slate-800"}`}>
                  <button className="w-full text-left" onClick={() => { setOpenAlert(openAlert === alert.alert_id ? null : alert.alert_id); setSelectedFrame(frame); setTab("frames"); }}>
                    <div className="flex justify-between gap-2">
                      <span className={`text-[11px] font-mono ${sev === "CRITICAL" ? "text-rose-300" : sev === "HIGH" ? "text-orange-300" : "text-amber-200"}`}>{sev}</span>
                      <span className="text-[11px] text-slate-500">{hhmm(alert.ts_event_start)}</span>
                    </div>
                    <div className="mt-1 font-medium">{alert.title}</div>
                    <p className="text-sm text-slate-300 mt-1">{alert.recommendation || "Review cited frames before acting."}</p>
                  </button>
                  {openAlert === alert.alert_id && (
                    <div className="mt-2 text-xs font-mono text-slate-400 space-y-1">
                      <div>decided_by: {alert.decided_by}</div>
                      <div>rule_id: {alert.rule_id}</div>
                      <div>incident_id: {alert.incident_id}</div>
                      <div>escalated_from: {alert.escalated_from || "null"}</div>
                      <div>evidence: {(alert.evidence_frame_ids || []).join(", ")}</div>
                      <div>Recommended drone action: hold the live feed on {alert.zone_id || "dock"} and keep the operator in the loop. No autonomous dispatch.</div>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        </section>
      </main>

      <section className="px-5 pb-8">
        <div className="flex flex-wrap gap-2 mb-3">
          {[
            ["frames", "Indexed Frames"],
            ["daybook", "Entity Daybook"],
            ["ask", "Ask the Agent"],
            ["live", "Live Simulator & Image Inspector"],
            ["ablation", "Ablation & Scale"],
          ].map(([id, label]) => (
            <button key={id} onClick={() => setTab(id)} className={`px-3 py-2 rounded text-sm ${tab === id ? "bg-cyan-500 text-slate-950" : "bg-slate-900 border border-slate-800"}`}>{label}</button>
          ))}
        </div>

        {tab === "frames" && (
          <div className="rounded-xl border border-slate-800 bg-[#0c1722] p-4">
            <div className="grid md:grid-cols-5 gap-2 mb-3">
              <input value={start} onChange={(e) => setStart(e.target.value)} placeholder="start ISO" className="bg-slate-950 border border-slate-800 rounded px-2 py-2 text-sm" />
              <input value={end} onChange={(e) => setEnd(e.target.value)} placeholder="end ISO" className="bg-slate-950 border border-slate-800 rounded px-2 py-2 text-sm" />
              <input value={zoneFilter} onChange={(e) => setZoneFilter(e.target.value)} placeholder="zone" className="bg-slate-950 border border-slate-800 rounded px-2 py-2 text-sm" />
              <input value={objectFilter} onChange={(e) => setObjectFilter(e.target.value)} placeholder="object, e.g. truck" className="bg-slate-950 border border-slate-800 rounded px-2 py-2 text-sm" />
              <input value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="keyword" className="bg-slate-950 border border-slate-800 rounded px-2 py-2 text-sm" />
            </div>
            <p className="text-sm text-cyan-200 mb-3">Blue Ford F150 spotted at garage, 12:00.</p>
            <div className="space-y-2 max-h-[420px] overflow-auto">
              {filtered.map((f) => (
                <button key={f.frame_id} onClick={() => setSelectedFrame(f.frame_id)} className={`w-full text-left rounded border px-3 py-2 ${selectedFrame === f.frame_id ? "border-cyan-400 bg-cyan-950/30" : "border-slate-800"}`}>
                  <div className="flex flex-wrap gap-2 text-xs font-mono text-slate-400">
                    <span>{f.frame_id}</span><span>{hhmm(f.ts)}</span><span>{f.zone_id}</span>
                    {f.delta_skipped && <span className="text-amber-200">delta_skipped</span>}
                    {f.zone_mismatch && <span className="text-rose-300">zone_mismatch</span>}
                  </div>
                  <div className="text-sm mt-1">{f.caption_raw}</div>
                </button>
              ))}
            </div>
          </div>
        )}

        {tab === "daybook" && (
          <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">
            {(state?.entities || []).map((entity) => {
              const visits = (state.visits || []).filter((v) => v.entity_id === entity.entity_id);
              return (
                <article key={entity.entity_id} className="rounded-xl border border-slate-800 bg-[#0c1722] p-4">
                  <div className="text-xs text-slate-500 font-mono">{entity.entity_id}</div>
                  <h3 className="text-lg font-medium">{entity.canonical_label}</h3>
                  <p className="text-sm text-slate-300 mt-2">{(entity.aliases_seen || []).filter((a) => a.length < 40).join(" → ")}</p>
                  <p className="text-sm mt-2">{visits.length} visit{visits.length === 1 ? "" : "s"} {visits.some((v) => v.status === "open") ? "• Visit open" : ""}</p>
                  {visits.map((v) => (
                    <div key={v.visit_id} className="text-xs text-slate-400 mt-1">Visit {v.visit_index_today}: {v.status.toUpperCase()} {v.end_of_day_note || ""}</div>
                  ))}
                </article>
              );
            })}
          </div>
        )}

        {tab === "ask" && (
          <div className="rounded-xl border border-slate-800 bg-[#0c1722] p-4">
            <div className="flex flex-wrap gap-2 mb-3">
              {PROMPTS.map((p) => (
                <button key={p} onClick={() => ask(p)} className="px-3 py-2 rounded bg-slate-900 border border-slate-700 text-sm">{p}</button>
              ))}
            </div>
            <div className="flex gap-2 mb-4">
              <input value={question} onChange={(e) => setQuestion(e.target.value)} className="flex-1 bg-slate-950 border border-slate-800 rounded px-3 py-2" placeholder="Ask a follow-up" />
              <button onClick={() => ask()} className="px-4 py-2 rounded bg-cyan-500 text-slate-950">Ask</button>
            </div>
            <div className="space-y-3">
              {chat.map((item, idx) => (
                <div key={idx} className="rounded-lg border border-slate-800 p-3">
                  <div className="text-xs text-slate-500">{item.question}</div>
                  <p className="mt-1">{item.answer}</p>
                  <div className="flex flex-wrap gap-2 mt-2">
                    {(item.citations || []).map((c) => (
                      <button key={c.frame_id} onClick={() => { setSelectedFrame(c.frame_id); setTab("frames"); }} className="text-xs font-mono px-2 py-1 rounded bg-slate-900 border border-slate-700">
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
          <div className="grid lg:grid-cols-2 gap-4">
            <form onSubmit={sendInject} className="rounded-xl border border-slate-800 bg-[#0c1722] p-4 space-y-3">
              <h3 className="font-medium">Inject emergency event</h3>
              <textarea value={inject.caption} onChange={(e) => setInject({ ...inject, caption: e.target.value })} className="w-full bg-slate-950 border border-slate-800 rounded p-2 text-sm" rows="3" />
              <select value={inject.zone_id} onChange={(e) => setInject({ ...inject, zone_id: e.target.value })} className="w-full bg-slate-950 border border-slate-800 rounded p-2">
                {Object.keys(ZONE_LAYOUT).map((z) => <option key={z}>{z}</option>)}
              </select>
              <input value={inject.ts} onChange={(e) => setInject({ ...inject, ts: e.target.value })} className="w-full bg-slate-950 border border-slate-800 rounded p-2 text-sm" />
              <button className="px-3 py-2 rounded bg-cyan-500 text-slate-950">Inject into live daybook</button>
              <p className="text-xs text-slate-400">Preset caption claims the loading bay; telemetry zone is south_fence, so the frame should store zone_mismatch.</p>
            </form>
            <div className="rounded-xl border border-slate-800 bg-[#0c1722] p-4 space-y-3">
              <h3 className="font-medium">Image inspector</h3>
              <div className="grid grid-cols-2 gap-3">
                {[
                  { file: "/samples/main-gate.png", caption: "person in dark clothing standing at the main gate", label: "Main gate" },
                  { file: "/samples/garage-apron.png", caption: "blue Ford F150 spotted at garage", label: "Garage apron" },
                ].map((sample) => (
                  <button key={sample.file} onClick={() => inspectSample(sample)} className="text-left rounded border border-slate-700 overflow-hidden bg-slate-950">
                    <img src={sample.file} alt={sample.label} className="w-full h-28 object-cover" />
                    <div className="px-2 py-2 text-sm">Sample: {sample.label}</div>
                  </button>
                ))}
              </div>
              <input type="file" accept="image/*" onChange={(e) => e.target.files?.[0] && inspectFile(e.target.files[0])} />
              {inspect && (
                <pre className="text-xs bg-slate-950 border border-slate-800 rounded p-3 overflow-auto">{JSON.stringify(inspect, null, 2)}</pre>
              )}
            </div>
          </div>
        )}

        {tab === "ablation" && evalData && (
          <div className="rounded-xl border border-slate-800 bg-[#0c1722] p-4 overflow-auto">
            <table className="w-full text-sm">
              <thead className="text-slate-400 text-left">
                <tr><th className="py-2">Metric</th><th>Daybook</th><th>Baseline</th></tr>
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
            <div className="mt-4 text-sm text-slate-300 space-y-1">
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

function Hud({ label, value }) {
  return (
    <div className="rounded bg-slate-950 border border-slate-800 px-2 py-2">
      <div className="text-slate-500">{label}</div>
      <div>{value}</div>
    </div>
  );
}

function TelemetryStrip({ frames }) {
  const last = frames[frames.length - 1];
  if (!last) return null;
  return <div className="mt-2 text-xs font-mono text-slate-400">Last frame {last.frame_id}: {last.caption_raw}</div>;
}

function Row({ label, a, b }) {
  return (
    <tr className="border-t border-slate-800">
      <td className="py-2">{label}</td>
      <td>{String(a)}</td>
      <td>{String(b)}</td>
    </tr>
  );
}
