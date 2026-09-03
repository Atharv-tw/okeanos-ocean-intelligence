import { useEffect, useRef, useState } from "react";
import { useStore } from "@/state/store";

// Free CC0 underwater ambience (short loop) — hosted on freesound-CDN-friendly place
// Fallback: silent if load fails.
const AUDIO_URL = "https://cdn.pixabay.com/download/audio/2022/03/15/audio_5b8c827daa.mp3?filename=underwater-ambience-6182.mp3";

/**
 * Ambient underwater audio — quiet loop that ducks with depth. Requires a user
 * gesture to start (browser policy). We attach to the first click anywhere.
 */
export default function AmbientAudio() {
  const { state } = useStore();
  const [enabled, setEnabled] = useState(false);
  const [muted, setMuted] = useState(false);
  const audioRef = useRef();

  useEffect(() => {
    const handler = async () => {
      if (audioRef.current || enabled) return;
      const a = new Audio(AUDIO_URL);
      a.loop = true;
      a.volume = 0;
      try {
        await a.play();
        audioRef.current = a;
        setEnabled(true);
      } catch (e) {
        // browser blocked — ignore
      }
    };
    const events = ["click", "keydown", "touchstart"];
    events.forEach((e) => window.addEventListener(e, handler, { once: true }));
    return () => events.forEach((e) => window.removeEventListener(e, handler));
  }, [enabled]);

  useEffect(() => {
    if (!audioRef.current) return;
    const d = state.depthSmooth ?? state.depth;
    // volume rises then dips at depth — mimics real underwater soundfield
    const target = muted ? 0 : Math.min(0.35, 0.08 + Math.min(0.28, d / 400));
    audioRef.current.volume = target;
  }, [state.depthSmooth, state.depth, muted]);

  return (
    <button
      data-testid="btn-audio"
      onClick={() => setMuted((m) => !m)}
      title={enabled ? (muted ? "Un-mute ocean" : "Mute ocean") : "Click anywhere to enable audio"}
      className="fixed bottom-24 right-6 z-50 hud-panel w-11 h-11 rounded-full flex items-center justify-center pointer-events-auto"
      style={{ color: enabled && !muted ? "#00f0ff" : "#94a3b8" }}
    >
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        {enabled && !muted ? (
          <>
            <path d="M11 5L6 9H2v6h4l5 4V5z" />
            <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
            <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
          </>
        ) : (
          <>
            <path d="M11 5L6 9H2v6h4l5 4V5z" />
            <line x1="23" y1="9" x2="17" y2="15" />
            <line x1="17" y1="9" x2="23" y2="15" />
          </>
        )}
      </svg>
    </button>
  );
}
