import { ScatterplotLayer, BitmapLayer, IconLayer } from '@deck.gl/layers';

let cachedCanvas = null;
let lastSlice = null;
let lastVar = null;

function getColormapColor(val, min, max) {
  const t = Math.max(0, Math.min(1, (val - min) / (max - min)));
  if (t < 0.33) return [0, Math.floor(t * 3 * 255), 255];
  if (t < 0.66) return [0, 255, Math.floor((1 - (t - 0.33) * 3) * 255)];
  return [255, Math.floor((1 - (t - 0.66) * 3) * 255), 0];
}

function getGridCanvas(slice, variable) {
  if (!slice || slice.length === 0) return null;
  if (slice === lastSlice && variable?.key === lastVar?.key) return cachedCanvas;

  const lats = slice.length;
  const lons = slice[0].length;
  const canvas = document.createElement('canvas');
  canvas.width = lons;
  canvas.height = lats;
  const ctx = canvas.getContext('2d');
  const imgData = ctx.createImageData(lons, lats);

  const min = variable?.min || 15;
  const max = variable?.max || 32;

  for (let i = 0; i < lats; i++) {
    for (let j = 0; j < lons; j++) {
      // MapLibre bounds: [45, 5] (bottom-left) to [105, 30] (top-right)
      // i=0 is lat 5 (bottom), i=100 is lat 30 (top)
      // Canvas y=0 is top, so we flip i.
      const canvasY = lats - 1 - i;
      const idx = (canvasY * lons + j) * 4;
      const val = slice[i][j];
      
      if (val != null) {
        const color = getColormapColor(val, min, max);
        imgData.data[idx] = color[0];
        imgData.data[idx+1] = color[1];
        imgData.data[idx+2] = color[2];
        imgData.data[idx+3] = 200; // Opacity 0-255
      }
    }
  }
  ctx.putImageData(imgData, 0, 0);

  cachedCanvas = canvas;
  lastSlice = slice;
  lastVar = variable;
  return canvas;
}

export function createOceanLayers({ gridData, depthIndex, variable, zoom }) {
  if (!gridData || gridData.length === 0) return [];

  const latMin = 5;
  const lonMin = 45;
  const latMax = 30;
  const lonMax = 105;
  const resolution = 0.25;

  const slice = gridData[depthIndex];
  if (!slice) return [];

  const layers = [];

  // Far Zoom (< 5): Show continuous raster (BitmapLayer)
  if (zoom < 5) {
    const canvas = getGridCanvas(slice, variable);
    if (canvas) {
      layers.push(
        new BitmapLayer({
          id: 'ocean-bitmap-layer',
          bounds: [lonMin, latMin, lonMax, latMax],
          image: canvas,
          opacity: 0.85,
          pickable: true,
        })
      );
    }
  } 
  // Medium/Close Zoom (>= 5): Show discrete grid points (ScatterplotLayer)
  else {
    const points = [];
    let step = 1;
    if (zoom < 6) step = 4;
    else if (zoom < 7) step = 2;

    for (let i = 0; i < slice.length; i += step) {
      if (!slice[i]) continue;
      for (let j = 0; j < slice[i].length; j += step) {
        const val = slice[i][j];
        if (val !== null && val !== undefined) {
          points.push({
            position: [lonMin + j * resolution, latMin + i * resolution],
            value: val,
            depth_m: depthIndex,
          });
        }
      }
    }

    layers.push(
      new ScatterplotLayer({
        id: 'ocean-data-points',
        data: points,
        pickable: true,
        opacity: 0.9,
        stroked: false,
        filled: true,
        radiusScale: 1,
        radiusMinPixels: zoom > 6 ? 6 : 3,
        radiusMaxPixels: 20,
        getPosition: d => d.position,
        getFillColor: d => getColormapColor(d.value, variable?.min || 15, variable?.max || 32),
        getRadius: zoom > 6 ? 12000 : 15000,
        updateTriggers: {
          getFillColor: [variable],
          getRadius: [zoom]
        },
        transitions: {
          getFillColor: 200,
        }
      })
    );
  }

  return layers;
}
