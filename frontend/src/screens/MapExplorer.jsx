import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Map, Source, Layer, AttributionControl } from "react-map-gl/maplibre";
import { AlertCircle, Loader2, Menu } from "lucide-react";
import { THERMAL, normalize, sampleColor } from "../lib/palette";

import MapSidebar from "../components/MapSidebar";
import TimelinePlayer from "../components/TimelinePlayer";
import FieldRaster from "../components/map/FieldRaster";
import { paintFieldForMap } from "../lib/colormaps";
import * as realApi from "../lib/mapApi";
import * as demoApi from "../lib/demoApi";
import "maplibre-gl/dist/maplibre-gl.css";

const INITIAL_VIEW_STATE = { longitude: 75, latitude: 17.5, zoom: 4.2, pitch: 0, bearing: 0 };
const MAP_STYLE = {
  version: 8,
  sources: {
    "esri-ocean-base": {
      type: "raster",
      tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256
    },
    "esri-ocean-reference": {
      type: "raster",
      tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Reference/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256
    }
  },
  layers: [
    {
      id: "esri-ocean-base-layer",
      type: "raster",
      source: "esri-ocean-base",
      minzoom: 0,
      maxzoom: 22
    },
    {
      id: "esri-ocean-reference-layer",
      type: "raster",
      source: "esri-ocean-reference",
      minzoom: 0,
      maxzoom: 22
    }
  ]
};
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

// Convert temperature slice to GeoJSON points for clustering
function sliceToGeoJSON(slice, domain) {
  if (!slice || !domain) return null;
  const features = [];
  const nLat = slice.length;
  const nLon = slice[0]?.length || 0;
  for (let latIndex = 0; latIndex < nLat; latIndex++) {
    for (let lonIndex = 0; lonIndex < nLon; lonIndex++) {
      const value = slice[latIndex][lonIndex];
      if (Number.isFinite(value)) {
        const lat = domain.lat_min + latIndex * domain.resolution;
        const lon = domain.lon_min + lonIndex * domain.resolution;
        features.push({
          type: "Feature",
          geometry: { type: "Point", coordinates: [lon, lat] },
          properties: { value, lat, lon }
        });
      }
    }
  }
  return { type: "FeatureCollection", features };
}

// MapLibre layer definitions
const clusterLayer = {
  id: "clusters",
  type: "circle",
  source: "ocean-data",
  filter: ["has", "point_count"],
  paint: {
    "circle-color": ["step", ["get", "point_count"], "#00f2fe", 100, "#0ea5e9", 750, "#0284c7"],
    "circle-radius": ["step", ["get", "point_count"], 15, 100, 20, 750, 25],
    "circle-opacity": 0.8,
    "circle-stroke-width": 1,
    "circle-stroke-color": "#fff"
  }
};

const clusterCountLayer = {
  id: "cluster-count",
  type: "symbol",
  source: "ocean-data",
  filter: ["has", "point_count"],
  layout: {
    "text-field": "{point_count_abbreviated}",
    "text-font": ["Arial Unicode MS Bold"],
    "text-size": 12,
  },
  paint: {
    "text-color": "#ffffff"
  }
};

const unclusteredPointLayer = {
  id: "unclustered-point",
  type: "circle",
  source: "ocean-data",
  filter: ["!", ["has", "point_count"]],
  paint: {
    "circle-color": [
      "interpolate",
      ["linear"],
      ["get", "value"],
      0, "#313695",
      16, "#ffffbf",
      32, "#a50026"
    ],
    "circle-radius": [
      "interpolate",
      ["linear"],
      ["zoom"],
      3, 3,
      5, 10,
      10, 50
    ],
    "circle-opacity": 0.7,
    "circle-stroke-width": 0,
    "circle-pitch-alignment": "map",
  }
};

const demoObservationsLayer = {
  id: "demo-observations",
  type: "circle",
  source: "observations-data",
  filter: ["!", ["has", "point_count"]],
  paint: {
    "circle-color": "#4ade80",
    "circle-radius": 4,
    "circle-stroke-width": 1,
    "circle-stroke-color": "#000000"
  }
};

