import { useEffect, useState } from "react";
import { useStore } from "@/state/store";
import { fetchObservationProfile, fetchValidation, fetchObservations } from "@/lib/api";
import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, BarChart, Bar,
} from "recharts";



function ValidationView({ day }) {
  const [stats, setStats] = useState(null);
  useEffect(() => {
    fetchValidation({ day }).then((r) => setStats(r.stats));
  }, [day]);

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
          <div className="text-cyan-300 font-mono text-lg mt-1">
            {(stats.reduce((s, r) => s + r.rmse, 0) / stats.length).toFixed(2)}
          </div>
        </div>
        <div>
          <div className="label-caps">Mean Bias</div>
          <div className="text-amber-300 font-mono text-lg mt-1">
            {(stats.reduce((s, r) => s + r.bias, 0) / stats.length).toFixed(2)}
          </div>
        </div>
        <div>
          <div className="label-caps">Mean R</div>
          <div className="text-emerald-300 font-mono text-lg mt-1">
            {(stats.reduce((s, r) => s + r.correlation, 0) / stats.length).toFixed(2)}
          </div>
        </div>
      </div>
    </div>
  );
}




export default function HUDRightPanel() {
  const { state } = useStore();

  return (
    <div
      data-testid="hud-right"
      className="fixed right-5 top-24 bottom-28 w-[360px] z-40 flex flex-col gap-4 pointer-events-auto overflow-y-auto hidden-scrollbar"
    >
      <div className="hud-panel p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="label-caps text-cyan-300/80">Validation</div>
            <div className="font-display text-xl font-bold mt-1">Model vs Observation</div>
          </div>
        </div>

        <ValidationView day={state.day} />
      </div>
    </div>
  );
}
