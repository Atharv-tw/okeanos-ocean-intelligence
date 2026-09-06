// Dummy API to replace real backend calls until it's connected.
// Simulates the exact structure of real JSON responses.

const LON_MIN = 45;
const LON_MAX = 105;
const LAT_MIN = 5;
const LAT_MAX = 30;
const RESOLUTION = 0.25;

const LATS = Math.round((LAT_MAX - LAT_MIN) / RESOLUTION) + 1; // 101
const LONS = Math.round((LON_MAX - LON_MIN) / RESOLUTION) + 1; // 241
const DEPTH_LEVELS = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000];

// Pseudo-random noise for smooth generation
function generateNoise(x, y, z, seed) {
  return (Math.sin(x * 0.1 + seed) + Math.cos(y * 0.1 - seed) + Math.sin(z * 0.05)) / 3;
}

export async function fetchGrid({ date, variable }) {
  // Simulate network delay
  await new Promise(r => setTimeout(r, 600));

  let data = [];
  
  // Seed based on variable and date
  const seed = (variable.charCodeAt(0) || 0) + (new Date(date).getTime() / 1000000000);

  for (let dIdx = 0; dIdx < DEPTH_LEVELS.length; dIdx++) {
    const depth = DEPTH_LEVELS[dIdx];
    const slice = [];
    
    // Depth scaling
    const depthScale = Math.max(0, 1 - (depth / 1000));
    
    for (let i = 0; i < LATS; i++) {
      const row = [];
      const lat = LAT_MIN + i * RESOLUTION;
      
      for (let j = 0; j < LONS; j++) {
        const lon = LON_MIN + j * RESOLUTION;
        
        let val;
        const noise = generateNoise(lat, lon, depth, seed);

        if (variable === 'sst') {
          // Temperature: 32 down to 4 based on depth
          const baseT = 28 + (lat / 30) * 4;
          val = 4 + (baseT - 4) * Math.pow(depthScale, 1.5) + noise * 2;
        } else if (variable === 'sss') {
          // Salinity: ~35
          val = 35 + noise;
        } else if (variable === 'ssh') {
          // SSH: -0.5 to 0.5
          val = noise * 0.5;
        } else if (variable === 'ucur' || variable === 'uwind') {
          val = noise * (variable === 'ucur' ? 1.5 : 10);
        } else if (variable === 'vcur' || variable === 'vwind') {
          const noiseV = generateNoise(lat, lon + 100, depth, seed + 50);
          val = noiseV * (variable === 'vcur' ? 1.5 : 10);
        } else {
          val = noise * 10;
        }
        
        row.push(val);
      }
      slice.push(row);
    }
    data.push(slice);
  }

  return {
    date,
    variable,
    lats: LATS,
    lons: LONS,
    depths: DEPTH_LEVELS.length,
    data
  };
}

export async function fetchPoint({ lat, lon, date, variable, depthIndex = 0 }) {
  await new Promise(r => setTimeout(r, 200));
  
  // Reuse same logic
  const seed = (variable.charCodeAt(0) || 0) + (new Date(date).getTime() / 1000000000);
  const depth = DEPTH_LEVELS[depthIndex];
  const depthScale = Math.max(0, 1 - (depth / 1000));
  const noise = generateNoise(lat, lon, depth, seed);
  
  let val = 0;
  if (variable === 'sst') val = 4 + (28 + (lat/30)*4 - 4) * Math.pow(depthScale, 1.5) + noise * 2;
  else if (variable === 'sss') val = 35 + noise;
  else if (variable === 'ssh') val = noise * 0.5;
  else if (variable.startsWith('u')) val = noise * 5;
  else if (variable.startsWith('v')) val = generateNoise(lat, lon+100, depth, seed+50) * 5;
  
  return { lat, lon, date, variable, depth, value: val };
}

export async function fetchProfile({ lat, lon, date, variable = 'sst' }) {
  await new Promise(r => setTimeout(r, 400));
  
  const seed = (variable.charCodeAt(0) || 0) + (new Date(date).getTime() / 1000000000);
  const profile = DEPTH_LEVELS.map(depth => {
    const depthScale = Math.max(0, 1 - (depth / 1000));
    const noise = generateNoise(lat, lon, depth, seed);
    let val = 4 + (28 + (lat/30)*4 - 4) * Math.pow(depthScale, 1.5) + noise * 2;
    return val;
  });

  return { lat, lon, date, variable, profile, depths: DEPTH_LEVELS };
}

export async function fetchValidate({ lat, lon, date }) {
  await new Promise(r => setTimeout(r, 500));
  
  const seed = new Date(date).getTime() / 1000000000;
  
  const modelProfile = [];
  const truthProfile = [];
  const metrics = [];
  
  for(let i=0; i<DEPTH_LEVELS.length; i++){
    const depth = DEPTH_LEVELS[i];
    const depthScale = Math.max(0, 1 - (depth / 1000));
    const noise = generateNoise(lat, lon, depth, seed);
    const base = 4 + (28 + (lat/30)*4 - 4) * Math.pow(depthScale, 1.5);
    
    const model = base + noise * 2;
    const truth = model + (Math.random() * 0.5 - 0.25);
    
    modelProfile.push(model);
    truthProfile.push(truth);
    
    metrics.push({
      depth,
      rmse: Math.abs(model - truth).toFixed(3),
      bias: (model - truth).toFixed(3),
      correlation: (0.9 + Math.random() * 0.09).toFixed(3)
    });
  }
  
  return {
    lat, lon, date, 
    model: modelProfile,
    truth: truthProfile,
    depths: DEPTH_LEVELS,
    metrics
  };
}
