import { useEffect, useState, useCallback } from "react";
import "@/App.css";
import { AnimatePresence } from "framer-motion";
import { StoreProvider } from "@/state/store";
import Splash from "@/components/Splash";
import OceanExperience from "@/components/OceanExperience";
import { Toaster } from "sonner";
import { fetchConfig, fetchFloats } from "@/lib/api";
import CuboidAnalyzer from "@/screens/CuboidAnalyzer";
import Onboarding from "@/components/Onboarding";
import BootLoader from "@/components/BootLoader";

export default function App() {
  const [config, setConfig] = useState(null);
  const [floats, setFloats] = useState([]);
  const [screen, setScreen] = useState("ocean");
  const [prevScreen, setPrevScreen] = useState("ocean");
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

  const goCuboid = useCallback((id) => {
    setSelectedFloatId(id);
    setPrevScreen(screen => {
      // Don't overwrite prevScreen if we are somehow already in cuboid, 
      // but typically we come from 'ocean' or 'explorer'
      return screen;
    });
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
                   <OceanExperience active={booted} onSelectFloat={goCuboid} />
                </div>
              )}
              {screen === "cuboid" && (
                <CuboidAnalyzer
                  key="cuboid"
                  {...shared}
                  floatId={selectedFloatId}
                  onBack={() => setScreen("ocean")}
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
