import { BitmapLayer } from "@deck.gl/layers";
import { THERMAL, normalize, sampleColor } from "../lib/palette";

let cachedCanvas = null;
let lastSlice = null;
let lastRange = null;

function gridCanvas(slice, range) {
  if (!slice || slice.length === 0) return null;
  if (slice === lastSlice && range === lastRange) return cachedCanvas;

  const nLat = slice.length;
  const nLon = slice[0]?.length || 0;
  if (!nLon) return null;

  const canvas = document.createElement("canvas");
  canvas.width = nLon;
  canvas.height = nLat;
  const context = canvas.getContext("2d");
  const image = context.createImageData(nLon, nLat);

  for (let latIndex = 0; latIndex < nLat; latIndex += 1) {
    for (let lonIndex = 0; lonIndex < nLon; lonIndex += 1) {
      const value = slice[latIndex][lonIndex];
      const pixelIndex = ((nLat - 1 - latIndex) * nLon + lonIndex) * 4;
      if (!Number.isFinite(value)) continue;

      const [red, green, blue] = sampleColor(normalize(value, range.min, range.max), THERMAL);
      image.data[pixelIndex] = red;
      image.data[pixelIndex + 1] = green;
      image.data[pixelIndex + 2] = blue;
      image.data[pixelIndex + 3] = 210;
    }
  }

  context.putImageData(image, 0, 0);
  cachedCanvas = canvas;
  lastSlice = slice;
  lastRange = range;
  return canvas;
}

export function createOceanLayers({ slice, domain, range }) {
  const image = gridCanvas(slice, range);
  if (!image || !domain) return [];

  return [
    new BitmapLayer({
      id: "reconstructed-temperature",
      bounds: [domain.lon_min, domain.lat_min, domain.lon_max, domain.lat_max],
      image,
      opacity: 0.88,
      pickable: false,
    }),
  ];
}
