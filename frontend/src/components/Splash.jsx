import { useEffect, useState } from "react";

export default function Splash({ ready, onEnter }) {
  const [dots, setDots] = useState("");
  useEffect(() => {
    const t = setInterval(() => setDots((d) => (d.length >= 3 ? "" : d + ".")), 400);
    return () => clearInterval(t);
  }, []);

  return (
    <div
      data-testid="splash-screen"
      className="absolute inset-0 z-[100] flex items-center justify-center"
      style={{
        background:
          "radial-gradient(ellipse at 50% 40%, #0a1f3a 0%, #01050a 60%, #000 100%)",
      }}
    >
      <div className="max-w-2xl px-8 boot-fade">
        <div className="label-caps mb-6 text-cyan-300/80">
          INCOIS · Ocean Reconstruction Interface · v1.0
        </div>
        <h1
          className="font-display text-5xl sm:text-6xl lg:text-7xl font-black leading-[0.95] tracking-tighter"
          style={{ color: "#f8fafc" }}
        >
          North Indian
          <br />
          <span className="glow-cyan" style={{ color: "#00f0ff" }}>
            Ocean Explorer
          </span>
        </h1>
        <p className="mt-6 text-sm sm:text-base text-slate-400 max-w-lg leading-relaxed">
          Dive through the water column of the Arabian Sea and Bay of Bengal.
          Explore AI-reconstructed subsurface temperature, currents and real
          Argo observations — 5°N to 30°N, 45°E to 105°E.
        </p>

        <div className="mt-10 flex items-center gap-4">
          {ready ? (
            <button
              data-testid="splash-enter-btn"
              onClick={onEnter}
              className="group px-8 py-3 rounded-full text-sm font-bold tracking-widest uppercase text-black transition-all hover:scale-[1.03]"
              style={{
                background: "#00f0ff",
                boxShadow: "0 0 40px rgba(0, 240, 255, 0.5)",
              }}
            >
              Begin Dive
              <span className="ml-2 group-hover:translate-x-1 inline-block transition-transform">
                →
              </span>
            </button>
          ) : (
            <div className="label-caps text-cyan-300/80" data-testid="splash-loading">
              Warming up the currents{dots}
            </div>
          )}
        </div>

        <div className="mt-16 grid grid-cols-3 gap-6 text-xs font-mono text-slate-500">
          <div>
            <div className="text-cyan-400 text-lg font-bold">15</div>
            <div>DEPTH LEVELS</div>
          </div>
          <div>
            <div className="text-cyan-400 text-lg font-bold">30</div>
            <div>DAILY STEPS</div>
          </div>
          <div>
            <div className="text-cyan-400 text-lg font-bold">39</div>
            <div>ACTIVE INSTRUMENTS</div>
          </div>
        </div>
      </div>
    </div>
  );
}
