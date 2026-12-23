import React, { useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, X, RotateCcw, MapPin } from 'lucide-react';
import MainLayout from '../layouts/MainLayout.jsx';
import JourneyHistoryCard from '../components/journey/JourneyHistoryCard.jsx';
import EmptyState from '../components/common/EmptyState.jsx';
import RiskBadge from '../components/safety/RiskBadge.jsx';
import SafetyDisclaimer from '../components/common/SafetyDisclaimer.jsx';
import { useApp } from '../context/AppContext.jsx';
import { TRANSPORT_MODES } from '../data/sampleRoutes.js';
import { formatDateTime, formatDistance, formatDuration } from '../utils/formatters.js';

const STATUS_OPTIONS = ['All', 'In Progress', 'Completed', 'Deviated', 'SOS Demo Tested', 'Cancelled'];

export default function JourneyHistory() {
  const navigate = useNavigate();
  const { journeys, performRouteSearch, showToast } = useApp();

  const [modeFilter, setModeFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('All');
  const [query, setQuery] = useState('');
  const [activeJourney, setActiveJourney] = useState(null);

  const filteredJourneys = useMemo(() => {
    return journeys.filter((j) => {
      const matchMode = modeFilter === 'all' || j.mode === modeFilter;
      const matchStatus = statusFilter === 'All' || j.status === statusFilter;
      const q = query.trim().toLowerCase();
      const matchQuery =
        !q ||
        (j.source || '').toLowerCase().includes(q) ||
        (j.destination || '').toLowerCase().includes(q) ||
        (j.routeName || '').toLowerCase().includes(q);
      return matchMode && matchStatus && matchQuery;
    });
  }, [journeys, modeFilter, statusFilter, query]);

  const handleResetFilters = () => {
    setModeFilter('all');
    setStatusFilter('All');
    setQuery('');
  };

  const handleReplan = async (journey) => {
    setActiveJourney(null);
    await performRouteSearch({
      source: journey.source,
      destination: journey.destination,
     mode: journey.mode || 'walking',
    });
    showToast({
      title: 'Corridor loaded in planner',
      message: `${journey.source} → ${journey.destination}`,
      variant: 'success',
    });
    navigate('/planner');
  };

  return (
    <MainLayout>
      <div className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div>
            <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
              Journey History
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Review past sample journeys and live demo drills across Bengaluru corridors.
            </p>
          </div>
          <span className="font-mono-tabular text-xs font-semibold text-slate-500">
            Showing {filteredJourneys.length} of {journeys.length} journeys
          </span>
        </div>

        {/* Filter Bar */}
        <section className="rounded-xl border border-slate-200 bg-white p-4 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
            <div className="md:col-span-5 relative">
              <Search
                className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2"
                aria-hidden="true"
              />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search origin, destination, or corridor..."
                aria-label="Search journey history"
                className="w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
              />
            </div>

            <div className="md:col-span-4">
              <select
                value={modeFilter}
                onChange={(e) => setModeFilter(e.target.value)}
                aria-label="Filter by transport mode"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
              >
                <option value="all">All Transport Modes</option>
                {TRANSPORT_MODES.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="md:col-span-3">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by journey status"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
              >
                {STATUS_OPTIONS.map((st) => (
                  <option key={st} value={st}>
                    {st === 'All' ? 'All Statuses' : st}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </section>

        {/* Journey List */}
        {filteredJourneys.length > 0 ? (
          <div className="space-y-3">
            {filteredJourneys.map((journey) => (
              <JourneyHistoryCard
                key={journey.id}
                journey={journey}
                onOpenDetails={setActiveJourney}
              />
            ))}
          </div>
        ) : (
          <EmptyState
            title="No matching journeys"
            description="No sample or session journeys match the selected transport mode, status, or search term."
            actionLabel="Reset Filters"
            onAction={handleResetFilters}
          />
        )}

        <SafetyDisclaimer compact />
      </div>

      {/* Journey Details Modal */}
      {activeJourney ? (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/60 backdrop-blur-[2px] p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="sr-jrn-detail-title"
        >
          <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white shadow-xl overflow-hidden">
            <div className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
              <div>
                <p className="text-xs font-medium text-slate-500">
                  {formatDateTime(activeJourney.dateTime)} · {activeJourney.modeLabel}
                </p>
                <h2 id="sr-jrn-detail-title" className="text-lg font-bold text-slate-900 mt-0.5">
                  {activeJourney.source} → {activeJourney.destination}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setActiveJourney(null)}
                aria-label="Close journey details"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="px-5 py-4 space-y-4">
              <div className="grid grid-cols-3 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs">
                <div>
                  <p className="text-slate-500">Distance</p>
                  <p className="font-mono-tabular text-sm font-bold text-slate-900 mt-0.5">
                    {formatDistance(activeJourney.distanceKm)}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Duration</p>
                  <p className="font-mono-tabular text-sm font-bold text-slate-900 mt-0.5">
                    {formatDuration(activeJourney.durationMin)}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Est. Safety</p>
                  <p className="font-mono-tabular text-sm font-bold text-emerald-700 mt-0.5">
                    {activeJourney.estimatedSafetyScore ?? '—'}/100
                  </p>
                </div>
              </div>

              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-600">
                  Corridor: <strong className="text-slate-900">{activeJourney.routeName}</strong>
                </span>
                <RiskBadge riskLevel={activeJourney.riskLevel} compact />
              </div>

              <div className="space-y-1.5">
                <p className="text-xs font-semibold text-slate-800">Journey Notes</p>
                <p className="text-sm text-slate-600 leading-relaxed">{activeJourney.notes}</p>
              </div>

              {activeJourney.highlights?.length ? (
                <div className="space-y-1.5">
                  <p className="text-xs font-semibold text-slate-800">Corridor Observations</p>
                  <ul className="space-y-1 text-xs text-slate-600">
                    {activeJourney.highlights.map((h, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <MapPin className="h-3.5 w-3.5 text-emerald-600 shrink-0 mt-0.5" />
                        <span>{h}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="text-xs text-slate-500">
                Trusted Contacts Notified:{' '}
                <strong className="text-slate-800">
                  {activeJourney.trustedNotified?.length
                    ? activeJourney.trustedNotified.join(', ')
                    : 'None'}
                </strong>
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 border-t border-slate-100 bg-slate-50 px-5 py-3.5">
              <button
                type="button"
                onClick={() => setActiveJourney(null)}
                className="px-4 py-2 text-xs font-semibold text-slate-700 border border-slate-200 bg-white rounded-lg hover:bg-slate-50"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => handleReplan(activeJourney)}
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Re-plan This Route
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </MainLayout>
  );
}
