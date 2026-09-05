import React, { useState } from 'react';
import * as Tabs from '@radix-ui/react-tabs';
import * as Slider from '@radix-ui/react-slider';
import { Search, MapPin, Layers, Droplets, Wind, Navigation } from 'lucide-react';

const VARIABLES = [
  { key: 'sst', label: 'Temperature', icon: <Droplets className="w-4 h-4" />, min: 15, max: 32 },
  { key: 'sss', label: 'Salinity', icon: <Droplets className="w-4 h-4 text-cyan-400" />, synthetic: true },
  { key: 'ssh', label: 'SSH Anomaly', icon: <Layers className="w-4 h-4 text-purple-400" />, synthetic: true },
  { key: 'ucur', label: 'Currents', icon: <Navigation className="w-4 h-4 text-emerald-400" />, synthetic: true },
  { key: 'uwind', label: 'Winds', icon: <Wind className="w-4 h-4 text-gray-400" />, synthetic: true },
];

const DEPTH_LEVELS = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000];

export default function MapSidebar({
  currentDate,
  setCurrentDate,
  variable,
  setVariable,
  depthIndex,
  setDepthIndex,
  onLocationSubmit
}) {
  const [latInput, setLatInput] = useState('');
  const [lonInput, setLonInput] = useState('');

  const handleLocationSubmit = (e) => {
    e.preventDefault();
    const lat = parseFloat(latInput);
    const lon = parseFloat(lonInput);
    if (!isNaN(lat) && !isNaN(lon)) {
      onLocationSubmit(lat, lon);
    }
  };

  return (
    <div className="w-80 bg-black/80 backdrop-blur-xl border-r border-white/10 h-full text-white flex flex-col shadow-2xl relative z-10 overflow-y-auto">
      <div className="p-6 pb-2 border-b border-white/5">
        <h1 className="text-2xl font-bold bg-gradient-to-r from-blue-400 to-cyan-300 bg-clip-text text-transparent">NIO Explorer</h1>
        <p className="text-sm text-gray-400 mt-1">North Indian Ocean Subsurface</p>
      </div>

      <Tabs.Root defaultValue="explorer" className="flex-1 flex flex-col">
        <Tabs.List className="flex border-b border-white/10 px-4">
          <Tabs.Trigger
            value="explorer"
            className="px-4 py-3 text-sm font-medium text-gray-400 hover:text-white data-[state=active]:text-cyan-400 data-[state=active]:border-b-2 data-[state=active]:border-cyan-400 transition-colors"
          >
            Explorer
          </Tabs.Trigger>
          <Tabs.Trigger
            value="validate"
            className="px-4 py-3 text-sm font-medium text-gray-400 hover:text-white data-[state=active]:text-purple-400 data-[state=active]:border-b-2 data-[state=active]:border-purple-400 transition-colors"
          >
            Model vs Obs
          </Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="explorer" className="p-6 flex flex-col gap-8">
          
          {/* Date Picker */}
          <div className="space-y-3">
            <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Date</label>
            <input 
              type="date" 
              value={currentDate}
              onChange={(e) => setCurrentDate(e.target.value)}
              className="w-full bg-white/5 border border-white/10 rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500 transition-all"
            />
          </div>

          {/* Variables */}
          <div className="space-y-3">
            <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Parameter</label>
            <div className="grid grid-cols-1 gap-2">
              {VARIABLES.map(v => (
                <button
                  key={v.key}
                  onClick={() => setVariable(v.key)}
                  className={`flex items-center justify-between px-4 py-3 rounded-xl border transition-all ${
                    variable === v.key 
                      ? 'bg-cyan-500/10 border-cyan-500/50 shadow-[0_0_15px_rgba(6,182,212,0.15)]' 
                      : 'bg-white/5 border-transparent hover:bg-white/10'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    {v.icon}
                    <span className="text-sm font-medium">{v.label}</span>
                  </div>
                  {v.synthetic && (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30">
                      SIMULATED
                    </span>
                  )}
                </button>
              ))}
            </div>
          </div>

          {/* Depth Slider */}
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Depth Slice</label>
              <span className="text-sm font-mono text-cyan-400">{DEPTH_LEVELS[depthIndex]}m</span>
            </div>
            
            <Slider.Root
              className="relative flex items-center select-none touch-none w-full h-5"
              value={[depthIndex]}
              max={DEPTH_LEVELS.length - 1}
              step={1}
              onValueChange={(val) => setDepthIndex(val[0])}
            >
              <Slider.Track className="bg-white/10 relative grow rounded-full h-[3px]">
                <Slider.Range className="absolute bg-gradient-to-r from-blue-500 to-cyan-400 rounded-full h-full" />
              </Slider.Track>
              <Slider.Thumb className="block w-4 h-4 bg-white shadow-[0_0_10px_rgba(0,0,0,0.5)] rounded-[10px] hover:bg-cyan-50 focus:outline-none focus:ring-2 focus:ring-cyan-400 cursor-grab active:cursor-grabbing" />
            </Slider.Root>
            <div className="flex justify-between text-[10px] text-gray-500">
              <span>Surface (0m)</span>
              <span>Deep (1000m)</span>
            </div>
          </div>

          {/* Location Jump */}
          <div className="space-y-3 pt-4 border-t border-white/10">
            <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider flex items-center gap-2">
              <Search className="w-3 h-3" /> Jump to Coordinate
            </label>
            <form onSubmit={handleLocationSubmit} className="flex gap-2">
              <input
                type="number" step="any" placeholder="Lat"
                value={latInput} onChange={e => setLatInput(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              />
              <input
                type="number" step="any" placeholder="Lon"
                value={lonInput} onChange={e => setLonInput(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              />
              <button type="submit" className="bg-white/10 hover:bg-cyan-500/20 text-white rounded-lg px-3 py-2 transition-colors">
                <MapPin className="w-4 h-4" />
              </button>
            </form>
          </div>

        </Tabs.Content>
        
        <Tabs.Content value="validate" className="p-6">
          <div className="p-4 bg-purple-500/10 border border-purple-500/20 rounded-xl mb-4">
            <h3 className="text-sm font-semibold text-purple-300 mb-2">Validation Mode</h3>
            <p className="text-xs text-gray-400 leading-relaxed">
              Compare AI model reconstructions against Argo Climatology and GLORYS reanalysis truth data.
              Click any point on the map to view the depth-temperature profile comparison.
            </p>
          </div>
        </Tabs.Content>

      </Tabs.Root>
    </div>
  );
}
