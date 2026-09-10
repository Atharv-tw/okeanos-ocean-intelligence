/**
 * What the map can show, and what each thing actually is.
 *
 * The old sidebar offered Temperature / Salinity / Currents / **Chlorophyll** /
 * **Waves**. This project models none of the last two — they existed only to
 * address a Copernicus tile service. It also offered surface variables named
 * `ssh`, `u_current`, `v_current`, `u_wind`, `v_wind`; the API's channels are
 * `sla, ucur, vcur, uwnd, vwnd`, so five of seven buttons returned 422.
 *
 * So this table is the single place a layer is defined, and every entry names
 * the product it came from. `variable` is the API channel name and nothing else
 * may be passed to `/field`.
 *
 * One name is deliberately not the channel name: the channel is called `sla`
 * but it carries **absolute dynamic topography**, not sea level anomaly.
 * `harmonise.py` chose ADT so the Stage A and Stage B channels stay comparable
 * (against GLORYS zos, adt scores r = 0.972 and sla r = 0.571 — they differ by
 * the mean dynamic topography, a spatially varying field). The values run
 * roughly 0.3–1.7 m, not an anomaly about zero, so labelling it "SLA" in the
 * interface would be wrong on the face of the numbers.
 */

/** A layer whose field is a vector magnitude computed from two channels. */
const MAGNITUDE = "magnitude";

export const LAYERS = [
  {
    id: "model_temp",
    label: "Reconstructed temperature",
    short: "Model T",
    kind: "model",
    unit: "°C",
    ramp: "thermal",
    depthAware: true,
    source: "Okeanos U-Net, Stage B",
    note:
      "The model's own output at the selected depth. At 0 m this is close to the " +
      "SST input restated; the reconstruction earns its skill in the thermocline.",
  },
  {
    id: "sst",
    label: "Sea surface temperature",
    short: "SST",
    kind: "input",
    variable: "sst",
    unit: "°C",
    ramp: "thermal",
    source: "OSTIA L4 reprocessed, 0.05° daily (CMEMS)",
    note: "A model input. Converted from kelvin and area-averaged onto the 0.25° grid.",
  },
  {
    id: "sss",
    label: "Sea surface salinity",
    short: "SSS",
    kind: "input",
    variable: "sss",
    unit: "PSU",
    ramp: "haline",
    source: "SMOS/SMAP multi-observation, 0.125° daily (CMEMS)",
    note: "A model input.",
  },
  {
    id: "adt",
    label: "Absolute dynamic topography",
    short: "ADT",
    kind: "input",
    variable: "sla",
    unit: "m",
    ramp: "dense",
    source: "DUACS C3S two-satellite L4, 0.25° daily (CMEMS)",
    note:
      "Absolute dynamic topography, not sea level anomaly — the channel is named " +
      "sla in the model but carries adt, so its values run about 0.3–1.7 m rather " +
      "than about zero.",
  },
  {
    id: "currents",
    label: "Surface currents",
    short: "Currents",
    kind: MAGNITUDE,
    components: ["ucur", "vcur"],
    unit: "m/s",
    ramp: "speed",
    vectors: true,
    source: "OSCAR L4 OC FINAL v2.0, 0.25° daily (PO.DAAC)",
    note: "Shaded by speed; arrows show direction. Both model inputs.",
  },
  {
    id: "winds",
    label: "Surface winds (10 m)",
    short: "Winds",
    kind: MAGNITUDE,
    components: ["uwnd", "vwnd"],
    unit: "m/s",
    ramp: "amp",
    vectors: true,
    source: "CCMP v3.1, 0.25° 6-hourly, daily-averaged (PO.DAAC)",
    note:
      "Shaded by speed; arrows show direction. CCMP assimilates a model background, " +
      "so these are not purely observational.",
  },
  {
    id: "glorys",
    label: "GLORYS reanalysis",
    short: "GLORYS",
    kind: "reference",
    unit: "°C",
    ramp: "thermal",
    depthAware: true,
    source: "GLORYS12V1 reanalysis — the training target",
    note:
      "What the model was trained to reproduce, at the selected depth. It is the " +
      "target, not independent truth: agreement with it is not validation. " +
      "Independent skill is the ARGO comparison in the subsurface view.",
  },
];

export const LAYER_BY_ID = Object.fromEntries(LAYERS.map((l) => [l.id, l]));

export const DEFAULT_LAYER = "model_temp";

export function isMagnitude(layer) {
  return layer?.kind === MAGNITUDE;
}

/**
 * A stable cache key for one rendered field.
 *
 * Depth is part of the key only for layers that vary with it. Including it
 * unconditionally would refetch SST every time the depth slider moved.
 */
export function fieldKey(layer, date, depthM) {
  return layer.depthAware ? `${layer.id}|${date}|${depthM}` : `${layer.id}|${date}`;
}
