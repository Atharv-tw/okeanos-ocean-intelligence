import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Map } from 'react-map-gl/maplibre';
import DeckGL from '@deck.gl/react';
import { ScatterplotLayer } from '@deck.gl/layers';
import { createOceanLayers } from '../components/OceanDeckGLLayer';
import MapSidebar from '../components/MapSidebar';
import { Loader2, AlertCircle } from 'lucide-react';
import { fetchGrid } from '../lib/dummyApi';
import 'maplibre-gl/dist/maplibre-gl.css';

const INITIAL_VIEW_STATE = {
  longitude: 75,
  latitude: 17.5,
  zoom: 3.5,
  pitch: 0,
  bearing: 0,
};

const MAP_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json';

// Bounds strictly around NIO (45-105E, 5-30N), with slight padding
const MAX_BOUNDS = [
  [40, 0], // Southwest coords
  [110, 35] // Northeast coords
];

export default function MapExplorer({ onSelectPoint, selectedPoint }) {
  const [currentDate, setCurrentDate] = useState('2020-05-15');
  const [variable, setVariable] = useState('sst');
  const [depthIndex, setDepthIndex] = useState(0);
  
  const [viewState, setViewState] = useState(INITIAL_VIEW_STATE);
  const [gridResponse, setGridResponse] = useState(null);
  
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [hoverInfo, setHoverInfo] = useState(null);
  
  const containerRef = useRef(null);

  // Critical Blank-Map Prevention: Resize observer
  useEffect(() => {
    if (!containerRef.current) return;
    const observer = new ResizeObserver((entries) => {
      for (let entry of entries) {
        if (entry.contentRect.width === 0 || entry.contentRect.height === 0) {
          console.warn("Map container has 0 dimensions, map may be blank.");
        }
      }
    });
    observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, []);

  // Fetch Data
  useEffect(() => {
    let active = true;
    const loadGrid = async () => {
      setLoading(true);
      setErrorMsg(null);
      try {
        const res = await fetchGrid({ date: currentDate, variable });
        
        // Blank Map Prevention: Data Validation
        if (!res || !res.data || res.data.length === 0) {
          throw new Error("Grid data returned empty from server");
        }
        if (res.lats !== 101 || res.lons !== 241) {
          throw new Error(`Grid dimensions mismatch: Expected 101x241, got ${res.lats}x${res.lons}`);
        }
        
        if (active) {
          setGridResponse(res);
        }
      } catch (err) {
        console.error("Grid load error:", err);
        if (active) setErrorMsg(err.message || "Failed to load grid data");
      } finally {
        if (active) setLoading(false);
      }
    };
    loadGrid();
    return () => { active = false; };
  }, [currentDate, variable]);

  const handleLocationSubmit = (lat, lon) => {
    if (lat < 5 || lat > 30 || lon < 45 || lon > 105) {
      setErrorMsg("Coordinates out of NIO bounds (Lon 45-105, Lat 5-30)");
      setTimeout(() => setErrorMsg(null), 3000);
      return;
    }
    const snapLon = Math.round(lon * 4) / 4;
    const snapLat = Math.round(lat * 4) / 4;
    setViewState(v => ({
      ...v,
      longitude: lon,
      latitude: lat,
      zoom: 6,
      transitionDuration: 1000
    }));
    onSelectPoint({ lat: snapLat, lon: snapLon, date: currentDate });
  };

  const onClick = (info) => {
    if (info.coordinate) {
      const [lon, lat] = info.coordinate;
      // Snap to nearest 0.25
      const snapLon = Math.round(lon * 4) / 4;
      const snapLat = Math.round(lat * 4) / 4;
      if (snapLat >= 5 && snapLat <= 30 && snapLon >= 45 && snapLon <= 105) {
        onSelectPoint({ lat: snapLat, lon: snapLon, date: currentDate });
      }
    }
  };

  // Determine global min/max for variable to maintain stable colormap
  let varMin = 15, varMax = 32;
  if (variable === 'sst') { varMin = 4; varMax = 32; }
  else if (variable === 'sss') { varMin = 34; varMax = 36; }
  else if (variable === 'ssh') { varMin = -0.5; varMax = 0.5; }
  else if (variable === 'ucur' || variable === 'vcur') { varMin = -1.5; varMax = 1.5; }
  else if (variable === 'uwind' || variable === 'vwind') { varMin = -10; varMax = 10; }

  const layers = createOceanLayers({
    gridData: gridResponse?.data,
    depthIndex,
    variable: { key: variable, min: varMin, max: varMax },
    zoom: viewState.zoom
  });
  
  // Marker Layer for selected point
  if (selectedPoint) {
    layers.push(
      new ScatterplotLayer({
        id: 'selected-point-marker',
        data: [{ position: [selectedPoint.lon, selectedPoint.lat] }],
        getPosition: d => d.position,
        getFillColor: [255, 50, 50],
        getRadius: 15000,
        radiusMinPixels: 6,
        radiusMaxPixels: 20,
        stroked: true,
        getLineColor: [255, 255, 255],
        lineWidthMinPixels: 2,
        pickable: false,
      })
    );
  }

  return (
    <div className="w-full h-full flex relative overflow-hidden bg-[#01050a]" ref={containerRef}>
      <MapSidebar
        currentDate={currentDate}
        setCurrentDate={setCurrentDate}
        variable={variable}
        setVariable={setVariable}
        depthIndex={depthIndex}
        setDepthIndex={setDepthIndex}
        onLocationSubmit={handleLocationSubmit}
        selectedPoint={selectedPoint}
      />

      <div className="flex-1 relative min-w-0 min-h-0 bg-[#0a0e17]">
        {errorMsg ? (
          <div className="absolute inset-0 flex items-center justify-center z-20">
            <div className="bg-red-950/80 border border-red-500 text-red-200 px-6 py-4 rounded-xl flex flex-col items-center max-w-md text-center backdrop-blur-md">
              <AlertCircle className="w-8 h-8 mb-3 text-red-400" />
              <h2 className="text-lg font-bold mb-1">Grid data failed to load</h2>
              <p className="text-sm">{errorMsg}</p>
            </div>
          </div>
        ) : (
          <DeckGL
            style={{ width: '100%', height: '100%' }}
            layers={layers}
            viewState={viewState}
            onViewStateChange={({ viewState }) => setViewState(viewState)}
            controller={{ minZoom: 3, maxZoom: 12 }}
            onClick={onClick}
            onHover={(info) => setHoverInfo(info)}
            getCursor={({ isHovering }) => isHovering ? 'pointer' : 'grab'}
          >
            <Map
              mapStyle={MAP_STYLE}
              reuseMaps
              preventStyleDiffing
              maxBounds={MAX_BOUNDS}
            />
          </DeckGL>
        )}
        
        {loading && !errorMsg && (
          <div className="absolute top-4 right-4 bg-black/60 backdrop-blur-md text-cyan-400 px-4 py-2 rounded-full flex items-center gap-2 border border-cyan-500/30 z-20">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span className="text-sm font-medium">Loading subsurface data...</span>
          </div>
        )}

        {hoverInfo && hoverInfo.object && (
          <div
            className="absolute z-10 pointer-events-none bg-black/80 backdrop-blur-md border border-white/20 text-white p-3 rounded-lg shadow-xl text-sm"
            style={{ left: hoverInfo.x + 15, top: hoverInfo.y + 15 }}
          >
            <div className="font-semibold text-cyan-400 mb-1 border-b border-white/10 pb-1 uppercase text-xs tracking-wider">
              {variable.toUpperCase()} Observation
            </div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1">
              <span className="text-gray-400">Lon:</span>
              <span className="font-mono text-right">{hoverInfo.object.position[0].toFixed(2)}°E</span>
              <span className="text-gray-400">Lat:</span>
              <span className="font-mono text-right">{hoverInfo.object.position[1].toFixed(2)}°N</span>
              <span className="text-gray-400">Depth:</span>
              <span className="font-mono text-right">{[0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000][hoverInfo.object.depth_m]} m</span>
              <span className="text-gray-400">Value:</span>
              <span className="font-mono text-cyan-200 text-right">{hoverInfo.object.value.toFixed(2)}</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
