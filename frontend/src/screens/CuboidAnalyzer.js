import { useCallback, useEffect, useState, useMemo } from "react";
import { motion } from "framer-motion";
import { ChevronLeft, ChevronUp, ChevronDown, Download, Waypoints, Loader2, AlertCircle, Maximize2, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine, ReferenceArea, BarChart, Bar, Cell, Legend as RLegend } from "recharts";
import DepthCuboid from "@/three/DepthCuboid";
import { fetchProfileAt, fetchValidation, fetchMeta } from "@/lib/api";
import { fetchArgoProfile, fetchReferenceProfile, splitOf } from "@/lib/okeanos";
import { sampleColor, normalize, PALETTES } from "@/lib/palette";
import ExpandModal from "@/components/hud/ExpandModal";

const AXIS = { fontSize: 10, fontFamily: "JetBrains Mono", fill: "#94a3b8" };
const fmt = (v, digits = 2) => (v == null || !Number.isFinite(v) ? "—" : v.toFixed(digits));

/* The band the problem statement locates the operational value in. */
const THERMOCLINE = [50, 200];

const SERIES = {
  ai: { color: "#00f0ff", label: "Reconstruction" },
  glorys: { color: "#94a3b8", label: "GLORYS (training target)" },
  argo: { color: "#ffb800", label: "INCOIS gridded ARGO (observed)" },
};

/** 2nd-98th percentile of the finite values, with a floor on the span.
 *
 * A fixed 0-32 degC scale puts every level below 300 m into one flat blue.
 * The floor stops a nearly isothermal column from being stretched into a
 * rainbow of noise. */
