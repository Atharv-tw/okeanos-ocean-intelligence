import { useEffect, useState } from "react";
import { Toaster } from "sonner";
import { StoreProvider } from "@/state/store";
import Splash from "@/components/Splash";
import OceanExperience from "@/components/OceanExperience";
import CuboidAnalyzer from "@/screens/CuboidAnalyzer";
import { AnimatePresence } from "framer-motion";
import "@/App.css";

export default function App() {
  const [booted, setBooted] = useState(false);
  const [ready, setReady] = useState(false);
  const [screen, setScreen] = useState("ocean");
  const [selectedFloatId, setSelectedFloatId] = useState(null);

  useEffect(() => {
    const t = setTimeout(() => setReady(true), 2200);
    return () => clearTimeout(t);
  }, []);

  const goCuboid = (id) => {
    setSelectedFloatId(id);
    setScreen("cuboid");
  };

  return (
    <StoreProvider>
      <div className="w-screen h-screen relative overflow-hidden bg-[#01050a]">
        {!booted && (
          <Splash ready={ready} onEnter={() => setBooted(true)} />
        )}
        <AnimatePresence mode="wait">
          {screen === "ocean" && (
            <div key="ocean" className="w-full h-full relative">
              <OceanExperience active={booted} onSelectFloat={goCuboid} />
            </div>
          )}
          {screen === "cuboid" && (
            <CuboidAnalyzer
              key="cuboid"
              floatId={selectedFloatId}
              onBack={() => setScreen("ocean")}
            />
          )}
        </AnimatePresence>
        <Toaster position="top-center" theme="dark" />
      </div>
    </StoreProvider>
  );
}
