import { useEffect, useRef } from "react";

function hourOf(ts) {
  return ts ? Number(ts.slice(11, 13)) + Number(ts.slice(14, 16) || 0) / 60 : 12;
}

function hash(n) {
  const x = Math.sin(n * 127.1) * 43758.5453;
  return x - Math.floor(x);
}

function parseScene(frame) {
  const text = (frame?.caption_raw || "").toLowerCase();
  const objects = frame?.indexed_objects || [];
  const observations = frame?.observations || [];
  const personObs = observations.filter((obs) => obs.object_class === "person");
  const vehicleObs = observations.filter((obs) => ["vehicle", "truck", "van", "pickup"].includes(obs.object_class) || obs.subclass);
  return {
    text,
    person: objects.includes("person") || /person|worker/.test(text),
    twoPeople: /two workers/.test(text),
    hiVis: /hi-vis/.test(text),
    lookingFence: /looking along the fence/.test(text),
    walking: /walking|unloading/.test(text) || personObs.some((obs) => /walk|unload/.test(obs.action || "")),
    vehicle: objects.some((item) => ["vehicle", "truck", "pickup", "van", "f150"].includes(item)) || /pickup|f150|f-150|van|truck|ford/.test(text),
    van: objects.includes("van") || text.includes("van"),
    red: objects.includes("red") || text.includes("red"),
    moving: /entering|leaving|driving|parking/.test(text),
    leaving: /leaving/.test(text),
    parked: /parked|still parked|spotted/.test(text),
    empty: /empty|no activity|no people|clear|quiet|gone|closed|no vehicles|no traffic/.test(text),
    dockedNight: /no camera coverage/.test(text),
    personObs,
    vehicleObs,
  };
}

function skyColors(hour, night) {
  if (night && (hour < 5.5 || hour >= 20)) return ["#05080d", "#0b1520", "#10180f"];
  if (hour < 7.5) return ["#1a2740", "#c47a4a", "#6d7a58"];
  if (hour >= 17.2) return ["#2a3348", "#d08a4a", "#5d684c"];
  return ["#6f9fbe", "#c9d6c8", "#6a7a55"];
}

