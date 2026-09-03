import { useEffect, useState } from "react";
import { useStore } from "@/state/store";
import { fetchSlice } from "@/lib/api";
import { PALETTES, sampleColor } from "@/lib/palette";

/**
 * Compare mode — renders a HUD panel with two side-by-side depth-slice
 * previews: AI Reconstruction (left) vs GLORYS (right), at the current depth
 * and day. The 3D scene stays as-is; this HUD gives a quick anomaly-spotting
 * overlay without a full split-screen re-render (which would cost 2× GPU).
 */
export default function CompareSplit({ active, onClose }) {
  const { state } = useStore();
  const [ai, setAi] = useState(null);
  const [gl, setGl] = useState(null);

  useEffect(() => {
    if (!active) return;
    fetchSlice({ depth: state.depth, day: state.day, dataset: "ai_reconstruction" }).then(setAi);
    fetchSlice({ depth: state.depth, day: state.day, dataset: "glorys_reference" }).then(setGl);
  }, [active, state.depth, state.day]);

  if (!active) return null;

  const palette = PALETTES[state.paletteName] || PALETTES.thermal;

  const renderPreview = (slice, label, accent) => {
    if (!slice) return <div className="text-xs font-mono text-slate-500">Loading…</div>;
    const { data, min, max, nx, ny } = slice;
    const range = max - min || 1;
    const canvas = <SliceCanvas data={data} nx={nx} ny={ny} palette={palette} range={range} min={min} />;
    return (
      <div className="flex-1 flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <div className="label-caps" style={{ color: accent }}>{label}</div>
          <div className="text-[10px] font-mono text-slate-400">
            {min.toFixed(2)} – {max.toFixed(2)}°C
          </div>
        </div>
        {canvas}
      </div>
    );
  };

  // Difference map
  const diff = ai && gl ? computeDiff(ai.data, gl.data, ai.nx, ai.ny) : null;

  return (
    <div
      data-testid="compare-split"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md pointer-events-auto"
    >
      <div className="hud-panel p-6 w-[90vw] max-w-4xl">
        <div className="flex items-start justify-between mb-4">
          <div>
            <div className="label-caps text-cyan-300/80">Compare · {state.depth} m</div>
            <div className="font-display text-2xl font-bold text-slate-100">AI Reconstruction vs GLORYS</div>
            <div className="text-[10px] font-mono text-slate-400 mt-0.5">
              Day {state.day + 1}/30 · same depth · same time
            </div>
          </div>
          <button
            data-testid="btn-compare-close"
            onClick={onClose}
            className="hud-btn w-9 h-9 rounded-full"
          >
            ×
          </button>
        </div>

        <div className="flex gap-4">
          {renderPreview(ai, "AI Reconstruction", "#00f0ff")}
          {renderPreview(gl, "GLORYS Reference", "#ffb800")}
        </div>

        {diff && (
          <div className="mt-5">
            <div className="flex items-center justify-between mb-2">
              <div className="label-caps text-rose-300/80">Difference (AI − GLORYS)</div>
              <div className="text-[10px] font-mono text-slate-400">
                mean {diff.mean.toFixed(3)}°C · max |δ| {diff.absMax.toFixed(3)}°C
              </div>
            </div>
            <SliceCanvas
              data={diff.grid}
              nx={ai.nx}
              ny={ai.ny}
              palette={PALETTES.thermal}
              range={2 * diff.absMax || 1}
              min={-diff.absMax}
            />
          </div>
        )}
      </div>
    </div>
  );
}

function computeDiff(a, b, nx, ny) {
  const grid = [];
  let sum = 0;
  let absMax = 0;
  for (let j = 0; j < ny; j++) {
    grid.push([]);
    for (let i = 0; i < nx; i++) {
      const d = a[j][i] - b[j][i];
      grid[j].push(d);
      sum += d;
      if (Math.abs(d) > absMax) absMax = Math.abs(d);
    }
  }
  return { grid, mean: sum / (nx * ny), absMax };
}

function SliceCanvas({ data, nx, ny, palette, range, min }) {
  const ref = (node) => {
    if (!node) return;
    const ctx = node.getContext("2d");
    const scale = Math.min(360 / nx, 160 / ny);
    node.width = nx * scale;
    node.height = ny * scale;
    const img = ctx.createImageData(nx, ny);
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        const t = (data[j][i] - min) / range;
        const [r, g, b] = sampleColor(Math.max(0, Math.min(1, t)), palette);
        const idx = (j * nx + i) * 4;
        img.data[idx] = r;
        img.data[idx + 1] = g;
        img.data[idx + 2] = b;
        img.data[idx + 3] = 255;
      }
    }
    // draw scaled
    const tmp = document.createElement("canvas");
    tmp.width = nx;
    tmp.height = ny;
    tmp.getContext("2d").putImageData(img, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(tmp, 0, 0, node.width, node.height);
  };
  return <canvas ref={ref} style={{ width: "100%", borderRadius: 8, border: "1px solid rgba(255,255,255,0.08)" }} />;
}
