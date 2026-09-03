import { useEffect, useRef, useState } from "react";
import { useStore, DEPTHS } from "@/state/store";
import { fetchObservations, fetchObservationProfile } from "@/lib/api";

/**
 * Bay-of-Bengal narrated story tour. One tap plays a scripted sequence that
 * takes the user from surface satellite conditions → dive to 1000m →
 * meet an Argo → compare AI vs Observed → GLORYS switch → time-scrub.
 * Uses store dispatches only — no direct scene manipulation — so it works
 * with all the existing state/machinery.
 */
export default function StoryTour({ active, onEnd }) {
  const { state, dispatch } = useStore();
  const [step, setStep] = useState(0);
  const [caption, setCaption] = useState("");
  const timers = useRef([]);

  useEffect(() => {
    if (!active) return;
    // Cleanup any previous run
    timers.current.forEach(clearTimeout);
    timers.current = [];

    const push = (delayMs, fn, cap) =>
      timers.current.push(
        setTimeout(() => {
          if (cap !== undefined) setCaption(cap);
          if (fn) fn();
        }, delayMs),
      );

    // Reset baseline
    dispatch({ type: "SET", payload: {
      timeMode: "day",
      dataset: "ai_reconstruction",
      surfaceVar: "sst",
      showSurface: true,
      showSlices: true,
      showObservations: true,
      showIsosurface: false,
      selectedObsId: null,
      followingObs: false,
    }});

    let t = 0;
    const dt = 3200;

    push(t, () => setStep(1), "Bay of Bengal · Northern Indian Ocean.");
    t += dt;

    push(t, () => dispatch({ type: "SET_REGION", regionId: "bay_of_bengal" }),
      "Zooming to Bay of Bengal — 5°N to 22°N, 80°E to 100°E.");
    t += dt;

    push(t, () => dispatch({ type: "SET", payload: { day: 8 } }),
      "Picking a date — 09 January 2024. Satellite pass is complete.");
    t += dt;

    push(t, () => dispatch({ type: "SET", payload: { surfaceVar: "sst" } }),
      "Surface temperature — the warm pool over the Bay of Bengal is visible.");
    t += dt;

    // Dive sequence
    const diveDepths = [0, 30, 75, 150, 300, 500, 800, 1000];
    diveDepths.forEach((d, i) => {
      push(t, () => {
        const idx = DEPTHS.indexOf(d);
        if (idx >= 0) dispatch({ type: "SET_DEPTH_INDEX", value: idx });
        dispatch({ type: "SET_DEPTH_SMOOTH", value: d });
      }, i === 0 ? "Starting the dive. AI reconstructs subsurface temperature from surface signals."
              : `${d} m — ${zoneLabel(d)}.`);
      t += 2200;
    });

    // Meet an Argo (choose one near BoB)
    push(t, async () => {
      try {
        const r = await fetchObservations({ day: 8 });
        const nearBoB = (r.observations || []).find(
          (o) => o.lat >= 5 && o.lat <= 22 && o.lon >= 80 && o.lon <= 100 && o.type === "argo",
        );
        if (nearBoB) {
          dispatch({ type: "SET", payload: { selectedObsId: nearBoB.id } });
        }
      } catch (e) {}
    }, "Meeting an Argo float — real ocean observations coming online.");
    t += dt;

    push(t, () => {
      // Auto-follow the argo
      const id = state.selectedObsId;
      // fetch trajectory in follow-up
      (async () => {
        try {
          if (id) {
            const p = await fetchObservationProfile({ id, day: 8 });
            dispatch({ type: "START_FOLLOW", trajectory: p.trajectory });
          }
        } catch (e) {}
      })();
    }, "Following the float — camera glides with its path.");
    t += dt;

    push(t, null, "Compare AI reconstruction (cyan) vs Observed (magenta) — see the right panel.");
    t += dt;

    push(t, () => dispatch({ type: "SET", payload: { dataset: "glorys_reference" } }),
      "Switching to GLORYS reference — an independent ocean reanalysis.");
    t += dt;

    push(t, () => {
      dispatch({ type: "STOP_FOLLOW" });
      dispatch({ type: "SET", payload: { dataset: "ai_reconstruction", playing: true } });
    }, "Play the timeline — watch the ocean evolve day by day.");
    t += dt + 3500;

    push(t, () => {
      dispatch({ type: "SET", payload: { playing: false } });
      setCaption("Tour complete. Explore freely — drag, dive, scrub, tap a float.");
    });
    t += 3000;

    push(t, () => {
      setCaption("");
      setStep(0);
      onEnd && onEnd();
    });

    return () => timers.current.forEach(clearTimeout);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  if (!active) return null;

  return (
    <div
      data-testid="story-caption"
      className="fixed bottom-28 left-1/2 -translate-x-1/2 z-50 pointer-events-none w-[90vw] max-w-2xl"
    >
      <div className="hud-panel px-6 py-4 boot-fade">
        <div className="label-caps text-cyan-300/80 mb-2">Guided Tour · Bay of Bengal</div>
        <div className="font-display text-lg sm:text-xl font-bold text-slate-100 leading-snug">
          {caption}
        </div>
      </div>
    </div>
  );
}

function zoneLabel(d) {
  if (d <= 5) return "at the sea surface";
  if (d <= 50) return "descending through the mixed layer";
  if (d <= 200) return "crossing the thermocline";
  if (d <= 500) return "entering the mesopelagic zone";
  return "deep ocean — near-uniform cold water";
}
