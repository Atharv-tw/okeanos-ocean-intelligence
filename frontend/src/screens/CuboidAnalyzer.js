import { useEffect, useState, useMemo } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ChevronLeft, ChevronUp, ChevronDown, Download, Thermometer, TrendingDown, Waypoints, Loader2, AlertCircle, Maximize2, X } from "lucide-react";
import { toast } from "sonner";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine, BarChart, Bar, Cell, Legend as RLegend } from "recharts";
import DepthCuboid from "@/three/DepthCuboid";
import { fetchProfileAt, fetchValidation } from "@/lib/api";
import { rampColor, tempToNorm } from "@/lib/colormap";

const AXIS = { fontSize: 10, fontFamily: "JetBrains Mono", fill: "#94a3b8" };
const fmt = (v, digits = 2) => (v == null || !Number.isFinite(v) ? "—" : v.toFixed(digits));

function Stat({ label, value, tone, small }) {
  return (
    <div className="bg-slate-900/50 border border-slate-800 rounded-md px-2 py-1.5">
      <p className="text-[8px] uppercase font-mono text-slate-500 tracking-wider mb-0.5">{label}</p>
      <p className={`font-mono ${small ? "text-xs mt-0.5" : "text-xs mt-0.5"} ${tone}`}>{value}</p>
    </div>
  );
}

