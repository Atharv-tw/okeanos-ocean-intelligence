/**
 * The 15 standard levels as a slider.
 *
 * Stops are equally spaced because they are an ordered set of 15 named levels,
 * not a continuous axis — the model has no value between 500 m and 700 m and
 * a slider that implied otherwise would invite the user to look for one. The
 * metres are always shown.
 */

import * as Slider from "@radix-ui/react-slider";

export default function DepthSlider({ depths, index, onChange, compact = false }) {
  const depthM = depths?.[index];
  if (!depths?.length) return null;

  return (
    <div className={compact ? "" : "px-1"} data-testid="depth-slider">
      <div className="mb-2 flex items-baseline justify-between">
        <span className="label-caps">Depth level</span>
        <span className="font-mono text-sm text-cyan-300">
          {depthM} m<span className="ml-1.5 text-[10px] text-slate-500">{index + 1}/{depths.length}</span>
        </span>
      </div>
      <Slider.Root
        className="relative flex h-5 w-full touch-none select-none items-center"
        value={[index]}
        max={depths.length - 1}
        step={1}
        onValueChange={([next]) => onChange(next)}
        aria-label="Depth level"
      >
        <Slider.Track className="relative h-1 grow rounded-full bg-slate-700">
          <Slider.Range className="absolute h-full rounded-full bg-cyan-400" />
        </Slider.Track>
        <Slider.Thumb className="block h-4 w-4 rounded-full border border-cyan-100 bg-cyan-400 shadow-[0_0_12px_rgba(0,242,254,0.8)] focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-200" />
      </Slider.Root>
      {!compact && (
        <div className="mt-1.5 flex justify-between font-mono text-[9px] text-slate-500">
          <span>0 m</span>
          <span className="text-slate-400">50–200 m thermocline</span>
          <span>1000 m</span>
        </div>
      )}
    </div>
  );
}
