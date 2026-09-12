import { useMemo } from "react";
import { Source, Layer } from "react-map-gl/maplibre";

export function fieldBounds(domain) {
  const h = domain.resolution / 2;
  const w = domain.lon_min - h;
  const e = domain.lon_max + h;
  const s = domain.lat_min - h;
  const n = domain.lat_max + h;
  return [[w, n], [e, n], [e, s], [w, s]];
}

function safeImageDataUrl(imageData) {
  const canvas = document.createElement("canvas");
  canvas.width = imageData.width;
  canvas.height = imageData.height;
  canvas.getContext("2d").putImageData(imageData, 0, 0);
  return canvas.toDataURL();
}

export default function FieldRaster({ image, domain, opacity = 0.92, smooth = true, beforeId }) {
  const url = useMemo(() => safeImageDataUrl(image), [image]);
  const coordinates = useMemo(() => fieldBounds(domain), [domain]);

  return (
    <Source id="okeanos-field-src" type="image" url={url} coordinates={coordinates}>
      <Layer
        id="okeanos-field-layer"
        type="raster"
        source="okeanos-field-src"
        beforeId={beforeId}
        paint={{
          "raster-opacity": opacity,
          "raster-fade-duration": 0,
          "raster-resampling": smooth ? "linear" : "nearest",
        }}
      />
    </Source>
  );
}
