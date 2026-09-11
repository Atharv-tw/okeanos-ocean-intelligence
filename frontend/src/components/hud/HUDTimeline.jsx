import { useStore } from "@/state/store";

export default function HUDTimeline({ meta }) {
  const { state, dispatch } = useStore();
  const steps = meta?.timesteps || [];
  const currentDate = steps[state.day] || "—";

  return (
    <div
      data-testid="hud-timeline"
      className="fixed bottom-6 left-1/2 -translate-x-1/2 w-[92vw] max-w-5xl z-50 pointer-events-auto hud-panel-floating px-8 py-4"
    >
      <div className="flex items-center gap-6">
        <button
          data-testid="btn-prev"
          onClick={() => dispatch({ type: "STEP_DAY", delta: -1 })}
          className="w-10 h-10 rounded-full flex items-center justify-center bg-white/5 hover:bg-cyan-500/20 text-slate-300 hover:text-cyan-300 transition-colors border border-white/10 hover:border-cyan-500/50"
          aria-label="Previous day"
        >
          ◀
        </button>
        <button
          data-testid="btn-play"
          onClick={() => dispatch({ type: "SET", payload: { playing: !state.playing } })}
          className={`w-14 h-14 rounded-full flex items-center justify-center text-xl transition-all shadow-lg ${state.playing ? "bg-cyan-500/20 text-cyan-300 border border-cyan-400/60 shadow-[0_0_20px_rgba(0,240,255,0.3)]" : "bg-white/10 text-white border border-white/20 hover:bg-white/20"}`}
          aria-label={state.playing ? "Pause" : "Play"}
        >
          {state.playing ? "❚❚" : "▶"}
        </button>
        <button
          data-testid="btn-next"
          onClick={() => dispatch({ type: "STEP_DAY", delta: 1 })}
          className="w-10 h-10 rounded-full flex items-center justify-center bg-white/5 hover:bg-cyan-500/20 text-slate-300 hover:text-cyan-300 transition-colors border border-white/10 hover:border-cyan-500/50"
          aria-label="Next day"
        >
          ▶
        </button>

        <div className="flex-1 relative">
          <input
            data-testid="timeline-slider"
            type="range"
            min="0"
            max={Math.max(0, steps.length - 1)}
            value={state.day}
            onChange={(e) => dispatch({ type: "SET", payload: { day: +e.target.value } })}
            className="ocean-range w-full"
          />
          <div className="flex justify-between mt-3 text-[10px] uppercase font-mono text-slate-400 tracking-widest font-bold">
            <span>{steps[0]}</span>
            <span>{steps[Math.floor(steps.length / 2)]}</span>
            <span>{steps[steps.length - 1]}</span>
          </div>
        </div>

        <div className="w-px h-12 bg-white/10 mx-2" />

        <div className="min-w-[140px] text-right">
          <div className="label-caps mb-1 text-slate-400">Observation Date</div>
          <div className="font-display text-2xl font-black text-cyan-300 glow-cyan tracking-tight">
            {currentDate}
          </div>
        </div>
      </div>
    </div>
  );
}
