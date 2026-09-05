/**
 * Snapshot the current WebGL scene, composite an info strip over it, and
 * trigger a PNG download.
 */
export async function snapshotScene({ regionName, dateStr, depthM, dataset, mode }) {
  const canvas = document.querySelector('canvas[data-engine], canvas');
  if (!canvas) return false;

  // Force re-render before grabbing (canvas is auto-cleared to background otherwise)
  const src = canvas.toDataURL("image/png");
  const img = await loadImage(src);

  const w = img.width;
  const h = img.height;
  const out = document.createElement("canvas");
  out.width = w;
  out.height = h;
  const ctx = out.getContext("2d");
  ctx.drawImage(img, 0, 0);

  // Bottom strip
  const strip = Math.round(h * 0.09);
  const grad = ctx.createLinearGradient(0, h - strip, 0, h);
  grad.addColorStop(0, "rgba(1,5,10,0)");
  grad.addColorStop(0.4, "rgba(1,5,10,0.75)");
  grad.addColorStop(1, "rgba(1,5,10,0.95)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, h - strip, w, strip);

  // Text
  const padding = Math.round(w * 0.025);
  ctx.font = `bold ${Math.round(strip * 0.28)}px "Cabinet Grotesk", sans-serif`;
  ctx.fillStyle = "#00f0ff";
  ctx.textBaseline = "top";
  ctx.fillText("NIO Explorer", padding, h - strip + padding * 0.6);

  ctx.font = `${Math.round(strip * 0.18)}px "JetBrains Mono", monospace`;
  ctx.fillStyle = "#f8fafc";
  const line = `${regionName || "North Indian Ocean"}   ·   ${dateStr || ""}   ·   ${depthM ?? 0} m   ·   ${dataset || ""}   ·   ${mode || ""}`;
  ctx.fillText(line.toUpperCase(), padding, h - strip + padding * 0.6 + strip * 0.4);

  // Accent line
  ctx.fillStyle = "#00f0ff";
  ctx.fillRect(padding, h - strip + strip * 0.35, Math.round(w * 0.06), 2);

  const out64 = out.toDataURL("image/png");
  const a = document.createElement("a");
  a.href = out64;
  a.download = `nio-explorer-${(dateStr || "snapshot").replace(/[^0-9-]/g, "")}-d${depthM ?? 0}.png`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  return true;
}

function loadImage(src) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.src = src;
  });
}
