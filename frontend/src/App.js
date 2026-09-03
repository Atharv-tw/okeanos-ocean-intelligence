import { useEffect, useState, useCallback } from "react";
import "@/App.css";
import { AnimatePresence } from "framer-motion";
import { StoreProvider } from "@/state/store";
import Splash from "@/components/Splash";
import OceanExperience from "@/components/OceanExperience";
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

  const [booted, setBooted] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => setReady(true), 2200);
    return () => clearTimeout(t);
  }, []);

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
    <StoreProvider>
      <div className="App bg-[#030712] w-screen h-screen relative overflow-hidden">
        {!booted ? (
          <Splash ready={ready} onEnter={() => { setBooted(true); setScreen("ocean"); }} />
        ) : (
          <>
            <Toaster theme="dark" position="bottom-right" richColors />
            <AnimatePresence mode="wait">
              {screen === "ocean" && (
                <div key="ocean" className="w-full h-full relative">
                   <OceanExperience active={booted} />
                   <button onClick={() => setScreen("landing")} className="absolute top-4 left-4 z-50 bg-white/10 text-white px-4 py-2 rounded text-xs">Old UI</button>
                </div>
              )}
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
          </>
        )}
      </div>
    </StoreProvider>
  );
}
