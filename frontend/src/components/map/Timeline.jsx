/**
 * Date control for both views.
 *
 * The bar behind the scrubber is the train/validation/test split. It is there
 * because the same reconstruction means different things either side of a
 * boundary: a 2015 field is a fit to data the model trained on, a 2022 field is
 * genuinely out of sample. Nothing in the previous build said which you were
 * looking at.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play, SkipBack, SkipForward } from "lucide-react";
import { splitOf } from "@/lib/okeanos";

const DAY_MS = 86400000;

const SPLIT_STYLE = {
  train: { label: "Training", color: "#64748b", tone: "text-slate-400" },
  val: { label: "Validation", color: "#c084fc", tone: "text-fuchsia-300" },
  test: { label: "Held-out test", color: "#22d3ee", tone: "text-cyan-300" },
};

const toDayNumber = (iso) => Math.round(Date.parse(`${iso}T00:00:00Z`) / DAY_MS);
const toISO = (dayNumber) => new Date(dayNumber * DAY_MS).toISOString().slice(0, 10);

export default function Timeline({ date, onChange, minDate, maxDate, splits }) {
  const [playing, setPlaying] = useState(false);
  const timer = useRef(null);

  const first = toDayNumber(minDate);
  const last = toDayNumber(maxDate);
  const current = toDayNumber(date);

  const step = useCallback(
    (delta) => {
      const next = Math.min(last, Math.max(first, current + delta));
      if (next === current && delta > 0) setPlaying(false);
      onChange(toISO(next));
    },
    [current, first, last, onChange]
  );

  useEffect(() => {
    if (!playing) return undefined;
    timer.current = setInterval(() => step(1), 350);
    return () => clearInterval(timer.current);
  }, [playing, step]);

  // Where each split sits along the scrubber, as a background gradient.
  const bands = useMemo(() => {
    const span = last - first || 1;
    const stops = Object.entries(splits || {})
      .map(([name, [from, to]]) => ({
        name,
        from: ((toDayNumber(from) - first) / span) * 100,
        to: ((toDayNumber(to) - first) / span) * 100,
      }))
      .sort((a, b) => a.from - b.from);
    if (!stops.length) return "rgba(255,255,255,0.12)";
    const pieces = stops.map(
      (s) => `${SPLIT_STYLE[s.name]?.color || "#475569"} ${s.from}% ${s.to}%`
    );
    return `linear-gradient(to right, ${pieces.join(", ")})`;
  }, [splits, first, last]);

  const split = splitOf(date, splits);
  const style = SPLIT_STYLE[split];

  return (
    <div className="hud-panel flex items-center gap-4 px-4 py-2.5" data-testid="timeline">
      <div className="flex items-center gap-1 border-r border-white/10 pr-3">
        <button
          onClick={() => step(-1)}
          className="rounded p-1.5 text-slate-400 transition hover:bg-white/10 hover:text-white"
          aria-label="Previous day"
        >
          <SkipBack className="h-4 w-4" />
        </button>
        <button
          onClick={() => setPlaying((p) => !p)}
          className="rounded p-1.5 text-cyan-300 transition hover:bg-cyan-400/15"
          aria-label={playing ? "Pause" : "Play"}
          data-testid="timeline-play"
        >
          {playing ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5 fill-current" />}
        </button>
        <button
          onClick={() => step(1)}
          className="rounded p-1.5 text-slate-400 transition hover:bg-white/10 hover:text-white"
          aria-label="Next day"
        >
          <SkipForward className="h-4 w-4" />
        </button>
      </div>

      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <div className="flex items-baseline justify-between gap-4">
          <input
            type="date"
            value={date}
            min={minDate}
            max={maxDate}
            onChange={(event) => event.target.value && onChange(event.target.value)}
            className="bg-transparent font-mono text-sm text-white outline-none [color-scheme:dark]"
            data-testid="timeline-date"
          />
          {style && (
            <span className={`text-[10px] font-semibold uppercase tracking-widest ${style.tone}`}>
              {style.label}
            </span>
          )}
        </div>
        <input
          type="range"
          min={first}
          max={last}
          value={current}
          onChange={(event) => onChange(toISO(Number(event.target.value)))}
          className="timeline-range"
          style={{ background: bands }}
          aria-label="Date"
          data-testid="timeline-scrub"
        />
        <div className="flex justify-between font-mono text-[9px] text-slate-500">
          <span>{minDate}</span>
          <span>{maxDate}</span>
        </div>
      </div>
    </div>
  );
}
