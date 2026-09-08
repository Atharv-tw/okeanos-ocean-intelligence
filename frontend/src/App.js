import { useEffect, useState } from "react";
import { Toaster } from "sonner";
import { StoreProvider } from "@/state/store";
import OceanExperience from "@/components/OceanExperience";
import CuboidAnalyzer from "@/screens/CuboidAnalyzer";
import MapExplorer from "@/screens/MapExplorer";
import { AnimatePresence } from "framer-motion";
import "@/App.css";

export default function App() {
  const [booted, setBooted] = useState(true);
  const [ready, setReady] = useState(false);
  const [screen, setScreen] = useState("map"); // Default to map
  const [selectedPoint, setSelectedPoint] = useState(null); // {lat, lon, date}

  useEffect(() => {
    const t = setTimeout(() => setReady(true), 2200);
    return () => clearTimeout(t);
  }, []);

  // Markers used to carry a synthetic float id. The analyzer now reads the
  // model's own profile at a point, so what it needs is a location and a date.
  const goCuboid = (pointInfo) => {
    if (pointInfo && pointInfo.lat != null) setSelectedPoint(pointInfo);
    setScreen("cuboid");
  };

  const handleMapPointSelect = (pointInfo) => {
    setSelectedPoint(pointInfo);
    // Don't auto-transition so user can see 2D profile in sidebar
  };

  return (
    <StoreProvider>
      <div className="w-screen h-screen relative overflow-hidden bg-[#01050a]">
        <AnimatePresence mode="wait">
          {screen === "map" && (
            <div key="map" className="w-full h-full relative">
              <MapExplorer 
                onSelectPoint={handleMapPointSelect} 
                selectedPoint={selectedPoint} 
                currentView={screen}
                onViewChange={setScreen}
              />
            </div>
          )}
          {screen === "ocean" && (
            <div key="ocean" className="w-full h-full relative">
              <OceanExperience
                active={booted}
                onSelectFloat={goCuboid}
                selectedPoint={selectedPoint}
                onViewChange={setScreen}
              />
            </div>
          )}
          {screen === "cuboid" && (
            <CuboidAnalyzer
              key="cuboid"
              point={selectedPoint}
              onBack={() => setScreen("ocean")}
            />
          )}
        </AnimatePresence>
        <Toaster position="top-center" theme="dark" />
      </div>
    </StoreProvider>
  );
}
