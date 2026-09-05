import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

const http = axios.create({ baseURL: API, timeout: 30000 });

export async function fetchMeta() {
  const { data } = await http.get("/meta");
  return data;
}

export async function fetchSlice({ depth, day, dataset = "ai_reconstruction" }) {
  const { data } = await http.get("/temperature/slice", {
    params: { depth, day, dataset },
  });
  return data;
}

export async function fetchVolume({ day, dataset = "ai_reconstruction" }) {
  const { data } = await http.get("/temperature/volume", {
    params: { day, dataset },
  });
  return data;
}

export async function fetchSurface({ variable, day }) {
  const { data } = await http.get("/surface", { params: { var: variable, day } });
  return data;
}

export async function fetchCurrents({ day, depth = 0 }) {
  const { data } = await http.get("/currents", { params: { day, depth } });
  return data;
}

export async function fetchObservations({ day }) {
  const { data } = await http.get("/observations", { params: { day } });
  return data;
}

export async function fetchObservationProfile({ id, day }) {
  const { data } = await http.get(`/observations/${id}/profile`, { params: { day } });
  return data;
}

export async function fetchValidation({ day }) {
  const { data } = await http.get("/validation", { params: { day } });
  return data;
}
