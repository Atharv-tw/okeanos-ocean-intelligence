// Demo Data Provider for OKEANOS
// Generates deterministic, realistic-looking spatial fields for frontend testing.

export async function fetchMapMetadata() {
  // Simulate network delay
  await new Promise((resolve) => setTimeout(resolve, 300));
  
  return {
    domain: { lat_min: 5.0, lat_max: 30.0, lon_min: 45.0, lon_max: 105.0, resolution: 0.25 },
    depths: [0.0, 5.0, 10.0, 20.0, 30.0, 50.0, 75.0, 100.0, 125.0, 150.0, 200.0, 300.0, 500.0, 700.0, 1000.0]
  };
}

export async function fetchTemperatureSlice({ date, depthM }) {
  await new Promise((resolve) => setTimeout(resolve, 300));
  
  const nLat = 101;
  const nLon = 241;
  
  // Calculate a base temperature that drops with depth
  // Surface is ~28C, drops to ~4C at 1000m
  const baseTemp = 28 - Math.min(24, (depthM / 1000) * 24);
  
  // Generate spatial data using sine waves for realistic gradients
  const data = new Array(nLat * nLon).fill(0).map((_, i) => {
    const row = Math.floor(i / nLon);
    const col = i % nLon;
    
    // Latitudinal gradient: warmer near equator (lower rows in grid)
    const latGradient = (nLat - row) * 0.05;
    
    // Longitudinal large-scale variation
    const lonGradient = Math.sin((col / nLon) * Math.PI) * 1.5;
    
    // Smaller scale eddies
    const eddy = Math.sin(row / 8) * Math.cos(col / 12) * 1.2;
    
    // Seasonality based on date (very simplistic)
    const month = parseInt(date.split('-')[1] || "1", 10);
    const season = Math.sin((month / 12) * Math.PI * 2) * 1.0;
    
    // Final temperature
    let temp = baseTemp + latGradient + lonGradient + eddy + season;
    
    // Add some noise
    temp += (Math.random() * 0.4 - 0.2);
    
    // Avoid dropping below freezing or above 35
    return Math.max(-1.5, Math.min(35, temp));
  });
  
  return {
    date: date,
    depth_m: depthM,
    shape: [nLat, nLon],
    data: data,
    is_synthetic: true,
    model_loaded: true,
    stage: "B"
  };
}

export async function fetchTemperatureProfile({ date, lat, lon }) {
  await new Promise((resolve) => setTimeout(resolve, 200));
  
  // Surface temp depends loosely on latitude
  const surfaceTemp = 28 - Math.max(0, (lat - 5) * 0.2);
  
  return {
    profile: [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000].map(d => {
      // Exponential decay to approximate thermocline
      const temp = 4 + (surfaceTemp - 4) * Math.exp(-d / 150);
      return {
        depth_m: d,
        temp_c: temp + (Math.random() * 0.2 - 0.1)
      };
    })
  };
}

export async function fetchDemoObservations() {
  await new Promise((resolve) => setTimeout(resolve, 200));
  
  const observations = [];
  const numPoints = 250;
  
  // deterministic random using simple seed
  let seed = 12345;
  const random = () => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };
  
  // Generate random points in the NIO domain
  for (let i = 0; i < numPoints; i++) {
    // Generate until we find a water point
    let lat, lon, isWater;
    let attempts = 0;
    
    do {
      lat = 5 + random() * 25; // 5N to 30N
      lon = 45 + random() * 60; // 45E to 105E
      isWater = true;
      
      // Simple land mask rejection
      // Arabian Peninsula
      if (lon < 60 && lat > 15) isWater = false;
      // India (approx triangle)
      if (lon > 70 && lon < 85 && lat > 8 + (lon - 72) * 1.5) isWater = false;
      if (lon >= 72 && lon < 80 && lat > 12) isWater = false;
      // SE Asia / Indochina
      if (lon > 95 && lat > 10) isWater = false;
      
      attempts++;
    } while (!isWater && attempts < 50);
    
    if (isWater) {
      observations.push({
        id: `demo-obs-${i}`,
        lat: lat,
        lon: lon,
        temp_c: 20 + random() * 10,
        type: "DEMO OBSERVATION"
      });
    }
  }
  
  return {
    type: "FeatureCollection",
    features: observations.map(obs => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [obs.lon, obs.lat] },
      properties: obs
    }))
  };
}
