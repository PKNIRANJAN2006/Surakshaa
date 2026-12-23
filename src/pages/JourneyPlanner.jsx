import React, { useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowRight, ShieldCheck, Building2 } from 'lucide-react';
import MainLayout from '../layouts/MainLayout.jsx';
import JourneyForm from '../components/journey/JourneyForm.jsx';
import MapView from '../components/map/MapView.jsx';
import LoadingSpinner from '../components/common/LoadingSpinner.jsx';
import SafetyDisclaimer from '../components/common/SafetyDisclaimer.jsx';
import RiskBadge from '../components/safety/RiskBadge.jsx';
import DemoRouteBanner from '../components/common/DemoRouteBanner.jsx';
import { useApp } from '../context/AppContext.jsx';
import { formatDistance, formatDuration } from '../utils/formatters.js';

export default function JourneyPlanner() {
  const navigate = useNavigate();
  const [urlParams] = useSearchParams();
  const {
    searchParams,
    searchResult,
    selectedRouteId,
    selectRoute,
    performRouteSearch,
    isSearching,
    showToast,
  } = useApp();

  const modeFromQuery = urlParams.get('mode');

  useEffect(() => {
    if (
      modeFromQuery &&
      modeFromQuery !== searchParams.mode &&
      searchParams.source &&
      searchParams.destination
    ) {
      performRouteSearch({ ...searchParams, mode: modeFromQuery }).catch(() => {});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modeFromQuery]);

  const handleSearch = async (params) => {
    let res;
    try {
      res = await performRouteSearch(params);
    } catch (error) {
      showToast({
        title: 'Could not find routes',
        message: error?.message || 'The route search failed. Please try again.',
        variant: 'error',
        duration: 8000,
      });
      return;
    }
    showToast({
      title: res.isDemo ? 'Sample routes shown' : 'Routes evaluated',
      message: `Found ${res.routes.length} alternatives from ${res.source.label} to ${res.destination.label}.`,
      variant: 'success',
    });
  };

  const handleUseCurrentLocation = (info) => {
    if (info?.demo) {
      showToast({
        title: 'Demo location applied',
        message: `Using sample Bengaluru coordinates for ${info.name}.`,
        variant: 'info',
      });
      return;
    }
    const meters = Number(info?.accuracyMeters);
    showToast({
      title: 'Location found',
      message: Number.isFinite(meters)
        ? `Starting from your position (accurate to about ${Math.round(meters)} m).`
        : 'Starting from your current position.',
      variant: 'success',
    });
  };

  const activeRoute =
    searchResult?.routes?.find((r) => r.id === selectedRouteId) || searchResult?.routes?.[0];
  const facilities = activeRoute?.safetyFacilities || [];

  return (
    <MainLayout>
      <div className="space-y-6">
        <DemoRouteBanner searchResult={searchResult} />
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div>
            <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
              Journey Planner
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Compare safety-prioritized routes and nearby support facilities between any two places.
            </p>
          </div>
          <button
            type="button"
            onClick={() => navigate('/routes')}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 transition-colors whitespace-nowrap shrink-0"
          >
            Compare All {searchResult?.routes?.length || 0} Routes
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Panel: Form & Quick Route Snapshot */}
          <div className="lg:col-span-5 space-y-5">
            <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <JourneyForm
                initialValues={{
                  ...searchParams,
                  mode: modeFromQuery || searchParams.mode,
                }}
                onSearch={handleSearch}
                isSearching={isSearching}
                onUseCurrentLocation={handleUseCurrentLocation}
              />
            </section>

            {isSearching ? (
              <div className="rounded-xl border border-slate-200 bg-white">
                <LoadingSpinner label="Scoring lighting, transit access, and corridor routes..." />
              </div>
            ) : activeRoute ? (
              <section className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-5 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold text-emerald-800">
                      Highlighted Map Route
                    </p>
                    <h2 className="text-base font-bold text-slate-900 mt-0.5">
                      {activeRoute.name}
                    </h2>
                  </div>
                  <RiskBadge riskLevel={activeRoute.riskLevel} compact />
                </div>

                <div className="grid grid-cols-3 gap-3 pt-1 text-xs">
                  <div>
                    <p className="text-slate-500">Est. Score</p>
                    <p className="font-mono-tabular text-base font-bold text-emerald-700">
                      {activeRoute.estimatedSafetyScore}/100
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">Distance</p>
                    <p className="font-mono-tabular text-base font-bold text-slate-900">
                      {formatDistance(activeRoute.distanceKm)}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">Duration</p>
                    <p className="font-mono-tabular text-base font-bold text-slate-900">
                      {formatDuration(activeRoute.durationMin)}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => navigate('/routes')}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800 transition-colors whitespace-nowrap"
                  >
                    Compare Alternatives
                  </button>
                  <button
                    type="button"
                    onClick={() => navigate('/live')}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap"
                  >
                    Start Live Monitor
                  </button>
                </div>
              </section>
            ) : null}
          </div>

          {/* Right Panel: Interactive Leaflet Map + Nearby Facilities */}
          <div className="lg:col-span-7 space-y-5">
            <MapView
              source={searchResult?.source}
              destination={searchResult?.destination}
              routes={searchResult?.routes || []}
              selectedRouteId={selectedRouteId}
              onSelectRoute={(id) => selectRoute(id)}
              facilities={facilities}
              heightClass="h-[440px] lg:h-[580px]"
            />

            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <Building2 className="h-4 w-4 text-slate-600" aria-hidden="true" />
                  Nearby Safety & Transit Facilities Along The Route (from OpenStreetMap)
                </h2>
                <span className="text-xs text-slate-500 font-mono-tabular">
                  {facilities.length} mapped
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {facilities.slice(0, 6).map((fac) => (
                  <div
                    key={fac.id}
                    className="rounded-lg border border-slate-200 bg-slate-50/60 px-3.5 py-2.5 flex items-start justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-bold text-slate-900 truncate">{fac.name}</p>
                      <p className="text-[11px] text-slate-500">
                        {fac.typeLabel} · {fac.hours}
                      </p>
                    </div>
                    <span className="text-[11px] font-mono-tabular font-medium text-emerald-700 shrink-0">
                      {fac.distanceKm < 1 ? `${Math.round(fac.distanceKm * 1000)} m` : `${fac.distanceKm} km`}
                    </span>
                  </div>
                ))}
              </div>
            </section>

            <SafetyDisclaimer compact />
          </div>
        </div>
      </div>
    </MainLayout>
  );
}