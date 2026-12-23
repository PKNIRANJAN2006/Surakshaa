import React from 'react';
import { Footprints, Car, Bike, Bus, Gauge } from 'lucide-react';
import { TRANSPORT_MODES } from '../../data/sampleRoutes.js';

const MODE_ICONS = {
  walking: Footprints,
  cab: Car,
  scooter: Gauge,
  cycling: Bike,
  transit: Bus,
};

export default function TransportSelector({ value, onChange, compact = false }) {
  return (
    <div
      className={`grid gap-2 ${
        compact ? 'grid-cols-2 sm:grid-cols-5' : 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-2 xl:grid-cols-3'
      }`}
      role="radiogroup"
      aria-label="Transport mode"
    >
      {TRANSPORT_MODES.map((mode) => {
        const Icon = MODE_ICONS[mode.id] || Footprints;
        const selected = value === mode.id;
        return (
          <button
            key={mode.id}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(mode.id)}
            className={`flex items-center gap-2 rounded-lg border px-3 py-2.5 text-left transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-900 ${
              selected
                ? 'border-slate-900 bg-slate-900 text-white shadow-sm'
                : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50'
            }`}
          >
            <Icon className={`h-4 w-4 shrink-0 ${selected ? 'text-emerald-400' : 'text-slate-500'}`} />
            <span className="text-xs font-semibold whitespace-nowrap truncate">{mode.label}</span>
          </button>
        );
      })}
    </div>
  );
}
