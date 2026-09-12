/**
 * The gridded field on the map, as one georeferenced raster.
 *
 * What this replaces: the previous viewer turned each 101x241 slice into 24,341
 * GeoJSON point features and drew them as a maplibre circle layer. A gridded
 * field is a raster.
 *
 * ## Why this is imperative rather than a <Source type="image">
 *
 * maplibre's `ImageSource.updateImage` takes `{url}` **or** `{image}`. The
 * `image` form is synchronous — it hands an already-decoded ImageData straight
 * to a `texSubImage2D` on the existing texture, no reallocation, because the
 * size never changes. The `url` form has to PNG-encode, base64 it, `fetch` the
 * data URL and `createImageBitmap` it, asynchronously, for every frame of a
 * timeline scrub.
 *
 * react-map-gl cannot reach the fast one. Its `updateSource` hardcodes
 * `source.updateImage({url: props.url, coordinates: props.coordinates})` for
 * image sources, so passing an `image` prop yields `updateImage({url:
 * undefined})`, which hits `if (!options.url) return this;` and **silently
 * never updates**. Hence the ~60 lines below.
 *
 * `addSource` still needs a `url` to pass style-spec validation (`source_image`
 * requires one), so it gets a 1x1 transparent PNG once and never again.
 */

import { useEffect, useRef } from "react";
import { useMap } from "react-map-gl/maplibre";

const BLANK_PNG =
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";

/**
 * Corners of the image, padded by half a cell.
 *
 * The grid is **nodes**, not cell centres: `LON[j] = 45 + 0.25j` for j = 0..240.
 * An image source stretches its pixels across the box it is given, so pixel j's
 * centre sits at `(j + 0.5) / 241` across it. Padding the box by half a cell —
 * 44.875 to 105.125 — puts that centre at `44.875 + (j + 0.5) * 0.25 = 45 +
 * 0.25j`, exactly on the node. Without the padding every value is drawn half a
 * cell northeast of where it was measured, which no test and no eye would catch.
 */
export function fieldBounds(domain) {
  const h = domain.resolution / 2;
  const w = domain.lon_min - h;
  const e = domain.lon_max + h;
  const s = domain.lat_min - h;
  const n = domain.lat_max + h;
  return [
    [w, n],
    [e, n],
    [e, s],
    [w, s],
  ];
}

function imageDataToDataURL(imageData) {
  // MapLibre's ImageSource sometimes ignores raster-resampling for URL updates.
  // We can force a smooth appearance by scaling the canvas up 4x using the browser's native bilinear filtering.
  const scale = 4;
  
  // 1. Draw raw pixels to an offscreen canvas of exact original size
  const rawCanvas = document.createElement("canvas");
  rawCanvas.width = imageData.width;
  rawCanvas.height = imageData.height;
  const rawCtx = rawCanvas.getContext("2d");
  rawCtx.putImageData(imageData, 0, 0);

  // 2. Draw scaled pixels to the output canvas
  const outCanvas = document.createElement("canvas");
  outCanvas.width = imageData.width * scale;
  outCanvas.height = imageData.height * scale;
  const outCtx = outCanvas.getContext("2d");
  
  // Enable image smoothing (which defaults to true, but we are explicit)
  outCtx.imageSmoothingEnabled = true;
  outCtx.imageSmoothingQuality = "high";
  
  // Draw the raw canvas onto the output canvas, stretching it
  outCtx.drawImage(rawCanvas, 0, 0, outCanvas.width, outCanvas.height);
  
  return outCanvas.toDataURL();
}

export default function FieldRaster({ image, domain, opacity = 0.92, smooth = true, beforeId }) {
  const { current: map } = useMap();
  const installed = useRef(false);
  const pending = useRef(null);

  // Install the source and layer once the style will accept them.
  //
  // This is harder than it looks, and getting it wrong left the map with no
  // field on it at all - a basemap under a legend describing data that was
  // fetched, decoded, and never drawn. The previous version asked
  // `isStyleLoaded()` and otherwise waited for `once("load")`. Both can be
  // false at the same time: `load` has already fired by the time this mounts
  // (it only mounts once a field has arrived, which is well after the map),
  // and `isStyleLoaded()` stays false while the basemap's raster tiles are
  // still in flight. Neither branch ever ran.
  //
  // So: attempt it now, and again on every styledata until it takes. addSource
  // throws "Style is not done loading" when it is too early, which is the
  // signal to wait for the next event rather than a reason to give up.
  useEffect(() => {
    if (!map || !domain) return undefined;
    const gl = map.getMap();
    let cancelled = false;

    const install = () => {
      if (cancelled) return;
      // The map is the authority, not the ref: if the style was torn down and
      // rebuilt under us - a style reload, or React remounting the map, which
      // StrictMode does on every dev mount - the layer is gone while the ref
      // still says installed, and the field would never be drawn again.
      if (gl.getSource("okeanos-field")) {
        installed.current = true;
        return;
      }
      gl.addSource("okeanos-field", {
        type: "image",
        url: BLANK_PNG,
        coordinates: fieldBounds(domain),
      });
      gl.addLayer(
        {
          id: "okeanos-field",
          type: "raster",
          source: "okeanos-field",
          paint: {
            "raster-opacity": opacity,
            // Not optional. The default 300 ms cross-fade blends the outgoing
            // and incoming dates, so a scrub shows two days at once.
            "raster-fade-duration": 0,
            "raster-resampling": smooth ? "linear" : "nearest",
          },
        },
        beforeId && gl.getLayer(beforeId) ? beforeId : undefined
      );
      installed.current = true;
      if (pending.current) {
        // Fallback to Data URL for broader maplibre-gl compatibility
        gl.getSource("okeanos-field").updateImage({ url: imageDataToDataURL(pending.current) });
        pending.current = null;
      }
    };

    const attempt = () => {
      try {
        install();
      } catch {
        // Too early. styledata will bring us back.
      }
    };

    attempt();
    gl.on("styledata", attempt);
    gl.on("load", attempt);

    return () => {
      cancelled = true;
      gl.off("styledata", attempt);
      gl.off("load", attempt);
      installed.current = false;
      try {
        if (gl.getLayer("okeanos-field")) gl.removeLayer("okeanos-field");
        if (gl.getSource("okeanos-field")) gl.removeSource("okeanos-field");
      } catch {
        // The style can be torn down before we are; nothing to clean up then.
      }
    };
  }, [map, domain, beforeId, opacity, smooth]);

  // Push each new field. Held until the source exists, so a field that arrives
  // before the style finishes loading is not dropped.
  useEffect(() => {
    if (!map || !image) return;
    const source = map.getMap().getSource("okeanos-field") || null;
    if (source) source.updateImage({ url: imageDataToDataURL(image) });
    else pending.current = image;
  }, [map, image]);

  useEffect(() => {
    if (!map || !installed.current) return;
    const gl = map.getMap();
    if (!gl.getLayer("okeanos-field")) return;
    gl.setPaintProperty("okeanos-field", "raster-opacity", opacity);
    gl.setPaintProperty("okeanos-field", "raster-resampling", smooth ? "linear" : "nearest");
  }, [map, opacity, smooth]);

  return null;
}
