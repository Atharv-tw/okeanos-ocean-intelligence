/**
 * The layer switcher.
 *
 * Every entry here resolves to a real request against a real channel; there is
 * nothing on this rail the API cannot serve. The two groups are the distinction
 * that matters scientifically — what the model was *given*, and what it
 * *produced* — and they are labelled as such rather than mixed into one list.
 */

import { Layers } from "lucide-react";
import DepthSlider from "@/components/DepthSlider";
import { LAYERS } from "@/lib/layers";

const GROUPS = [
  { title: "Model output", kinds: ["model"] },
  { title: "Satellite inputs", kinds: ["input", "magnitude"] },
  { title: "Reanalysis", kinds: ["reference"] },
];

export default function LayerRail({ layerId, onSelect, depthM, depths, depthIndex, onDepth, showDepth }) {
  return (
    <div className="hud-panel flex min-h-0 w-full flex-col p-3" data-testid="layer-rail">
      <div className="mb-3 flex items-center gap-2 px-1">
        <Layers className="h-3.5 w-3.5 text-cyan-300" />
        <span className="label-caps">Map layer</span>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto hidden-scrollbar">
      {GROUPS.map((group) => {
        const items = LAYERS.filter((l) => group.kinds.includes(l.kind));
        if (!items.length) return null;
        return (
          <div key={group.title} className="mb-3 last:mb-0">
            <div className="mb-1.5 px-1 text-[9px] font-semibold uppercase tracking-widest text-slate-500">
              {group.title}
            </div>
            <div className="flex flex-col gap-1">
              {items.map((layer) => {
                const active = layer.id === layerId;
                return (
                  <button
                    key={layer.id}
                    onClick={() => onSelect(layer.id)}
                    data-testid={`layer-${layer.id}`}
                    aria-pressed={active}
                    className={`hud-btn rounded-md px-2.5 py-2 text-left text-[11px] font-semibold leading-tight ${
                      active ? "active" : ""
                    }`}
                  >
                    <span className="block">{layer.label}</span>
                    <span className="mt-0.5 block font-mono text-[9px] font-normal text-slate-500">
                      {layer.unit}
                      {layer.depthAware ? ` · ${depthM} m` : " · surface"}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        );
      })}
      </div>

      {showDepth && (
        <div className="mt-1 shrink-0 border-t border-white/10 pt-3">
          <DepthSlider depths={depths} index={depthIndex} onChange={onDepth} compact />
        </div>
      )}
    </div>
  );
}
