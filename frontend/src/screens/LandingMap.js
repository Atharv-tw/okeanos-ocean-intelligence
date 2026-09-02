import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { Waves, MapPin, Info, Radio, Crosshair } from "lucide-react";
import { fieldValue, sampleRamp } from "@/lib/colormap";
import Legend from "@/components/Legend";

const REG = { latMin: 5, latMax: 30, lonMin: 45, lonMax: 105 };
const W = 60, H = 25; // degrees

function isLand(lat, lon) {
  if (lon < 44) return true;
  if (lon < 51 && lat > 1 && lat < 12 && lon < 45 + (12 - lat) * 0.7) return true; // Somalia
  if (lat > 20 && lon < 60) return true; // Arabia
  if (lat > 15 && lon < 52) return true;
  if (lat > 22 && lon < 68) return true;
  if (lat > 24 && lon >= 60 && lon < 90) return true; // north rim
  if (lat >= 8 && lat <= 24 && lon >= 70 && lon <= 89) { // India peninsula
    const t = (24 - lat) / 16;
    const half = (1 - t) * 9.2;
    const cx = 79 - t * 1.5;
    if (Math.abs(lon - cx) < half) return true;
  }
  if (lon > 92 && lat > 9) return true; // Myanmar
  if (lon > 97) return true;
  if (lat > 19 && lon > 90) return true;
  const dSL = Math.hypot(lat - 7.8, lon - 80.7); // Sri Lanka
  if (dSL < 1.3) return true;
  return false;
}

function project(lat, lon, w, h) {
  return [((lon - REG.lonMin) / W) * w, ((REG.latMax - lat) / H) * h];
}
function unproject(px, py, w, h) {
  return {
    lon: REG.lonMin + (px / w) * W,
    lat: REG.latMax - (py / h) * H,
  };
}

