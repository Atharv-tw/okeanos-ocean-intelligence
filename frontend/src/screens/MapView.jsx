import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AttributionControl, Layer, Map, Source } from "react-map-gl/maplibre";
import { AlertTriangle, Grid3x3, Loader2, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import "maplibre-gl/dist/maplibre-gl.css";

import FieldRaster, { fieldBounds } from "../components/map/FieldRaster";
import LayerRail from "../components/map/LayerRail";
import Legend from "../components/map/Legend";
import LocationPanel from "../components/map/LocationPanel";
import Timeline from "../components/map/Timeline";
import { paintFieldForMap } from "../lib/colormaps";
import { LAYER_BY_ID, LAYERS } from "../lib/layers";
import { snapToNode, valueAt } from "../lib/okeanos";
import { useLayerField } from "../lib/useOkeanos";
import { arrowsGeoJSON } from "../lib/vectors";

const INITIAL_VIEW = { longitude: 75, latitude: 17.5, zoom: 4.1, pitch: 0, bearing: 0 };

/**
 * Where maplibre's worker actually lives.
 *
 * maplibre-gl 6 resolves its worker as `new URL("./maplibre-gl-worker.mjs",
 * import.meta.url)`. Webpack rewrites `import.meta.url` to the bundled chunk's
 * own path under /static/js/, where no such file is emitted - so the request
 * 404s, the dev server answers with index.html, and the browser rejects it for
 * its MIME type. The worker never boots.
 *
 * Nothing errors, because raster and image sources are decoded on the main
 * thread: the basemap and the field kept painting while every *GeoJSON* source
 * sat parsed-but-never-tiled at `isSourceLoaded() === false`. That silently
 * removed the current and wind arrows, the domain mask, the domain outline and
 * the selected-point marker - four of the five overlays on this screen.
 *
 * craco.config.js stages the file into public/ from the installed version;
 * react-map-gl's `workerUrl` prop calls `setWorkerUrl` before constructing the
 * map. Done through the prop rather than by importing maplibre here on purpose:
 * a static `import "maplibre-gl"` pulls it out of its async chunk and adds
 * ~120 kB gzip to the initial bundle.
 */
const WORKER_URL = `${process.env.PUBLIC_URL || ""}/maplibre-gl-worker.mjs`;

const ESRI_ATTRIBUTION =
  'Basemap: <a href="https://www.esri.com/">Esri</a>, GEBCO, NOAA, National Geographic, Garmin';

const MAP_STYLE = {
  version: 8,
  sources: {
    "esri-ocean-base": {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      attribution: ESRI_ATTRIBUTION,
    },
    "esri-ocean-reference": {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Reference/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
    },
  },
  layers: [
    { id: "esri-ocean-base-layer", type: "raster", source: "esri-ocean-base" },
    { id: "esri-ocean-reference-layer", type: "raster", source: "esri-ocean-reference" },
  ],
};

const MASK_GEOJSON = {
  type: "FeatureCollection",
  features: [
    { type: "Feature", geometry: { type: "Polygon", coordinates: [[[-180, 30.125], [180, 30.125], [180, 85], [-180, 85], [-180, 30.125]]] } },
    { type: "Feature", geometry: { type: "Polygon", coordinates: [[[-180, -85], [180, -85], [180, 4.875], [-180, 4.875], [-180, -85]]] } },
    { type: "Feature", geometry: { type: "Polygon", coordinates: [[[-180, 4.875], [44.875, 4.875], [44.875, 30.125], [-180, 30.125], [-180, 4.875]]] } },
    { type: "Feature", geometry: { type: "Polygon", coordinates: [[[105.125, 4.875], [180, 4.875], [180, 30.125], [105.125, 30.125], [105.125, 4.875]]] } },
  ],
};

const DOMAIN_OUTLINE = {
  type: "Feature",
  geometry: {
    type: "LineString",
    coordinates: [[45, 5], [105, 5], [105, 30], [45, 30], [45, 5]],
  },
};

const MASK_LAYER = { id: "domain-mask", type: "fill", paint: { "fill-color": "#01050a", "fill-opacity": 1.0 } };
const OUTLINE_LAYER = {
  id: "domain-outline",
  type: "line",
  paint: { "line-color": "#22d3ee", "line-width": 1.5, "line-dasharray": [3, 3], "line-opacity": 0.7 },
};
// Direction is drawn *over* speed, so the arrows have to stay subordinate to the
// ramp they annotate: pure white at 2 px covers the shading, and a fixed width is
// either lost at zoom 4 or a thicket at zoom 8. The glyph *count* already adapts
// through `stride`; this adapts the stroke. Same treatment the earlier viewer
// settled on, which is the one that was ever actually looked at.
const ARROW_LAYER = {
  id: "vector-arrows",
  type: "line",
  paint: {
    "line-color": "#e2e8f0",
    "line-opacity": 0.7,
    "line-width": ["interpolate", ["linear"], ["zoom"], 4, 0.9, 8, 1.8],
  },
};
const MARKER_LAYER = {
  id: "selected-marker",
  type: "circle",
  paint: {
    "circle-radius": 7,
    "circle-color": "rgba(0,0,0,0)",
    "circle-stroke-width": 2.5,
    "circle-stroke-color": "#00f2fe",
  },
};

import { fetchMetadata } from "../lib/okeanos";

const MODEL_LAYER = LAYER_BY_ID.model_temp;

export default function MapView({ 
  onSelectPoint,
  selectedPoint: point,
  currentView,
  onViewChange
}) {
  const [metadata, setMetadata] = useState(null);
  const [date, setDate] = useState("2020-01-01");
  const [layerId, setLayerId] = useState("model_temp");
  const [depthIndex, setDepthIndex] = useState(0);

  const [metaError, setMetaError] = useState(null);

  // fetchMetadata is where the viewer refuses to display an untrained
  // checkpoint or a Stage A service. Sending that refusal to console.error
  // meant the refusal never reached the person looking at the screen - and the
  // field request below went out regardless, so the map painted anyway.
  useEffect(() => {
    fetchMetadata()
      .then(setMetadata)
      .catch((e) => setMetaError(e.message || String(e)));
  }, []);

  const [railOpen, setRailOpen] = useState(true);
  const [viewState, setViewState] = useState(INITIAL_VIEW);
  const [hover, setHover] = useState(null);
  const mapRef = useRef(null);

  const domain = metadata?.domain;
  const depths = metadata?.depths || [0];
  const depthM = depths[depthIndex];
  const layer = LAYER_BY_ID[layerId] || MODEL_LAYER;

  // No field is requested until metadata has passed those checks: a layer
  // drawn beside a refusal is the refusal not being enforced.
  const ready = Boolean(metadata);

  // useLayerField loads the data via okeanos.js and returns { field, range }
  const { data, error, loading } = useLayerField(ready ? layer : null, date, depthM);

  // We need an unmasked ocean gate to determine if a point is ocean or land
  // We use model_temp since the model is evaluated there
  const gate = useLayerField(ready ? MODEL_LAYER : null, date, depthM);

  const image = useMemo(() => {
    if (!data?.field || !data?.range) return null;
    return paintFieldForMap(data.field, {
      nLat: data.nLat || 101,
      nLon: data.nLon || 241,
      min: data.range.min,
      max: data.range.max,
      ramp: layer.ramp,
    });
  }, [data, layer]);


  const stride = Math.max(2, Math.round(8 / Math.pow(2, viewState.zoom - 4)));
  const arrows = useMemo(() => {
    if (!layer.vectors || !data?.u || !data?.v || !domain) return null;
    return arrowsGeoJSON({
      u: data.u,
      v: data.v,
      nLat: data.nLat || 101,
      nLon: data.nLon || 241,
      domain,
      stride,
      maxSpeed: data.range?.max,
    });
  }, [layer, data, domain, stride]);

  const select = useCallback(
    (lat, lon, pan = false) => {
      onSelectPoint({ lat, lon, date });
      if (pan) {
        setViewState((v) => ({ ...v, latitude: lat, longitude: lon, zoom: 6, transitionDuration: 900 }));
      }
    },
    [onSelectPoint, date]
  );

  const onClick = useCallback(
    (event) => {
      if (!domain || !event.lngLat) return;
      const { lat, lng } = event.lngLat;
      if (lat < domain.lat_min || lat > domain.lat_max || lng < domain.lon_min || lng > domain.lon_max) return;
      const node = snapToNode(lat, lng, domain);
      select(node.lat, node.lon);

      if (gate.data?.field) {
        const isOcean = valueAt(gate.data.field, node.lat, node.lon, domain) !== null;
        if (isOcean && onViewChange) {
          // Defer the view change to allow the click animation/event to finish
          setTimeout(() => onViewChange("ocean"), 100);
        }
      }
    },
    [select, domain, gate.data, onViewChange]
  );

  const onMouseMove = useCallback(
    (event) => {
      if (!domain || !data?.field || !event.lngLat) return;
      const { lat, lng } = event.lngLat;
      if (lat < domain.lat_min || lat > domain.lat_max || lng < domain.lon_min || lng > domain.lon_max) {
        setHover(null);
        return;
      }
      setHover({
        ...snapToNode(lat, lng, domain),
        value: valueAt(data.field, lat, lng, domain),
        x: event.point.x,
        y: event.point.y,
      });
    },
    [data, domain]
  );

  const pointValue = point && domain && data?.field ? valueAt(data.field, point.lat, point.lon, domain) : null;
  const pointIsOcean = point && domain && gate.data?.field ? valueAt(gate.data.field, point.lat, point.lon, domain) !== null : null;

  const maxBounds = domain ? [
    [domain.lon_min - 3, domain.lat_min - 3],
    [domain.lon_max + 3, domain.lat_max + 3],
  ] : [
    [45 - 3, 5 - 3],
    [105 + 3, 30 + 3],
  ];

  const markerGeoJSON = useMemo(
    () =>
      point
        ? { type: "Feature", geometry: { type: "Point", coordinates: [point.lon, point.lat] } }
        : null,
    [point]
  );

  return (
    <div className="relative flex h-full w-full flex-col overflow-hidden bg-[#030712]">
      <Header 
        metadata={metadata} 
        currentView={currentView}
        onViewChange={onViewChange}
        railOpen={railOpen}
        setRailOpen={setRailOpen}
      />

      <div className="relative min-h-0 flex-1">
        {metadata ? (
          <Map
            ref={mapRef}
            workerUrl={WORKER_URL}
            mapStyle={MAP_STYLE}
            {...viewState}
            onMove={(e) => setViewState(e.viewState)}
            onClick={onClick}
            onMouseMove={onMouseMove}
            onMouseOut={() => setHover(null)}
            cursor="crosshair"
            maxBounds={maxBounds}
          >
            {image && domain && (
              <FieldRaster
                image={image}
                domain={domain}
                opacity={0.92}
                smooth={true}
                beforeId="esri-ocean-reference-layer"
              />
            )}

            <Source id="domain-mask-src" type="geojson" data={MASK_GEOJSON}>
              <Layer {...MASK_LAYER} source="domain-mask-src" />
            </Source>
            <Source id="domain-outline-src" type="geojson" data={DOMAIN_OUTLINE}>
              <Layer {...OUTLINE_LAYER} source="domain-outline-src" />
            </Source>

            {arrows && (
              <Source id="vector-arrows-src" type="geojson" data={arrows}>
                <Layer {...ARROW_LAYER} source="vector-arrows-src" />
              </Source>
            )}

            {markerGeoJSON && (
              <Source id="selected-marker-src" type="geojson" data={markerGeoJSON}>
                <Layer {...MARKER_LAYER} />
              </Source>
            )}

            <AttributionControl compact position="bottom-right" />
          </Map>
        ) : (
          <div className="flex h-full w-full items-center justify-center">
            <Loader2 className="h-8 w-8 animate-spin text-cyan-400" />
          </div>
        )}

        {/* Left column */}
        <div className="pointer-events-none absolute top-4 bottom-24 md:bottom-4 left-2 md:left-4 z-10 flex max-md:w-[220px] w-[264px] flex-col gap-3">
          

        {metadata && (
            <div className="pointer-events-auto shrink-0">
              <LocationPanel
                point={point}
                domain={domain}
                layer={layer}
                value={pointValue}
                isOcean={pointIsOcean}
                onSubmitCoords={(lat, lon) => select(lat, lon, true)}
                onExplore={() => {
                  if (point && onViewChange) onViewChange("ocean");
                }}
              />
            </div>
          )}

          {metadata && railOpen && (
            <div className="pointer-events-auto flex min-h-0 flex-1 flex-col gap-3">
              <LayerRail
                layerId={layer.id}
                onSelect={setLayerId}
                depthM={depthM}
                depths={depths}
                depthIndex={depthIndex}
                onDepth={setDepthIndex}
                showDepth={layer.depthAware}
              />
            </div>
          )}
        </div>

        {/* Right column */}
        {metadata && (
          <div className="absolute max-md:right-2 max-md:top-4 right-4 top-4 z-10 flex max-md:w-[120px] w-[268px] flex-col gap-2">
            <Legend layer={layer} range={data?.range} depthM={depthM} />
          </div>
        )}

        {metadata && (
          <div className="absolute bottom-4 left-1/2 z-10 w-[calc(100%-2rem)] md:w-[min(30rem,calc(100%-24rem))] -translate-x-1/2">
            <Timeline
              date={date}
              onChange={setDate}
              minDate={metadata.minDate || "2010-01-01"}
              maxDate={metadata.maxDate || "2022-12-31"}
              splits={metadata.splits || {}}
            />
          </div>
        )}

        {loading && (
          <div className="hud-panel absolute left-1/2 top-4 z-20 flex -translate-x-1/2 items-center gap-2 px-4 py-2 text-xs text-cyan-200">
            <Loader2 className="h-4 w-4 animate-spin" />
            Loading {layer.short}…
          </div>
        )}

        {(metaError || error) && (
          <div className="absolute inset-0 z-30 flex items-center justify-center bg-slate-950/70 p-6 backdrop-blur-sm">
            <div className="hud-panel max-w-md p-6 text-center">
              <AlertTriangle className="mx-auto mb-3 h-8 w-8 text-rose-400" />
              <h2 className="font-mono text-base font-bold text-white">
                {metaError ? "Not showing this" : "No field to show"}
              </h2>
              <p className="mt-2 text-sm leading-6 text-slate-300">
                {metaError || error.message || error}
              </p>
            </div>
          </div>
        )}

        {hover && (
          <div
            className="hud-panel pointer-events-none absolute z-20 px-3 py-2"
            style={{ left: hover.x + 16, top: hover.y + 16 }}
          >
            <div className="grid grid-cols-[auto_auto] gap-x-3 gap-y-0.5 font-mono text-[11px]">
              <span className="text-slate-500">lat</span>
              <span className="text-slate-200">{hover.lat.toFixed(2)}°N</span>
              <span className="text-slate-500">lon</span>
              <span className="text-slate-200">{hover.lon.toFixed(2)}°E</span>
              <span className="text-slate-500">{layer.short}</span>
              <span className="text-cyan-200">
                {hover.value == null ? "—" : `${hover.value.toFixed(2)} ${layer.unit}`}
              </span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function Header({ metadata, currentView, onViewChange, railOpen, setRailOpen }) {
  return (
    <header className="z-30 flex items-center justify-between border-b border-white/10 bg-slate-950 px-5 py-2.5">
      <div className="flex items-center gap-3">
        <button onClick={() => setRailOpen(!railOpen)} className="rounded p-1 text-slate-400 hover:bg-white/5 hover:text-cyan-300 transition-colors" title="Toggle Sidebar">
          <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><line x1="4" x2="20" y1="12" y2="12"/><line x1="4" x2="20" y1="6" y2="6"/><line x1="4" x2="20" y1="18" y2="18"/></svg>
        </button>
        <div>
          <h1 className="font-mono text-base font-bold tracking-wide text-white flex items-center gap-2">OKEANOS</h1>
        <p className="max-md:hidden text-[10px] uppercase tracking-widest text-cyan-400">
          North Indian Ocean · subsurface temperature reconstruction
        </p>
        </div>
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
  );
}
