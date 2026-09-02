import { useState, useMemo, useEffect, useRef } from "react";
import { motion } from "framer-motion";
import { ChevronLeft, ChevronUp, ChevronDown, Database, Layers as LayersIcon, Radio, ArrowUpRight, Sun, Camera, MousePointerClick, Waves, Play, Pause, ChevronsDown, Columns2, Rewind } from "lucide-react";
import { toast } from "sonner";
import OceanScene from "@/three/OceanScene";
import Legend from "@/components/Legend";

const ZONE_TINT = { epipelagic: "from-cyan-500/10", mesopelagic: "from-indigo-500/10", bathypelagic: "from-orange-900/20" };
const VAR_FREQ = { sst: 6, sss: 10, ssh: 4, ucur: 14, uwind: 8 };

export default function Explorer({ config, floats, dataset, setDataset, variable, setVariable, depthIndex, setDepthIndex, zone, setZone, obsDate, setObsDate, onBack, onSelectFloat }) {
  const [tab, setTab] = useState("explorer");
  const [layers, setLayers] = useState({ isotherms: true, eddies: true, trails: true });
  const [playing, setPlaying] = useState(false);
  const [diveSignal, setDiveSignal] = useState(0);
  const [compare, setCompare] = useState(false);
  const depths = config.depthLayers;
  const dates = config.observationDates;
  const varObj = config.variables.find((v) => v.key === variable);
  const activeDepth = depths[depthIndex];
  const fieldRamp = varObj.ramp;
  const dateIndex = Math.max(0, dates.indexOf(obsDate));
  const phase = dateIndex * 1.25;
  const freq = VAR_FREQ[variable] ?? 6;

  const timer = useRef(null);
  useEffect(() => {
    if (playing) {
      timer.current = setInterval(() => {
        setObsDate((cur) => {
          const i = dates.indexOf(cur);
          return dates[(i + 1) % dates.length];
        });
      }, 1400);
    }
    return () => clearInterval(timer.current);
  }, [playing, dates, setObsDate]);

  const vBias = { sst: 0, sss: -0.05, ssh: 0.05, ucur: -0.1, uwind: 0.1 }[variable] ?? 0;
  const aiBias = 0.14 + vBias;
  const glorysBias = 0.22 + vBias;
  const satBias = 0.08 + vBias;
  const bias = ({ ai: aiBias, glorys: glorysBias, satellite: satBias })[dataset] ?? aiBias;

  const dive = (dir) => setDepthIndex((i) => Math.max(0, Math.min(depths.length - 1, i + dir)));

  return (
    <motion.div
      initial={{ opacity: 0, scale: 1.04 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }}
      transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
      className="w-screen h-screen relative bg-[#03060f] overflow-hidden"
      data-testid="explorer-screen"
    >
      <div className={`absolute inset-0 bg-gradient-to-b ${ZONE_TINT[zone]} to-transparent pointer-events-none z-[1]`} />
      {compare ? (
        <div className="absolute inset-0 z-0 flex" data-testid="compare-view">
          <div className="relative w-1/2 h-full border-r border-cyan-400/40" data-testid="compare-view-ai">
            <OceanScene floats={floats} depths={depths} activeDepth={activeDepth} ramp={fieldRamp} bias={aiBias} phase={phase} freq={freq} selectedId={null} onSelect={onSelectFloat} showEddies={layers.eddies} showTrails={layers.trails} />
            <span className="absolute top-16 left-1/2 -translate-x-1/2 hud-panel rounded-sm px-3 py-1 font-mono text-[10px] text-cyan-300 uppercase tracking-widest">AI Reconstruction</span>
          </div>
          <div className="relative w-1/2 h-full" data-testid="compare-view-glorys">
            <OceanScene floats={floats} depths={depths} activeDepth={activeDepth} ramp={fieldRamp} bias={glorysBias} phase={phase} freq={freq} selectedId={null} onSelect={onSelectFloat} showEddies={layers.eddies} showTrails={layers.trails} />
            <span className="absolute top-16 left-1/2 -translate-x-1/2 hud-panel rounded-sm px-3 py-1 font-mono text-[10px] text-indigo-300 uppercase tracking-widest">GLORYS Reference</span>
          </div>
        </div>
      ) : (
        <div className="absolute inset-0 z-0">
          <OceanScene floats={floats} depths={depths} activeDepth={activeDepth} ramp={fieldRamp} bias={bias} phase={phase} freq={freq} selectedId={null} onSelect={onSelectFloat}
            diveSignal={diveSignal} onDepthChange={setDepthIndex} showEddies={layers.eddies} showTrails={layers.trails} />
        </div>
      )}

      {/* Top bar */}
      <div className="absolute top-0 left-0 right-0 z-20 flex items-center justify-between px-5 py-3">
        <div className="flex items-center gap-3">
          <button data-testid="btn-back-to-map" onClick={onBack} className="hud-panel glass-hover rounded-sm px-3 py-2 flex items-center gap-1.5 text-xs font-mono text-slate-200">
            <ChevronLeft size={14} /> Region
          </button>
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-sm bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center"><Waves size={16} className="text-cyan-300" /></div>
            <div>
              <h1 className="font-head text-sm font-extrabold text-slate-100 leading-none tracking-tight">INCOIS <span className="text-cyan-400">SUBSURFACE</span> EXPLORER</h1>
              <p className="text-[10px] font-mono text-slate-500 mt-0.5">North Indian Ocean · 5–30°N · 45–105°E</p>
            </div>
          </div>
        </div>
        <div className="hud-panel rounded-sm flex overflow-hidden">
          {[["explorer", "Explorer"], ["validation", "Model vs ARGO"], ["deep", "Deep Analysis"]].map(([k, l]) => (
            <button key={k} data-testid={`nav-tab-${k}`} onClick={() => setTab(k)}
              className={`px-4 py-2 text-[11px] font-mono uppercase tracking-wider glass-hover ${tab === k ? "bg-cyan-500 text-slate-900 font-bold" : "text-slate-300"}`}>{l}</button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <button data-testid="btn-dive" onClick={() => setDiveSignal((n) => n + 1)} disabled={compare}
            className="hud-panel glass-hover rounded-sm px-3 py-2 flex items-center gap-1.5 text-xs font-mono text-cyan-300 disabled:opacity-40"><ChevronsDown size={13} /> Fly-Through</button>
          <button data-testid="btn-compare" onClick={() => setCompare((c) => !c)}
            className={`hud-panel glass-hover rounded-sm px-3 py-2 flex items-center gap-1.5 text-xs font-mono ${compare ? "text-slate-900 bg-cyan-500 border-cyan-400" : "text-cyan-300"}`}><Columns2 size={13} /> Compare</button>
          <div className="hud-panel rounded-sm px-3 py-2 flex items-center gap-2 font-mono text-[11px] text-amber-300"><Sun size={13} /> {obsDate}</div>
          <button data-testid="btn-capture" onClick={() => toast.success("Frame captured to workspace")} className="hud-panel glass-hover rounded-sm px-3 py-2 flex items-center gap-1.5 text-xs font-mono text-cyan-300"><Camera size={13} /> Capture</button>
        </div>
      </div>

      {/* LEFT CONTROL PANEL */}
      <div className="absolute left-5 top-[68px] bottom-5 z-20 w-60 flex flex-col gap-3 overflow-y-auto pr-1">
        <div className="hud-panel rounded-sm p-3">
          <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400 mb-2 flex items-center gap-1.5"><Database size={12} className="text-cyan-400" /> Dataset</p>
          <div className="space-y-1.5">
            {config.datasets.map((d) => (
              <button key={d.key} data-testid={`dataset-${d.key}`} onClick={() => setDataset(d.key)}
                className={`w-full text-left px-2.5 py-2 rounded-sm border glass-hover ${dataset === d.key ? "bg-cyan-500/15 border-cyan-400 text-cyan-200" : "bg-slate-900/50 border-slate-700 text-slate-300"}`}>
                <span className="block text-xs font-semibold uppercase tracking-wide">{d.label}</span>
                <span className="block text-[9px] text-slate-500 leading-tight mt-0.5">{d.desc}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="hud-panel rounded-sm p-3">
          <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400 mb-2">Surface Variable</p>
          <div className="space-y-1">
            {config.variables.map((v) => (
              <button key={v.key} data-testid={`surface-variable-${v.key}`} onClick={() => setVariable(v.key)}
                className="w-full flex items-center gap-2 px-2 py-1.5 rounded-sm glass-hover text-left">
                <span className={`w-3.5 h-3.5 rounded-sm border flex items-center justify-center ${variable === v.key ? "bg-cyan-400 border-cyan-400" : "border-slate-600"}`}>
                  {variable === v.key && <span className="w-1.5 h-1.5 bg-slate-900 rounded-[1px]" />}
                </span>
                <span className={`text-xs font-mono ${variable === v.key ? "text-cyan-200" : "text-slate-400"}`}>{v.label}</span>
                <span className="ml-auto text-[9px] font-mono text-slate-600">{v.unit}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="hud-panel rounded-sm p-3">
          <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400 mb-2 flex items-center gap-1.5"><LayersIcon size={12} className="text-cyan-400" /> Layers</p>
          {[["isotherms", "Isotherm Volume"], ["eddies", "Mesoscale Eddies"], ["trails", "ARGO Trajectories"]].map(([k, l]) => (
            <label key={k} data-testid={`layer-toggle-${k}`} onClick={() => setLayers((s) => ({ ...s, [k]: !s[k] }))}
              className="flex items-center justify-between py-1.5 cursor-pointer glass-hover">
              <span className="text-xs text-slate-300">{l}</span>
              <span className={`w-8 h-4 rounded-full relative transition-colors ${layers[k] ? "bg-cyan-500" : "bg-slate-700"}`}>
                <span className={`absolute top-0.5 w-3 h-3 rounded-full bg-white transition-all ${layers[k] ? "left-4" : "left-0.5"}`} />
              </span>
            </label>
          ))}
          <div className="mt-2 pt-2 border-t border-slate-700/60 space-y-1">
            <div className="flex items-center gap-2 text-[9px] font-mono text-slate-400"><span className="w-2 h-2 rounded-full bg-[#ff8a3d]" /> Warm-core eddy · clockwise ↻</div>
            <div className="flex items-center gap-2 text-[9px] font-mono text-slate-400"><span className="w-2 h-2 rounded-full bg-[#3fd8ff]" /> Cold-core eddy · anti-clockwise ↺</div>
          </div>
        </div>
        <div className="hud-panel rounded-sm p-3">
          <div className="flex items-center justify-between mb-2">
            <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400">Observation Date</p>
            <button data-testid="playback-toggle" onClick={() => setPlaying((p) => !p)}
              className={`w-6 h-6 rounded-sm flex items-center justify-center glass-hover border ${playing ? "bg-cyan-500 text-slate-900 border-cyan-400" : "bg-slate-900/60 text-cyan-300 border-slate-700"}`}>
              {playing ? <Pause size={12} /> : <Play size={12} />}
            </button>
          </div>
          <select data-testid="observation-date-picker" value={obsDate} onChange={(e) => setObsDate(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-sm px-2 py-1.5 text-xs font-mono text-cyan-200 focus:border-cyan-400 outline-none">
            {dates.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
          <div className="mt-2 flex items-center gap-1" data-testid="date-timeline">
            {dates.map((d, i) => (
              <button key={d} onClick={() => setObsDate(d)}
                className={`h-1.5 flex-1 rounded-full transition-all ${i === dateIndex ? "bg-cyan-400 shadow-[0_0_6px_#00f2fe]" : "bg-slate-700 hover:bg-slate-500"}`} />
            ))}
          </div>
          <p className="text-[9px] font-mono text-slate-500 mt-1.5">{playing ? "▶ sweeping field day-by-day…" : `frame ${dateIndex + 1}/${dates.length}`}</p>
        </div>
        <Legend variable={varObj} ramp={fieldRamp} />
      </div>

      {/* VERTICAL DEPTH SLIDER (scroll to dive) */}
      <div
        className="absolute right-[300px] top-[68px] bottom-5 z-20 flex items-center pointer-events-none"
        data-testid="depth-slider"
      >
        <div
          onWheel={(e) => { e.preventDefault(); dive(e.deltaY > 0 ? 1 : -1); }}
          className="hud-panel rounded-sm p-2.5 flex flex-col items-center gap-1.5 pointer-events-auto reticle"
        >
          <p className="text-[9px] uppercase font-mono tracking-widest text-slate-400">Depth</p>
          <button data-testid="depth-up" disabled={depthIndex === 0} onClick={() => dive(-1)} className="text-cyan-300 disabled:text-slate-600 glass-hover"><ChevronUp size={16} /></button>
          <div className="flex flex-col-reverse gap-0.5 items-center">
            {depths.map((d, i) => (
              <button key={d} data-testid={`depth-marker-${d}`} onClick={() => setDepthIndex(i)} className="group flex items-center gap-1.5 justify-end">
                <span className={`font-mono text-[9px] w-9 text-right ${i === depthIndex ? "text-cyan-300 font-bold" : "text-slate-500"}`}>{d}m</span>
                <span className={`rounded-full transition-all ${i === depthIndex ? "w-4 h-2 bg-cyan-400 shadow-[0_0_8px_#00f2fe]" : "w-2 h-2 bg-slate-600 group-hover:bg-slate-400"}`} />
              </button>
            ))}
          </div>
          <button data-testid="depth-down" disabled={depthIndex === depths.length - 1} onClick={() => dive(1)} className="text-cyan-300 disabled:text-slate-600 glass-hover"><ChevronDown size={16} /></button>
          <p className="text-[8px] font-mono text-slate-500 mt-1 flex items-center gap-1"><MousePointerClick size={9} /> scroll</p>
        </div>
      </div>

      {/* FLOATING ZONE CONTROL */}
      <div className="absolute left-1/2 -translate-x-1/2 bottom-5 z-20 hud-panel rounded-sm p-1.5 flex gap-1" data-testid="zone-control">
        {config.zones.map((z) => (
          <button key={z.key} data-testid={`zone-control-${z.key}`} onClick={() => setZone(z.key)}
            className={`px-3 py-1.5 rounded-sm text-[10px] font-mono glass-hover ${zone === z.key ? "bg-cyan-500 text-slate-900 font-bold" : "text-slate-300"}`}>
            {z.label}<span className="block text-[8px] opacity-70">{z.range}</span>
          </button>
        ))}
      </div>

      {/* RIGHT INSTRUMENT PANEL */}
      <div className="absolute right-5 top-[68px] bottom-5 z-20 w-72 hud-panel rounded-sm flex flex-col" data-testid="instrument-panel">
        <div className="p-3 border-b border-cyan-500/20">
          <p className="text-[10px] uppercase font-mono tracking-widest text-slate-300 flex items-center gap-1.5"><Radio size={12} className="text-amber-300" /> {tab === "validation" ? "Basin Skill" : "Instruments"}</p>
          <p className="text-[10px] text-slate-500 mt-1">{tab === "validation" ? "AI reconstruction vs ARGO/GLORYS" : "Select an ARGO float to open its depth cuboid"}</p>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
          {tab === "validation" ? <PerfList floats={floats} /> : floats.map((f, idx) => (
            <button key={f.id} data-testid={`argo-float-card-${f.id}`} onClick={() => onSelectFloat(f.id)}
              className="w-full text-left p-2.5 rounded-sm bg-slate-900/50 border border-slate-700 glass-hover group">
              <div className="flex items-center justify-between mb-1">
                <span className="font-mono text-xs text-cyan-200">ARGO #{String(idx + 1).padStart(3, "0")} · {f.id}</span>
                <span className={`text-[9px] font-mono px-1.5 py-0.5 rounded-sm ${f.status === "Active" ? "bg-emerald-500/15 text-emerald-300" : "bg-amber-500/15 text-amber-300"}`}>{f.status}</span>
              </div>
              <div className="flex items-center justify-between font-mono text-[10px] text-slate-400">
                <span>{f.lat.toFixed(2)}°N · {f.lon.toFixed(2)}°E</span>
                <span className="text-slate-500">↓{f.deepestProfile}m</span>
              </div>
              <div className="flex items-center justify-between mt-1">
                <span className="text-[9px] text-slate-500">{f.sea}</span>
                <span className="flex items-center gap-0.5 text-[10px] text-cyan-400 opacity-0 group-hover:opacity-100 transition-opacity">Analyze <ArrowUpRight size={11} /></span>
              </div>
            </button>
          ))}
        </div>
      </div>
    </motion.div>
  );
}

function PerfList({ floats }) {
  const avgRmse = (floats.reduce((s, f) => s + f.overallRmse, 0) / floats.length).toFixed(3);
  const avgCorr = (floats.reduce((s, f) => s + f.overallCorr, 0) / floats.length).toFixed(3);
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 gap-2">
        <div className="p-2.5 rounded-sm bg-slate-900/50 border border-slate-700">
          <p className="text-[9px] uppercase font-mono text-slate-500">Basin RMSE</p>
          <p className="font-mono text-lg text-cyan-300">{avgRmse}<span className="text-xs text-slate-500"> °C</span></p>
        </div>
        <div className="p-2.5 rounded-sm bg-slate-900/50 border border-slate-700">
          <p className="text-[9px] uppercase font-mono text-slate-500">Mean Corr (r)</p>
          <p className="font-mono text-lg text-emerald-300">{avgCorr}</p>
        </div>
      </div>
      {floats.map((f) => (
        <div key={f.id} className="p-2 rounded-sm bg-slate-900/40 border border-slate-800 flex items-center justify-between font-mono text-[10px]">
          <span className="text-slate-300">{f.id}</span>
          <span className="text-cyan-300">RMSE {f.overallRmse}</span>
          <span className="text-emerald-300">r {f.overallCorr}</span>
        </div>
      ))}
    </div>
  );
}
