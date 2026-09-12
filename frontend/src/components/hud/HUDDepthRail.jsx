import { useStore, DEPTHS } from "@/state/store";

export default function HUDDepthRail() {
  const { state, dispatch } = useStore();
  return (
    <div
      data-testid="depth-rail"
      className="fixed right-2 md:right-[400px] top-24 md:top-36 bottom-20 md:bottom-28 z-30 pointer-events-auto flex flex-col items-center"
      style={{ width: 48 }}
    >
      <div className="bg-slate-950/40 backdrop-blur-xl border border-white/10 rounded-full py-6 flex flex-col items-center gap-2 h-full shadow-[0_0_30px_rgba(0,0,0,0.5)] relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-b from-cyan-500/5 via-transparent to-transparent pointer-events-none" />
        <div className="label-caps rotate-180 [writing-mode:vertical-rl] absolute -left-3 top-6 text-cyan-300/50 tracking-[0.3em]">
          DEPTH
        </div>
        {DEPTHS.map((d, i) => {
          const active = i === state.depthIndex;
          return (
            <button
              key={d}
              data-testid={`depth-${d}`}
              onClick={() => dispatch({ type: "SET_DEPTH_INDEX", value: i })}
              className={`w-10 h-6 flex items-center justify-center text-[10px] font-mono rounded-full transition-all duration-300 relative z-10 ${active
                ? "bg-cyan-400 text-slate-950 font-bold shadow-[0_0_15px_rgba(0,240,255,0.6)] scale-110"
                : "text-slate-400 hover:text-cyan-200 hover:bg-white/5"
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