function drawStars(ctx, w, horizon) {
  ctx.fillStyle = "rgba(220, 236, 255, 0.75)";
  for (let i = 0; i < 42; i += 1) {
    const x = hash(i + 2) * w;
    const y = hash(i + 19) * (horizon - 8);
    const r = hash(i + 7) > 0.82 ? 1.4 : 0.7;
    ctx.globalAlpha = 0.35 + hash(i + 3) * 0.65;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.globalAlpha = 1;
}

function drawClouds(ctx, w, horizon, t, night) {
  if (night) return;
  ctx.fillStyle = "rgba(255,255,255,0.16)";
  for (let i = 0; i < 4; i += 1) {
    const x = ((hash(i + 11) * w) + t * (8 + i * 3)) % (w + 80) - 40;
    const y = 28 + hash(i + 21) * (horizon * 0.35);
    ctx.beginPath();
    ctx.ellipse(x, y, 46 + i * 8, 12, 0, 0, Math.PI * 2);
    ctx.ellipse(x + 28, y + 2, 30, 10, 0, 0, Math.PI * 2);
    ctx.fill();
  }
}

function drawGround(ctx, w, h, horizon, scroll, night, flying) {
  const ground = ctx.createLinearGradient(0, horizon, 0, h);
  if (night) {
    ground.addColorStop(0, "#1a2418");
    ground.addColorStop(1, "#0b120c");
  } else {
    ground.addColorStop(0, "#6b7a52");
    ground.addColorStop(1, "#3e4a34");
  }
  ctx.fillStyle = ground;
  ctx.fillRect(-30, horizon, w + 60, h);

  ctx.strokeStyle = night ? "rgba(120, 160, 140, 0.12)" : "rgba(230, 236, 214, 0.16)";
  ctx.lineWidth = 1;
  for (let i = 0; i < 16; i += 1) {
    const y = horizon + ((i * 26 + scroll) % (h - horizon + 26));
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }
  for (let i = -10; i <= 10; i += 1) {
    ctx.beginPath();
    ctx.moveTo(w / 2 + i * 16, horizon);
    ctx.lineTo(w / 2 + i * 110, h);
    ctx.stroke();
  }

  if (flying) {
    ctx.fillStyle = night ? "rgba(180,200,210,0.08)" : "rgba(255,255,255,0.08)";
    for (let i = 0; i < 18; i += 1) {
      const x = (hash(i + 40) * w + scroll * 6) % w;
      const y = horizon + ((hash(i + 70) * (h - horizon) + scroll * 3) % (h - horizon));
      ctx.fillRect(x, y, 18, 1);
    }
  }
}

function lamp(ctx, x, y, night) {
  ctx.fillStyle = night ? "#8aa0b0" : "#6a756c";
  ctx.fillRect(x, y - 54, 4, 54);
  ctx.fillStyle = night ? "#f0d48a" : "#c5c0a8";
  ctx.beginPath();
  ctx.arc(x + 2, y - 56, 4, 0, Math.PI * 2);
  ctx.fill();
  if (night) {
    const glow = ctx.createRadialGradient(x + 2, y - 56, 2, x + 2, y - 20, 48);
    glow.addColorStop(0, "rgba(240, 212, 138, 0.28)");
    glow.addColorStop(1, "rgba(240, 212, 138, 0)");
    ctx.fillStyle = glow;
    ctx.fillRect(x - 46, y - 90, 96, 90);
  }
}

function drawPerson(ctx, x, y, scale, hiVis, gait, lookSide) {
  const swing = Math.sin(gait) * 5 * scale;
  ctx.fillStyle = "rgba(0,0,0,0.28)";
  ctx.beginPath();
  ctx.ellipse(x, y + 30 * scale, 14 * scale, 4.5 * scale, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.strokeStyle = hiVis ? "#d6e35a" : "#1c2430";
  ctx.lineWidth = 3.2 * scale;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(x - 3 * scale, y + 10 * scale);
  ctx.lineTo(x - 5 * scale - swing, y + 28 * scale);
  ctx.moveTo(x + 3 * scale, y + 10 * scale);
  ctx.lineTo(x + 5 * scale + swing, y + 28 * scale);
  ctx.stroke();

  ctx.fillStyle = hiVis ? "#d7e35c" : "#243040";
  ctx.fillRect(x - 8 * scale, y - 8 * scale, 16 * scale, 20 * scale);
  if (hiVis) {
    ctx.fillStyle = "#f4f7d0";
    ctx.fillRect(x - 8 * scale, y - 2 * scale, 16 * scale, 3 * scale);
  }
  ctx.strokeStyle = hiVis ? "#c9d44e" : "#2a3848";
  ctx.beginPath();
  ctx.moveTo(x - 8 * scale, y - 2 * scale);
  ctx.lineTo(x - 14 * scale, y + 8 * scale + swing * 0.3);
  ctx.moveTo(x + 8 * scale, y - 2 * scale);
  ctx.lineTo(x + 14 * scale, y + 8 * scale - swing * 0.3);
  ctx.stroke();

  ctx.fillStyle = hiVis ? "#e8d3b0" : "#c4a58a";
  ctx.beginPath();
  ctx.arc(x + (lookSide ? 2 * scale : 0), y - 16 * scale, 6.2 * scale, 0, Math.PI * 2);
  ctx.fill();
}

function drawVehicle(ctx, x, y, color, van, night, lights) {
  const w = van ? 108 : 96;
  const h = van ? 40 : 34;
  ctx.fillStyle = "rgba(0,0,0,0.3)";
  ctx.beginPath();
  ctx.ellipse(x + w / 2, y + h + 8, w * 0.46, 7, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.roundRect(x, y + 8, w, h - 6, 4);
  ctx.fill();
  ctx.fillStyle = van ? color : shade(color, -18);
  ctx.beginPath();
  ctx.roundRect(x + (van ? 8 : 28), y, van ? 78 : 46, 22, 3);
  ctx.fill();

  ctx.fillStyle = night ? "#d7ecf8" : "#9fd4ea";
  ctx.fillRect(x + (van ? 16 : 34), y + 4, 18, 12);
  ctx.fillRect(x + (van ? 52 : 54), y + 4, 16, 12);

  ctx.fillStyle = "#0b1014";
  ctx.beginPath();
  ctx.arc(x + 20, y + h, 8, 0, Math.PI * 2);
  ctx.arc(x + w - 20, y + h, 8, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#8b97a3";
  ctx.beginPath();
  ctx.arc(x + 20, y + h, 3.2, 0, Math.PI * 2);
  ctx.arc(x + w - 20, y + h, 3.2, 0, Math.PI * 2);
  ctx.fill();

  if (lights) {
    ctx.fillStyle = "#ffe7a0";
    ctx.fillRect(x + w - 6, y + 16, 5, 6);
    const beam = ctx.createLinearGradient(x + w, y + 18, x + w + 70, y + 18);
    beam.addColorStop(0, "rgba(255, 231, 160, 0.28)");
    beam.addColorStop(1, "rgba(255, 231, 160, 0)");
    ctx.fillStyle = beam;
    ctx.beginPath();
    ctx.moveTo(x + w, y + 14);
    ctx.lineTo(x + w + 78, y + 4);
    ctx.lineTo(x + w + 78, y + 34);
    ctx.closePath();
    ctx.fill();
  }
}

function shade(hex, amt) {
  const n = hex.replace("#", "");
  const num = parseInt(n.length === 3 ? n.split("").map((c) => c + c).join("") : n, 16);
  const r = Math.max(0, Math.min(255, (num >> 16) + amt));
  const g = Math.max(0, Math.min(255, ((num >> 8) & 255) + amt));
  const b = Math.max(0, Math.min(255, (num & 255) + amt));
  return `rgb(${r}, ${g}, ${b})`;
}

function box(ctx, x, y, w, h, label, color) {
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.5;
  ctx.strokeRect(x, y, w, h);
  ctx.fillStyle = color;
  ctx.fillRect(x, y - 16, Math.max(54, label.length * 7.1), 16);
  ctx.fillStyle = "#071018";
  ctx.font = "11px IBM Plex Mono, monospace";
  ctx.fillText(label, x + 4, y - 4);
}

function drawDock(ctx, w, h, horizon, night, charging, t) {
  ctx.fillStyle = night ? "#1a2833" : "#8b9aa2";
  ctx.fillRect(w * 0.28, horizon + 28, w * 0.44, h * 0.28);
  ctx.strokeStyle = "#7aa2ff";
  ctx.lineWidth = 3;
  ctx.strokeRect(w * 0.36, horizon + 46, w * 0.28, h * 0.16);
  ctx.fillStyle = "#7aa2ff";
  ctx.font = `${Math.round(h * 0.07)}px Barlow Condensed, sans-serif`;
  ctx.fillText("DOCK 01", w * 0.445, horizon + h * 0.16);
  if (charging) {
    const pulse = 0.35 + Math.sin(t * 3.2) * 0.25;
    ctx.strokeStyle = `rgba(62, 224, 160, ${pulse})`;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(w * 0.5, horizon + h * 0.14, 34 + Math.sin(t * 3.2) * 4, 0, Math.PI * 2);
    ctx.stroke();
  }
}

function drawGate(ctx, w, h, horizon, night) {
  ctx.fillStyle = night ? "#243240" : "#6d7c86";
  ctx.fillRect(w * 0.22, horizon - 18, 18, h * 0.38);
  ctx.fillRect(w * 0.74, horizon - 18, 18, h * 0.38);
  ctx.fillRect(w * 0.22, horizon + 4, w * 0.54, 10);
  ctx.fillStyle = night ? "#3a4c5c" : "#8b9aa4";
  ctx.fillRect(w * 0.34, horizon + 14, w * 0.32, 8);
  lamp(ctx, w * 0.18, horizon + 40, night);
  lamp(ctx, w * 0.8, horizon + 40, night);
}

function drawBuilding(ctx, w, horizon, night, bay) {
  ctx.fillStyle = night ? "#18242e" : "#8b9490";
  ctx.fillRect(w * 0.12, horizon - 86, w * 0.76, 128);
  ctx.fillStyle = night ? "#101820" : "#5d6762";
  ctx.fillRect(w * 0.12, horizon - 96, w * 0.76, 12);
  if (bay) {
    ctx.fillStyle = night ? "#0b1218" : "#3f4946";
    ctx.fillRect(w * 0.28, horizon - 18, 78, 88);
    ctx.fillRect(w * 0.5, horizon - 18, 78, 88);
    ctx.strokeStyle = night ? "#2a3b48" : "#c5cdc8";
    for (let i = 0; i < 5; i += 1) {
      ctx.beginPath();
      ctx.moveTo(w * 0.28, horizon - 10 + i * 14);
      ctx.lineTo(w * 0.28 + 78, horizon - 10 + i * 14);
      ctx.stroke();
    }
  } else {
    ctx.fillStyle = night ? "#0d161c" : "#4d5854";
    ctx.fillRect(w * 0.4, horizon - 8, 96, 78);
  }
  lamp(ctx, w * 0.1, horizon + 46, night);
}

function drawFence(ctx, w, horizon, night) {
  ctx.strokeStyle = night ? "rgba(150,170,180,0.35)" : "rgba(70,80,72,0.45)";
  ctx.lineWidth = 1;
  for (let i = 0; i < 18; i += 1) {
    const x = 24 + i * ((w - 48) / 17);
    ctx.beginPath();
    ctx.moveTo(x, horizon - 6);
    ctx.lineTo(x + 10, horizon + 84);
    ctx.moveTo(x + 10, horizon - 6);
    ctx.lineTo(x, horizon + 84);
    ctx.stroke();
  }
  for (let i = 0; i < 10; i += 1) {
    const x = 30 + i * ((w - 60) / 9);
    ctx.fillStyle = night ? "#314454" : "#6a756c";
    ctx.fillRect(x, horizon - 10, 7, 96);
  }
  ctx.fillStyle = night ? "#3a5160" : "#7d8a80";
  ctx.fillRect(22, horizon + 16, w - 44, 3);
}

export default function LiveFeed({ frame, telemetry, playing }) {
  const canvasRef = useRef(null);
  const frameRef = useRef(frame);
  const telRef = useRef(telemetry);
  const playingRef = useRef(playing);
  frameRef.current = frame;
  telRef.current = telemetry;
  playingRef.current = playing;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext("2d");
    let raf = 0;
    let scroll = 0;
    let cssW = 640;
    let cssH = 340;

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      const nextW = Math.max(320, Math.floor(rect.width) || 640);
      const nextH = Math.max(240, Math.floor(rect.height) || 340);
      const pixelW = Math.floor(nextW * dpr);
      const pixelH = Math.floor(nextH * dpr);
      cssW = nextW;
      cssH = nextH;
      if (canvas.width !== pixelW || canvas.height !== pixelH) {
        canvas.width = pixelW;
        canvas.height = pixelH;
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(canvas.parentElement || canvas);

    const draw = (now) => {
      try {
      const current = frameRef.current;
      const tel = telRef.current;
      const t = now / 1000;
      const hour = hourOf(current?.ts);
      const night = hour < 6 || hour >= 19;
      const flying = ["patrol", "launching", "returning", "landing"].includes(tel?.flight_state);
      const charging = tel?.flight_state === "charging" || tel?.flight_state === "docked";
      const scene = parseScene(current);
      const zone = current?.zone_id || tel?.zone_id || "dock";
      const bob = Math.sin(t * (flying ? 3.4 : 1.3)) * (flying ? 4.5 : 1.6);
      const sway = Math.sin(t * 1.15) * (flying ? 5.5 : 1.8);
      if (flying || playingRef.current) scroll = (scroll + (flying ? 2.6 : 0.45)) % 26;

      ctx.setTransform(window.devicePixelRatio || 1, 0, 0, window.devicePixelRatio || 1, 0, 0);
      ctx.clearRect(0, 0, cssW, cssH);

      const [top, mid, bot] = skyColors(hour, night);
      const sky = ctx.createLinearGradient(0, 0, 0, cssH);
      sky.addColorStop(0, top);
      sky.addColorStop(0.5, mid);
      sky.addColorStop(1, bot);
      ctx.fillStyle = sky;
      ctx.fillRect(0, 0, cssW, cssH);

      const horizon = cssH * (tel?.flight_state === "launching" ? 0.5 : charging ? 0.38 : 0.42) + bob;
      if (night) drawStars(ctx, cssW, horizon);
      else {
        const sunX = cssW * (0.18 + ((hour - 6) / 14) * 0.64);
        const sunY = 34 + Math.abs(hour - 12) * 3;
        const sun = ctx.createRadialGradient(sunX, sunY, 4, sunX, sunY, 36);
        sun.addColorStop(0, "rgba(255, 236, 180, 0.95)");
        sun.addColorStop(1, "rgba(255, 236, 180, 0)");
        ctx.fillStyle = sun;
        ctx.fillRect(sunX - 40, sunY - 40, 80, 80);
      }
      if (night && hour >= 19) {
        ctx.fillStyle = "rgba(226, 232, 240, 0.8)";
        ctx.beginPath();
        ctx.arc(cssW * 0.82, 42, 12, 0, Math.PI * 2);
        ctx.fill();
      }
      drawClouds(ctx, cssW, horizon, t, night);

      ctx.save();
      ctx.translate(sway, bob * 0.35);
      drawGround(ctx, cssW, cssH, horizon, scroll, night, flying);

      if (zone === "dock" || charging) drawDock(ctx, cssW, cssH, horizon, night, charging, t);
      if (zone === "main_gate") drawGate(ctx, cssW, cssH, horizon, night);
      if (zone === "garage" || zone === "warehouse_east" || zone === "loading_bay") {
        drawBuilding(ctx, cssW, horizon, night, zone === "loading_bay");
      }
      if (zone === "north_fence" || zone === "south_fence") drawFence(ctx, cssW, horizon, night);
      if (zone !== "dock" && !charging) {
        lamp(ctx, 28, horizon + 52, night);
        lamp(ctx, cssW - 36, horizon + 52, night);
      }

      const gait = t * (scene.walking ? 7 : 2.2);
      if (scene.person) {
        const count = scene.twoPeople ? 2 : 1;
        for (let i = 0; i < count; i += 1) {
          const px = cssW * (scene.twoPeople ? 0.34 + i * 0.1 : 0.38) + Math.sin(t * 1.4 + i) * (scene.walking ? 10 : 3);
          const py = horizon + cssH * 0.2;
          drawPerson(ctx, px, py, cssH / 300, scene.hiVis, gait + i, scene.lookingFence);
          const label = scene.hiVis ? "PERSON  HI-VIS" : "PERSON";
          box(ctx, px - 26, py - 42, 54, 78, label, "#f0b429");
        }
      }

      if (scene.vehicle) {
        const travel = scene.moving ? ((t * (scene.leaving ? -28 : 28)) % 90) : 0;
        const vx = cssW * (scene.parked ? 0.52 : 0.5) + travel;
        const vy = horizon + cssH * 0.18;
        const color = scene.van ? "#d9dee4" : scene.red ? "#a33b3b" : "#1d4f78";
        drawVehicle(ctx, vx, vy, color, scene.van, night, night || scene.moving);
        const name = scene.van ? "VAN  WHITE" : scene.red ? "PICKUP  RED" : "PICKUP  BLUE";
        box(ctx, vx - 6, vy - 8, scene.van ? 116 : 104, 58, name, "#3ec8ff");
      }
      ctx.restore();

      if (scene.dockedNight) {
        ctx.fillStyle = "rgba(5, 8, 12, 0.42)";
        ctx.fillRect(0, 0, cssW, cssH);
        ctx.fillStyle = "#d7f6ff";
        ctx.font = "13px IBM Plex Mono, monospace";
        ctx.fillText("DOCKED HEARTBEAT · YARD UNOBSERVED", 18, cssH * 0.22);
      }

      ctx.fillStyle = "rgba(0,0,0,0.12)";
      for (let y = 0; y < cssH; y += 3) ctx.fillRect(0, y, cssW, 1);
      const vignette = ctx.createRadialGradient(cssW / 2, cssH / 2, cssH * 0.18, cssW / 2, cssH / 2, cssH * 0.74);
      vignette.addColorStop(0, "rgba(0,0,0,0)");
      vignette.addColorStop(1, "rgba(0,0,0,0.5)");
      ctx.fillStyle = vignette;
      ctx.fillRect(0, 0, cssW, cssH);

      ctx.fillStyle = "rgba(215, 246, 255, 0.08)";
      for (let i = 0; i < 40; i += 1) {
        ctx.fillRect(hash(i + now / 40) * cssW, hash(i + 90 + now / 50) * cssH, 1.2, 1.2);
      }

      if (!current) {
        ctx.fillStyle = "#8ea0b3";
        ctx.font = "16px IBM Plex Mono, monospace";
        ctx.fillText("NO FEED · STANDBY", 24, 36);
      }
      } catch (err) {
        window.__feedError = String(err && err.stack ? err.stack : err);
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.fillStyle = "#1a1014";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.fillStyle = "#ff5d6c";
        ctx.font = "14px IBM Plex Mono, monospace";
        ctx.fillText("FEED ERROR", 16, 28);
      }

      raf = requestAnimationFrame(draw);
    };

    raf = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
    };
  }, []);

  return <canvas ref={canvasRef} className="live-feed" aria-label="Reconstructed drone camera feed" />;
}
