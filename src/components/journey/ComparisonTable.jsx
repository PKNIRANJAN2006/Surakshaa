import React from 'react';
import { formatDistance, formatDuration } from '../../utils/formatters.js';

// Each row: how to read the value, and whether a higher or lower number is better.
const DIMENSIONS = [
  ['roads', 'Road type'],
  ['lighting', 'Daylight and lighting'],
  ['weather', 'Weather'],
  ['people', 'People and help nearby'],
  ['shelter', 'Shelter from weather'],
  ['surroundings', 'Surroundings'],
  ['signal', 'Mobile signal (estimate)'],
].map(([key, label]) => ({
  label: `${label} (0 to 100)`,
  get: (r) => r.dimensions?.find((d) => d.key === key)?.score ?? null,
  best: 'max',
  show: (v) => v,
}));

const ROWS = [
  { label: 'Safety score (out of 100)', get: (r) => r.estimatedSafetyScore, best: 'max', show: (v) => v },
  { label: 'Safety rank', get: (r) => r.safetyRank, best: 'min', show: (v) => `#${v}` },
  { label: 'Risk level', get: (r) => r.riskLevel, show: (v) => v },
  { label: 'Weakest side', get: (r) => r.weakestSide, show: (v) => v },
  ...DIMENSIONS,
  { label: 'Travel time', get: (r) => r.durationMin, best: 'min', show: formatDuration },
  { label: 'Distance', get: (r) => r.distanceKm, best: 'min', show: formatDistance },
  { label: 'Arrives at', get: (r) => r.arrivesAt, show: (v) => v },
  { label: 'Extra time vs fastest', get: (r) => r.additionalMinutes, best: 'min', show: (v) => (v ? `+${v} min` : 'None') },
  { label: 'Part of trip after dark', get: (r) => r.darkSharePct, best: 'min', show: (v) => `${v}%` },
  { label: 'Weather effect on score', get: (r) => (r.weather ? r.weather.impactPoints : null), best: 'max', show: (v) => (v ? v : 'None') },
  { label: 'Weather forecast', get: (r) => r.weather?.label, show: (v) => v },
  { label: 'Street lighting (mapped)', get: (r) => r.lightingCoveragePct, best: 'max', show: (v) => `${v}%` },
  { label: 'On main roads and streets', get: (r) => r.mainRoadPct, best: 'max', show: (v) => `${v}%` },
  { label: 'On paths or tracks', get: (r) => r.isolatedPct, best: 'min', show: (v) => `${v}%` },
  { label: 'Open 24/7 places on route', get: (r) => r.open24Count, best: 'max', show: (v) => v },
  { label: 'Help points near route', get: (r) => r.helpPointsNearby, best: 'max', show: (v) => v },
  { label: 'Unpaved surface', get: (r) => r.unpavedPct, best: 'min', show: (v) => `${v}%` },
  { label: 'Places mapped near route', get: (r) => r.mappedPlaces, show: (v) => v },
  { label: 'Different roads from fastest', get: (r) => r.differsFromFastestPct, show: (v) => (v ? `${v}%` : 'Same') },
  { label: 'Recent user reports', get: (r) => r.reportCount, best: 'min', show: (v) => v },
  { label: 'Weakest stretch score', get: (r) => r.worstSegment?.score, best: 'max', show: (v) => v },
  { label: 'Points lost (darkness, weather, risks)', get: (r) => r.scorePointsLost, best: 'max', show: (v) => v },
  { label: 'Points gained (lighting, help nearby)', get: (r) => r.scorePointsGained, best: 'max', show: (v) => `+${v}` },
];

export default function ComparisonTable({ routes, activeId, onPick }) {
  if (!routes || routes.length < 2) return null;

  return (
    <section aria-label="Compare routes at a glance" className="rounded-xl border border-slate-200 bg-white">
      <div className="px-5 pt-5">
        <h2 className="text-base font-bold text-slate-900">Compare at a glance</h2>
        <p className="mt-1 text-xs text-slate-600">
          The best value in each row is highlighted. Blank rows are hidden when the data is not available for this trip.
        </p>
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[34rem] text-left text-xs">
          <thead>
            <tr className="border-y border-slate-200 bg-slate-50">
              <th scope="col" className="px-5 py-2.5 font-semibold text-slate-600">Measure</th>
              {routes.map((r) => (
                <th key={r.id} scope="col" className="px-3 py-2.5 font-semibold text-slate-900">
                  <button
                    type="button"
                    onClick={() => onPick?.(r)}
                    className={`text-left underline-offset-2 hover:underline ${r.id === activeId ? 'text-emerald-700' : ''}`}
                  >
                    {r.name}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => {
              const values = routes.map((r) => row.get(r));
              if (values.every((v) => v == null)) return null;
              const numeric = values.filter((v) => typeof v === 'number');
              const target = row.best && numeric.length > 1
                ? (row.best === 'max' ? Math.max(...numeric) : Math.min(...numeric))
                : null;
              const allSame = numeric.length > 0 && numeric.every((v) => v === numeric[0]);
              return (
                <tr key={row.label} className="border-b border-slate-100 last:border-0">
                  <th scope="row" className="px-5 py-2 font-medium text-slate-700">{row.label}</th>
                  {values.map((v, i) => {
                    const isBest = target !== null && !allSame && v === target;
                    return (
                      <td
                        key={routes[i].id}
                        className={`px-3 py-2 font-mono-tabular ${isBest ? 'bg-emerald-50 font-bold text-emerald-800' : 'text-slate-800'}`}
                      >
                        {v == null ? '—' : row.show(v)}
                        {isBest ? <span className="sr-only"> (best)</span> : null}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}