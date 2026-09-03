import { useStore, DEPTHS } from "@/state/store";

export default function HUDDepthRail() {
  const { state, dispatch } = useStore();
  return (
    <div
      data-testid="depth-rail"
      className="fixed right-[400px] top-24 bottom-28 z-30 pointer-events-none flex flex-col items-center"
      style={{ width: 46 }}
    >
      <div className="hud-panel px-2 py-3 h-full flex flex-col items-center gap-1 relative pointer-events-none">
        <div className="label-caps rotate-180 [writing-mode:vertical-rl] absolute -left-4 top-4 text-cyan-300/70">
          Depth · m
        </div>
        {DEPTHS.map((d, i) => {
          const active = i === state.depthIndex;
          return (
            <button
              key={d}
              data-testid={`depth-${d}`}
              onClick={() => dispatch({ type: "SET_DEPTH_INDEX", value: i })}
              className={`pointer-events-auto w-full text-[9px] font-mono py-1 rounded transition-all ${active
                ? "bg-cyan-400/20 text-cyan-200 border border-cyan-400/60"
                : "text-slate-500 hover:text-slate-200 border border-transparent"
              }`}
            >
              {d}
            </button>
          );
        })}
      </div>
    </div>
  );
}