function stretch(values, minSpan = 4) {
  const v = values.filter((x) => x != null && Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return [0, 32];
  const at = (q) => v[Math.min(v.length - 1, Math.max(0, Math.round(q * (v.length - 1))))];
  let lo = at(0.02);
  let hi = at(0.98);
  if (hi - lo < minSpan) {
    const mid = (hi + lo) / 2;
    lo = mid - minSpan / 2;
    hi = mid + minSpan / 2;
  }
  // Rounded outward to a half degree. Recharts renders a domain endpoint as a
  // tick verbatim, so an unrounded bound prints as "28.175024032592773".
  return [Math.floor(lo * 2) / 2, Math.ceil(hi * 2) / 2];
}

/** Join the three columns on depth, never on array index.
 *
 * All three are on the same 15 standard depths today. A positional join would
 * still be how a 5 m observation silently ends up plotted at 0 m the first
 * time one of them ships a different level set. */
function mergeProfiles(ai, glorys, argo) {
  const byDepth = new Map();
  const put = (rows, key, read) => {
    (rows || []).forEach((r) => {
      const d = read(r);
      if (d == null) return;
      const row = byDepth.get(d) || { depth: d, ai: null, glorys: null, argo: null };
      row[key] = r.temp_c != null && Number.isFinite(r.temp_c) ? r.temp_c
        : (r.ai != null && Number.isFinite(r.ai) ? r.ai : null);
      byDepth.set(d, row);
    });
  };
  put(ai, "ai", (r) => r.depth);
  put(glorys, "glorys", (r) => r.depth_m);
  put(argo, "argo", (r) => r.depth_m);

  return [...byDepth.values()]
    .sort((a, b) => a.depth - b.depth)
    .map((r) => ({
      ...r,
      dAiArgo: r.ai != null && r.argo != null ? r.ai - r.argo : null,
      dGlorysArgo: r.glorys != null && r.argo != null ? r.glorys - r.argo : null,
      dAiGlorys: r.ai != null && r.glorys != null ? r.ai - r.glorys : null,
    }));
}

/** The badge beside a slab, painted from the same ramp and the same range. */
function badgeColor(value, range, ramp) {
  if (value == null || !Number.isFinite(value)) return "#334155";
  const palette = PALETTES[ramp] || PALETTES.thermal;
  const [r, g, b] = sampleColor(normalize(value, range[0], range[1]), palette);
  return `rgb(${r},${g},${b})`;
}

function Stat({ label, value, tone, small }) {
  return (
    <div className="bg-slate-900/50 border border-slate-800 rounded-md px-2 py-1.5">
      <p className="text-[8px] uppercase font-mono text-slate-500 tracking-wider mb-0.5">{label}</p>
      <p className={`font-mono ${small ? "text-xs mt-0.5" : "text-xs mt-0.5"} ${tone}`}>{value}</p>
    </div>
  );
}


/* ------------------------------------------------------------------ */
/* Basin-wide skill charts, opened on demand                           */
/* ------------------------------------------------------------------ */

const SKILL_CHARTS = [
  { key: "rmse", label: "RMSE", title: "Depth-wise RMSE (°C)", kind: "bar", accent: "#00f0ff" },
  { key: "bias", label: "Bias", title: "Bias (°C) · + = warm", kind: "bar", accent: "#ffb800" },
  { key: "correlation", label: "Correlation", title: "Correlation", kind: "line", accent: "#10b981" },
];

const TOOLTIP_STYLE = {
  background: "#021124", border: "1px solid rgba(0,240,255,0.4)",
  borderRadius: 8, fontFamily: "JetBrains Mono", fontSize: 12,
};
// Recharts colours each tooltip row by its series fill. These bars are coloured
// per depth through <Cell>, so the series has no fill and the text came out
// near-black on a dark box. Set it explicitly.
const TOOLTIP_LABEL = { color: "#e2e8f0", fontWeight: 700, marginBottom: 4 };
const TOOLTIP_ITEM = { color: "#e2e8f0" };

/**
 * One metric by depth, reconstruction beside GLORYS.
 *
 * Depth runs along X, as the old panel had it, with `interval={0}` so all
 * fifteen levels get a tick instead of recharts dropping 300 m and 700 m for
 * space. The selected level is drawn at full strength and the rest dimmed.
 */
function SkillChart({ chart, stats, activeDepth, onPick, height }) {
  const data = stats.map((r) => ({
    depth: r.depth,
    unet: r.models?.unet?.[chart.key] ?? r[chart.key] ?? null,
    glorys: r.models?.glorys?.[chart.key] ?? null,
  }));
  const axis = { ...AXIS, fontSize: 9 };
  const pick = (e) => {
    const i = data.findIndex((d) => d.depth === Number(e?.activeLabel));
    if (i >= 0) onPick(i);
  };
  const common = [
    <CartesianGrid key="g" stroke="rgba(255,255,255,0.06)" vertical={false} />,
    <XAxis key="x" dataKey="depth" tick={axis} interval={0} axisLine={{ stroke: "#334155" }} tickLine={false} />,
    <YAxis key="y" tick={axis} axisLine={false} tickLine={false} width={34}
      domain={chart.key === "correlation" ? [0.6, 1] : ["auto", "auto"]} />,
    <Tooltip
      key="t"
      contentStyle={TOOLTIP_STYLE}
      labelStyle={TOOLTIP_LABEL}
      itemStyle={TOOLTIP_ITEM}
      cursor={{ fill: "rgba(0,240,255,0.06)" }}
      labelFormatter={(d) => `${d} m`}
      formatter={(v, n) => [v == null ? "no observation" : v.toFixed(3), n === "unet" ? "Reconstruction" : "GLORYS"]}
    />,
  ];

  return (
    <ResponsiveContainer width="100%" height={height}>
      {chart.kind === "bar" ? (
        <BarChart data={data} margin={{ top: 6, right: 4, bottom: 0, left: -12 }} barGap={1} onClick={pick}>
          {common}
          {chart.key === "bias" && <ReferenceLine y={0} stroke="#64748b" />}
          <Bar dataKey="unet" fill={chart.accent} radius={[2, 2, 0, 0]} isAnimationActive={false}>
            {data.map((d) => (
              <Cell key={d.depth} fill={chart.accent} fillOpacity={d.depth === activeDepth ? 1 : 0.45} />
            ))}
          </Bar>
          <Bar dataKey="glorys" fill="#94a3b8" radius={[2, 2, 0, 0]} isAnimationActive={false}>
            {data.map((d) => (
              <Cell key={d.depth} fill="#94a3b8" fillOpacity={d.depth === activeDepth ? 0.9 : 0.35} />
            ))}
          </Bar>
        </BarChart>
      ) : (
        <LineChart data={data} margin={{ top: 6, right: 8, bottom: 0, left: -12 }} onClick={pick}>
          {common}
          <ReferenceLine x={activeDepth} stroke="#00f0ff" strokeDasharray="3 3" />
          <Line dataKey="glorys" stroke="#94a3b8" strokeWidth={1.4} dot={{ r: 2 }} connectNulls={false} isAnimationActive={false} />
          <Line dataKey="unet" stroke={chart.accent} strokeWidth={2.2} dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />
        </LineChart>
      )}
    </ResponsiveContainer>
  );
}

function SkillCharts({ stats, activeDepth, onPick }) {
  const [open, setOpen] = useState(() => new Set());
  const [expanded, setExpanded] = useState(false);
  const toggle = (k) => setOpen((prev) => {
    const next = new Set(prev);
    if (next.has(k)) next.delete(k); else next.add(k);
    return next;
  });

  return (
    <div className="shrink-0">
      <div className="flex items-center gap-1.5">
        {SKILL_CHARTS.map((c) => (
          <button
            key={c.key}
            data-testid={`toggle-chart-${c.key}`}
            onClick={() => toggle(c.key)}
            className={`hud-btn flex-1 rounded-md py-1.5 text-[10px] uppercase tracking-widest font-bold ${open.has(c.key) ? "active" : "text-slate-200"}`}
            style={open.has(c.key) ? { color: c.accent } : undefined}
          >
            {c.label}
          </button>
        ))}
        <button
          data-testid="expand-skill-charts"
          onClick={() => setExpanded(true)}
          className="hud-btn rounded-md p-1.5 text-cyan-300"
          title="All three charts, full size"
        >
          <Maximize2 size={12} />
        </button>
      </div>

      {SKILL_CHARTS.filter((c) => open.has(c.key)).map((c) => (
        <div key={c.key} className="mt-3" data-testid={`chart-${c.key}`}>
          <div className="text-[10px] uppercase font-mono tracking-widest mb-1" style={{ color: c.accent }}>
            {c.title}
          </div>
          <SkillChart chart={c} stats={stats} activeDepth={activeDepth} onPick={onPick} height={150} />
        </div>
      ))}

      {open.size > 0 && (
        <div className="flex items-center gap-3 mt-1.5 text-[10px] font-mono text-slate-300">
          <span className="flex items-center gap-1"><span className="inline-block w-2.5 h-2.5 rounded-sm bg-cyan-400" /> Reconstruction</span>
          <span className="flex items-center gap-1"><span className="inline-block w-2.5 h-2.5 rounded-sm bg-slate-400" /> GLORYS</span>
        </div>
      )}

      <ExpandModal
        open={expanded}
        onClose={() => setExpanded(false)}
        testId="skill-charts-modal"
        title="Skill against independent ARGO"
        subtitle="Basin-wide, 24 months · reconstruction beside GLORYS · 0 m has no observation"
      >
        <div className="grid gap-6 lg:grid-cols-3">
          {SKILL_CHARTS.map((c) => (
            <div key={c.key} className="bg-black/20 border border-white/5 rounded-lg p-4">
              <div className="text-xs uppercase font-mono tracking-widest mb-2" style={{ color: c.accent }}>{c.title}</div>
              <SkillChart chart={c} stats={stats} activeDepth={activeDepth} onPick={onPick} height={320} />
            </div>
          ))}
        </div>
      </ExpandModal>
    </div>
  );
}

export default function CuboidAnalyzer({ point, ramp, onBack }) {
  const [data, setData] = useState(null);
  const [glorys, setGlorys] = useState(null);
  const [argo, setArgo] = useState(null);
  const [meta, setMeta] = useState(null);
  const [skill, setSkill] = useState(null);
  const [skillMeta, setSkillMeta] = useState(null);
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [active, setActive] = useState(0);
  const [expandedGraph, setExpandedGraph] = useState(false);
  const [mobileInfoOpen, setMobileInfoOpen] = useState(false);

  /* The default is an *example*, and the screen says so. It used to be a
   * literal 2022-06-15 presented exactly like a point the user had chosen -
   * and a hardcoded date 404s the moment the served range moves, which on the
   * deployed box is three years wide. */
  const isDefaultPoint = !point || point.lat == null;
  const target = useMemo(() => (
    isDefaultPoint
      ? { lat: 15.0, lon: 88.0, date: meta?.timesteps?.[Math.floor((meta.timesteps.length || 1) / 2)] || "2022-06-15" }
      : point
  ), [isDefaultPoint, point, meta]);

  const retry = useCallback(() => { setError(null); setAttempt((a) => a + 1); }, []);

  useEffect(() => {
    let live = true;
    setError(null);

    /* The stage gate this screen never had. `api.fetchMeta` refuses an
     * untrained checkpoint and refuses Stage A - GLORYS predicting GLORYS,
     * which CLAUDE.md says may never be presented as a result. The map went
     * through that check and this screen did not, so a Stage A service
     * rendered here with no warning at all. */
    fetchMeta()
      .then((m) => {
        if (!live) return;
        setMeta(m);
      })
      .catch((e) => live && setError(e.message || String(e)));
    return () => { live = false; };
  }, [attempt]);

  useEffect(() => {
    if (!meta) return;
    let live = true;
    const { lat, lon, date } = target;

    fetchProfileAt(target)
      .then((d) => live && setData(d))
      .catch((e) => live && setError(e.message || "Failed to load the reconstruction."));

    /* The two comparison columns. Neither is required: GLORYS is absent for
     * years whose target file is not on the box, and ARGO reports its own
     * absence with a reason. A failure in either must not take the screen
     * down with it. */
    fetchReferenceProfile(date, lat, lon)
      .then((r) => live && setGlorys(r))
      .catch((e) => live && setGlorys({ unavailable: true, reason: `GLORYS: ${e.message}` }));
    fetchArgoProfile(date, lat, lon)
      .then((r) => live && setArgo(r))
      // The real reason, not "did not answer": a backend without this endpoint
      // returns 404, and that points at a stale deploy rather than a dead server.
      .catch((e) => live && setArgo({ available: false, reason: `ARGO: ${e.message}` }));

    // Basin-wide, and deliberately not passed this point: the panel below says
    // "not measured at this point", and it used to say that while showing
    // numbers the API had scaled by a sine of these very coordinates.
    fetchValidation()
      .then((v) => {
        if (!live) return;
        setSkill(v.stats || []);
        setSkillMeta(v.meta || null);
      })
      .catch(() => live && setSkill([]));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [meta, target.lat, target.lon, target.date]);

  const rows = useMemo(
    () => mergeProfiles(data?.profile, glorys?.profile, argo?.available ? argo.profile : null),
    [data, glorys, argo],
  );

  const thermoclineIdx = useMemo(() => {
    if (!rows.length) return 0;
    let maxg = 0, idx = 0;
    for (let i = 1; i < rows.length; i++) {
      const a = rows[i - 1].ai, b = rows[i].ai;
      if (a == null || b == null) continue;
      const g = (a - b) / (rows[i].depth - rows[i - 1].depth || 1);
      if (g > maxg) { maxg = g; idx = i; }
    }
    return idx;
  }, [rows]);

  // Stretched over every column on screen, so the three series and the slabs
  // share one scale and can be read against each other.
  const range = useMemo(
    () => stretch(rows.flatMap((r) => [r.ai, r.glorys, r.argo])),
    [rows],
  );

  if (error) {
    return (
      <div data-testid="cuboid-error" className="w-screen h-screen flex flex-col items-center justify-center bg-[#01050a] relative px-8">
        <button onClick={onBack} className="absolute top-6 left-6 hud-panel px-4 py-2 rounded-full flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-slate-300 hover:text-white transition-colors z-50">
          <ChevronLeft size={16} /> Back
        </button>
        <AlertCircle className="h-8 w-8 text-rose-400 mb-4" />
        <p className="font-mono text-rose-300 text-xs uppercase tracking-widest mb-2">Cannot show this profile</p>
        <p className="font-mono text-slate-400 text-[11px] max-w-lg text-center leading-relaxed mb-5">{error}</p>
        <button onClick={retry} className="hud-btn px-4 py-2 rounded-full flex items-center gap-2 text-[10px] uppercase tracking-widest font-bold text-cyan-300">
          <RefreshCw size={12} /> Retry
        </button>
      </div>
    );
  }

  // `rows` is empty until the reconstruction lands. Indexing it before then is
  // how this screen used to throw rather than show a spinner.
  if (!data || !rows.length) {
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

  const idx = Math.min(active, rows.length - 1);
  const layer = rows[idx];
  const split = meta?.splits ? splitOf(target.date, meta.splits) : null;
  const scoredWindow = skillMeta
    ? target.date.slice(0, 7) >= skillMeta.first_month && target.date.slice(0, 7) <= skillMeta.last_month
    : true;

  const exportJson = () => {
    const payload = {
      date: data.date, lat: data.lat, lon: data.lon,
      split, is_default_point: isDefaultPoint,
      columns: {
        ai: "Okeanos U-Net reconstruction, daily 0.25 deg",
        glorys: glorys?.source || "GLORYS12V1 reanalysis (training target, not an observation)",
        argo: argo?.available
          ? `${argo.source} - ${argo.month} monthly mean at ${argo.cell.lat}N ${argo.cell.lon}E`
          : `unavailable: ${argo?.reason || "not fetched"}`,
      },
      note: "Differences between columns are arithmetic at one cell in one month, not skill metrics. Basin-wide skill is in reports/argo_validation.csv.",
      profile: rows,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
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
      <LineChart layout="vertical" data={rows} margin={{ top: 5, right: 12, bottom: 5, left: -10 }}>
        <CartesianGrid stroke="rgba(255,255,255,0.05)" strokeDasharray="2 4" />
        {/* Stretched to the data, not pinned to 0-32. */}
        <XAxis type="number" domain={range} tickFormatter={(v) => v.toFixed(1)} tick={AXIS} axisLine={{ stroke: "#334155" }} tickLine={false} label={{ value: "°C", position: "insideBottomRight", fill: "#64748b", fontSize: 10 }} />
        <YAxis type="number" dataKey="depth" domain={[0, 1000]} tick={AXIS} axisLine={{ stroke: "#334155" }} tickLine={false} width={38} label={{ value: "m", position: "insideTopLeft", fill: "#64748b", fontSize: 10 }} />
        <Tooltip
          contentStyle={{ background: "rgba(2,17,36,0.95)", border: "1px solid rgba(0,240,255,0.3)", borderRadius: 8, fontFamily: "JetBrains Mono", fontSize: 11 }}
          labelStyle={{ color: "#94a3b8" }}
          formatter={(v, n) => [v == null ? "—" : `${v.toFixed(2)} °C`, SERIES[n]?.label ?? n]}
          labelFormatter={(d) => `${d} m`}
        />
        {!hideLegend && <RLegend wrapperStyle={{ fontSize: 10, fontFamily: "JetBrains Mono" }} formatter={(n) => SERIES[n]?.label ?? n} />}
        <ReferenceArea y1={THERMOCLINE[0]} y2={THERMOCLINE[1]} fill="rgba(255,184,0,0.05)" stroke="none" />
        <ReferenceLine y={rows[thermoclineIdx]?.depth} stroke="#f59e0b" strokeDasharray="4 3" label={{ value: "thermocline", fill: "#f59e0b", fontSize: 9, position: "right" }} />
        <ReferenceLine y={layer.depth} stroke="#00f2fe" strokeWidth={1} />
        <Line dataKey="glorys" name="glorys" stroke={SERIES.glorys.color} strokeWidth={1.4} dot={false} connectNulls={false} isAnimationActive={false} />
        {/* `connectNulls={false}`: ARGO's gaps are real. Floats do not sample
            every 1 degree cell every month, and a line drawn straight across a
            gap asserts an observation that was never made. */}
        <Line dataKey="argo" name="argo" stroke={SERIES.argo.color} strokeWidth={1.8} strokeDasharray="5 3" dot={{ r: 2.5 }} connectNulls={false} isAnimationActive={false} />
        <Line dataKey="ai" name="ai" stroke={SERIES.ai.color} strokeWidth={2} connectNulls={false} dot={(props) => {
          const { cx, cy, index } = props;
          if (cx == null || cy == null || Number.isNaN(cx) || Number.isNaN(cy)) return null;
          return <circle key={index} cx={cx} cy={cy} r={index === idx ? 5 : 2} fill={index === idx ? "#fff" : "#00f0ff"} stroke={index === idx ? "#00f0ff" : "none"} strokeWidth={2} style={{ cursor: "pointer" }} onClick={() => setActive(index)} />;
        }} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  );

  return (
    <motion.div
      /* No `exit`. App.js wraps the screens in `<AnimatePresence mode="wait">`,
       * which holds the next screen back until the outgoing one finishes
       * exiting - and framer-motion 11 never reports that under React 19. This
       * was the only screen with an exit animation, which made it a dead end:
       * Back and 2D Map both did nothing once you were here. */
      initial={{ opacity: 0 }} animate={{ opacity: 1 }}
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

      {/* Mobile Info Overlay.
          Not wrapped in AnimatePresence: framer-motion 11 does not unmount
          exiting children under React 19, and this one is `fixed inset-0
          z-[100]` - left mounted it swallows every touch in the app. */}
      {mobileInfoOpen && (
        <motion.div 
          initial={{ y: "100%" }} animate={{ y: 0 }} transition={{ type: "spring", damping: 25, stiffness: 200 }}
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
              <div className="font-mono text-slate-400 text-xs">{rows.length} levels</div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Depth Range</div>
              <div className="font-mono text-slate-400 text-xs">{rows[0].depth}–{rows[rows.length - 1].depth} m</div>
            </div>
          </div>
          {isDefaultPoint && (
            <div data-testid="point-is-default" className="mt-3 flex items-start gap-1.5 bg-amber-400/10 border border-amber-400/20 rounded p-2">
              <AlertCircle className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />
              <p className="text-[9px] text-amber-200 leading-tight">
                Example location — no point was selected. Pick one on the map to analyse it.
              </p>
            </div>
          )}
          {split && (
            <p className="mt-2 text-[9px] font-mono text-slate-500 leading-tight">
              {target.date} is in the <span className="text-slate-300">{split}</span> split.
              {split === "train" && " The model was fitted on this year, so this is a fit, not a prediction."}
            </p>
          )}
          
          <div className="text-sm font-mono font-bold text-white mt-2 mb-4 uppercase tracking-widest border-b border-white/10 pb-2 flex items-center gap-2">
            <div className="w-1.5 h-3.5 rounded-full bg-cyan-400"></div> Active Layer: {layer.depth} m
          </div>

          <div className="grid grid-cols-3 gap-2 mb-6">
            <Stat label="Recon" value={layer.ai == null ? "—" : `${fmt(layer.ai)}°`} tone="text-cyan-300" />
            <Stat label="GLORYS" value={layer.glorys == null ? "—" : `${fmt(layer.glorys)}°`} tone="text-slate-300" />
            <Stat label="ARGO" value={layer.argo == null ? "—" : `${fmt(layer.argo)}°`} tone="text-amber-300" />
          </div>

          <div className="flex-1 min-h-[300px] mt-2 mb-8 bg-white/5 border border-white/10 rounded-xl p-3">
            <div className="flex items-center justify-between mb-2">
              <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400">Temperature vs Depth</p>
            </div>
            {renderProfileChart(true)}
          </div>
        </motion.div>
      )}

      <div className="absolute inset-0">
        <DepthCuboid profile={rows} activeIndex={idx} onSelect={setActive} ramp={ramp} range={range} />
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
              <div className="font-mono text-slate-400 text-xs">{rows.length} levels</div>
            </div>
            <div>
              <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-0.5 font-bold">Depth Range</div>
              <div className="font-mono text-slate-400 text-xs">{rows[0].depth}–{rows[rows.length - 1].depth} m</div>
            </div>
          </div>
          {isDefaultPoint && (
            <div data-testid="point-is-default" className="mt-3 flex items-start gap-1.5 bg-amber-400/10 border border-amber-400/20 rounded p-2">
              <AlertCircle className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />
              <p className="text-[9px] text-amber-200 leading-tight">
                Example location — no point was selected. Pick one on the map to analyse it.
              </p>
            </div>
          )}
          {split && (
            <p className="mt-2 text-[9px] font-mono text-slate-500 leading-tight">
              {target.date} is in the <span className="text-slate-300">{split}</span> split.
              {split === "train" && " The model was fitted on this year, so this is a fit, not a prediction."}
            </p>
          )}
          {data.isSynthetic && (
            <div className="mt-3 flex items-start gap-1.5 bg-rose-500/10 border border-rose-500/20 rounded p-2">
              <AlertCircle className="h-3.5 w-3.5 text-rose-400 shrink-0 mt-0.5" />
              <p className="text-[9px] text-rose-300 leading-tight">This region uses an untrained fallback model. Outputs are synthetic.</p>
            </div>
          )}
        </div>

        <div className="hud-panel p-4 shrink-0 flex flex-col">
          <div className="flex items-center gap-2 mb-3 shrink-0">
            <div className="w-1 h-2.5 rounded-full bg-cyan-400"></div>
            <div className="text-[10px] uppercase font-bold tracking-widest text-cyan-300">Active Layer</div>
          </div>
          
          <div className="flex items-center justify-between mb-3 bg-white/5 border border-white/10 rounded-lg p-2 shrink-0">
            <span className="font-mono text-base font-bold text-cyan-100">{layer.depth} m</span>
            {/* One colormap. The badge used `colormap.js` (a turbo ramp
                normalised over 3.8-32) while the slab beside it used
                `palette.js` (thermal over 0-32) - the same number in two
                colours on one screen. */}
            <span className="font-mono text-[10px] px-2 py-0.5 rounded font-bold" style={{ background: badgeColor(layer.ai, range, ramp), color: "#04121f" }}>Level {idx + 1}</span>
          </div>

          <div className="grid grid-cols-3 gap-2 shrink-0">
            <Stat label="Recon" value={layer.ai == null ? "—" : `${fmt(layer.ai)}°`} tone="text-cyan-300" small />
            <Stat label="GLORYS" value={layer.glorys == null ? "—" : `${fmt(layer.glorys)}°`} tone="text-slate-300" small />
            <Stat label="ARGO" value={layer.argo == null ? "—" : `${fmt(layer.argo)}°`} tone="text-amber-300" small />
          </div>

          {glorys?.unavailable && glorys.reason && (
            <div data-testid="glorys-unavailable" className="mt-2 text-[10px] font-mono text-amber-200 leading-snug bg-amber-400/[0.05] border border-amber-400/20 rounded p-2 shrink-0">
              {glorys.reason}
            </div>
          )}
          {argo && !argo.available && argo.reason && (
            <div data-testid="argo-unavailable" className="mt-2 text-[9px] font-mono text-amber-300/80 leading-snug bg-amber-400/[0.05] border border-amber-400/20 rounded p-2 shrink-0">
              {argo.reason}
            </div>
          )}

          {idx === thermoclineIdx && (
            <div className="mt-2.5 flex items-center gap-1.5 text-[9px] font-mono text-amber-300 shrink-0">
              <Waypoints size={10} /> Thermocline — steepest temperature gradient
            </div>
          )}
          {idx === 0 && (
            <div className="mt-2.5 text-[9px] font-mono text-slate-500 leading-tight shrink-0">
              0 m is close to the SST input restated; the thermocline is where the reconstruction earns its skill.
            </div>
          )}

          <div className="mt-3 flex flex-col border-t border-white/5 pt-3">
            <div className="flex items-center justify-between mb-2">
              <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400">Temperature vs Depth · 0–1000 m</p>
              <button onClick={() => setExpandedGraph(true)} className="text-cyan-400 hover:text-cyan-200 transition-colors" title="Expand Graph">
                <Maximize2 size={12} />
              </button>
            </div>
            {/* A fixed height, not whatever the cards above leave over. */}
            <div className="h-[280px]">
              {renderProfileChart(true)}
            </div>
          </div>
        </div>
      </div>

      {/* Right Panel */}
      <div className="absolute right-6 top-24 bottom-24 w-[380px] flex flex-col gap-4 z-40 overflow-y-auto hidden-scrollbar pointer-events-auto">
        <div className="hud-panel p-5 flex flex-col shrink-0">
          <div className="flex items-center gap-2 mb-1 shrink-0">
            <div className="w-1 h-3 rounded-full bg-cyan-400"></div>
            <div className="label-caps text-cyan-300">Skill vs ARGO by depth</div>
          </div>
          <p className="text-[10px] font-mono text-slate-300 mb-3 leading-snug shrink-0">
            Basin-wide, U-Net Stage B against independent{" "}
            <span className="text-slate-400">{skillMeta?.product || "gridded ARGO"}</span>
            {skillMeta?.matched_months
              ? ` over ${skillMeta.matched_months} months (${skillMeta.first_month}–${skillMeta.last_month})`
              : ""}
            . From <span className="text-slate-400">reports/argo_validation.csv</span>. Not measured at this point.
          </p>
          {/* The cube covers 2004-2026, so an observed profile exists for a
              date the frozen 24-month scoring never touched. Without this line
              the panel on the right silently describes a different period from
              the one on the left. */}
          {!scoredWindow && skillMeta && (
            <p data-testid="outside-scored-window" className="text-[9px] font-mono text-amber-300/80 mb-3 leading-snug shrink-0 bg-amber-400/[0.05] border border-amber-400/20 rounded p-2">
              {target.date} is outside the scored window. The observed profile on the left is
              for this month; the numbers below are from {skillMeta.first_month}–{skillMeta.last_month}.
            </p>
          )}
          
          {skill === null && <p className="font-mono text-[10px] text-slate-500">Loading…</p>}
          {skill && skill.length === 0 && <p className="font-mono text-[10px] text-slate-500">Validation report unavailable.</p>}
          {skill && skill.length > 0 && (
            <div className="flex flex-col gap-4">
              <SkillCharts stats={skill} activeDepth={layer.depth} onPick={setActive} />
              <div className="rounded bg-black/20 border border-white/5">
                <table className="w-full font-mono text-[11px]">
                  <thead className="sticky top-0 bg-[#021124] border-b border-white/10 z-10">
                    <tr className="text-slate-200 text-left">
                      <th className="py-2 pl-3">m</th>
                      <th>RMSE</th>
                      <th>r</th>
                      <th>bias</th>
                    </tr>
                  </thead>
                  <tbody>
                    {skill.map((s, i) => (
                      <tr key={s.depth} onClick={() => setActive(i)} data-testid={`skill-row-${s.depth}`}
                        className={`cursor-pointer transition-colors ${s.depth === layer.depth ? "text-cyan-300 bg-cyan-500/10" : "text-slate-200 hover:bg-white/5"}`}>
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
        <button data-testid="layer-up" onClick={() => setActive(Math.max(0, idx - 1))} disabled={idx === 0} className="hud-btn p-2 rounded-full disabled:opacity-30">
          <ChevronUp size={16} />
        </button>
        <div className="flex flex-col items-center px-4 border-x border-white/10">
          <span className="label-caps mb-0.5">Depth</span>
          <span className="font-mono text-cyan-300 text-base font-bold w-16 text-center">{layer.depth}m</span>
        </div>
        <button data-testid="layer-down" onClick={() => setActive(Math.min(rows.length - 1, idx + 1))} disabled={idx === rows.length - 1} className="hud-btn p-2 rounded-full disabled:opacity-30">
          <ChevronDown size={16} />
        </button>
      </div>

      <ExpandModal
        open={expandedGraph}
        onClose={() => setExpandedGraph(false)}
        testId="cuboid-graph-modal"
        title="Temperature vs depth"
        subtitle={`${data.lat.toFixed(2)}°N ${data.lon.toFixed(2)}°E · ${data.date} · reconstruction, GLORYS and observed ARGO`}
      >
        <div className="h-full min-h-[420px] bg-black/20 rounded-lg p-4 border border-white/5">
          {renderProfileChart(false)}
        </div>
      </ExpandModal>

    </motion.div>
  );
}
