import React, { useState, useEffect } from 'react';
import * as Tabs from '@radix-ui/react-tabs';
import * as Slider from '@radix-ui/react-slider';
import { Search, MapPin, Layers, Droplets, Wind, Navigation, Activity } from 'lucide-react';
import { fetchValidate } from '../lib/dummyApi';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip, Legend, ResponsiveContainer } from 'recharts';

const VARIABLES = [
  { key: 'sst', label: 'Temperature', icon: <Droplets className="w-4 h-4" /> },
  { key: 'sss', label: 'Salinity', icon: <Droplets className="w-4 h-4 text-cyan-400" /> },
  { key: 'ssh', label: 'SSH Anomaly', icon: <Layers className="w-4 h-4 text-purple-400" /> },
  { key: 'ucur', label: 'Currents (U)', icon: <Navigation className="w-4 h-4 text-emerald-400" /> },
  { key: 'uwind', label: 'Winds (U)', icon: <Wind className="w-4 h-4 text-gray-400" /> },
];

const DEPTH_LEVELS = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000];

export default function MapSidebar({
  currentDate,
  setCurrentDate,
  variable,
  setVariable,
  depthIndex,
  setDepthIndex,
  onLocationSubmit,
  selectedPoint
}) {
  const [latInput, setLatInput] = useState('');
  const [lonInput, setLonInput] = useState('');
  const [valData, setValData] = useState(null);
  const [loadingVal, setLoadingVal] = useState(false);

  useEffect(() => {
    if (selectedPoint) {
      setLatInput(selectedPoint.lat.toString());
      setLonInput(selectedPoint.lon.toString());
      
      const loadVal = async () => {
        setLoadingVal(true);
        try {
          const res = await fetchValidate({ lat: selectedPoint.lat, lon: selectedPoint.lon, date: selectedPoint.date });
          const chartData = res.depths.map((d, i) => ({
            depth: d,
            model: res.model[i],
            truth: res.truth[i]
          }));
          setValData(chartData);
        } catch (err) {
          console.error(err);
        } finally {
          setLoadingVal(false);
        }
      };
      loadVal();
    }
  }, [selectedPoint]);

  const handleLocationSubmit = (e) => {
    e.preventDefault();
    const lat = parseFloat(latInput);
    const lon = parseFloat(lonInput);
    if (!isNaN(lat) && !isNaN(lon)) {
      onLocationSubmit(lat, lon);
    }
  };

  // Determine global min/max for colorbar based on variable
  let varMin = 15, varMax = 32, unit = '°C';
  if (variable === 'sst') { varMin = 4; varMax = 32; unit = '°C'; }
  else if (variable === 'sss') { varMin = 34; varMax = 36; unit = 'PSU'; }
  else if (variable === 'ssh') { varMin = -0.5; varMax = 0.5; unit = 'm'; }
  else if (variable === 'ucur' || variable === 'vcur') { varMin = -1.5; varMax = 1.5; unit = 'm/s'; }
  else if (variable === 'uwind' || variable === 'vwind') { varMin = -10; varMax = 10; unit = 'm/s'; }

  return (
    <div className="w-80 bg-black/80 backdrop-blur-xl border-r border-white/10 h-full text-white flex flex-col shadow-2xl relative z-10 overflow-y-auto">
      <div className="p-6 pb-2 border-b border-white/5">
        <h1 className="text-2xl font-bold bg-gradient-to-r from-blue-400 to-cyan-300 bg-clip-text text-transparent">NIO Explorer</h1>
        <p className="text-sm text-gray-400 mt-1">North Indian Ocean Subsurface</p>
      </div>

      <Tabs.Root defaultValue="explorer" className="flex-1 flex flex-col">
        <Tabs.List className="flex border-b border-white/10 px-4">
          <Tabs.Trigger value="explorer" className="px-4 py-3 text-sm font-medium text-gray-400 hover:text-white data-[state=active]:text-cyan-400 data-[state=active]:border-b-2 data-[state=active]:border-cyan-400 transition-colors">
            Explorer
          </Tabs.Trigger>
          <Tabs.Trigger value="validate" className="px-4 py-3 text-sm font-medium text-gray-400 hover:text-white data-[state=active]:text-purple-400 data-[state=active]:border-b-2 data-[state=active]:border-purple-400 transition-colors">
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

          {/* Colorbar Legend */}
          <div className="space-y-2 mt-2">
            <div className="flex items-center justify-between text-xs text-gray-400">
              <span>{varMin} {unit}</span>
              <span>Legend</span>
              <span>{varMax} {unit}</span>
            </div>
            {/* Scientific Jet/Turbo colormap gradient representation */}
            <div className="w-full h-3 rounded-full bg-gradient-to-r from-blue-600 via-cyan-400 to-red-600 shadow-inner"></div>
          </div>

          {/* Location Jump */}
          <div className="space-y-3 pt-4 border-t border-white/10">
            <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider flex items-center gap-2">
              <Search className="w-3 h-3" /> Jump to Coordinate
            </label>
            <form onSubmit={handleLocationSubmit} className="flex gap-2">
              <input
                type="number" step="any" placeholder="Lat (5-30)"
                value={latInput} onChange={e => setLatInput(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              />
              <input
                type="number" step="any" placeholder="Lon (45-105)"
                value={lonInput} onChange={e => setLonInput(e.target.value)}
                className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              />
              <button type="submit" className="bg-white/10 hover:bg-cyan-500/20 text-white rounded-lg px-3 py-2 transition-colors">
                <MapPin className="w-4 h-4" />
              </button>
            </form>
          </div>

        </Tabs.Content>
        
        <Tabs.Content value="validate" className="p-6 flex flex-col flex-1 h-full">
          <div className="p-4 bg-purple-500/10 border border-purple-500/20 rounded-xl mb-4">
            <h3 className="text-sm font-semibold text-purple-300 mb-2">Validation Mode</h3>
            <p className="text-xs text-gray-400 leading-relaxed">
              Compare AI model reconstructions against observation truth data. Click any point on the map to view the depth profile.
            </p>
          </div>

          {!selectedPoint ? (
            <div className="flex-1 flex flex-col items-center justify-center text-gray-500 text-sm">
              <MapPin className="w-8 h-8 mb-2 opacity-50" />
              <p>Click a point on the map</p>
            </div>
          ) : loadingVal ? (
            <div className="flex-1 flex flex-col items-center justify-center text-cyan-400 text-sm">
              <Activity className="w-6 h-6 mb-2 animate-pulse" />
              <p>Loading profile...</p>
            </div>
          ) : valData ? (
            <div className="flex-1 min-h-[300px] bg-black/40 rounded-xl p-2 border border-white/5">
              <h4 className="text-xs text-center text-gray-400 mb-2">
                Temperature Profile ({selectedPoint.lat}°N, {selectedPoint.lon}°E)
              </h4>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={valData} layout="vertical" margin={{ top: 5, right: 10, left: -20, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
                  <XAxis type="number" stroke="#888" tick={{ fontSize: 10 }} domain={['dataMin - 1', 'dataMax + 1']} />
                  <YAxis dataKey="depth" reversed type="number" stroke="#888" tick={{ fontSize: 10 }} />
                  <RechartsTooltip 
                    contentStyle={{ backgroundColor: '#000000dd', border: '1px solid #333', borderRadius: '8px', fontSize: '12px' }}
                  />
                  <Legend wrapperStyle={{ fontSize: '10px' }} />
                  <Line type="monotone" dataKey="model" stroke="#06b6d4" strokeWidth={2} dot={{ r: 2 }} name="AI Model" />
                  <Line type="monotone" dataKey="truth" stroke="#a855f7" strokeWidth={2} dot={{ r: 2 }} name="Observation" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : null}
        </Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
