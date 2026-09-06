import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Map } from "react-map-gl/maplibre";
import DeckGL from "@deck.gl/react";
import { ScatterplotLayer } from "@deck.gl/layers";
import { AlertCircle, Loader2 } from "lucide-react";

import { createOceanLayers } from "../components/OceanDeckGLLayer";
import MapSidebar from "../components/MapSidebar";
import { fetchMapMetadata, fetchTemperatureSlice } from "../lib/mapApi";
import "maplibre-gl/dist/maplibre-gl.css";

const INITIAL_VIEW_STATE = { longitude: 75, latitude: 17.5, zoom: 3.6, pitch: 0, bearing: 0 };
const MAP_STYLE = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";
const TEMPERATURE_RANGE = { min: 0, max: 32 };

function nearestGridPoint(lat, lon, domain) {
  const snap = (value, origin) => origin + Math.round((value - origin) / domain.resolution) * domain.resolution;
  return { lat: snap(lat, domain.lat_min), lon: snap(lon, domain.lon_min) };
}

function valueAt(slice, point, domain) {
  if (!slice || !point) return null;
  const latIndex = Math.round((point.lat - domain.lat_min) / domain.resolution);
  const lonIndex = Math.round((point.lon - domain.lon_min) / domain.resolution);
  const value = slice[latIndex]?.[lonIndex];
  return Number.isFinite(value) ? value : null;
}

