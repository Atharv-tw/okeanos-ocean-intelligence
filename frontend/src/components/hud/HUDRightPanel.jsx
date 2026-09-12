import { useEffect, useState } from "react";
import { fetchValidation } from "@/lib/api";
import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, BarChart, Bar,
} from "recharts";



/** Mean over the depths that have a measurement.
 *
 * `null` is how the API says "not measured here" - the 0 m level has no ARGO
 * comparison. Summing it arithmetically turns it into 0, which for RMSE and
 * bias reads as a perfect score and for correlation as no skill at all. Both
 * were wrong by a fifteenth. */
function meanOf(stats, key) {
  const values = stats.map((row) => row[key]).filter((v) => typeof v === "number" && isFinite(v));
  if (!values.length) return null;
  return values.reduce((a, b) => a + b, 0) / values.length;
}

function fmt(v) {
  return v == null ? "—" : v.toFixed(2);
}

function ValidationView({ onMeta }) {
  const [stats, setStats] = useState(null);
  useEffect(() => {
    // No point is passed: skill is basin-wide and there is no per-point number
    // to ask for. See fetchValidation.
    fetchValidation().then((r) => {
      setStats(r.stats);
      if (onMeta) onMeta(r.meta || null);
    });
  }, [onMeta]);

  if (!stats) return <div className="text-xs text-slate-500 font-mono">Loading metrics…</div>;

  return (
    <div className="space-y-4">
      <div>
        <div className="label-caps mb-2 text-cyan-300/80">Depth-wise RMSE (°C)</div>
        <ResponsiveContainer width="100%" height={160}>
          <BarChart data={stats} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
            <CartesianGrid stroke="rgba(255,255,255,0.05)" />
            <XAxis dataKey="depth" tick={{ fill: "#94a3b8", fontSize: 9, fontFamily: "JetBrains Mono" }} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 9, fontFamily: "JetBrains Mono" }} />
            <Tooltip contentStyle={{ background: "rgba(2,17,36,0.95)", border: "1px solid rgba(0,240,255,0.3)", fontSize: 11 }} />
            <Bar dataKey="rmse" fill="#00f0ff" opacity={0.85} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div>
        <div className="label-caps mb-2 text-amber-300/80">Bias (°C)</div>
        <ResponsiveContainer width="100%" height={140}>
          <BarChart data={stats} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
            <CartesianGrid stroke="rgba(255,255,255,0.05)" />
            <XAxis dataKey="depth" tick={{ fill: "#94a3b8", fontSize: 9 }} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 9 }} />
            <Tooltip contentStyle={{ background: "rgba(2,17,36,0.95)", border: "1px solid rgba(255,184,0,0.3)", fontSize: 11 }} />
            <Bar dataKey="bias" fill="#ffb800" opacity={0.85} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div>
        <div className="label-caps mb-2 text-emerald-300/80">Correlation</div>
        <ResponsiveContainer width="100%" height={140}>
          <LineChart data={stats} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
            <CartesianGrid stroke="rgba(255,255,255,0.05)" />
            <XAxis dataKey="depth" tick={{ fill: "#94a3b8", fontSize: 9 }} />
            <YAxis domain={[0.6, 1]} tick={{ fill: "#94a3b8", fontSize: 9 }} />
            <Tooltip contentStyle={{ background: "rgba(2,17,36,0.95)", border: "1px solid rgba(16,185,129,0.3)", fontSize: 11 }} />
            <Line type="monotone" dataKey="correlation" stroke="#10b981" strokeWidth={2} dot={{ r: 3 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="grid grid-cols-3 gap-2 text-center pt-2 border-t border-white/5">
        <div>
          <div className="label-caps">Mean RMSE</div>
          <div className="text-cyan-300 font-mono text-lg mt-1">{fmt(meanOf(stats, "rmse"))}</div>
        </div>
        <div>
          <div className="label-caps">Mean Bias</div>
          <div className="text-amber-300 font-mono text-lg mt-1">{fmt(meanOf(stats, "bias"))}</div>
        </div>
        <div>
          <div className="label-caps">Mean R</div>
          <div className="text-emerald-300 font-mono text-lg mt-1">
            {fmt(meanOf(stats, "correlation"))}
          </div>
        </div>
      </div>
      <p className="text-[9px] font-mono text-slate-500 leading-tight">
        Means over the depths with an observation; 0 m has none.
      </p>
    </div>
  );
}




export default function HUDRightPanel() {
  const [meta, setMeta] = useState(null);

  return (
    <div
      data-testid="hud-right"
      className="fixed right-6 max-md:right-auto max-md:left-0 max-md:top-16 top-36 max-md:bottom-auto bottom-28 max-md:w-full w-[360px] z-40 flex max-md:flex-row flex-col max-md:gap-4 gap-5 pointer-events-auto max-md:overflow-x-auto overflow-y-auto hidden-scrollbar max-md:px-4"
    >
      <div className="hud-panel max-md:p-4 p-5 relative overflow-hidden shrink-0 max-md:w-[300px]">
        <div className="absolute top-0 right-0 w-32 h-32 bg-cyan-500/10 rounded-full blur-3xl -mr-12 -mt-12 pointer-events-none" />
        <div className="flex items-center gap-2 mb-4 relative z-10">
          <div className="w-1 h-3 rounded-full bg-cyan-400"></div>
          <div>
            <div className="label-caps text-cyan-300 tracking-[0.2em]">Validation</div>
            {/* Basin-wide, always. This title used to become "Model vs
                Observation (lat°, lon°)" on a click, over numbers the API had
                scaled by a sine of those coordinates. Nothing is measured per
                point: the comparison is monthly means on a 1° grid. */}
            <div className="font-display text-lg font-bold mt-0.5 text-white glow-cyan">
              Basin-wide skill
            </div>
            <div className="text-[10px] font-mono text-slate-400 mt-0.5 leading-tight">
              vs {meta?.product || "independent gridded ARGO"}
              {meta?.matched_months
                ? ` · ${meta.matched_months} months, ${meta.first_month}–${meta.last_month}`
                : ""}
            </div>
          </div>
        </div>

        <div className="relative z-10">
          <ValidationView onMeta={setMeta} />
        </div>
      </div>
    </div>
  );
}
