import { useEffect, useState } from "react";
import { Toaster } from "sonner";
import { StoreProvider } from "@/state/store";
import OceanExperience from "@/components/OceanExperience";
import CuboidAnalyzer from "@/screens/CuboidAnalyzer";
import MapExplorer from "@/screens/MapExplorer";
import { AnimatePresence } from "framer-motion";
import { Map, Box } from "lucide-react";
import "@/App.css";

export default function App() {
  const [booted, setBooted] = useState(true);
  const [ready, setReady] = useState(false);
  const [screen, setScreen] = useState("map"); // Default to map
  const [selectedFloatId, setSelectedFloatId] = useState(null);
  const [selectedPoint, setSelectedPoint] = useState(null); // {lat, lon, date}

  useEffect(() => {
    const t = setTimeout(() => setReady(true), 2200);
    return () => clearTimeout(t);
  }, []);

  const goCuboid = (id) => {
    setSelectedFloatId(id);
    setScreen("cuboid");
  };

  const handleMapPointSelect = (pointInfo) => {
    setSelectedPoint(pointInfo);
    // Don't auto-transition so user can see 2D profile in sidebar
  };

  return (
    <StoreProvider>
      <div className="w-screen h-screen relative overflow-hidden bg-[#01050a]">
        
        {/* Persistent 2D/3D View Toggle */}
        <div className="absolute top-4 left-1/2 -translate-x-1/2 z-50 flex items-center bg-black/60 backdrop-blur-md border border-white/10 rounded-full p-1">
          <button
            onClick={() => setScreen("map")}
            className={`flex items-center gap-2 px-4 py-1.5 rounded-full text-sm font-medium transition-all ${
              screen === "map" ? "bg-cyan-500/20 text-cyan-400" : "text-gray-400 hover:text-white"
            }`}
          >
            <Map className="w-4 h-4" /> 2D Map
          </button>
          <button
            onClick={() => setScreen("ocean")}
            className={`flex items-center gap-2 px-4 py-1.5 rounded-full text-sm font-medium transition-all ${
              screen === "ocean" ? "bg-cyan-500/20 text-cyan-400" : "text-gray-400 hover:text-white"
            }`}
          >
            <Box className="w-4 h-4" /> 3D Ocean
          </button>
        </div>

        <AnimatePresence mode="wait">
          {screen === "map" && (
            <div key="map" className="w-full h-full relative">
              <MapExplorer onSelectPoint={handleMapPointSelect} selectedPoint={selectedPoint} />
            </div>
          )}
          {screen === "ocean" && (
            <div key="ocean" className="w-full h-full relative">
              <OceanExperience 
                active={booted} 
                onSelectFloat={goCuboid} 
                selectedPoint={selectedPoint} 
              />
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
