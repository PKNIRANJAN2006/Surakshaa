import React from 'react';
import { ArrowRight, Calendar, ChevronRight } from 'lucide-react';
import RiskBadge from '../safety/RiskBadge.jsx';
import { formatDateTime, formatDistance, formatDuration } from '../../utils/formatters.js';

const STATUS_TONES = {
  Completed: 'text-emerald-700',
  Deviated: 'text-amber-700',
  'SOS Demo Tested': 'text-red-700',
  Cancelled: 'text-slate-600',
  'In Progress': 'text-sky-700',
};

export default function JourneyHistoryCard({ journey, onOpenDetails }) {
  const statusTone = STATUS_TONES[journey.status] || 'text-slate-700';

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-4 sm:p-5 transition-colors hover:border-slate-300">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span className="inline-flex items-center gap-1 font-mono-tabular">
              <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
              {formatDateTime(journey.dateTime)}
            </span>
            <span aria-hidden="true">·</span>
            <span className="font-medium text-slate-700">{journey.modeLabel}</span>
            <span aria-hidden="true">·</span>
            <span className={`font-semibold ${statusTone}`}>{journey.status}</span>
          </div>

          <h3 className="flex flex-wrap items-center gap-1.5 text-base font-bold text-slate-900">
            <span className="truncate">{journey.source}</span>
            <ArrowRight className="h-4 w-4 text-slate-400 shrink-0" aria-hidden="true" />
            <span className="truncate">{journey.destination}</span>
          </h3>
          <p className="text-xs text-slate-600">{journey.routeName}</p>
        </div>

        <div className="flex flex-wrap sm:flex-nowrap items-center gap-4 sm:gap-6 shrink-0 pt-2 sm:pt-0 border-t sm:border-t-0 border-slate-100">
          <div className="text-left sm:text-right">
            <p className="text-xs text-slate-500">Distance / Time</p>
            <p className="font-mono-tabular text-sm font-semibold text-slate-900">
              {formatDistance(journey.distanceKm)} · {formatDuration(journey.durationMin)}
            </p>
          </div>

          <div className="text-left sm:text-right">
            <p className="text-xs text-slate-500">Est. Safety</p>
            <div className="flex items-center gap-2">
              <span className="font-mono-tabular text-sm font-bold text-slate-900">
                {journey.estimatedSafetyScore ?? '—'}/100
              </span>
              <RiskBadge riskLevel={journey.riskLevel} compact />
            </div>
          </div>

          <button
            type="button"
            onClick={() => onOpenDetails(journey)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-100 transition-colors whitespace-nowrap shrink-0"
          >
            View Details
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </article>
  );
}