export default function LandingMap({ config, floats, variable, ramp, setVariable, setRamp, onEnter }) {
  const canvasRef = useRef(null);
  const [hover, setHover] = useState(null);
  const [flying, setFlying] = useState(null);
  const varObj = config.variables.find((v) => v.key === variable);

  useEffect(() => {
    const cv = canvasRef.current;
    if (!cv) return;
    const w = (cv.width = 960);
    const h = (cv.height = 400);
    const ctx = cv.getContext("2d");
    const step = 4;
    for (let py = 0; py < h; py += step) {
      for (let px = 0; px < w; px += step) {
        const { lat, lon } = unproject(px, py, w, h);
        if (isLand(lat, lon)) {
          ctx.fillStyle = "#0b1220";
        } else {
          const v = fieldValue(lat, lon, variable);
          const [r, g, b] = sampleRamp(v, ramp);
          ctx.fillStyle = `rgb(${r},${g},${b})`;
        }
        ctx.fillRect(px, py, step, step);
      }
    }
    // land coast glow
    ctx.globalCompositeOperation = "source-over";
    // graticule
    ctx.strokeStyle = "rgba(148,163,184,0.18)";
    ctx.lineWidth = 1;
    for (let lon = 45; lon <= 105; lon += 5) {
      const [x] = project(0, lon, w, h);
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
    }
    for (let lat = 5; lat <= 30; lat += 5) {
      const [, y] = project(lat, 0, w, h);
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
    }
  }, [variable, ramp]);

  const handleMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * 960;
    const py = ((e.clientY - rect.top) / rect.height) * 400;
    const { lat, lon } = unproject(px, py, 960, 400);
    if (isLand(lat, lon)) { setHover(null); return; }
    setHover({ lat, lon, x: e.clientX - rect.left, y: e.clientY - rect.top, sst: (15 + fieldValue(lat, lon, "sst") * 17).toFixed(1) });
  };

  const handleClick = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const relx = (e.clientX - rect.left) / rect.width;
    const rely = (e.clientY - rect.top) / rect.height;
    const { lat, lon } = unproject(relx * 960, rely * 400, 960, 400);
    if (isLand(lat, lon)) return;
    setFlying({ x: relx * 100, y: rely * 100 });
    setTimeout(() => onEnter({ lat, lon }), 720);
  };

  return (
    <motion.div
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      transition={{ duration: 0.4 }}
      className="w-screen h-screen relative bg-[#030712] hud-grid overflow-hidden"
      data-testid="landing-screen"
    >
      {/* Header */}
      <div className="absolute top-0 left-0 right-0 z-20 flex items-center justify-between px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-sm bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center">
            <Waves size={18} className="text-cyan-300" />
          </div>
          <div>
            <h1 className="font-head text-base font-extrabold text-slate-100 tracking-tight leading-none">OCEAN EXPLORER <span className="text-cyan-400">3D</span></h1>
            <p className="text-[10px] font-mono text-slate-500 tracking-widest uppercase mt-0.5">Subsurface Temperature Reconstruction</p>
          </div>
        </div>
        <div className="hud-panel rounded-sm px-3 py-1.5 flex items-center gap-2">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          <span className="text-[10px] font-mono text-emerald-300 uppercase tracking-widest">PoC · Demo Data</span>
        </div>
      </div>

      {/* Map */}
      <div className="absolute inset-0 flex items-center justify-center px-4 pt-16 pb-6">
        <motion.div
          className="relative w-full max-w-[1080px] reticle"
          animate={flying ? { scale: 2.4, opacity: 0.2, transformOrigin: `${flying.x}% ${flying.y}%` } : { scale: 1, opacity: 1 }}
          transition={{ duration: 0.72, ease: [0.22, 1, 0.36, 1] }}
        >
          <canvas
            ref={canvasRef}
            data-testid="landing-region-map-canvas"
            onMouseMove={handleMove}
            onMouseLeave={() => setHover(null)}
            onClick={handleClick}
            className="w-full rounded-sm border border-cyan-500/30 cursor-crosshair"
            style={{ aspectRatio: "960/400", boxShadow: "0 0 40px rgba(0,242,254,0.08)" }}
          />
          {/* premium overlays */}
          <div className="absolute inset-0 pointer-events-none rounded-sm overflow-hidden">
            <div className="absolute inset-0" style={{ boxShadow: "inset 0 0 90px 20px rgba(3,7,18,0.85)" }} />
            <div className="absolute left-0 right-0 h-8 bg-gradient-to-b from-cyan-400/10 to-transparent animate-sweep" />
          </div>
          {/* bounding box label corners */}
          <span className="absolute -top-5 left-0 text-[10px] font-mono text-cyan-300/80">30°N</span>
          <span className="absolute -bottom-5 left-0 text-[10px] font-mono text-cyan-300/80">5°N</span>
          <span className="absolute -bottom-5 left-0 ml-0 text-[10px] font-mono text-cyan-300/80" style={{ marginLeft: 0 }} />
          <span className="absolute -bottom-5 right-0 text-[10px] font-mono text-cyan-300/80">105°E</span>
          <span className="absolute -top-5 right-0 text-[10px] font-mono text-cyan-300/80">45°E → 105°E</span>

          {/* ARGO floats */}
          {floats.map((f) => {
            const [px, py] = project(f.lat, f.lon, 100, 100);
            return (
              <div key={f.id} className="absolute -translate-x-1/2 -translate-y-1/2 group" style={{ left: `${px}%`, top: `${py}%` }}>
                <span className="block w-2 h-2 rounded-full bg-amber-300 shadow-[0_0_8px_#fbbf24] group-hover:scale-150 transition-transform" />
              </div>
            );
          })}

          {/* hover tooltip */}
          {hover && (
            <div className="absolute z-30 pointer-events-none hud-panel rounded-sm px-2.5 py-1.5 font-mono text-[10px]"
              style={{ left: hover.x + 12, top: hover.y + 12 }}>
              <p className="text-cyan-300">{hover.lat.toFixed(2)}°N · {hover.lon.toFixed(2)}°E</p>
              <p className="text-amber-300">SST ≈ {hover.sst} °C</p>
              <p className="text-slate-500 flex items-center gap-1 mt-0.5"><Crosshair size={9} /> click to dive</p>
            </div>
          )}
        </motion.div>
      </div>

      {/* Region info card */}
      <div className="absolute bottom-6 left-6 z-20 hud-panel rounded-sm p-4 max-w-xs" data-testid="region-info-card">
        <div className="flex items-center gap-2 mb-2">
          <MapPin size={14} className="text-cyan-300" />
          <h2 className="font-head text-sm font-bold text-slate-100">North Indian Ocean Basin</h2>
        </div>
        <p className="text-xs text-slate-400 leading-relaxed mb-3">Arabian Sea &amp; Bay of Bengal · 5°N–30°N, 45°E–105°E. AI-reconstructed subsurface temperature from satellite surface embeddings.</p>
        <div className="flex items-center gap-4 font-mono text-[10px]">
          <span className="flex items-center gap-1 text-amber-300"><Radio size={11} /> {floats.length} ARGO floats</span>
          <span className="text-slate-500">15 depth layers · 0–1000 m</span>
        </div>
      </div>

      {/* Right controls: variable + legend */}
      <div className="absolute bottom-6 right-6 z-20 space-y-3 w-64">
        <div className="hud-panel rounded-sm p-3">
          <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400 mb-2">Surface Variable</p>
          <div className="grid grid-cols-3 gap-1.5">
            {config.variables.map((v) => (
              <button key={v.key} data-testid={`landing-var-${v.key}`} onClick={() => setVariable(v.key)}
                className={`px-1.5 py-1 rounded-sm font-mono text-[10px] glass-hover border ${variable === v.key ? "bg-cyan-500 text-slate-900 border-cyan-400 font-bold" : "bg-slate-900/60 text-slate-300 border-slate-700"}`}>
                {v.label}
              </button>
            ))}
          </div>
          <div className="flex gap-1.5 mt-2">
            {["turbo", "viridis"].map((r) => (
              <button key={r} data-testid={`landing-ramp-${r}`} onClick={() => setRamp(r)}
                className={`flex-1 px-2 py-1 rounded-sm font-mono text-[10px] capitalize glass-hover border ${ramp === r ? "border-cyan-400 text-cyan-300" : "border-slate-700 text-slate-500"}`}>
                {r}
              </button>
            ))}
          </div>
        </div>
        <Legend variable={varObj} ramp={ramp} />
        <div className="hud-panel rounded-sm p-2.5 flex items-center gap-2">
          <Info size={13} className="text-cyan-400 shrink-0" />
          <p className="text-[10px] text-slate-400 leading-snug">Click any ocean cell to fly into the 3D explorer.</p>
        </div>
      </div>
    </motion.div>
  );
}