export default function MapExplorer({ onSelectPoint, selectedPoint }) {
  const [metadata, setMetadata] = useState(null);
  const [date, setDate] = useState("2020-01-01");
  const [depthIndex, setDepthIndex] = useState(0);
  const [slice, setSlice] = useState(null);
  const [viewState, setViewState] = useState(INITIAL_VIEW_STATE);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [hoverPoint, setHoverPoint] = useState(null);
  const containerRef = useRef(null);

  useEffect(() => {
    let active = true;
    fetchMapMetadata()
      .then((result) => active && setMetadata(result))
      .catch((cause) => active && setError(cause.message))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, []);

  const depths = metadata?.depths || [];
  const domain = metadata?.domain;
  const depthM = depths[depthIndex];

  useEffect(() => {
    if (!domain || depthM === undefined) return undefined;
    let active = true;
    setLoading(true);
    setError(null);
    setSlice(null);
    fetchTemperatureSlice({ date, depthM })
      .then((result) => active && setSlice(result.data))
      .catch((cause) => active && setError(cause.message))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [date, depthM, domain]);

  const pointFromCoordinate = useCallback((coordinate) => {
    if (!coordinate || !domain) return null;
    const [lon, lat] = coordinate;
    if (lat < domain.lat_min || lat > domain.lat_max || lon < domain.lon_min || lon > domain.lon_max) {
      return null;
    }
    return nearestGridPoint(lat, lon, domain);
  }, [domain]);

  const handleClick = useCallback((info) => {
    const point = pointFromCoordinate(info.coordinate);
    if (!point) return;
    if (valueAt(slice, point, domain) === null) {
      setError("That selected grid cell is land or below the seabed at this depth.");
      return;
    }
    onSelectPoint({ ...point, date });
  }, [date, domain, onSelectPoint, pointFromCoordinate, slice]);

  const handleHover = useCallback((info) => {
    const point = pointFromCoordinate(info.coordinate);
    const value = valueAt(slice, point, domain);
    setHoverPoint(point && value !== null ? { ...point, value, x: info.x, y: info.y } : null);
  }, [domain, pointFromCoordinate, slice]);

  const layers = useMemo(() => {
    const result = createOceanLayers({ slice, domain, range: TEMPERATURE_RANGE });
    if (selectedPoint && domain) {
      result.push(new ScatterplotLayer({
        id: "selected-grid-point",
        data: [{ position: [selectedPoint.lon, selectedPoint.lat] }],
        getPosition: (row) => row.position,
        getFillColor: [0, 242, 254],
        getLineColor: [255, 255, 255],
        getRadius: 12000,
        radiusMinPixels: 6,
        radiusMaxPixels: 14,
        lineWidthMinPixels: 2,
        stroked: true,
        pickable: false,
      }));
    }
    return result;
  }, [domain, selectedPoint, slice]);

  const maxBounds = domain && [
    [domain.lon_min - 5, domain.lat_min - 5],
    [domain.lon_max + 5, domain.lat_max + 5],
  ];

  return (
    <div className="w-full h-full flex relative overflow-hidden bg-[#030712]" ref={containerRef}>
      <MapSidebar
        date={date}
        setDate={setDate}
        depths={depths}
        depthIndex={depthIndex}
        setDepthIndex={setDepthIndex}
        domain={domain}
        selectedPoint={selectedPoint}
        onLocationSubmit={(lat, lon) => {
          const point = nearestGridPoint(lat, lon, domain);
          if (valueAt(slice, point, domain) === null) {
            setError("That selected grid cell is land or below the seabed at this depth.");
            return;
          }
          setViewState((current) => ({
            ...current,
            latitude: point.lat,
            longitude: point.lon,
            zoom: 6,
            transitionDuration: 900,
          }));
          onSelectPoint({ ...point, date });
        }}
      />

      <div className="flex-1 relative min-w-0 min-h-0" data-testid="landing-region-map-canvas">
        <DeckGL
          style={{ width: "100%", height: "100%" }}
          layers={layers}
          viewState={viewState}
          onViewStateChange={({ viewState: next }) => setViewState(next)}
          controller={{ minZoom: 3, maxZoom: 10 }}
          onClick={handleClick}
          onHover={handleHover}
          getCursor={({ isHovering }) => (isHovering ? "crosshair" : "grab")}
        >
          <Map mapStyle={MAP_STYLE} maxBounds={maxBounds} reuseMaps preventStyleDiffing />
        </DeckGL>

        <div className="absolute top-4 left-4 z-10 border border-cyan-400/30 bg-slate-950/85 backdrop-blur-md px-4 py-3 shadow-[0_0_18px_rgba(0,242,254,0.1)]">
          <p className="text-[10px] tracking-[0.2em] uppercase text-cyan-300">Okeanos · SIH26066</p>
          <h1 className="mt-1 font-mono text-lg text-white">North Indian Ocean Reconstruction</h1>
          <p className="mt-1 text-xs text-slate-300">AI temperature field · {depthM ?? "—"} m · {date}</p>
        </div>

        <div className="absolute right-4 bottom-5 z-10 w-56 border border-cyan-400/30 bg-slate-950/85 p-3 backdrop-blur-md">
          <div className="mb-2 flex justify-between text-[10px] font-mono text-slate-300"><span>0 °C</span><span>32 °C</span></div>
          <div className="h-3 bg-gradient-to-r from-[#313695] via-[#ffffbf] to-[#a50026]" />
          <p className="mt-2 text-[10px] text-slate-400">Fixed temperature scale. Transparent cells are land or below the seabed.</p>
        </div>

        {loading && <div className="absolute top-4 right-4 z-10 flex items-center gap-2 rounded-full border border-cyan-400/30 bg-slate-950/85 px-4 py-2 text-sm text-cyan-200 backdrop-blur-md"><Loader2 className="h-4 w-4 animate-spin" />Loading Okeanos field…</div>}

        {error && <div className="absolute inset-0 z-20 flex items-center justify-center bg-slate-950/35 p-5"><div className="max-w-md border border-rose-400/50 bg-slate-950/95 p-6 text-center shadow-2xl"><AlertCircle className="mx-auto mb-3 h-8 w-8 text-rose-400" /><h2 className="font-mono text-base text-white">Real field unavailable</h2><p className="mt-2 text-sm leading-6 text-slate-300">{error}</p><p className="mt-3 text-xs text-slate-500">No synthetic ocean data is displayed in this map.</p></div></div>}

        {hoverPoint && <div className="pointer-events-none absolute z-10 border border-white/20 bg-slate-950/90 p-3 font-mono text-xs text-white shadow-xl" style={{ left: hoverPoint.x + 15, top: hoverPoint.y + 15 }}><p className="text-cyan-300">Reconstructed temperature</p><p className="mt-1">{hoverPoint.lat.toFixed(2)}°N · {hoverPoint.lon.toFixed(2)}°E</p><p>{depthM} m · {hoverPoint.value.toFixed(2)} °C</p></div>}
      </div>
    </div>
  );
}
