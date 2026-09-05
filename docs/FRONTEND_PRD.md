# Ocean Explorer 3D — Subsurface Temperature Reconstruction (Frontend PoC)

## Problem Statement
Web frontend PoC visualizing AI-reconstructed subsurface ocean temperature for the North Indian Ocean (5°N–30°N, 45°E–105°E). Heavy 3D + clean data viz for researchers. Hardcoded/generated JSON from FastAPI+MongoDB, fully navigable, not a live ML backend. Recreate + upgrade a reference video (INCOIS-style explorer with floating ARGO orbs, depth slicing, seabed).

## Architecture
- Frontend: React (JS) + Three.js via @react-three/fiber + drei, custom GLSL surface shader, Recharts, framer-motion, Tailwind. Dark scientific HUD theme (deep navy + turbo/viridis temperature ramps).
- Backend: FastAPI, `/api` routes serving generated oceanographic JSON (25 ARGO floats, per-depth profiles, skill metrics), seeded into MongoDB on startup.
- No authentication.

## User Personas
- Ocean researchers / forecasters / reviewers evaluating a subsurface-temperature reconstruction PoC (Bay of Bengal / Arabian Sea).

## Core Requirements (static)
- 3-screen flow: Landing region map → 3D Explorer → Depth Cuboid Analyzer.
- Standard depths: 0,5,10,20,30,50,75,100,125,150,200,300,500,700,1000 m.
- Datasets (AI Reconstruction / GLORYS / Satellite), variables (SST/SSS/SSH/U-V Current/U-V Wind), depth slider, zones, observation date.
- Reconstruction skill (RMSE/Correlation/Bias), model-vs-ARGO validation.

## Implemented (2026-09-02)
- Backend: `/api/config`, `/api/floats`, `/api/floats/{id}` with deterministic realistic temperature-vs-depth model + skill metrics; Mongo seeding.
- Screen 1 Landing: canvas map of North Indian Ocean with graticule, bounding box, land masses, SST turbo/viridis field, hover lat/lon+SST readout, ARGO markers, variable & ramp toggles, legend, region card, click-ocean fly-in.
- Screen 2 Explorer: R3F 3D ocean — animated GLSL surface, volumetric isotherm layers, moving active-depth plane, warm procedural seabed terrain, drifting particles, glowing instanced ARGO orbs with halos + tethers. Left dataset/variable(checkbox)/layers/date panel, vertical depth slider with scroll-to-dive, floating zone control, top tabs (Explorer/Model vs ARGO/Deep Analysis), right instrument list, Capture button. Verified rendering.
- Screen 3 Cuboid Analyzer: R3F stacked depth-layer cuboid with active-layer highlight/glow + edges, layer stepper, active-layer stat panel (AI/ARGO/GLORYS/gradient + RMSE/r/bias), temperature-vs-depth profile chart with thermocline marker, AI-vs-ARGO validation scatter, error-by-depth RMSE bars + per-layer skill table, JSON export.
- Onboarding briefing overlay; framer-motion screen transitions.

## Notes / Caveats
- Preview screenshot tool re-navigates and captured pre-paint frames; scene confirmed rendering via console logs. Full click-through E2E not run through testing agent (budget-constrained per user request).
- Data is generated/hardcoded (no real ML/GLORYS/ARGO ingestion).

## Backlog (P1/P2)
- P1: Time-series playback across observation dates; live variable-driven change to 3D field colors per surface variable.
- P1: Houdini/Blender baked volume/glTF asset pipeline swap-in.
- P2: CSV export, uncertainty-bounds layer visualization, per-variable legends for orbs.
- P2: Wire to real reconstruction model + GLORYS/ARGO data.
