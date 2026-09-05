import { useEffect, useState } from "react";
import { useStore } from "@sanchi/state/store";
import { fetchMeta } from "@sanchi/lib/api";
import OceanScene from "@sanchi/components/three/OceanScene";
import HUDTopBar from "@sanchi/components/hud/HUDTopBar";
import HUDLeftPanel from "@sanchi/components/hud/HUDLeftPanel";
import HUDRightPanel from "@sanchi/components/hud/HUDRightPanel";
import HUDTimeline from "@sanchi/components/hud/HUDTimeline";
import HUDDepthRail from "@sanchi/components/hud/HUDDepthRail";
import DepthReadout from "@sanchi/components/hud/DepthReadout";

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
