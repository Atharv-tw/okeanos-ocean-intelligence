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
  const [mobileInfoOpen, setMobileInfoOpen] = useState(false);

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

      {/* Mobile Info Toggle Button */}
      {!state.simpleMode && (
        <button 
          className="md:hidden fixed top-20 right-4 z-[60] hud-btn px-4 py-2 rounded-full text-xs font-bold uppercase tracking-widest text-cyan-300 shadow-[0_0_15px_rgba(0,240,255,0.3)] bg-[#021124]/90 backdrop-blur"
          onClick={() => setMobileInfoOpen(true)}
        >
          Data & Controls
        </button>
      )}

      {/* Mobile Info Overlay */}
      {mobileInfoOpen && !state.simpleMode && (
        <div className="md:hidden fixed inset-0 z-[100] bg-[#01050a]/95 backdrop-blur-xl overflow-y-auto hidden-scrollbar p-5 pt-20 pb-32 flex flex-col gap-6">
          <button 
            className="absolute top-6 right-6 hud-btn px-4 py-2 rounded-full text-xs font-bold text-rose-300 bg-rose-500/10 border-rose-500/30"
            onClick={() => setMobileInfoOpen(false)}
          >
            Close
          </button>
          
          <div className="text-sm font-mono font-bold text-white mb-2 uppercase tracking-widest border-b border-white/10 pb-2">Environment Controls</div>
          <HUDLeftPanel meta={meta} isMobileMode={true} />
          
          <div className="text-sm font-mono font-bold text-white mt-4 mb-2 uppercase tracking-widest border-b border-white/10 pb-2">Validation Data</div>
          <HUDRightPanel meta={meta} selectedPoint={selectedPoint} onSelectFloat={onSelectFloat} isMobileMode={true} />
        </div>
      )}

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