export default function CuboidAnalyzer({ point, ramp, onBack }) {
  const [data, setData] = useState(null);
  const [skill, setSkill] = useState(null);
  const [skillMeta, setSkillMeta] = useState(null);
  const [active, setActive] = useState(0);
  const [expandedGraph, setExpandedGraph] = useState(false);
  const [mobileInfoOpen, setMobileInfoOpen] = useState(false);

  const target = point || { lat: 15.0, lon: 88.0, date: "2022-06-15" };

  useEffect(() => {
    fetchProfileAt(target)
      .then(setData)
      .catch(() => toast.error("Failed to load profile — is the API running?"));
    // Basin-wide, and deliberately not passed this point: the panel below says
    // "not measured at this point", and it used to say that while showing
    // numbers the API had scaled by a sine of these very coordinates.
    fetchValidation()
      .then((v) => {
        setSkill(v.stats || []);
        setSkillMeta(v.meta || null);
      })
      .catch(() => setSkill([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target.lat, target.lon, target.date]);

  const thermoclineIdx = useMemo(() => {
    if (!data) return 0;
    let maxg = 0, idx = 0;
    for (let i = 1; i < data.profile.length; i++) {
      const a = data.profile[i - 1].ai, b = data.profile[i].ai;
      if (a == null || b == null) continue;
      const g = (a - b) / (data.profile[i].depth - data.profile[i - 1].depth || 1);
      if (g > maxg) { maxg = g; idx = i; }
    }
    return idx;
  }, [data]);

  if (!data) {
    return (
      <div className="w-screen h-screen flex flex-col items-center justify-center bg-[#01050a] relative">
        <button onClick={onBack} className="absolute top-6 left-6 hud-panel px-4 py-2 rounded-full flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-slate-300 hover:text-white transition-colors z-50">
          <ChevronLeft size={16} /> 3D Ocean
        </button>
        <Loader2 className="h-8 w-8 animate-spin text-cyan-400 mb-4" />
        <p className="font-mono text-cyan-300 text-xs uppercase tracking-widest animate-pulse">Loading volumetric profile…</p>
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
    toast("Profile exported", { style: { background: "#021124", color: "#f8fafc", border: "1px solid rgba(0,240,255,0.3)" } });
  };

  const renderProfileChart = (hideLegend = false) => (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart layout="vertical" data={data.profile} margin={{ top: 5, right: 12, bottom: 5, left: -10 }}>
        <CartesianGrid stroke="rgba(255,255,255,0.05)" strokeDasharray="2 4" />
        <XAxis type="number" domain={[0, 32]} tick={AXIS} axisLine={{ stroke: "#334155" }} tickLine={false} label={{ value: "°C", position: "insideBottomRight", fill: "#64748b", fontSize: 10 }} />
        <YAxis type="number" dataKey="depth" reversed domain={[0, 1000]} tick={AXIS} axisLine={{ stroke: "#334155" }} tickLine={false} width={38} label={{ value: "m", position: "insideTopLeft", fill: "#64748b", fontSize: 10 }} />
        <Tooltip contentStyle={{ background: "rgba(2,17,36,0.95)", border: "1px solid rgba(0,240,255,0.3)", borderRadius: 8, fontFamily: "JetBrains Mono", fontSize: 11 }} labelStyle={{ color: "#94a3b8" }} />
        {!hideLegend && <RLegend wrapperStyle={{ fontSize: 10, fontFamily: "JetBrains Mono" }} />}
        <ReferenceLine y={data.profile[thermoclineIdx]?.depth} stroke="#f59e0b" strokeDasharray="4 3" label={{ value: "thermocline", fill: "#f59e0b", fontSize: 9, position: "right" }} />
        <ReferenceLine y={layer.depth} stroke="#00f2fe" strokeWidth={1} />
        <Line dataKey="ai" name="AI Recon" stroke="#00f2fe" strokeWidth={2} dot={(props) => {
          const { cx, cy, index } = props;
          return <circle key={index} cx={cx} cy={cy} r={index === active ? 5 : 2} fill={index === active ? "#fff" : "#00f0ff"} stroke={index === active ? "#00f0ff" : "none"} strokeWidth={2} style={{ cursor: "pointer" }} onClick={() => setActive(index)} />;
        }} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  );

  return (
    <motion.div
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      transition={{ duration: 0.45 }}
      className="w-screen h-screen relative bg-[#01050a] overflow-hidden"
      data-testid="cuboid-screen"
    >
      {/* 3D scene as background */}
      
      {/* Mobile Info Toggle Button */}
      <button 
        className="md:hidden absolute bottom-6 right-6 z-[60] hud-btn px-4 py-3 rounded-full text-xs font-bold uppercase tracking-widest text-cyan-300 shadow-[0_0_15px_rgba(0,240,255,0.3)] bg-[#021124]/90 backdrop-blur flex items-center gap-2"
        onClick={() => setMobileInfoOpen(true)}
      >
        Location Details <ChevronUp size={14} />
      </button>

      {/* Mobile Info Overlay */}
      <AnimatePresence>
      {mobileInfoOpen && (
        <motion.div 
          initial={{ y: "100%" }} animate={{ y: 0 }} exit={{ y: "100%" }} transition={{ type: "spring", damping: 25, stiffness: 200 }}
          className="md:hidden fixed inset-0 z-[100] bg-[#01050a]/95 backdrop-blur-xl overflow-y-auto hidden-scrollbar flex flex-col p-5 pt-16 pb-12"
        >
          <button 
            className="absolute top-6 right-6 hud-btn p-2 rounded-full text-rose-300 bg-rose-500/10 border-rose-500/30"
            onClick={() => setMobileInfoOpen(false)}
          >
            <ChevronDown size={20} />
          </button>
          
          <div className="text-sm font-mono font-bold text-white mb-4 uppercase tracking-widest border-b border-white/10 pb-2 flex items-center gap-2">
            <div className="w-1.5 h-3.5 rounded-full bg-cyan-400"></div> Location Details
          </div>
          
          <div className="grid grid-cols-2 gap-x-4 gap-y-3 mb-6">
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Latitude</div>
              <div className="font-mono text-cyan-200 text-lg">{data.lat.toFixed(3)}°N</div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Longitude</div>
              <div className="font-mono text-cyan-200 text-lg">{data.lon.toFixed(3)}°E</div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Resolution</div>
              <div className="font-mono text-slate-400 text-xs">15 levels</div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Depth Range</div>
              <div className="font-mono text-slate-400 text-xs">0–1000 m</div>
            </div>
          </div>
          
          <div className="text-sm font-mono font-bold text-white mt-2 mb-4 uppercase tracking-widest border-b border-white/10 pb-2 flex items-center gap-2">
            <div className="w-1.5 h-3.5 rounded-full bg-cyan-400"></div> Active Layer: {layer.depth} m
          </div>

          <div className="grid grid-cols-3 gap-2 mb-6">
            <Stat label="AI Recon" value={layer.ai == null ? "—" : `${fmt(layer.ai)}°`} tone="text-cyan-300" />
            <Stat label="∇T /m" value={grad} tone="text-slate-200" />
            <Stat label="Water" value={layer.ai == null ? "no" : "yes"} tone={layer.ai == null ? "text-slate-500" : "text-emerald-300"} />
          </div>

          <div className="flex-1 min-h-[300px] mt-2 mb-8 bg-white/5 border border-white/10 rounded-xl p-3">
            <div className="flex items-center justify-between mb-2">
              <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400">Temperature vs Depth</p>
            </div>
            {renderProfileChart(true)}
          </div>
        </motion.div>
      )}
      </AnimatePresence>

      <div className="absolute inset-0">
        <DepthCuboid profile={data.profile} activeIndex={active} onSelect={setActive} ramp={ramp} />
      </div>

      {/* Floating Header */}
      <div className="absolute max-md:top-2 top-6 left-1/2 -translate-x-1/2 flex max-md:flex-wrap justify-center items-center max-md:gap-1.5 gap-3 hud-panel-floating max-md:px-2 max-md:py-1 px-5 py-2 z-50 max-md:w-full max-md:max-w-[95vw]">
        <button data-testid="btn-back-to-explorer" onClick={onBack} className="hud-btn max-md:px-2 px-4 py-1.5 rounded-full flex items-center gap-1.5 text-[10px] uppercase tracking-widest font-bold text-slate-300">
          <ChevronLeft size={14} /> <span className="hidden sm:inline">Back</span>
        </button>
        <div className="max-md:hidden w-px h-6 bg-white/10 mx-1" />
        <div className="flex flex-col items-center">
          <div className="label-caps text-cyan-300 max-md:tracking-[0.1em] tracking-[0.2em] flex items-center max-md:gap-1 gap-2">
            <span className="hidden sm:inline">Reconstructed Profile</span><span className="sm:hidden">Profile</span> <span className="text-cyan-500">•</span> {data.date}
          </div>
        </div>
        <div className="max-md:hidden w-px h-6 bg-white/10 mx-1" />
        <button data-testid="btn-export" onClick={exportJson} className="hud-btn max-md:px-2 px-4 py-1.5 rounded-full flex items-center gap-1.5 text-[10px] uppercase tracking-widest font-bold text-cyan-300 border-cyan-500/30 hover:bg-cyan-500/10">
          <Download className="w-3.5 h-3.5" /> <span className="hidden sm:inline">Export</span>
        </button>
        <button data-testid="btn-maximize-graph" onClick={() => setExpandedGraph(true)} className="hud-btn max-md:px-2 px-4 py-1.5 rounded-full flex items-center gap-1.5 text-[10px] uppercase tracking-widest font-bold text-amber-300 border-amber-500/30 hover:bg-amber-500/10">
          <Maximize2 className="w-3.5 h-3.5" /> <span className="hidden sm:inline">Graph</span>
        </button>
      </div>

      <div className="max-md:hidden absolute left-6 top-24 bottom-24 w-[340px] flex flex-col gap-3 z-40 overflow-y-auto hidden-scrollbar pointer-events-auto">
        {/* Left Side: Dense Status & Data Panel */}
        <div className="hud-panel p-4 shrink-0">
          <div className="flex items-center gap-2 mb-3">
            <div className="w-1 h-2.5 rounded-full bg-cyan-400"></div>
            <div className="text-[10px] uppercase font-bold tracking-widest text-cyan-300">Location Details</div>
          </div>
          <div className="grid grid-cols-2 gap-x-4 gap-y-2">
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Latitude</div>
              <div className="font-mono text-slate-200 text-base">{data.lat.toFixed(3)}°N</div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Longitude</div>
              <div className="font-mono text-slate-200 text-base">{data.lon.toFixed(3)}°E</div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Resolution</div>
              <div className="font-mono text-slate-400 text-xs">15 levels</div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Depth Range</div>
              <div className="font-mono text-slate-400 text-xs">0–1000 m</div>
            </div>
          </div>
          {data.isSynthetic && (
            <div className="mt-3 flex items-start gap-1.5 bg-rose-500/10 border border-rose-500/20 rounded p-2">
              <AlertCircle className="h-3.5 w-3.5 text-rose-400 shrink-0 mt-0.5" />
              <p className="text-[9px] text-rose-300 leading-tight">This region uses an untrained fallback model. Outputs are synthetic.</p>
            </div>
          )}
        </div>

        <div className="hud-panel p-4 flex-1 min-h-0 flex flex-col">
          <div className="flex items-center gap-2 mb-3 shrink-0">
            <div className="w-1 h-2.5 rounded-full bg-cyan-400"></div>
            <div className="text-[10px] uppercase font-bold tracking-widest text-cyan-300">Active Layer</div>
          </div>
          
          <div className="flex items-center justify-between mb-3 bg-white/5 border border-white/10 rounded-lg p-2 shrink-0">
            <span className="font-mono text-base font-bold text-cyan-100">{layer.depth} m</span>
            <span className="font-mono text-[10px] px-2 py-0.5 rounded font-bold" style={{ background: rampColor(tempToNorm(layer.ai ?? 0), ramp), color: "#04121f" }}>Level {active + 1}</span>
          </div>

          <div className="grid grid-cols-3 gap-2 shrink-0">
            <Stat label="AI Recon" value={layer.ai == null ? "—" : `${fmt(layer.ai)}°`} tone="text-cyan-300" small />
            <Stat label="∇T /m" value={grad} tone="text-slate-200" small />
            <Stat label="Water" value={layer.ai == null ? "no" : "yes"} tone={layer.ai == null ? "text-slate-500" : "text-emerald-300"} small />
          </div>

          {active === thermoclineIdx && (
            <div className="mt-2.5 flex items-center gap-1.5 text-[9px] font-mono text-amber-300 shrink-0">
              <Waypoints size={10} /> Thermocline — steepest temperature gradient
            </div>
          )}
          {active === 0 && (
            <div className="mt-2.5 text-[9px] font-mono text-slate-500 leading-tight shrink-0">
              0 m is close to the SST input restated; the thermocline is where the reconstruction earns its skill.
            </div>
          )}

          <div className="mt-3 flex-1 min-h-0 flex flex-col border-t border-white/5 pt-3">
            <div className="flex items-center justify-between mb-2">
              <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400">Temperature vs Depth · 0–1000 m</p>
              <button onClick={() => setExpandedGraph(true)} className="text-cyan-400 hover:text-cyan-200 transition-colors" title="Expand Graph">
                <Maximize2 size={12} />
              </button>
            </div>
            <div className="flex-1 min-h-0">
              {renderProfileChart(true)}
            </div>
          </div>
        </div>
      </div>

      {/* Right Panel */}
      <div className="absolute right-6 top-24 bottom-24 w-[380px] flex flex-col gap-4 z-40 overflow-y-auto hidden-scrollbar pointer-events-auto">
        <div className="hud-panel p-5 flex flex-col h-full min-h-0">
          <div className="flex items-center gap-2 mb-1 shrink-0">
            <div className="w-1 h-3 rounded-full bg-cyan-400"></div>
            <div className="label-caps text-cyan-300">Skill vs ARGO by depth</div>
          </div>
          <p className="text-[9px] font-mono text-slate-500 mb-4 leading-snug shrink-0">
            Basin-wide, U-Net Stage B against independent{" "}
            <span className="text-slate-400">{skillMeta?.product || "gridded ARGO"}</span>
            {skillMeta?.matched_months
              ? ` over ${skillMeta.matched_months} months (${skillMeta.first_month}–${skillMeta.last_month})`
              : ""}
            . From <span className="text-slate-400">reports/argo_validation.csv</span>. Not measured at this point.
          </p>
          
          {skill === null && <p className="font-mono text-[10px] text-slate-500">Loading…</p>}
          {skill && skill.length === 0 && <p className="font-mono text-[10px] text-slate-500">Validation report unavailable.</p>}
          {skill && skill.length > 0 && (
            <div className="flex-1 min-h-0 flex flex-col gap-4">
              <div className="h-32 shrink-0">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart layout="vertical" data={skill.filter((s) => s.rmse != null)} margin={{ top: 2, right: 8, bottom: 2, left: -10 }}>
                    <XAxis type="number" tick={AXIS} axisLine={false} tickLine={false} />
                    <YAxis type="category" dataKey="depth" tick={{ ...AXIS, fontSize: 9 }} axisLine={false} tickLine={false} width={30} />
                    <Tooltip contentStyle={{ background: "rgba(2,17,36,0.95)", border: "1px solid rgba(0,240,255,0.3)", borderRadius: 8, fontFamily: "JetBrains Mono", fontSize: 11 }} cursor={{ fill: "rgba(0,240,255,0.08)" }} />
                    <Bar dataKey="rmse" radius={[0, 2, 2, 0]}>
                      {skill.filter((s) => s.rmse != null).map((s, i) => <Cell key={i} fill={s.depth === layer.depth ? "#00f0ff" : "rgba(0, 240, 255, 0.3)"} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="flex-1 min-h-0 overflow-y-auto hidden-scrollbar rounded bg-black/20 border border-white/5">
                <table className="w-full font-mono text-[10px]">
                  <thead className="sticky top-0 bg-[#021124] border-b border-white/10 z-10">
                    <tr className="text-slate-400 text-left">
                      <th className="py-2 pl-3">m</th>
                      <th>RMSE</th>
                      <th>r</th>
                      <th>bias</th>
                    </tr>
                  </thead>
                  <tbody>
                    {skill.map((s, i) => (
                      <tr key={s.depth} onClick={() => setActive(i)} data-testid={`skill-row-${s.depth}`}
                        className={`cursor-pointer transition-colors ${s.depth === layer.depth ? "text-cyan-300 bg-cyan-500/10" : "text-slate-400 hover:bg-white/5"}`}>
                        <td className="py-1.5 pl-3">{s.depth}</td>
                        <td>{fmt(s.rmse, 3)}</td>
                        <td>{fmt(s.correlation, 3)}</td>
                        <td>{s.bias == null ? "—" : `${s.bias > 0 ? "+" : ""}${s.bias.toFixed(3)}`}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Layer Stepper */}
      <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-50 flex items-center gap-4 hud-panel-floating px-4 py-2 pointer-events-auto">
        <button data-testid="layer-up" onClick={() => setActive(Math.max(0, active - 1))} disabled={active === 0} className="hud-btn p-2 rounded-full disabled:opacity-30">
          <ChevronUp size={16} />
        </button>
        <div className="flex flex-col items-center px-4 border-x border-white/10">
          <span className="label-caps mb-0.5">Depth</span>
          <span className="font-mono text-cyan-300 text-base font-bold w-16 text-center">{layer.depth}m</span>
        </div>
        <button data-testid="layer-down" onClick={() => setActive(Math.min(data.profile.length - 1, active + 1))} disabled={active === data.profile.length - 1} className="hud-btn p-2 rounded-full disabled:opacity-30">
          <ChevronDown size={16} />
        </button>
      </div>

      {/* Expanded Graph Modal */}
      <AnimatePresence>
        {expandedGraph && (
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.95 }}
            transition={{ duration: 0.2 }}
            className="absolute inset-16 z-[60] hud-panel p-8 flex flex-col bg-[#020610]/95 backdrop-blur-xl border border-cyan-500/30 shadow-2xl pointer-events-auto"
          >
            <div className="flex justify-between items-start mb-6 shrink-0">
              <div>
                <h2 className="text-cyan-300 text-lg font-bold tracking-widest uppercase mb-1">Temperature vs Depth Profile</h2>
                <p className="text-slate-400 text-xs font-mono">Detailed view · 0–1000 m · {data.date}</p>
              </div>
              <button onClick={() => setExpandedGraph(false)} className="hud-btn p-2 rounded-full hover:bg-white/10 text-slate-300 transition-colors">
                <X size={20} />
              </button>
            </div>
            <div className="flex-1 min-h-0 bg-black/20 rounded-lg p-4 border border-white/5">
              {renderProfileChart(false)}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}
