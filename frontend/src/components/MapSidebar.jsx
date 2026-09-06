import React, { useEffect, useState } from "react";
import * as Slider from "@radix-ui/react-slider";
import * as Tabs from "@radix-ui/react-tabs";
import { Activity, CalendarDays, MapPin, Search } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { fetchTemperatureProfile } from "../lib/mapApi";

export default function MapSidebar({
  date,
  setDate,
  depths,
  depthIndex,
  setDepthIndex,
  domain,
  selectedPoint,
  onLocationSubmit,
}) {
  const [latInput, setLatInput] = useState("");
  const [lonInput, setLonInput] = useState("");
  const [profile, setProfile] = useState(null);
  const [profileError, setProfileError] = useState(null);
  const [loadingProfile, setLoadingProfile] = useState(false);

  useEffect(() => {
    if (!selectedPoint) return undefined;
    let active = true;
    setLatInput(String(selectedPoint.lat));
    setLonInput(String(selectedPoint.lon));
    setLoadingProfile(true);
    setProfileError(null);
    fetchTemperatureProfile(selectedPoint)
      .then((payload) => {
        if (!active) return;
        setProfile(payload.profile.map((row) => ({ depth: row.depth_m, temperature: row.temp_c })));
      })
      .catch((error) => active && setProfileError(error.message))
      .finally(() => active && setLoadingProfile(false));
    return () => { active = false; };
  }, [selectedPoint]);

  const submit = (event) => {
    event.preventDefault();
    const lat = Number(latInput);
    const lon = Number(lonInput);
    if (!domain || !Number.isFinite(lat) || !Number.isFinite(lon)) return;
    if (lat < domain.lat_min || lat > domain.lat_max || lon < domain.lon_min || lon > domain.lon_max) {
      setProfileError(`Choose coordinates inside ${domain.lat_min}–${domain.lat_max}°N and ${domain.lon_min}–${domain.lon_max}°E.`);
      return;
    }
    setProfileError(null);
    onLocationSubmit(lat, lon);
  };

  const dateMin = domain ? "2010-01-01" : undefined;
  const dateMax = "2022-12-31";

  return (
    <aside className="z-20 flex h-full w-80 flex-col overflow-y-auto border-r border-cyan-400/20 bg-slate-950/95 text-white shadow-2xl backdrop-blur-xl">
      <div className="border-b border-cyan-400/20 p-5">
        <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-cyan-300">Satellite embedding framework</p>
        <h2 className="mt-1 font-mono text-xl font-bold">2D Basin Explorer</h2>
        <p className="mt-2 text-xs leading-5 text-slate-400">Daily reconstructed temperature over the North Indian Ocean. Drag to pan, scroll to zoom, and click an ocean cell for its profile.</p>
      </div>

      <Tabs.Root defaultValue="field" className="flex flex-1 flex-col">
        <Tabs.List className="flex border-b border-white/10 px-4">
          <Tabs.Trigger value="field" className="px-3 py-3 text-xs font-medium text-slate-400 data-[state=active]:border-b-2 data-[state=active]:border-cyan-400 data-[state=active]:text-cyan-300">Field</Tabs.Trigger>
          <Tabs.Trigger value="profile" className="px-3 py-3 text-xs font-medium text-slate-400 data-[state=active]:border-b-2 data-[state=active]:border-cyan-400 data-[state=active]:text-cyan-300">Profile</Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="field" className="space-y-6 p-5">
          <section>
            <label className="mb-2 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-widest text-slate-400"><CalendarDays className="h-3.5 w-3.5" />Observation date</label>
            <input data-testid="observation-date-picker" type="date" value={date} min={dateMin} max={dateMax} onChange={(event) => setDate(event.target.value)} className="w-full border border-white/15 bg-white/5 px-3 py-2 text-sm text-white outline-none focus:border-cyan-400" />
          </section>

          <section>
            <div className="mb-3 flex items-center justify-between"><label className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">Depth slice</label><span className="font-mono text-sm text-cyan-300">{depths[depthIndex] ?? "—"} m</span></div>
            <Slider.Root data-testid="depth-slider" className="relative flex h-5 w-full touch-none select-none items-center" value={[depthIndex]} max={Math.max(depths.length - 1, 0)} step={1} onValueChange={([next]) => setDepthIndex(next)}>
              <Slider.Track className="relative h-1 grow bg-slate-700"><Slider.Range className="absolute h-full bg-cyan-400" /></Slider.Track>
              <Slider.Thumb className="block h-4 w-4 rounded-full border border-cyan-100 bg-cyan-400 shadow-[0_0_12px_rgba(0,242,254,0.8)] focus:outline-none" />
            </Slider.Root>
            <div className="mt-2 flex justify-between font-mono text-[10px] text-slate-500"><span>0 m</span><span>50–200 m thermocline</span><span>1000 m</span></div>
          </section>

          <section className="border-y border-white/10 py-4">
            <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">Map content</p>
            <p className="mt-2 text-sm text-cyan-200">AI reconstructed temperature</p>
            <p className="mt-1 text-xs leading-5 text-slate-400">A trained Okeanos checkpoint is required. The interface deliberately refuses untrained or generated fields.</p>
          </section>

          <section>
            <label className="mb-3 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-widest text-slate-400"><Search className="h-3.5 w-3.5" />Jump to coordinate</label>
            <form onSubmit={submit} className="grid grid-cols-2 gap-2">
              <input type="number" step="0.01" placeholder="Latitude" value={latInput} onChange={(event) => setLatInput(event.target.value)} className="min-w-0 border border-white/15 bg-white/5 px-3 py-2 text-sm outline-none focus:border-cyan-400" />
              <input type="number" step="0.01" placeholder="Longitude" value={lonInput} onChange={(event) => setLonInput(event.target.value)} className="min-w-0 border border-white/15 bg-white/5 px-3 py-2 text-sm outline-none focus:border-cyan-400" />
              <button type="submit" className="col-span-2 flex items-center justify-center gap-2 border border-cyan-400/50 bg-cyan-400/10 px-3 py-2 text-xs font-semibold text-cyan-100 hover:bg-cyan-400/20"><MapPin className="h-4 w-4" />Snap to 0.25° grid</button>
            </form>
          </section>
        </Tabs.Content>

        <Tabs.Content value="profile" className="flex flex-1 flex-col p-5">
          {!selectedPoint && <div className="flex flex-1 flex-col items-center justify-center text-center text-slate-500"><MapPin className="mb-3 h-8 w-8" /><p className="text-sm">Click an ocean grid cell to inspect its reconstructed temperature profile.</p></div>}
          {selectedPoint && loadingProfile && <div className="flex flex-1 flex-col items-center justify-center text-cyan-300"><Activity className="mb-3 h-6 w-6 animate-pulse" /><p className="text-sm">Loading real profile…</p></div>}
          {selectedPoint && profileError && <p className="border border-rose-400/40 bg-rose-950/30 p-3 text-xs leading-5 text-rose-200">{profileError}</p>}
          {selectedPoint && profile && !loadingProfile && <div className="flex flex-1 flex-col"><p className="font-mono text-xs text-cyan-300">{selectedPoint.lat.toFixed(2)}°N · {selectedPoint.lon.toFixed(2)}°E</p><p className="mb-3 mt-1 text-[10px] uppercase tracking-widest text-slate-500">Reconstructed profile · °C</p><div className="min-h-[340px] flex-1 border border-white/10 bg-black/20 p-2"><ResponsiveContainer width="100%" height="100%"><LineChart data={profile} layout="vertical" margin={{ top: 10, right: 12, left: -10, bottom: 10 }}><CartesianGrid strokeDasharray="3 3" stroke="#ffffff12" /><XAxis type="number" stroke="#94a3b8" tick={{ fontSize: 10 }} unit="°C" /><YAxis dataKey="depth" type="number" reversed stroke="#94a3b8" tick={{ fontSize: 10 }} unit=" m" /><Tooltip contentStyle={{ backgroundColor: "#020617", border: "1px solid #22d3ee55", fontSize: "12px" }} formatter={(value) => [`${Number(value).toFixed(2)} °C`, "Temperature"]} /><Line type="monotone" dataKey="temperature" stroke="#22d3ee" strokeWidth={2} dot={{ r: 2 }} /></LineChart></ResponsiveContainer></div></div>}
        </Tabs.Content>
      </Tabs.Root>
    </aside>
  );
}
