import { useMemo } from "react";
import { useStore } from "@/state/store";
import { PALETTES, sampleColor } from "@/lib/palette";

/**
 * Temperature colorbar legend — makes the depth-slice colors immediately
 * meaningful. Shows min/max °C and the mapped color gradient. Sits bottom-
 * left of the viewport.
 */
export default function ColorLegend() {
  const { state } = useStore();
  const palette = PALETTES[state.paletteName] || PALETTES.thermal;

  const gradient = useMemo(() => {
    const stops = [];
    for (let i = 0; i <= 10; i++) {
      const t = i / 10;
      const [r, g, b] = sampleColor(t, palette);
      stops.push(`rgb(${r},${g},${b}) ${t * 100}%`);
    }
    return `linear-gradient(90deg, ${stops.join(",")})`;
  }, [palette]);

  const varLabel = state.surfaceVar === "sst" ? "Temperature · °C"
    : state.surfaceVar === "sss" ? "Salinity · PSU"
    : state.surfaceVar === "ssh" ? "Sea Level · m"
    : state.surfaceVar.replace("_", " ") + " · m/s";

  const ticks = [0, 0.25, 0.5, 0.75, 1];

  return (
    <div
      data-testid="color-legend"
      className="fixed bottom-24 left-6 z-40 hud-panel px-4 py-3 pointer-events-auto"
      style={{ width: 260 }}
    >
      <div className="flex items-baseline justify-between mb-2">
        <div className="label-caps text-cyan-300/80">{varLabel}</div>
        <div className="text-[9px] font-mono text-slate-500">{state.paletteName}</div>
      </div>
      <div
        className="h-3 rounded-full border border-white/10"
        style={{ background: gradient }}
      />
      <div className="flex justify-between mt-1.5">
        {ticks.map((t) => {
          const v = state.colorMin + (state.colorMax - state.colorMin) * t;
          return (
            <span key={t} className="text-[10px] font-mono text-slate-400 tabular-nums">
              {v.toFixed(0)}
            </span>
          );
        })}
      </div>
      <div className="mt-2 text-[9px] font-mono text-slate-500 leading-relaxed">
        Every layer below is coloured by <span className="text-cyan-300">AI-reconstructed</span> temperature at that depth. Slice glow = <span className="text-amber-300">thermocline</span>.
      </div>
    </div>
  );
}