const obsClusterLayer = {
  id: "obs-clusters",
  type: "circle",
  source: "observations-data",
  filter: ["has", "point_count"],
  paint: {
    "circle-color": "#22c55e",
    "circle-radius": ["step", ["get", "point_count"], 12, 50, 18, 100, 24],
    "circle-stroke-width": 2,
    "circle-stroke-color": "#fff"
  }
};

const obsClusterCountLayer = {
  id: "obs-cluster-count",
  type: "symbol",
  source: "observations-data",
  filter: ["has", "point_count"],
  layout: {
    "text-field": "{point_count_abbreviated}",
    "text-font": ["Arial Unicode MS Bold"],
    "text-size": 11,
  }
};

const targetDomainGeoJSON = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      geometry: {
        type: "LineString",
        coordinates: [
          [45, 5], [105, 5], [105, 30], [45, 30], [45, 5]
        ]
      }
    }
  ]
};

const maskGeoJSON = {
  type: "FeatureCollection",
  features: [
    // Top mask
    { type: "Feature", geometry: { type: "Polygon", coordinates: [[[-180, 30], [180, 30], [180, 85], [-180, 85], [-180, 30]]] } },
    // Bottom mask
    { type: "Feature", geometry: { type: "Polygon", coordinates: [[[-180, -85], [180, -85], [180, 5], [-180, 5], [-180, -85]]] } },
    // Left mask
    { type: "Feature", geometry: { type: "Polygon", coordinates: [[[-180, 5], [45, 5], [45, 30], [-180, 30], [-180, 5]]] } },
    // Right mask
    { type: "Feature", geometry: { type: "Polygon", coordinates: [[[105, 5], [180, 5], [180, 30], [105, 30], [105, 5]]] } }
  ]
};

const maskLayer = {
  id: "world-mask",
  type: "fill",
  paint: {
    "fill-color": "#030712", // Very dark blue/black matching bg
    "fill-opacity": 1.0
  }
};

const targetDomainLayer = {
  id: "target-domain-line",
  type: "line",
  paint: {
    "line-color": "#22d3ee",
    "line-width": 2,
    "line-dasharray": [2, 2],
    "line-opacity": 0.8
  }
};

const targetDomainLabelLayer = {
  id: "target-domain-label",
  type: "symbol",
  layout: {
    "text-field": "OKEANOS TARGET DOMAIN",
    "symbol-placement": "line",
    "text-offset": [0, -0.8],
    "text-size": 10,
    "text-letter-spacing": 0.15
  },
  paint: {
    "text-color": "#22d3ee",
    "text-halo-color": "#000",
    "text-halo-width": 1
  }
};

