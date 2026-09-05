import { useEffect, useState } from "react";
import { useStore } from "@/state/store";
import { fetchObservationProfile, fetchValidation, fetchObservations } from "@/lib/api";
import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, BarChart, Bar,
} from "recharts";

function ProfileChart({ profile }) {
  if (!profile) return null;
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart
        data={profile}
        margin={{ top: 10, right: 10, left: -10, bottom: 10 }}
        layout="vertical"
      >
        <CartesianGrid stroke="rgba(255,255,255,0.06)" />
        <XAxis
          type="number"
          domain={["dataMin - 1", "dataMax + 1"]}
          tick={{ fill: "#94a3b8", fontSize: 10, fontFamily: "JetBrains Mono" }}
          axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
        />
        <YAxis
          type="number"
          reversed
          dataKey="depth"
          tick={{ fill: "#94a3b8", fontSize: 10, fontFamily: "JetBrains Mono" }}
          axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
          label={{ value: "Depth (m)", angle: -90, position: "insideLeft", fill: "#64748b", fontSize: 10 }}
        />
        <Tooltip
          contentStyle={{
            background: "rgba(2,17,36,0.95)",
            border: "1px solid rgba(0,240,255,0.3)",
            borderRadius: "6px",
            fontFamily: "JetBrains Mono",
            fontSize: 11,
          }}
        />
        <Legend wrapperStyle={{ fontSize: 10, fontFamily: "JetBrains Mono" }} />
        <Line type="monotone" dataKey="observed" stroke="#ff2e93" strokeWidth={2} dot={{ r: 2 }} name="Observed" />
        <Line type="monotone" dataKey="ai_reconstructed" stroke="#00f0ff" strokeWidth={2} dot={{ r: 2 }} name="AI Reconstructed" />
        <Line type="monotone" dataKey="glorys" stroke="#ffb800" strokeWidth={1.5} dot={false} strokeDasharray="4 3" name="GLORYS" />
      </LineChart>
    </ResponsiveContainer>
  );
}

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

function ObservationPicker({ day, onPick }) {
  const [obs, setObs] = useState([]);
  useEffect(() => {
    fetchObservations({ day }).then((r) => setObs(r.observations || []));
  }, [day]);
  const dot = { argo: "#00f0ff", glider: "#ffb800", ctd: "#10b981", bgc: "#ff2e93" };
  return (
    <div data-testid="obs-picker" className="max-h-72 overflow-y-auto hidden-scrollbar space-y-1">
      {obs.slice(0, 24).map((o) => (
        <button
          key={o.id}
          data-testid={`obs-pick-${o.id}`}
          onClick={() => onPick(o.id)}
          className="hud-btn w-full flex items-center gap-3 px-3 py-2 rounded-md text-[11px] font-mono uppercase tracking-widest"
        >
          <span className="w-1.5 h-1.5 rounded-full" style={{ background: dot[o.type] || "#fff" }} />
          <span className="flex-1 text-left truncate">{o.label}</span>
          <span className="text-[9px] text-slate-500">{o.lat.toFixed(1)}°N {o.lon.toFixed(1)}°E</span>
        </button>
      ))}
    </div>
  );
}


function AIAnalysisView() {
  return (
    <div className="space-y-3 text-slate-300">
      <div className="label-caps">AI Reconstruction Chain</div>
      <div className="space-y-2">
        {[
          { s: "01", t: "Satellite Input", d: "SST · SSS · SSH · Winds · Currents", c: "#ff2e93" },
          { s: "02", t: "Learned Embedding", d: "Multi-modal encoder → 512-D latent", c: "#ffb800" },
          { s: "03", t: "3D Decoder", d: "Depth-conditioned reconstruction", c: "#00f0ff" },
          { s: "04", t: "Volumetric Temperature", d: "15 depth levels · 0–1000 m", c: "#10b981" },
        ].map((step) => (
          <div key={step.s} className="hud-btn rounded-md p-3 flex items-start gap-3">
            <div className="font-mono text-[10px]" style={{ color: step.c }}>{step.s}</div>
            <div>
              <div className="text-sm font-bold" style={{ color: step.c }}>{step.t}</div>
              <div className="text-[10px] font-mono text-slate-400 mt-0.5">{step.d}</div>
            </div>
          </div>
        ))}
      </div>
      <div className="text-[10px] font-mono text-slate-500 pt-2 border-t border-white/5">
        The AI reconstructs the full 3D temperature field from surface-only satellite observations by learning correlations across historical Argo profiles.
      </div>
    </div>
  );
}

