import React, { useState, useEffect } from 'react';
import Map from 'react-map-gl';
import maplibregl from 'maplibre-gl';
import DeckGL from '@deck.gl/react';
import { createOceanLayers } from '../components/OceanDeckGLLayer';
import MapSidebar from '../components/MapSidebar';
import { Loader2 } from 'lucide-react';
import 'maplibre-gl/dist/maplibre-gl.css';

const INITIAL_VIEW_STATE = {
  longitude: 75,
  latitude: 17.5,
  zoom: 3.5,
  pitch: 0,
  bearing: 0
};

// MapLibre base map style (Carto Dark Matter is a good free one)
const MAP_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json';

export default function MapExplorer({ onSelectPoint }) {
  const [currentDate, setCurrentDate] = useState('2020-05-15');
  const [variable, setVariable] = useState('sst');
  const [depthIndex, setDepthIndex] = useState(0);
  
  const [viewState, setViewState] = useState(INITIAL_VIEW_STATE);
  const [gridData, setGridData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [hoverInfo, setHoverInfo] = useState(null);

  useEffect(() => {
    // Fetch data for the selected date
    const fetchData = async () => {
      setLoading(true);
      try {
        const res = await fetch(`http://localhost:8000/api/predict/${currentDate}`);
        if (!res.ok) throw new Error('Failed to fetch data');
        const json = await res.json();
        
        // Data format: data[depth][lat][lon]
        if (json && json.data) {
          setGridData(json.data);
        }
      } catch (err) {
        console.error("Error fetching map data:", err);
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, [currentDate]);

  const handleLocationSubmit = (lat, lon) => {
    setViewState(v => ({
      ...v,
      longitude: lon,
      latitude: lat,
      zoom: 6,
      transitionDuration: 1000
    }));
  };

  const onClick = (info) => {
    if (info.coordinate) {
      const [lon, lat] = info.coordinate;
      // Navigate to the 3D Ocean Experience view for this lat/lon
      onSelectPoint({ lat, lon, date: currentDate });
    }
  };

  const layers = createOceanLayers({
    gridData,
    depthIndex,
    variable: { key: variable, min: 15, max: 32 }, // Hardcoded bounds for now
    zoom: viewState.zoom
  });

  return (
    <div className="w-full h-full flex relative overflow-hidden bg-[#01050a]">
      {/* Sidebar */}
      <MapSidebar
        currentDate={currentDate}
        setCurrentDate={setCurrentDate}
        variable={variable}
        setVariable={setVariable}
        depthIndex={depthIndex}
        setDepthIndex={setDepthIndex}
        onLocationSubmit={handleLocationSubmit}
      />

      {/* Map Area */}
      <div className="flex-1 relative" style={{ minWidth: 0 }}>
        <DeckGL
          style={{ width: '100%', height: '100%' }}
          layers={layers}
          viewState={viewState}
          onViewStateChange={({ viewState }) => setViewState(viewState)}
          controller={true}
          onClick={onClick}
          onHover={(info) => setHoverInfo(info)}
          getCursor={({ isHovering }) => isHovering ? 'pointer' : 'grab'}
        >
          <Map
            mapLib={maplibregl}
            mapStyle={MAP_STYLE}
            reuseMaps
            preventStyleDiffing
            style={{ width: '100%', height: '100%' }}
          />
        </DeckGL>
        
        {/* Loading Overlay */}
        {loading && (
          <div className="absolute top-4 right-4 bg-black/60 backdrop-blur-md text-cyan-400 px-4 py-2 rounded-full flex items-center gap-2 border border-cyan-500/30">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span className="text-sm font-medium">Loading subsurface data...</span>
          </div>
        )}

        {/* Hover Tooltip */}
        {hoverInfo && hoverInfo.object && (
          <div
            className="absolute z-10 pointer-events-none bg-black/80 backdrop-blur-md border border-white/20 text-white p-3 rounded-lg shadow-xl text-sm"
            style={{ left: hoverInfo.x + 15, top: hoverInfo.y + 15 }}
          >
            <div className="font-semibold text-cyan-400 mb-1 border-b border-white/10 pb-1">
              Data Point
            </div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1">
              <span className="text-gray-400">Lat:</span>
              <span className="font-mono">{hoverInfo.coordinate[1].toFixed(2)}°N</span>
              <span className="text-gray-400">Lon:</span>
              <span className="font-mono">{hoverInfo.coordinate[0].toFixed(2)}°E</span>
              <span className="text-gray-400">Value:</span>
              <span className="font-mono text-cyan-200">{hoverInfo.object.value.toFixed(2)}</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
