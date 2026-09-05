import { useStore } from "@conflict/state/store";

export default function HUDTimeline({ meta }) {
  const { state, dispatch } = useStore();
  const steps = meta?.timesteps || [];
  const currentDate = steps[state.day] || "—";

  return (
    <div
      data-testid="hud-timeline"
      className="fixed bottom-5 left-1/2 -translate-x-1/2 w-[92vw] max-w-5xl z-50 pointer-events-auto hud-panel px-5 py-3"
    >
      <div className="flex items-center gap-4">
        <button
          data-testid="btn-prev"
          onClick={() => dispatch({ type: "STEP_DAY", delta: -1 })}
          className="hud-btn w-9 h-9 rounded-full flex items-center justify-center"
          aria-label="Previous day"
        >
          ◀
        </button>
        <button
          data-testid="btn-play"
          onClick={() => dispatch({ type: "SET", payload: { playing: !state.playing } })}
          className={`hud-btn w-11 h-11 rounded-full flex items-center justify-center text-lg ${state.playing ? "active" : ""}`}
          aria-label={state.playing ? "Pause" : "Play"}
        >
          {state.playing ? "❚❚" : "▶"}
        </button>
        <button
          data-testid="btn-next"
          onClick={() => dispatch({ type: "STEP_DAY", delta: 1 })}
          className="hud-btn w-9 h-9 rounded-full flex items-center justify-center"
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
          <div className="flex justify-between mt-2 text-[9px] font-mono text-slate-500">
            <span>{steps[0]}</span>
            <span>{steps[Math.floor(steps.length / 2)]}</span>
            <span>{steps[steps.length - 1]}</span>
          </div>
        </div>

        <div className="min-w-[130px] text-right">
          <div className="label-caps">Observation Date</div>
          <div className="font-display text-lg font-bold text-cyan-300">
            {currentDate}
          </div>
        </div>
      </div>
    </div>
  );
}
