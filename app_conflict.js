import { useEffect, useState, useCallback } from "react";
import "@/App.css";
import { AnimatePresence } from "framer-motion";
import { Toaster } from "sonner";
import { fetchConfig, fetchFloats } from "@/lib/api";
import LandingMap from "@/screens/LandingMap";
import Explorer from "@/screens/Explorer";
import CuboidAnalyzer from "@/screens/CuboidAnalyzer";
import Onboarding from "@/components/Onboarding";
import BootLoader from "@/components/BootLoader";

export default function App() {
  const [config, setConfig] = useState(null);
  const [floats, setFloats] = useState([]);
  const [screen, setScreen] = useState("landing");
  const [entry, setEntry] = useState(null);
  const [selectedFloatId, setSelectedFloatId] = useState(null);
  const [showOnboarding, setShowOnboarding] = useState(true);

  // Shared visualization state
  const [dataset, setDataset] = useState("ai");
  const [variable, setVariable] = useState("sst");
  const [depthIndex, setDepthIndex] = useState(0);
  const [zone, setZone] = useState("epipelagic");
  const [obsDate, setObsDate] = useState("2024-06-15");
  const [ramp, setRamp] = useState("turbo");

  useEffect(() => {
    Promise.all([fetchConfig(), fetchFloats()])
      .then(([cfg, fl]) => {
        setConfig(cfg);
        setFloats(fl);
      })
      .catch((e) => console.error("Failed loading data", e));
  }, []);

  const goExplorer = useCallback((point) => {
    if (point) setEntry(point);
    setScreen("explorer");
  }, []);

  const goCuboid = useCallback((id) => {
    setSelectedFloatId(id);
    setScreen("cuboid");
  }, []);

  if (!config) return <BootLoader />;

  const shared = {
    config,
    floats,
    dataset,
    setDataset,
    variable,
    setVariable,
    depthIndex,
    setDepthIndex,
    zone,
    setZone,
    obsDate,
    setObsDate,
    ramp,
    setRamp,
  };

  return (
    <div className="App bg-[#030712]">
      <Toaster theme="dark" position="bottom-right" richColors />
      <AnimatePresence mode="wait">
        {screen === "landing" && (
          <LandingMap key="landing" {...shared} onEnter={goExplorer} />
        )}
        {screen === "explorer" && (
          <Explorer
            key="explorer"
            {...shared}
            entry={entry}
            onBack={() => setScreen("landing")}
            onSelectFloat={goCuboid}
          />
        )}
        {screen === "cuboid" && (
          <CuboidAnalyzer
            key="cuboid"
            {...shared}
            floatId={selectedFloatId}
            onBack={() => setScreen("explorer")}
          />
        )}
      </AnimatePresence>
      {showOnboarding && <Onboarding onClose={() => setShowOnboarding(false)} />}
    </div>
  );
}