export default function HUDRightPanel({ meta, onSelectFloat }) {
  const { state, dispatch } = useStore();
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (state.mode !== "explorer" || !state.selectedObsId) {
      setProfile(null);
      return;
    }
    setLoading(true);
    fetchObservationProfile({ id: state.selectedObsId, day: state.day })
      .then(setProfile)
      .finally(() => setLoading(false));
  }, [state.selectedObsId, state.day, state.mode]);

  const showEmpty = state.mode === "explorer" && !state.selectedObsId;

  return (
    <div
      data-testid="hud-right"
      className="fixed right-5 top-24 bottom-28 w-[360px] z-40 flex flex-col gap-4 pointer-events-auto overflow-y-auto hidden-scrollbar"
    >
      <div className="hud-panel p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="label-caps text-cyan-300/80">
              {state.mode === "explorer" ? "Instrument" : state.mode === "validation" ? "Validation" : "AI Analysis"}
            </div>
            <div className="font-display text-xl font-bold mt-1">
              {state.mode === "explorer"
                ? (profile?.label || "Select a marker")
                : state.mode === "validation"
                  ? "Model vs Observation"
                  : "Reconstruction Pipeline"}
            </div>
          </div>
          {state.mode === "explorer" && state.selectedObsId && (
            <button
              data-testid="close-profile"
              onClick={() => dispatch({ type: "SET", payload: { selectedObsId: null } })}
              className="hud-btn w-8 h-8 rounded-full text-slate-300 hover:text-white"
            >
              ×
            </button>
          )}
        </div>

        {state.mode === "explorer" && showEmpty && (
          <div className="space-y-3">
            <div className="text-xs font-mono text-slate-500">
              Click any Argo, Glider, CTD or BGC marker in the 3D scene <em>or</em> pick one below to inspect its depth profile and follow its trajectory.
            </div>
            <ObservationPicker day={state.day} onPick={(id) => dispatch({ type: "SET", payload: { selectedObsId: id } })} />
          </div>
        )}

        {state.mode === "explorer" && profile && (
          <div className="space-y-3">
            <div className="grid grid-cols-3 gap-2 text-center">
              <div>
                <div className="label-caps">Type</div>
                <div className="data-value text-sm mt-0.5 uppercase">{profile.type}</div>
              </div>
              <div>
                <div className="label-caps">Lat</div>
                <div className="data-value text-sm mt-0.5">{profile.position.lat.toFixed(2)}°</div>
              </div>
              <div>
                <div className="label-caps">Lon</div>
                <div className="data-value text-sm mt-0.5">{profile.position.lon.toFixed(2)}°</div>
              </div>
            </div>

            <button
              data-testid="btn-follow-argo"
              onClick={() => {
                if (state.followingObs) {
                  dispatch({ type: "STOP_FOLLOW" });
                } else {
                  dispatch({ type: "START_FOLLOW", trajectory: profile.trajectory });
                }
              }}
              className={`hud-btn w-full px-3 py-2.5 rounded-md text-[11px] uppercase tracking-widest font-bold flex items-center justify-center gap-2 ${state.followingObs ? "active" : ""}`}
            >
              <span className="w-1.5 h-1.5 rounded-full" style={{ background: state.followingObs ? "#00f0ff" : "#94a3b8" }} />
              {state.followingObs ? "Stop Following" : "Follow The Argo"}
            </button>

            <button
              data-testid="btn-analyze-3d"
              onClick={() => onSelectFloat && onSelectFloat(state.selectedObsId)}
              className="hud-btn w-full px-3 py-2.5 rounded-md text-[11px] uppercase tracking-widest font-bold flex items-center justify-center gap-2 text-cyan-400 border border-cyan-500/30 hover:bg-cyan-500/10 transition-colors"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"></path><polyline points="3.29 7 12 12 20.71 7"></polyline><line x1="12" y1="22" x2="12" y2="12"></line></svg>
              View in 3D Explorer
            </button>

            <div className="pt-2">
              <div className="label-caps mb-2">Depth Profile · Temperature (°C)</div>
              <ProfileChart profile={profile.profile} />
            </div>
          </div>
        )}

        {state.mode === "validation" && <ValidationView day={state.day} />}

        {state.mode === "ai_analysis" && <AIAnalysisView />}
      </div>
    </div>
  );
}
