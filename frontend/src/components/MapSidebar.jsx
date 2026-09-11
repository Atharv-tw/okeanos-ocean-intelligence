import React, { useEffect, useState } from "react";
import * as Slider from "@radix-ui/react-slider";
import * as Tabs from "@radix-ui/react-tabs";
import { Activity, CalendarDays, MapPin, Search, Menu, Thermometer, Droplets, Navigation, Leaf, Waves } from "lucide-react";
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
  dataSource,
  setDataSource,
  selectedParam,
  setSelectedParam,
  isOpen,
  setIsOpen,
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
    
    // Dynamic import based on mode to fetch profile
    const fetchApi = dataSource === "demo" ? require("../lib/demoApi") : require("../lib/mapApi");
    
    fetchApi.fetchTemperatureProfile(selectedPoint)
      .then((payload) => {
        if (!active) return;
        setProfile(payload.profile.map((row) => ({ 
          depth: row.depth ?? row.depth_m, 
          temperature: row.ai ?? row.temp_c ?? row.temperature 
        })));
      })
      .catch((error) => active && setProfileError(error.message))
      .finally(() => active && setLoadingProfile(false));
    return () => { active = false; };
  }, [selectedPoint, dataSource]);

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

  if (!isOpen) {
    return null;
  }

  return (
    <aside className="z-20 flex h-full w-80 flex-col overflow-y-auto border-r border-slate-800 bg-slate-900/95 text-slate-100 shadow-xl backdrop-blur-md transition-all duration-300">
      <div className="border-b border-slate-800 p-6">
        <div>
          <h2 className="text-lg font-medium text-slate-100 tracking-tight">2D Basin Explorer</h2>
        </div>
        
        <p className="mt-2 text-sm text-slate-400 font-light leading-relaxed">Daily reconstructed temperature over the North Indian Ocean. Drag to pan, scroll to zoom, and click an ocean cell for its profile.</p>
      </div>

      <Tabs.Root defaultValue="field" className="flex flex-1 flex-col">
        <Tabs.List className="flex border-b border-slate-800 px-4">
          <Tabs.Trigger value="field" className="px-4 py-3 text-sm font-medium text-slate-400 data-[state=active]:border-b-2 data-[state=active]:border-blue-400 data-[state=active]:text-blue-300 hover:text-slate-200 transition-colors">Field</Tabs.Trigger>
          <Tabs.Trigger value="profile" className="px-4 py-3 text-sm font-medium text-slate-400 data-[state=active]:border-b-2 data-[state=active]:border-blue-400 data-[state=active]:text-blue-300 hover:text-slate-200 transition-colors">Profile</Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="field" className="space-y-8 p-6">
          <section>
            <label className="mb-2 flex items-center gap-2 text-xs font-medium text-slate-400 uppercase tracking-wider"><CalendarDays className="h-4 w-4" />Observation date</label>
            <input data-testid="observation-date-picker" type="date" value={date} min={dateMin} max={dateMax} onChange={(event) => setDate(event.target.value)} className="w-full rounded-md border border-slate-700 bg-slate-800/50 px-3 py-2 text-sm text-slate-100 outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition-all" />
          </section>

          <section>
            <label className="mb-3 flex items-center gap-2 text-xs font-medium text-slate-400 uppercase tracking-wider">Parameter</label>
            <div className="grid grid-cols-2 gap-3">
              {[
                { id: "temperature", label: "Temperature", icon: Thermometer, color: "text-rose-400", activeBg: "bg-rose-500/15", activeBorder: "border-rose-400/80" },
                { id: "salinity", label: "Salinity", icon: Droplets, color: "text-blue-400", activeBg: "bg-blue-500/15", activeBorder: "border-blue-400/80" },
                { id: "sla", label: "SLA", icon: Activity, color: "text-emerald-400", activeBg: "bg-emerald-500/15", activeBorder: "border-emerald-400/80" },
                { id: "currents", label: "Currents", icon: Navigation, color: "text-indigo-400", activeBg: "bg-indigo-500/15", activeBorder: "border-indigo-400/80" },
                { id: "winds", label: "Winds", icon: Leaf, color: "text-amber-400", activeBg: "bg-amber-500/15", activeBorder: "border-amber-400/80" },
              ].map((p) => {
                const isActive = selectedParam === p.id;
                const Icon = p.icon;
                return (
                  <button
                    key={p.id}
                    onClick={() => setSelectedParam(p.id)}
                    className={`flex flex-col items-center justify-center gap-2 rounded-lg border p-3 transition-all ${
                      isActive ? `${p.activeBg} ${p.activeBorder} ${p.color} shadow-sm shadow-black/20` : `border-slate-700/50 bg-slate-800/30 text-slate-400 hover:bg-slate-700/50 hover:border-slate-600`
                    }`}
                  >
                    <Icon className={`h-5 w-5 ${isActive ? p.color : "text-slate-500"}`} />
                    <span className="text-xs font-medium tracking-wide">
                      {p.label}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>

          <section className={selectedParam !== 'temperature' ? 'opacity-40 pointer-events-none' : 'transition-opacity duration-300'}>
            <div className="mb-3 flex items-center justify-between"><label className="text-xs font-medium uppercase tracking-wider text-slate-400">Depth slice</label><span className="text-sm font-medium text-blue-300">{depths[depthIndex] ?? "—"} m</span></div>
            <p className="mb-3 text-[11px] leading-relaxed text-slate-400">This 2D map shows a horizontal slice of the 3D ocean volume at the selected depth.</p>
            <Slider.Root data-testid="depth-slider" className="relative flex h-5 w-full touch-none select-none items-center" value={[depthIndex]} max={Math.max(depths.length - 1, 0)} step={1} onValueChange={([next]) => setDepthIndex(next)}>
              <Slider.Track className="relative h-1.5 grow rounded-full bg-slate-700/50"><Slider.Range className="absolute h-full rounded-full bg-blue-500" /></Slider.Track>
              <Slider.Thumb className="block h-4 w-4 rounded-full border border-blue-200 bg-blue-500 shadow-md focus:outline-none focus:ring-2 focus:ring-blue-400/50 cursor-pointer" />
            </Slider.Root>
            <div className="mt-2 flex justify-between text-[11px] text-slate-500 font-medium"><span>0m</span><span>Thermocline</span><span>1000m</span></div>
            {selectedParam !== 'temperature' && <p className="mt-2 text-[11px] text-rose-400/80 italic font-medium">Depth selection only applies to the reconstructed temperature volume.</p>}
          </section>

          <section className="border-y border-slate-800 py-5">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Map content</p>
            <p className="mt-2 text-sm text-blue-200 font-medium">
              {selectedParam === "temperature" ? "AI Reconstructed Subsurface Temperature" : `Surface Input Observation (${selectedParam})`}
            </p>
            <p className="mt-1.5 text-xs text-slate-400 leading-relaxed">
              {selectedParam === "temperature" 
                ? "Showing 3D volumetric temperature reconstructed by the model from surface satellite observations."
                : "Showing raw satellite observation arrays used as input to the model."}
            </p>
          </section>

          <section>
            <label className="mb-3 flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-slate-400"><Search className="h-4 w-4" />Jump to coordinate</label>
            <form onSubmit={submit} className="grid grid-cols-2 gap-3">
              <input type="number" step="0.01" placeholder="Latitude" value={latInput} onChange={(event) => setLatInput(event.target.value)} className="min-w-0 rounded-md border border-slate-700 bg-slate-800/50 px-3 py-2 text-sm text-slate-100 outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition-all" />
              <input type="number" step="0.01" placeholder="Longitude" value={lonInput} onChange={(event) => setLonInput(event.target.value)} className="min-w-0 rounded-md border border-slate-700 bg-slate-800/50 px-3 py-2 text-sm text-slate-100 outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition-all" />
              <button type="submit" className="col-span-2 flex items-center justify-center gap-2 rounded-md bg-blue-600 hover:bg-blue-500 px-3 py-2 text-sm font-medium text-white transition-colors"><MapPin className="h-4 w-4" />Snap to 0.25° grid</button>
            </form>
          </section>
        </Tabs.Content>

        <Tabs.Content value="profile" className="flex flex-1 flex-col p-6">
          <p className="mb-6 text-sm text-slate-400 font-light leading-relaxed border-b border-slate-800 pb-4">
            The profile plots the vertical temperature distribution from the surface down to 1000m at a specific coordinate.
          </p>
          {!selectedPoint && <div className="flex flex-1 flex-col items-center justify-center text-center text-slate-500"><MapPin className="mb-4 h-10 w-10 opacity-50" /><p className="text-sm font-medium">Click an ocean grid cell on the map to inspect its reconstructed temperature profile.</p></div>}
          {selectedPoint && loadingProfile && <div className="flex flex-1 flex-col items-center justify-center text-blue-400"><Activity className="mb-4 h-8 w-8 animate-pulse" /><p className="text-sm font-medium">Loading real profile…</p></div>}
          {selectedPoint && profileError && <p className="rounded-md border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">{profileError}</p>}
          {selectedPoint && profile && !loadingProfile && <div className="flex flex-1 flex-col"><p className="text-sm font-medium text-blue-300">{selectedPoint.lat.toFixed(2)}°N · {selectedPoint.lon.toFixed(2)}°E</p><p className="mb-4 mt-1 text-xs font-medium uppercase tracking-wider text-slate-500">Reconstructed profile · °C</p><div className="min-h-[340px] flex-1 rounded-lg border border-slate-700 bg-slate-900/50 p-4"><ResponsiveContainer width="100%" height="100%"><LineChart data={profile} layout="vertical" margin={{ top: 10, right: 12, left: -10, bottom: 10 }}><CartesianGrid strokeDasharray="3 3" stroke="#334155" /><XAxis type="number" stroke="#94a3b8" tick={{ fontSize: 11 }} unit="°C" /><YAxis dataKey="depth" type="number" reversed stroke="#94a3b8" tick={{ fontSize: 11 }} unit="m" /><Tooltip contentStyle={{ backgroundColor: "#0f172a", border: "1px solid #334155", borderRadius: "6px", fontSize: "12px", color: "#f1f5f9" }} formatter={(value) => [`${Number(value).toFixed(2)} °C`, "Temperature"]} /><Line type="monotone" dataKey="temperature" stroke="#3b82f6" strokeWidth={2.5} dot={{ r: 3, fill: "#3b82f6", strokeWidth: 0 }} activeDot={{ r: 5 }} /></LineChart></ResponsiveContainer></div></div>}
        </Tabs.Content>
      </Tabs.Root>
    </aside>
  );
}
