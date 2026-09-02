import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

export async function fetchConfig() {
  const { data } = await axios.get(`${API}/config`);
  return data;
}

export async function fetchFloats() {
  const { data } = await axios.get(`${API}/floats`);
  return data;
}

export async function fetchFloat(id) {
  const { data } = await axios.get(`${API}/floats/${id}`);
  return data;
}
