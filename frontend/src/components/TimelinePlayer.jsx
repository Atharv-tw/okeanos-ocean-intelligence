import React, { useEffect, useRef, useState } from "react";
import { Play, Pause, SkipBack, SkipForward } from "lucide-react";

export default function TimelinePlayer({ date, setDate, minDate, maxDate }) {
  const [isPlaying, setIsPlaying] = useState(false);
  const timerRef = useRef(null);

  const incrementDate = (days = 1) => {
    setDate((prev) => {
      const d = new Date(prev);
      d.setDate(d.getDate() + days);
      const nextStr = d.toISOString().split("T")[0];
      if (nextStr > maxDate) {
        setIsPlaying(false);
        return prev;
      }
      return nextStr;
    });
  };

  const decrementDate = () => {
    setDate((prev) => {
      const d = new Date(prev);
      d.setDate(d.getDate() - 1);
      const prevStr = d.toISOString().split("T")[0];
      if (prevStr < minDate) return prev;
      return prevStr;
    });
  };

  useEffect(() => {
    if (isPlaying) {
      timerRef.current = setInterval(() => incrementDate(1), 1000); // 1 day per second
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
    }
    return () => clearInterval(timerRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isPlaying, maxDate]);

  return (
    <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-30 flex items-center gap-4 rounded-xl border border-white/10 bg-slate-950/90 p-3 shadow-2xl backdrop-blur-xl">
      <div className="flex gap-1 border-r border-white/10 pr-4">
        <button onClick={decrementDate} className="rounded p-2 text-slate-400 hover:bg-white/10 hover:text-white transition">
          <SkipBack className="h-4 w-4" />
        </button>
        <button onClick={() => setIsPlaying(!isPlaying)} className="rounded p-2 text-cyan-400 hover:bg-cyan-900/30 transition">
          {isPlaying ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5 fill-current" />}
        </button>
        <button onClick={() => incrementDate(1)} className="rounded p-2 text-slate-400 hover:bg-white/10 hover:text-white transition">
          <SkipForward className="h-4 w-4" />
        </button>
      </div>
      <div className="flex flex-col gap-1 w-48">
        <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Timeline</label>
        <input 
          type="date" 
          value={date} 
          min={minDate} 
          max={maxDate} 
          onChange={(e) => setDate(e.target.value)}
          className="bg-transparent text-sm font-mono text-cyan-100 outline-none"
        />
      </div>
    </div>
  );
}
