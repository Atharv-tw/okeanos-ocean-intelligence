import { rampStops } from "@/lib/colormap";

export default function Legend({ variable, ramp = "turbo", className = "" }) {
  const stops = rampStops(ramp, 28);
  return (
    <div className={`hud-panel rounded-sm p-3 ${className}`} data-testid="color-legend">
      <div className="flex items-center justify-between mb-2">
        <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400">{variable.long}</p>
        <p className="text-[10px] font-mono text-cyan-300">{variable.unit}</p>
      </div>
      <div
        className="h-2.5 w-full rounded-sm"
        style={{ background: `linear-gradient(to right, ${stops.join(",")})` }}
      />
      <div className="flex justify-between mt-1.5">
        <span className="text-[10px] font-mono text-slate-400">{variable.min}</span>
        <span className="text-[10px] font-mono text-slate-400">{(variable.min + variable.max) / 2}</span>
        <span className="text-[10px] font-mono text-slate-400">{variable.max}</span>
      </div>
    </div>
  );
}
