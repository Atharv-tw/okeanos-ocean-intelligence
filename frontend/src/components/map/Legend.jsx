/**
 * Colour bar for whatever is currently drawn.
 *
 * It reads its range from the field on screen. The previous legend was a fixed
 * "Surface Temp / 0° / 16° / 32°C" that never changed — so salinity was labelled
 * in degrees, and the 1000 m level, which spans about 4.8–12 °C, was labelled as
 * though it filled a 32-degree scale and rendered as one flat blue.
 */

import { rampCss } from "@/lib/colormaps";

const decimals = (span) => (span >= 20 ? 0 : span >= 2 ? 1 : 2);

export default function Legend({ layer, range, depthM }) {
  if (!layer) return null;

  const span = range ? range.max - range.min : 0;
  const digits = decimals(span);
  const mid = range ? (range.min + range.max) / 2 : 0;

  return (
    <div className="hud-panel w-[268px] p-3" data-testid="legend">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[11px] font-semibold text-slate-100">{layer.label}</span>
        <span className="font-mono text-[10px] text-cyan-300">
          {layer.depthAware ? `${depthM} m` : "surface"}
        </span>
      </div>

      {range ? (
        <>
          <div
            className="mt-2 h-3 w-full rounded-sm ring-1 ring-white/10"
            style={{ background: rampCss(layer.ramp) }}
          />
          <div className="mt-1 flex justify-between font-mono text-[10px] text-slate-300">
            <span>{range.min.toFixed(digits)}</span>
            <span>{mid.toFixed(digits)}</span>
            <span>
              {range.max.toFixed(digits)} {layer.unit}
            </span>
          </div>
          <p className="mt-1.5 text-[9px] leading-snug text-slate-500">
            Scaled to the 2nd–98th percentile of this field. Grey is land or below the sea floor.
          </p>
        </>
      ) : (
        <p className="mt-2 text-[10px] text-slate-500">No water at this level.</p>
      )}

      <p className="mt-2 border-t border-white/10 pt-2 text-[9px] leading-snug text-slate-400">
        <span className="text-slate-500">Source · </span>
        {layer.source}
      </p>
      {layer.note && (
        <p className="mt-1 text-[9px] leading-snug text-slate-500">{layer.note}</p>
      )}
    </div>
  );
}
