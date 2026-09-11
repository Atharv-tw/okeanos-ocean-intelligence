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
    <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-30 flex items-center gap-5 hud-panel-floating px-6 py-2.5">
      <div className="flex items-center gap-2 border-r border-white/10 pr-5">
        <button onClick={decrementDate} className="hud-btn p-2 rounded-full flex items-center justify-center">
          <SkipBack className="h-4 w-4" />
        </button>
        <button onClick={() => setIsPlaying(!isPlaying)} className={`hud-btn p-2.5 rounded-full flex items-center justify-center transition-all ${isPlaying ? "active scale-110" : ""}`}>
          {isPlaying ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5 fill-current ml-0.5" />}
        </button>
        <button onClick={() => incrementDate(1)} className="hud-btn p-2 rounded-full flex items-center justify-center">
          <SkipForward className="h-4 w-4" />
        </button>
      </div>
      <div className="flex flex-col gap-1 w-48 pl-2">
        <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold mb-0.5">Timeline</label>
        <input 
          type="date" 
          value={date} 
          min={minDate} 
          max={maxDate} 
          onChange={(e) => setDate(e.target.value)}
          className="bg-transparent text-sm font-mono text-cyan-300 font-bold outline-none hover:text-cyan-100 transition-colors cursor-pointer"
        />
      </div>
    </div>
  );
}
