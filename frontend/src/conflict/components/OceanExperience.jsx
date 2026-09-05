import { useEffect, useState } from "react";
import { useStore } from "@conflict/state/store";
import { fetchMeta } from "@conflict/lib/api";
import OceanScene from "@conflict/components/three/OceanScene";
import HUDTopBar from "@conflict/components/hud/HUDTopBar";
import HUDLeftPanel from "@conflict/components/hud/HUDLeftPanel";
import HUDRightPanel from "@conflict/components/hud/HUDRightPanel";
import HUDTimeline from "@conflict/components/hud/HUDTimeline";
import HUDDepthRail from "@conflict/components/hud/HUDDepthRail";
import DepthReadout from "@conflict/components/hud/DepthReadout";

export default function OceanExperience({ active }) {
  const { state } = useStore();
  const [meta, setMeta] = useState(null);
  const [err, setErr] = useState(null);

  useEffect(() => {
    if (!active) return;
    fetchMeta()
      .then(setMeta)
      .catch((e) => setErr(e.message));
  }, [active]);

  if (!active) return null;

  return (
    <div className="absolute inset-0" data-testid="ocean-experience">
      {/* 3D scene as background */}
      <OceanScene meta={meta} />

      {/* HUD overlays */}
      <HUDTopBar meta={meta} />
      {!state.simpleMode && <HUDLeftPanel meta={meta} />}
      {!state.simpleMode && <HUDRightPanel meta={meta} />}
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
