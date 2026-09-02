export default function BootLoader() {
  return (
    <div className="w-screen h-screen flex flex-col items-center justify-center bg-[#030712] hud-grid" data-testid="boot-loader">
      <div className="relative w-16 h-16 mb-6">
        <div className="absolute inset-0 rounded-full border-2 border-cyan-500/20" />
        <div className="absolute inset-0 rounded-full border-t-2 border-cyan-400 animate-spin" />
        <div className="absolute inset-3 rounded-full bg-cyan-400/20 animate-pulse" />
      </div>
      <p className="font-mono text-cyan-300 text-sm tracking-widest uppercase">Initializing Ocean Grid</p>
      <p className="font-mono text-slate-500 text-xs mt-2">North Indian Ocean · 5°N–30°N · 45°E–105°E</p>
    </div>
  );
}
