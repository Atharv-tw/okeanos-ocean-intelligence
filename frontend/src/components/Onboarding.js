import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { X, ChevronRight, Waves, Layers, Cpu } from "lucide-react";

const STEPS = [
  {
    icon: Waves,
    title: "Surface Variables",
    body: "SST (temperature), SSS (salinity) and SSH (sea-surface height) are satellite-observed surface fields. They are the only inputs the model can 'see'.",
  },
  {
    icon: Cpu,
    title: "AI Reconstruction",
    body: "The model learns surface embeddings and reconstructs the full subsurface temperature column (0–1000 m) — inferring the ocean interior from the surface alone.",
  },
  {
    icon: Layers,
    title: "Depth Cuboid Analyzer",
    body: "Click any ARGO float to expand it into a layered depth cuboid. Step through standard depth layers and compare AI vs GLORYS vs in-situ ARGO observations.",
  },
];

export default function Onboarding({ onClose }) {
  const [i, setI] = useState(0);
  const step = STEPS[i];
  const Icon = step.icon;
  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/70 backdrop-blur-sm" data-testid="onboarding-overlay">
      <AnimatePresence mode="wait">
        <motion.div
          key={i}
          initial={{ opacity: 0, y: 16, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: -16, scale: 0.98 }}
          transition={{ duration: 0.28 }}
          className="hud-panel reticle relative w-[440px] max-w-[92vw] p-6 rounded-sm"
        >
          <button
            onClick={onClose}
            data-testid="onboarding-close"
            className="absolute top-3 right-3 text-slate-500 hover:text-cyan-300 glass-hover"
          >
            <X size={18} />
          </button>
          <div className="flex items-center gap-3 mb-4">
            <div className="w-11 h-11 rounded-sm bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center">
              <Icon size={20} className="text-cyan-300" />
            </div>
            <div>
              <p className="text-[10px] uppercase font-mono tracking-widest text-slate-400">Research Briefing {i + 1}/3</p>
              <h3 className="font-head text-lg font-bold text-slate-100">{step.title}</h3>
            </div>
          </div>
          <p className="text-sm text-slate-300 leading-relaxed mb-6">{step.body}</p>
          <div className="flex items-center justify-between">
            <div className="flex gap-1.5">
              {STEPS.map((_, k) => (
                <span key={k} className={`h-1.5 rounded-full transition-all ${k === i ? "w-6 bg-cyan-400" : "w-1.5 bg-slate-600"}`} />
              ))}
            </div>
            <button
              data-testid="onboarding-next"
              onClick={() => (i < STEPS.length - 1 ? setI(i + 1) : onClose())}
              className="flex items-center gap-1.5 px-4 py-2 rounded-sm bg-cyan-500 text-slate-900 font-mono text-xs font-bold uppercase tracking-wider glass-hover hover:bg-cyan-400"
            >
              {i < STEPS.length - 1 ? "Next" : "Start Exploring"}
              <ChevronRight size={14} />
            </button>
          </div>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
