import { useEffect, useState } from "react";
import { useStore } from "@/state/store";
import { fetchMeta } from "@/lib/api";
import OceanScene from "@/components/three/OceanScene";
import HUDTopBar from "@/components/hud/HUDTopBar";
import HUDLeftPanel from "@/components/hud/HUDLeftPanel";
import HUDRightPanel from "@/components/hud/HUDRightPanel";
import HUDTimeline from "@/components/hud/HUDTimeline";
import HUDDepthRail from "@/components/hud/HUDDepthRail";
import DepthReadout from "@/components/hud/DepthReadout";

export default function OceanExperience({ active, onSelectFloat, selectedPoint, onViewChange }) {
  const { state, dispatch } = useStore();
  const [meta, setMeta] = useState(null);
  const [err, setErr] = useState(null);

  useEffect(() => {
    if (!active) return;
    fetchMeta()
      .then((m) => {
        setMeta(m);
        if (m.num_steps && dispatch) {
          dispatch({ type: "SET", payload: { numSteps: m.num_steps } });
        }
      })
      .catch((e) => setErr(e.message));
  }, [active, dispatch]);

  if (!active) return null;

  return (
    <div className="absolute inset-0" data-testid="ocean-experience">
      {/* 3D scene as background. It reports a failed field here rather than
          leaving the previous day's ocean on screen under the new date. */}
      <OceanScene meta={meta} selectedPoint={selectedPoint} onError={setErr} />

      {/* HUD overlays */}
      <HUDTopBar meta={meta} onViewChange={onViewChange} />
      {!state.simpleMode && <HUDLeftPanel meta={meta} />}
      {!state.simpleMode && <HUDRightPanel meta={meta} selectedPoint={selectedPoint} onSelectFloat={onSelectFloat} />}
      <HUDDepthRail />
      <DepthReadout />
      <HUDTimeline meta={meta} />

      {err && (
        <div
          data-testid="api-error"
          className="fixed bottom-24 left-6 hud-panel px-4 py-3 text-xs text-rose-300"
        >
          API error: {err}
        </div>
      )}
    </div>
  );
}
