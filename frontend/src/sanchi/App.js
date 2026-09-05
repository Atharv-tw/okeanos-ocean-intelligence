import { useEffect, useState } from "react";
import { Toaster } from "sonner";
import { StoreProvider } from "@sanchi/state/store";
import Splash from "@sanchi/components/Splash";
import OceanExperience from "@sanchi/components/OceanExperience";
import "@sanchi/App.css";

export default function App() {
  const [booted, setBooted] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => setReady(true), 2200);
    return () => clearTimeout(t);
  }, []);

  return (
    <StoreProvider>
      <div className="w-screen h-screen relative overflow-hidden bg-[#01050a]">
        {!booted && (
          <Splash ready={ready} onEnter={() => setBooted(true)} />
        )}
        <OceanExperience active={booted} />
        <Toaster position="top-center" theme="dark" />
      </div>
    </StoreProvider>
  );
}