export default function MapExplorer({ onSelectPoint, selectedPoint, currentView, onViewChange }) {
  // Open on our own reconstruction, not Copernicus. "copernicus" is a reference
  // basemap and "demo" is generated data; defaulting to either means the first
  // thing anyone sees is not the thing this project built.
  const [dataSource, setDataSource] = useState("ai");
  const [selectedParam, setSelectedParam] = useState("temperature");
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [metadata, setMetadata] = useState(null);
  const [date, setDate] = useState("2020-01-01");
  const [depthIndex, setDepthIndex] = useState(0);
  const [slice, setSlice] = useState(null);
  const [observations, setObservations] = useState(null);
  const [viewState, setViewState] = useState(INITIAL_VIEW_STATE);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [hoverPoint, setHoverPoint] = useState(null);
  const [latitudeInput, setLatitudeInput] = useState("");
  const [longitudeInput, setLongitudeInput] = useState("");
  const [coordinateError, setCoordinateError] = useState(null);
  const [wmtsLoading, setWmtsLoading] = useState(false);
  const [wmtsError, setWmtsError] = useState(false);
  const mapRef = useRef(null);
  
  // Resize map when sidebar toggles
  useEffect(() => {
    const timer = setTimeout(() => {
      if (mapRef.current) mapRef.current.resize();
    }, 300); // Wait for transition
    return () => clearTimeout(timer);
  }, [isSidebarOpen]);

  const activeApi = dataSource === "demo" ? demoApi : realApi;

  useEffect(() => {
    let active = true;
    activeApi.fetchMapMetadata()
      .then((result) => active && setMetadata(result))
      .catch((cause) => active && setError(cause.message))
      .finally(() => active && setLoading(false));
      
    if (dataSource === "demo") {
      demoApi.fetchDemoObservations().then(res => active && setObservations(res));
    } else {
      setObservations(null);
    }
    
    return () => { active = false; };
  }, [activeApi, dataSource]);

  const timelineMinDate = dataSource === "copernicus" ? "2023-11-01" : "2010-01-01";
  const timelineMaxDate = dataSource === "copernicus" ? "2026-09-01" : "2022-12-31";

  useEffect(() => {
    if (date < timelineMinDate || date > timelineMaxDate) {
      setDate(dataSource === "copernicus" ? "2024-01-01" : "2020-01-01");
    }
  }, [dataSource, timelineMinDate, timelineMaxDate, date]);

  const depths = metadata?.depths || [];
  const domain = metadata?.domain;
  const depthM = depths[depthIndex];

  useEffect(() => {
    if (!selectedPoint) return;
    setLatitudeInput(String(selectedPoint.lat));
    setLongitudeInput(String(selectedPoint.lon));
  }, [selectedPoint]);

  useEffect(() => {
    if (!domain) return undefined;
    let active = true;
    
    if (dataSource === "copernicus") {
      setSlice(null);
      return;
    }

    setError(null);
    setLoading(true);

    if (selectedParam === "temperature") {
      const depthM = metadata?.depths[depthIndex] ?? 0;
      activeApi.fetchTemperatureSlice({ date, depthM })
        .then((result) => active && setSlice(result.data))
        .catch((cause) => active && setError(cause.message))
        .finally(() => active && setLoading(false));
    } else if (selectedParam === "salinity") {
      activeApi.fetchSurfaceField({ date, variable: "sss" })
        .then((result) => active && setSlice(result.data))
        .catch((cause) => active && setError(cause.message))
        .finally(() => active && setLoading(false));
    } else if (selectedParam === "sla") {
      activeApi.fetchSurfaceField({ date, variable: "sla" })
        .then((result) => active && setSlice(result.data))
        .catch((cause) => active && setError(cause.message))
        .finally(() => active && setLoading(false));
    } else if (selectedParam === "currents") {
      Promise.all([
        activeApi.fetchSurfaceField({ date, variable: "ucur" }),
        activeApi.fetchSurfaceField({ date, variable: "vcur" })
      ]).then(([u, v]) => {
        const mag = u.data.map((row, i) => row.map((uVal, j) => {
           const vVal = v.data[i][j];
           if (Number.isFinite(uVal) && Number.isFinite(vVal)) return Math.sqrt(uVal*uVal + vVal*vVal);
           return null;
        }));
        if (active) setSlice(mag);
      }).catch((cause) => active && setError(cause.message)).finally(() => active && setLoading(false));
    } else if (selectedParam === "winds") {
      Promise.all([
        activeApi.fetchSurfaceField({ date, variable: "uwnd" }),
        activeApi.fetchSurfaceField({ date, variable: "vwnd" })
      ]).then(([u, v]) => {
        const mag = u.data.map((row, i) => row.map((uVal, j) => {
           const vVal = v.data[i][j];
           if (Number.isFinite(uVal) && Number.isFinite(vVal)) return Math.sqrt(uVal*uVal + vVal*vVal);
           return null;
        }));
        if (active) setSlice(mag);
      }).catch((cause) => active && setError(cause.message)).finally(() => active && setLoading(false));
    }

    return () => { active = false; };
  }, [date, depthIndex, domain, dataSource, activeApi, metadata, selectedParam]);

  const fieldImage = useMemo(() => {
    if (!slice || !domain) return null;
    const nLat = slice.length;
    const nLon = slice[0]?.length || 0;
    if (nLat === 0 || nLon === 0) return null;

    const flatField = new Float32Array(nLat * nLon);
    for (let i = 0; i < nLat; i++) {
      for (let j = 0; j < nLon; j++) {
        flatField[i * nLon + j] = slice[i][j];
      }
    }

    let min = 0, max = 32, ramp = "thermal";
    if (selectedParam === "salinity") { min = 30; max = 36; ramp = "haline"; }
    else if (selectedParam === "currents") { min = 0; max = 1; ramp = "speed"; }
    else if (selectedParam === "winds") { min = 0; max = 10; ramp = "amp"; }
    else if (selectedParam === "sla") { min = -0.5; max = 0.5; ramp = "dense"; }

    return paintFieldForMap(flatField, { nLat, nLon, min, max, ramp });
  }, [slice, domain, selectedParam]);

  const copernicusLayerMap = {
    temperature: "GLOBAL_ANALYSISFORECAST_PHY_001_024/cmems_mod_glo_phy_anfc_0.083deg_PT1H-m_202406/thetao",
    salinity: "GLOBAL_ANALYSISFORECAST_PHY_001_024/cmems_mod_glo_phy_anfc_0.083deg_PT1H-m_202406/so",
    currents: "GLOBAL_ANALYSISFORECAST_PHY_001_024/cmems_mod_glo_phy_anfc_0.083deg_PT1H-m_202406/uo",
  };

  const currentWMTSLayer = copernicusLayerMap[selectedParam] || copernicusLayerMap["temperature"];
  const formattedTime = `${date}T00:00:00.000Z`;
  const depthValue = metadata ? metadata.depths[depthIndex] : 0;
  const depthQuery = ['sla', 'winds'].includes(selectedParam) ? "" : `&elevation=${-Math.abs(depthValue)}`;

  const copernicusTiles = [
    `https://wmts.marine.copernicus.eu/teroWmts?service=WMTS&request=GetTile&version=1.0.0&Layer=${currentWMTSLayer}&Style=default&Format=image/png&TileMatrixSet=EPSG:3857&TileMatrix={z}&TileRow={y}&TileCol={x}&time=${formattedTime}${depthQuery}`
  ];
  
  const legendUrl = `https://wmts.marine.copernicus.eu/teroWmts?service=WMTS&request=GetLegendGraphic&version=1.0.0&Layer=${currentWMTSLayer}&Style=default&Format=image/png`;

  // Set loading state when dependencies change for Copernicus
  useEffect(() => {
    if (dataSource === "copernicus") {
      setWmtsLoading(true);
      setWmtsError(false);
    }
  }, [dataSource, selectedParam, date, depthIndex]);

  const onMapError = useCallback((e) => {
    if (e.sourceId === "copernicus-wmts" && e.error) {
      setWmtsError(true);
      setWmtsLoading(false);
    }
  }, []);

  const onSourceData = useCallback((e) => {
    if (e.sourceId === "copernicus-wmts" && e.isSourceLoaded) {
      setWmtsLoading(false);
    }
  }, []);

  // Strictly cut off the map at the exact boundaries: [45°E, 5°N] to [105°E, 30°N]
  const maxBounds = domain ? [
    [domain.lon_min, domain.lat_min], // SW corner
    [domain.lon_max, domain.lat_max], // NE corner
  ] : [
    [45, 5], [105, 30]
  ];


  const selectCoordinate = useCallback((lat, lon) => {
    if (!domain || !Number.isFinite(lat) || !Number.isFinite(lon)) return false;
    if (lat < domain.lat_min || lat > domain.lat_max || lon < domain.lon_min || lon > domain.lon_max) {
      setCoordinateError("Location is outside the Okeanos study region.");
      return false;
    }
    setCoordinateError(null);
    setLatitudeInput(String(lat));
    setLongitudeInput(String(lon));
    onSelectPoint({ lat, lon, date });
    return true;
  }, [date, domain, onSelectPoint]);

  const onClick = useCallback((e) => {
    if (e.lngLat) selectCoordinate(e.lngLat.lat, e.lngLat.lng);
  }, [selectCoordinate]);

  const submitCoordinate = useCallback((event) => {
    event.preventDefault();
    const latitude = Number(latitudeInput);
    const longitude = Number(longitudeInput);
    if (latitudeInput.trim() === "" || !Number.isFinite(latitude) || latitude < -90 || latitude > 90) {
      setCoordinateError("Enter a valid latitude between -90 and 90.");
      return;
    }
    if (longitudeInput.trim() === "" || !Number.isFinite(longitude) || longitude < -180 || longitude > 180) {
      setCoordinateError("Enter a valid longitude between -180 and 180.");
      return;
    }
    if (!selectCoordinate(latitude, longitude)) return;
    setViewState((current) => ({
      ...current,
      latitude,
      longitude,
      transitionDuration: 700,
    }));
  }, [latitudeInput, longitudeInput, selectCoordinate]);

  const onHover = useCallback((e) => {
    if (!mapRef.current || !e.lngLat) return;
    const map = mapRef.current.getMap();
    
    // Check if we're hovering over a demo observation first
    const features = map.queryRenderedFeatures(e.point, {
      layers: ["demo-observations"]
    });

    if (features.length > 0) {
      map.getCanvas().style.cursor = "crosshair";
      const props = features[0].properties;
      setHoverPoint({
        lat: props.lat,
        lon: props.lon,
        value: props.temp_c !== undefined ? props.temp_c : props.value,
        type: props.type || "DEMO OBSERVATION",
        x: e.point.x,
        y: e.point.y
      });
      return;
    }

    // Otherwise, check the raster field data
    if (!slice || !domain) {
      map.getCanvas().style.cursor = "grab";
      setHoverPoint(null);
      return;
    }

    const { lat, lng } = e.lngLat;
    if (lat < domain.lat_min || lat > domain.lat_max || lng < domain.lon_min || lng > domain.lon_max) {
      map.getCanvas().style.cursor = "grab";
      setHoverPoint(null);
      return;
    }

    const val = valueAt(slice, { lat, lon: lng }, domain);
    map.getCanvas().style.cursor = "crosshair";
    setHoverPoint({
      lat: lat,
      lon: lng,
      value: val,
      type: "Reconstructed " + selectedParam,
      x: e.point.x,
      y: e.point.y
    });
  }, [slice, domain, selectedParam]);

  const getDynamicColorExpression = (param) => {
    if (param === "salinity") {
      return ["interpolate", ["linear"], ["get", "value"], 30, "#e0f2fe", 33, "#0284c7", 36, "#1e3a8a"];
    } else if (param === "currents" || param === "winds") {
      const maxVal = param === "winds" ? 10 : 1;
      return ["interpolate", ["linear"], ["get", "value"], 0, "#f8fafc", maxVal/2, "#6366f1", maxVal, "#312e81"];
    } else if (param === "sla") {
      return ["interpolate", ["linear"], ["get", "value"], -0.5, "#b91c1c", 0, "#f1f5f9", 0.5, "#047857"];
    }
    return ["interpolate", ["linear"], ["get", "value"], 0, "#313695", 16, "#ffffbf", 32, "#a50026"];
  };

  const getLegendInfo = (param) => {
    if (param === "salinity") return { title: "Salinity", min: "30", mid: "33", max: "36 PSU", gradient: "from-[#e0f2fe] via-[#0284c7] to-[#1e3a8a]" };
    if (param === "currents") return { title: "Currents Mag", min: "0", mid: "0.5", max: "1.0 m/s", gradient: "from-[#f8fafc] via-[#6366f1] to-[#312e81]" };
    if (param === "winds") return { title: "Winds Mag", min: "0", mid: "5", max: "10 m/s", gradient: "from-[#f8fafc] via-[#6366f1] to-[#312e81]" };
    if (param === "sla") return { title: "Sea Level Anomaly", min: "-0.5", mid: "0", max: "+0.5 m", gradient: "from-[#b91c1c] via-[#f1f5f9] to-[#047857]" };
    return { title: "Temperature", min: "0°", mid: "16°", max: "32°C", gradient: "from-[#313695] via-[#ffffbf] to-[#a50026]" };
  };

  const legend = getLegendInfo(selectedParam);

  return (
    <div className="w-full h-full flex flex-col relative overflow-hidden bg-[#030712]">
      {/* Top Header */}
      <header className="z-30 flex items-center justify-between border-b border-white/10 bg-slate-950 px-6 py-3 shadow-md">
        <div className="flex items-center gap-4">
          <button 
            onClick={() => setIsSidebarOpen(!isSidebarOpen)} 
            className="mr-2 rounded p-1 text-slate-400 hover:bg-white/5 hover:text-cyan-300 transition-colors"
            title="Toggle Sidebar"
          >
            <Menu className="w-6 h-6" />
          </button>
          <div>
            <h1 className="font-mono text-lg font-bold text-white tracking-wide">OKEANOS</h1>
            <p className="text-[10px] uppercase tracking-widest text-cyan-400">North Indian Ocean Reconstruction</p>
          </div>
          {dataSource === "demo" && (
            <div className="ml-4 flex items-center gap-2 rounded border border-amber-500/50 bg-amber-500/10 px-3 py-1">
              <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-400 opacity-75"></span><span className="relative inline-flex h-2 w-2 rounded-full bg-amber-500"></span></span>
              <span className="text-[10px] font-bold tracking-wider text-amber-400">DEMO DATA</span>
            </div>
          )}
          {dataSource === "copernicus" && (
            <div className="ml-4 flex items-center gap-2 rounded border border-blue-500/50 bg-blue-500/10 px-3 py-1">
              <span className="text-[10px] font-bold tracking-wider text-blue-400">COPERNICUS REFERENCE</span>
            </div>
          )}
        </div>
        
        <div className="flex rounded-md border border-white/10 bg-black/40 p-1">
          <button 
            className={`rounded px-4 py-1.5 text-xs font-semibold transition-colors ${currentView === "map" ? "bg-cyan-900/50 text-cyan-100 shadow" : "text-slate-400 hover:text-white"}`}
            onClick={() => onViewChange && onViewChange("map")}
          >
            2D Map
          </button>
          <button 
            className={`rounded px-4 py-1.5 text-xs font-medium transition-colors ${currentView === "ocean" ? "bg-cyan-900/50 text-cyan-100 shadow" : "text-slate-400 hover:text-white"}`}
            onClick={() => onViewChange && onViewChange("ocean")}
          >
            3D Ocean
          </button>
        </div>
      </header>

      <div className="flex flex-1 relative overflow-hidden">
        <MapSidebar
          isOpen={isSidebarOpen}
          setIsOpen={setIsSidebarOpen}
          date={date}
          setDate={setDate}
          depths={depths}
          depthIndex={depthIndex}
          setDepthIndex={setDepthIndex}
          domain={domain}
          selectedPoint={selectedPoint}
          onLocationSubmit={(lat, lon) => {
            const point = nearestGridPoint(lat, lon, domain);
            if (dataSource === "ai" && valueAt(slice, point, domain) === null) {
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
          dataSource={dataSource}
          setDataSource={setDataSource}
          selectedParam={selectedParam}
          setSelectedParam={setSelectedParam}
        />

        {dataSource === "copernicus" && wmtsLoading && !wmtsError && (
          <div className="absolute left-1/2 top-1/2 z-30 -translate-x-1/2 -translate-y-1/2 flex flex-col items-center gap-3 rounded-xl border border-blue-400/20 bg-slate-950/90 px-6 py-4 shadow-2xl backdrop-blur-xl">
            <Loader2 className="h-8 w-8 animate-spin text-blue-400" />
            <span className="text-xs font-bold uppercase tracking-widest text-blue-400">Loading Copernicus Tiles...</span>
          </div>
        )}

        {dataSource === "copernicus" && wmtsError && (
          <div className="absolute left-1/2 top-1/2 z-30 -translate-x-1/2 -translate-y-1/2 flex flex-col items-center gap-2 rounded-xl border border-rose-400/20 bg-rose-950/90 px-6 py-4 shadow-2xl backdrop-blur-xl">
            <AlertCircle className="h-8 w-8 text-rose-400" />
            <span className="text-xs font-bold tracking-wide text-rose-400">No data available for this timestep/depth.</span>
          </div>
        )}

        <TimelinePlayer 
          date={date} 
          setDate={setDate} 
          minDate={timelineMinDate} 
          maxDate={timelineMaxDate} 
        />

      <div className="flex-1 relative min-w-0 min-h-0" data-testid="landing-region-map-canvas">
        <Map
          ref={mapRef}
          {...viewState}
          onMove={e => setViewState(e.viewState)}
          mapStyle={MAP_STYLE}
          minZoom={2}
          maxZoom={10}
          maxBounds={maxBounds}
          attributionControl={false}
          interactiveLayerIds={["obs-clusters", "demo-observations", "unclustered-point"]}
          onClick={onClick}
          onMouseMove={onHover}
          onError={onMapError}
          onSourceData={onSourceData}
          onMouseLeave={() => {
            if (mapRef.current) mapRef.current.getMap().getCanvas().style.cursor = "grab";
            setHoverPoint(null);
          }}
        >
          {/* Black Mask outside Target Domain */}
          <Source id="world-mask-source" type="geojson" data={maskGeoJSON}>
            <Layer {...maskLayer} />
          </Source>

          {/* Target Domain Box */}
          <Source id="target-domain-source" type="geojson" data={targetDomainGeoJSON}>
            <Layer {...targetDomainLayer} />
            <Layer {...targetDomainLabelLayer} />
          </Source>
          
          <AttributionControl compact={true} position="bottom-right" />

          {dataSource === "copernicus" && (
            <Source id="copernicus-wmts" type="raster" tiles={copernicusTiles} tileSize={256}>
              <Layer id="copernicus-layer" type="raster" beforeId="target-domain-line" paint={{ "raster-opacity": 0.8 }} />
            </Source>
          )}

          {fieldImage && (
            <FieldRaster
              image={fieldImage}
              domain={domain}
              smooth={true}
              beforeId="target-domain-line"
            />
          )}

          {observations && dataSource === "demo" && (
            <Source id="observations-data" type="geojson" data={observations} cluster={true} clusterMaxZoom={7} clusterRadius={40}>
              <Layer {...obsClusterLayer} />
              <Layer {...obsClusterCountLayer} />
              <Layer {...demoObservationsLayer} />
            </Source>
          )}
          
          {selectedPoint && (
            <Source
              id="selected-point"
              type="geojson"
              data={{
                type: "Feature",
                geometry: { type: "Point", coordinates: [selectedPoint.lon, selectedPoint.lat] }
              }}
            >
              <Layer
                id="selected-point-layer"
                type="circle"
                paint={{
                  "circle-radius": 8,
                  "circle-color": "transparent",
                  "circle-stroke-width": 2,
                  "circle-stroke-color": "#00f2fe"
                }}
              />
            </Source>
          )}
        </Map>

        {/* Selected coordinate control */}
        <form
          onSubmit={submitCoordinate}
          onClick={(event) => event.stopPropagation()}
          className="absolute bottom-4 left-4 z-10 w-[min(22rem,calc(100%-2rem))] border border-white/10 bg-slate-950/90 p-3 font-mono text-[10px] text-slate-300 shadow-xl backdrop-blur-md"
          aria-label="Selected map location"
        >
          <div className="mb-2 flex items-center justify-between gap-3">
            <span className="font-semibold uppercase tracking-widest text-cyan-300">Select location</span>
            {selectedPoint && <span className="text-slate-500">MARKER ACTIVE</span>}
          </div>
          <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2">
            <label className="min-w-0">
              <span className="mb-1 block text-slate-500">Latitude</span>
              <input
                aria-describedby={coordinateError ? "coordinate-error" : undefined}
                aria-label="Latitude"
                type="text"
                inputMode="decimal"
                value={latitudeInput}
                onChange={(event) => setLatitudeInput(event.target.value)}
                className="w-full min-w-0 border border-white/15 bg-white/5 px-2 py-1.5 text-xs text-white outline-none focus:border-cyan-400 focus:ring-1 focus:ring-cyan-400"
                placeholder="18.250000"
              />
            </label>
            <label className="min-w-0">
              <span className="mb-1 block text-slate-500">Longitude</span>
              <input
                aria-describedby={coordinateError ? "coordinate-error" : undefined}
                aria-label="Longitude"
                type="text"
                inputMode="decimal"
                value={longitudeInput}
                onChange={(event) => setLongitudeInput(event.target.value)}
                className="w-full min-w-0 border border-white/15 bg-white/5 px-2 py-1.5 text-xs text-white outline-none focus:border-cyan-400 focus:ring-1 focus:ring-cyan-400"
                placeholder="72.750000"
              />
            </label>
            <button type="submit" className="border border-cyan-400/50 bg-cyan-400/10 px-3 py-1.5 text-xs font-semibold text-cyan-100 hover:bg-cyan-400/20 focus:outline-none focus:ring-1 focus:ring-cyan-400">Apply</button>
          </div>
          {selectedPoint && !coordinateError && <p className="mt-2 text-slate-400">Selected: {selectedPoint.lat.toFixed(6)}°N, {selectedPoint.lon.toFixed(6)}°E</p>}
          {coordinateError && <p id="coordinate-error" role="alert" className="mt-2 text-rose-300">{coordinateError}</p>}
        </form>

        {/* Map Legend */}
        <div className="absolute right-4 bottom-8 z-10 w-48 border border-white/10 bg-slate-950/90 p-3 backdrop-blur-md shadow-xl pointer-events-none rounded-lg">
          <p className="mb-2 text-xs font-semibold uppercase tracking-widest text-slate-300">{legend.title}</p>
          <div className="flex justify-between text-[10px] font-mono text-slate-400 mb-1.5"><span>{legend.min}</span><span>{legend.mid}</span><span>{legend.max}</span></div>
          <div className={`h-2 w-full bg-gradient-to-r ${legend.gradient} rounded-full opacity-90`} />
        </div>

        {loading && <div className="absolute top-4 right-4 z-10 flex items-center gap-2 rounded-full border border-cyan-400/30 bg-slate-950/85 px-4 py-2 text-sm text-cyan-200 backdrop-blur-md"><Loader2 className="h-4 w-4 animate-spin" />Loading field data…</div>}

        {error && <div className="absolute inset-0 z-20 flex items-center justify-center bg-slate-950/50 p-5 backdrop-blur-sm"><div className="max-w-md rounded-lg border border-rose-500/50 bg-slate-950 p-6 text-center shadow-2xl pointer-events-auto"><AlertCircle className="mx-auto mb-3 h-8 w-8 text-rose-500" /><h2 className="font-mono text-lg font-bold text-white">Real field unavailable</h2><p className="mt-2 text-sm leading-6 text-slate-300">{error}</p></div></div>}

        {hoverPoint && hoverPoint.type && (
          <div className="pointer-events-none absolute z-20 rounded border border-white/20 bg-slate-950/95 p-3 shadow-xl backdrop-blur-sm min-w-[140px]" style={{ left: hoverPoint.x + 15, top: hoverPoint.y + 15 }}>
            <p className={`mb-2 text-[10px] font-bold tracking-widest ${hoverPoint.type === "DEMO OBSERVATION" ? "text-amber-400" : "text-cyan-400"}`}>{hoverPoint.type}</p>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1 font-mono text-xs text-white">
              <span className="text-slate-400">Lat:</span><span>{hoverPoint.lat.toFixed(2)}°N</span>
              <span className="text-slate-400">Lon:</span><span>{hoverPoint.lon.toFixed(2)}°E</span>
              <span className="text-slate-400">Value:</span>
              <span className={hoverPoint.type === "DEMO OBSERVATION" ? "text-amber-300" : "text-cyan-200"}>
                {hoverPoint.value === null ? "—" : hoverPoint.value.toFixed(2)}
              </span>
            </div>
          </div>
        )}
      </div>
    </div>
  </div>
);
}
