import { useEffect, useState, useMemo } from "react";
import { motion } from "framer-motion";
import { ChevronLeft, ChevronUp, ChevronDown, Download, Thermometer, TrendingDown, Waypoints } from "lucide-react";
import { toast } from "sonner";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend as RLegend, ReferenceLine, BarChart, Bar, Cell } from "recharts";
import DepthCuboid from "@/three/DepthCuboid";
import { fetchProfileAt, fetchValidation } from "@/lib/api";
import { rampColor, tempToNorm } from "@/lib/colormap";

const AXIS = { fontSize: 10, fontFamily: "JetBrains Mono", fill: "#64748b" };

const fmt = (v, digits = 2) => (v == null || !Number.isFinite(v) ? "—" : v.toFixed(digits));

export default function CuboidAnalyzer({ point, ramp, onBack }) {
  const [data, setData] = useState(null);
  const [skill, setSkill] = useState(null);
  const [active, setActive] = useState(0);

  const target = point || { lat: 15.0, lon: 88.0, date: "2022-06-15" };

  useEffect(() => {
    fetchProfileAt(target)
      .then(setData)
      .catch(() => toast.error("Failed to load profile — is the API running?"));
    // Basin-wide skill against independent ARGO. Read from reports/, never
    // computed here: a per-point RMSE from one checkpoint would be exactly the
    // single-run margin reports/CLAIMS.md forbids quoting.
    fetchValidation({ day: target.date, lat: target.lat, lon: target.lon })
      .then((v) => setSkill(v.stats || []))
      .catch(() => setSkill([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target.lat, target.lon, target.date]);

  // Steepest gradient between adjacent levels that both have water.
  const thermoclineIdx = useMemo(() => {
    if (!data) return 0;
    let maxg = 0, idx = 0;
    for (let i = 1; i < data.profile.length; i++) {
      const a = data.profile[i - 1].ai, b = data.profile[i].ai;
      if (a == null || b == null) continue;
      const g = Math.abs(a - b) / (data.profile[i].depth - data.profile[i - 1].depth + 0.1);
      if (g > maxg) { maxg = g; idx = i; }
    }
    return idx;
  }, [data]);

  if (!data) {
    return (
      <div className="w-screen h-screen flex flex-col items-center justify-center bg-[#050a17] relative">
        <button onClick={onBack} className="absolute top-6 left-6 hud-panel glass-hover rounded-sm px-3 py-1.5 flex items-center gap-1.5 text-xs font-mono text-slate-200 z-50">
          <ChevronLeft size={14} /> Back to 3D Explorer
        </button>
        <p className="font-mono text-cyan-300 text-sm animate-pulse">Loading profile…</p>
      </div>
    );
  }

  const layer = data.profile[active];
  const prev = data.profile[active - 1];
  const grad = prev && prev.ai != null && layer.ai != null
    ? ((layer.ai - prev.ai) / (layer.depth - prev.depth || 1)).toFixed(3)
    : "—";

  const exportJson = () => {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `okeanos_profile_${data.lat.toFixed(2)}N_${data.lon.toFixed(2)}E_${data.date}.json`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("Profile exported (JSON)");
  };

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }}
      transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
      className="w-screen h-screen relative bg-[#050a17] hud-grid overflow-hidden flex flex-col"
      data-testid="cuboid-screen"
    >
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3 border-b border-cyan-500/20 z-20">
        <div className="flex items-center gap-3">
          <button data-testid="btn-back-to-explorer" onClick={onBack} className="hud-panel glass-hover rounded-sm px-3 py-1.5 flex items-center gap-1.5 text-xs font-mono text-slate-200">
            <ChevronLeft size={14} /> 3D Explorer
          </button>
          <div>
            <h1 className="font-head text-base font-bold text-slate-100 leading-none">
              Reconstructed profile <span className="text-cyan-400">·</span> {data.date}
            </h1>
            <p className="text-[10px] font-mono text-slate-500 mt-0.5">
              {data.lat.toFixed(3)}°N · {data.lon.toFixed(3)}°E · 15 levels · 0–1000 m
              {data.isSynthetic && <span className="text-rose-400"> · UNTRAINED MODEL</span>}
            </p>
          </div>
        </div>
        <button data-testid="btn-export" onClick={exportJson} className="hud-panel glass-hover rounded-sm px-3 py-1.5 flex items-center gap-1.5 text-xs font-mono text-cyan-300">
          <Download size={13} /> Export
        </button>
      </div>

      <div className="flex-1 grid grid-cols-12 gap-3 p-3 min-h-0">
        {/* 3D cuboid */}
        <div className="col-span-4 relative hud-panel rounded-sm reticle overflow-hidden">
          <div className="absolute top-2 left-3 z-10 text-[10px] font-mono uppercase tracking-widest text-slate-400">Depth Cuboid · 15 layers</div>
          <DepthCuboid profile={data.profile} activeIndex={active} onSelect={setActive} ramp={ramp} />
          <div className="absolute bottom-3 left-1/2 -translate-x-1/2 z-10 hud-panel rounded-sm px-2 py-1.5 flex items-center gap-2" data-testid="layer-stepper">
            <button data-testid="layer-up" onClick={() => setActive(Math.max(0, active - 1))} disabled={active === 0} className="text-cyan-300 disabled:text-slate-600"><ChevronUp size={16} /></button>
            <span className="font-mono text-xs text-cyan-200 w-20 text-center">{layer.depth} m</span>
            <button data-testid="layer-down" onClick={() => setActive(Math.min(data.profile.length - 1, active + 1))} disabled={active === data.profile.length - 1} className="text-cyan-300 disabled:text-slate-600"><ChevronDown size={16} /></button>
          </div>
        </div>

        {/* Middle: active layer + profile chart */}
        <div className="col-span-5 flex flex-col gap-3 min-h-0">
          <div className="hud-panel rounded-sm p-3" data-testid="active-layer-panel">
            <div className="flex items-center justify-between mb-2">
              <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400 flex items-center gap-1.5"><Thermometer size={12} className="text-cyan-400" /> Active Layer</p>
              <span className="font-mono text-xs px-2 py-0.5 rounded-sm" style={{ background: rampColor(tempToNorm(layer.ai ?? 0), ramp), color: "#04121f" }}>{layer.depth} m band</span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <Stat label="AI Recon" value={layer.ai == null ? "—" : `${fmt(layer.ai)}°`} tone="text-cyan-300" />
              <Stat label="∇T /m" value={grad} tone="text-slate-200" />
              <Stat label="Water" value={layer.ai == null ? "below sea floor" : "yes"} tone={layer.ai == null ? "text-slate-500" : "text-emerald-300"} small />
            </div>
            {active === thermoclineIdx && (
              <div className="mt-2 flex items-center gap-1.5 text-[10px] font-mono text-amber-300"><Waypoints size={12} /> Thermocline — steepest temperature gradient</div>
            )}
            {active === 0 && (
              <div className="mt-2 text-[10px] font-mono text-slate-500">
                0 m is close to the SST input restated; the thermocline is where the reconstruction earns its skill.
              </div>
            )}
          </div>

          <div className="hud-panel rounded-sm p-3 flex-1 min-h-0 flex flex-col" data-testid="temperature-profile-chart">
            <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400 mb-1">Temperature vs Depth · 0–1000 m</p>
            <div className="flex-1 min-h-0">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart layout="vertical" data={data.profile} margin={{ top: 5, right: 12, bottom: 5, left: 0 }}>
                  <CartesianGrid stroke="#1e293b" strokeDasharray="2 4" />
                  <XAxis type="number" domain={[0, 32]} tick={AXIS} axisLine={{ stroke: "#334155" }} tickLine={false} label={{ value: "°C", position: "insideBottomRight", fill: "#64748b", fontSize: 10 }} />
                  <YAxis type="number" dataKey="depth" reversed domain={[0, 1000]} tick={AXIS} axisLine={{ stroke: "#334155" }} tickLine={false} width={38} label={{ value: "m", position: "insideTopLeft", fill: "#64748b", fontSize: 10 }} />
                  <Tooltip contentStyle={{ background: "#0b1329", border: "1px solid rgba(56,189,248,0.3)", borderRadius: 4, fontFamily: "JetBrains Mono", fontSize: 11 }} labelStyle={{ color: "#94a3b8" }} />
                  <RLegend wrapperStyle={{ fontSize: 10, fontFamily: "JetBrains Mono" }} />
                  <ReferenceLine y={data.profile[thermoclineIdx].depth} stroke="#f59e0b" strokeDasharray="4 3" label={{ value: "thermocline", fill: "#f59e0b", fontSize: 9, position: "right" }} />
                  <ReferenceLine y={layer.depth} stroke="#00f2fe" strokeWidth={1} />
                  <Line dataKey="ai" name="AI Reconstruction" stroke="#00f2fe" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Right: real ARGO validation, basin-wide */}
        <div className="col-span-3 flex flex-col gap-3 min-h-0">
          <div className="hud-panel rounded-sm p-3 flex-1 min-h-0 flex flex-col" data-testid="reconstruction-skill-panel">
            <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400 mb-0.5 flex items-center gap-1.5"><TrendingDown size={12} className="text-cyan-400" /> Skill vs ARGO by depth</p>
            <p className="text-[9px] font-mono text-slate-600 mb-2 leading-snug">
              Basin-wide, U-Net Stage B against independent Roemmich-Gilson observations.
              From <span className="text-slate-500">reports/argo_validation.csv</span>. Not measured at this point.
            </p>
            {skill === null && <p className="font-mono text-[10px] text-slate-500">Loading…</p>}
            {skill && skill.length === 0 && <p className="font-mono text-[10px] text-slate-500">Validation report unavailable.</p>}
            {skill && skill.length > 0 && (
              <>
                <div className="h-28 mb-2">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart layout="vertical" data={skill.filter((s) => s.rmse != null)} margin={{ top: 2, right: 8, bottom: 2, left: -8 }}>
                      <XAxis type="number" tick={AXIS} axisLine={false} tickLine={false} />
                      <YAxis type="category" dataKey="depth" tick={{ ...AXIS, fontSize: 8 }} axisLine={false} tickLine={false} width={30} />
                      <Tooltip contentStyle={{ background: "#0b1329", border: "1px solid rgba(56,189,248,0.3)", borderRadius: 4, fontFamily: "JetBrains Mono", fontSize: 11 }} cursor={{ fill: "rgba(56,189,248,0.08)" }} />
                      <Bar dataKey="rmse" radius={[0, 2, 2, 0]}>
                        {skill.filter((s) => s.rmse != null).map((s, i) => <Cell key={i} fill={s.depth === layer.depth ? "#00f2fe" : "#334f7a"} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="flex-1 overflow-y-auto">
                  <table className="w-full font-mono text-[10px]">
                    <thead className="sticky top-0 bg-[#0b1329]">
                      <tr className="text-slate-500 text-left"><th className="py-1">m</th><th>RMSE</th><th>r</th><th>bias</th></tr>
                    </thead>
                    <tbody>
                      {skill.map((s, i) => (
                        <tr key={s.depth} onClick={() => setActive(i)} data-testid={`skill-row-${s.depth}`}
                          className={`cursor-pointer ${s.depth === layer.depth ? "text-cyan-300 bg-cyan-500/10" : "text-slate-400 hover:bg-slate-800/40"}`}>
                          <td className="py-0.5">{s.depth}</td>
                          <td>{fmt(s.rmse, 3)}</td>
                          <td>{fmt(s.correlation, 3)}</td>
                          <td>{s.bias == null ? "—" : `${s.bias > 0 ? "+" : ""}${s.bias.toFixed(3)}`}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </motion.div>
  );
}

function Stat({ label, value, tone, small }) {
  return (
    <div className="bg-slate-900/50 border border-slate-700 rounded-sm px-2 py-1.5">
      <p className="text-[8px] uppercase font-mono text-slate-500 tracking-wider">{label}</p>
      <p className={`font-mono ${small ? "text-xs" : "text-sm"} ${tone}`}>{value}</p>
    </div>
  );
}
