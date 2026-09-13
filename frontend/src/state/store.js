import { createContext, useContext, useReducer, useMemo, useRef } from "react";

const DEPTHS = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000];

const initial = {
  mode: "validation",
  depth: 0,
  depthIndex: 0,
  day: 0,
  numSteps: 30,
  dataset: "ai_reconstruction",
  surfaceVar: "sst",
  showSurface: true,
  showSlices: true,
  showIsosurface: false,
  showCurrents: true,
  showObservations: true,
  showStreamlines: true,
  showGodRays: true,
  opacity: 0.75,
  verticalExaggeration: 8,
  paletteName: "thermal",
  colorMin: 4,
  colorMax: 32,
  logScale: false,
  playing: false,
  selectedRegion: "full",
  selectedObsId: null,
  followingObs: false,
  followingTrajectory: null,
  simpleMode: false,
  cinematicKey: 0, // increments on region change to trigger camera tween
  layerMeans: null, // basin mean per standard level, set by OceanScene
};

function reducer(state, action) {
  switch (action.type) {
    case "SET":
      return { ...state, ...action.payload };
    case "SET_DEPTH_INDEX": {
      const idx = Math.max(0, Math.min(DEPTHS.length - 1, action.value));
      return { ...state, depthIndex: idx, depth: DEPTHS[idx] };
    }
    case "STEP_DAY": {
      const max = state.numSteps || 30;
      const day = (state.day + action.delta + max) % max;
      return { ...state, day };
    }
    case "SET_REGION":
      return { ...state, selectedRegion: action.regionId, cinematicKey: state.cinematicKey + 1 };
    case "START_FOLLOW":
      return { ...state, followingObs: true, followingTrajectory: action.trajectory };
    case "STOP_FOLLOW":
      return { ...state, followingObs: false, followingTrajectory: null };
    default:
      return state;
  }
}

const Ctx = createContext(null);

export function StoreProvider({ children }) {
  const [state, dispatch] = useReducer(reducer, initial);
  const value = useMemo(() => ({ state, dispatch }), [state]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useStore() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useStore must be used within StoreProvider");
  return ctx;
}

export { DEPTHS };
