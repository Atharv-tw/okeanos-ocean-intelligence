import { ScatterplotLayer } from '@deck.gl/layers';

/**
 * Creates the DeckGL layers for the Ocean Map.
 * 
 * @param {Object} props
 * @param {Array} props.gridData - 3D Volume data array [depth][lat][lon] from backend.
 * @param {Number} props.depthIndex - Which depth index to slice (0..14).
 * @param {Object} props.variable - Current variable config (e.g. {key: 'sst', min: 15, max: 32, ramp: 'turbo'}).
 * @param {Number} props.zoom - Current map zoom level, to control point density LOD.
 */
export function createOceanLayers({ gridData, depthIndex, variable, zoom }) {
  if (!gridData || gridData.length === 0) return [];

  // Implement the zoom-dependent point-density logic.
  // The NIO bounding box is Lon 45E-105E, Lat 5N-30N
  // Resolution is 0.25 deg -> 101 lats, 241 lons
  const latMin = 5;
  const lonMin = 45;
  const resolution = 0.25;

  const points = [];
  const slice = gridData[depthIndex]; // [lat][lon]

  // Zoom-dependent LOD logic:
  let step = 4;
  if (zoom >= 6) step = 1;
  else if (zoom >= 5) step = 2;
  else if (zoom >= 4) step = 4;
  else step = 8; // Sparse at high level

  if (slice) {
    for (let i = 0; i < slice.length; i += step) {
      if (!slice[i]) continue;
      for (let j = 0; j < slice[i].length; j += step) {
        const val = slice[i][j];
        if (val !== null && val !== undefined) {
          points.push({
            position: [lonMin + j * resolution, latMin + i * resolution],
            value: val,
            depth_m: depthIndex, // index for now
          });
        }
      }
    }
  }

  const getColor = (val) => {
    const min = variable?.min || 15;
    const max = variable?.max || 32;
    const t = Math.max(0, Math.min(1, (val - min) / (max - min)));
    
    // Simple interpolation from blue -> cyan -> yellow -> red
    if (t < 0.33) return [0, Math.floor(t * 3 * 255), 255];
    if (t < 0.66) return [0, 255, Math.floor((1 - (t - 0.33) * 3) * 255)];
    return [255, Math.floor((1 - (t - 0.66) * 3) * 255), 0];
  };

  const scatterLayer = new ScatterplotLayer({
    id: 'ocean-data-points',
    data: points,
    pickable: true,
    opacity: 0.8,
    stroked: false,
    filled: true,
    radiusScale: 1,
    radiusMinPixels: 3,
    radiusMaxPixels: 15,
    lineWidthMinPixels: 0,
    getPosition: d => d.position,
    getFillColor: d => getColor(d.value),
    getRadius: zoom > 5 ? 8000 : 15000,
    updateTriggers: {
      getFillColor: [variable],
      getRadius: [zoom]
    },
    transitions: {
      getFillColor: 300,
    }
  });

  return [scatterLayer];
}
