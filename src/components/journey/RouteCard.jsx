import React from 'react';
import { Check, AlertCircle, Navigation, Eye } from 'lucide-react';
import SafetyScore from '../safety/SafetyScore.jsx';
import RiskBadge from '../safety/RiskBadge.jsx';
import { formatDistance, formatDuration } from '../../utils/formatters.js';

export default function RouteCard({
  route,
  isSelected,
  onPreview,
  onSelectAndMonitor,
}) {
  const isSafest = route.type === 'safest';

  return (
    <article
      className={`rounded-xl border p-5 transition-all duration-150 ${
        isSafest
          ? 'border-emerald-300 bg-emerald-50/35 shadow-sm'
          : isSelected
          ? 'border-slate-900 bg-white shadow-sm'
          : 'border-slate-200 bg-white'
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1 min-w-0">
          {isSafest ? (
            <p className="text-xs font-semibold text-emerald-700">
              #1 for safety · recommended{route.isFastest ? ' · also the fastest' : ''}
            </p>
          ) : (
            <p className="text-xs font-medium text-slate-500">
              {route.safetyRank ? `#${route.safetyRank} for safety · ` : ''}
              {route.type === 'fastest'
                ? 'Shortest travel time'
                : route.type === 'balanced'
                ? 'Best trade-off between time and safety'
                : 'Another road option'}
            </p>
          )}
          <h3 className="text-lg font-bold text-slate-900 leading-snug">{route.name}</h3>
        </div>
        <RiskBadge riskLevel={route.riskLevel} />
      </div>

      <div className="mt-4">
        <SafetyScore score={route.estimatedSafetyScore} size="lg" />
      </div>

      <div className="mt-4 grid grid-cols-3 gap-3 border-y border-slate-200/80 py-3">
        <div>
          <p className="text-xs text-slate-500">Distance</p>
          <p className="mt-0.5 font-mono-tabular text-sm font-semibold text-slate-900">
            {formatDistance(route.distanceKm)}
          </p>
        </div>
        <div>
          <p className="text-xs text-slate-500">Est. Duration</p>
          <p className="mt-0.5 font-mono-tabular text-sm font-semibold text-slate-900">
            {formatDuration(route.durationMin)}
          </p>
        </div>
        <div>
          <p className="text-xs text-slate-500">Vs. Fastest</p>
          <p
            className={`mt-0.5 font-mono-tabular text-sm font-semibold ${
              route.additionalMinutes > 0 ? 'text-slate-900' : 'text-slate-600'
            }`}
          >
            {route.additionalMinutes > 0 ? `+${route.additionalMinutes} min` : 'Baseline'}
          </p>
        </div>
      </div>

      {route.dimensions?.length ? (
        <div className="mt-4 space-y-1.5" aria-label="Safety breakdown">
          <p className="text-xs font-semibold text-slate-800">Safety breakdown (0 to 100 for each side)</p>
          {route.dimensions.map((d) => (
            <div key={d.key} className="text-xs" title={d.detail}>
              <div className="flex items-center justify-between gap-2 text-slate-600">
                <span className={d.label === route.weakestSide ? 'font-semibold text-slate-900' : ''}>
                  {d.label}
                  {d.label === route.weakestSide ? ' (weakest)' : ''}
                </span>
                <span className="font-mono-tabular font-semibold text-slate-900">{d.score}</span>
              </div>
              <div className="mt-0.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className={`h-full rounded-full ${d.score >= 75 ? 'bg-emerald-600' : d.score >= 55 ? 'bg-blue-600' : 'bg-amber-500'}`}
                  style={{ width: `${d.score}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      ) : null}

      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs text-slate-600">
        {[
          ['Arrives', route.arrivesAt],
          ['After dark', route.darkSharePct != null ? `${route.darkSharePct}% of trip` : null],
          ['Weather', route.weather ? `${route.weather.label}${route.weather.impactPoints ? ` (${route.weather.impactPoints})` : ''}` : null],
          ['Street lighting', route.lightingCoveragePct != null ? `${route.lightingCoveragePct}% lit` : null],
          ['Main roads', route.mainRoadPct != null ? `${route.mainRoadPct}%` : null],
          ['Paths / tracks', route.isolatedPct != null ? `${route.isolatedPct}%` : null],
          ['Help points', route.helpPointsNearby != null ? route.helpPointsNearby : null],
          ['User reports', route.reportCount != null ? route.reportCount : null],
          ['Weakest stretch', route.worstSegment ? `${route.worstSegment.score}/100` : null],
          ['Points lost / gained', route.scorePointsLost != null ? `${route.scorePointsLost} / +${route.scorePointsGained}` : null],
        ]
          .filter(([, value]) => value != null)
          .map(([label, value]) => (
            <div key={label} className="flex items-center justify-between gap-2">
              <dt>{label}</dt>
              <dd className="font-mono-tabular font-semibold text-slate-900 text-right">{value}</dd>
            </div>
          ))}
      </dl>

      {route.segments?.length ? (
        <details className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
          <summary className="cursor-pointer font-semibold text-slate-800">
            Segment by segment ({route.segments.length})
          </summary>
          <ul className="mt-2 space-y-2">
            {route.segments.map((seg) => (
              <li key={seg.name} className="text-slate-700">
                <div className="flex items-center justify-between gap-3">
                  <span className="font-medium text-slate-900">{seg.name}</span>
                  <span
                    className={`font-mono-tabular font-bold ${
                      seg.risk === 'Low' ? 'text-emerald-700' : seg.risk === 'Moderate' ? 'text-blue-700' : 'text-amber-800'
                    }`}
                  >
                    {seg.score != null ? `${seg.score}/100 · ` : ''}{seg.risk}
                  </span>
                </div>
                <p className="text-slate-500">Lighting: {seg.lighting}</p>
                {(seg.notes || []).map((n) => (
                  <p key={n} className="text-slate-600">{n}</p>
                ))}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[11px] text-slate-500">
            Segment scores are estimates from nearby mapped places. Colours on the map match these ratings.
          </p>
        </details>
      ) : null}

      {route.safetyFactors?.length ? (
        <details className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
          <summary className="cursor-pointer font-semibold text-slate-800">
            Why this score
            {route.scoreBasis === 'map-data' ? ' (map data)' : ' (estimate)'}
          </summary>
          <ul className="mt-2 space-y-1.5">
            {route.safetyFactors.map((f) => (
              <li key={f.label} className="flex items-start justify-between gap-3 text-slate-700">
                <span>
                  <span className="font-medium text-slate-900">{f.label}.</span> {f.detail}
                </span>
                <span
                  className={`font-mono-tabular font-bold shrink-0 ${
                    f.points < 0 ? 'text-amber-800' : f.points > 0 ? 'text-emerald-700' : 'text-slate-500'
                  }`}
                >
                  {f.points > 0 ? `+${f.points}` : f.points}
                </span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      <div className="mt-4 space-y-2">
        <p className="text-xs font-semibold text-slate-800">Key Factors (Estimate)</p>
        <ul className="space-y-1.5">
          {(route.advantages || []).map((adv, idx) => (
            <li key={idx} className="flex items-start gap-2 text-xs text-slate-700 leading-relaxed">
              <Check className="h-3.5 w-3.5 text-emerald-600 shrink-0 mt-0.5" aria-hidden="true" />
              <span>{adv}</span>
            </li>
          ))}
          {(route.cautionNotes || []).map((note, idx) => (
            <li key={`c-${idx}`} className="flex items-start gap-2 text-xs text-slate-600 leading-relaxed">
              <AlertCircle className="h-3.5 w-3.5 text-amber-600 shrink-0 mt-0.5" aria-hidden="true" />
              <span>{note}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-2.5">
        <button
          type="button"
          onClick={() => onSelectAndMonitor(route)}
          className={`flex-1 inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-xs sm:text-sm font-semibold transition-colors whitespace-nowrap shrink-0 ${
            isSafest
              ? 'bg-emerald-600 text-white hover:bg-emerald-700'
              : 'bg-slate-900 text-white hover:bg-slate-800'
          }`}
        >
          <Navigation className="h-4 w-4" />
          Select & Monitor Journey
        </button>

        {onPreview ? (
          <button
            type="button"
            onClick={() => onPreview(route)}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg border px-3.5 py-2.5 text-xs font-semibold transition-colors whitespace-nowrap shrink-0 ${
              isSelected
                ? 'border-slate-900 bg-slate-100 text-slate-900'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            <Eye className="h-3.5 w-3.5" />
            {isSelected ? 'Shown on Map' : 'Preview on Map'}
          </button>
        ) : null}
      </div>
    </article>
  );
}