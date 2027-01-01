import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldCheck, ArrowLeft, Clock, Lightbulb } from 'lucide-react';
import MainLayout from '../layouts/MainLayout.jsx';
import RouteCard from '../components/journey/RouteCard.jsx';
import ComparisonTable from '../components/journey/ComparisonTable.jsx';
import MapView from '../components/map/MapView.jsx';
import SafetyDisclaimer from '../components/common/SafetyDisclaimer.jsx';
import DemoRouteBanner from '../components/common/DemoRouteBanner.jsx';
import { useApp } from '../context/AppContext.jsx';

export default function RouteComparison() {
  const navigate = useNavigate();
  const {
    searchResult,
    selectedRouteId,
    selectRoute,
    startLiveJourney,
    showToast,
  } = useApp();

  const routes = searchResult?.routes || [];
  const safestRoute = routes.find((r) => r.type === 'safest') || routes[0];
  const fastestRoute = routes.find((r) => r.isFastest) || routes.find((r) => r.type === 'fastest') || routes[routes.length - 1];
  const activeRoute = routes.find((r) => r.id === selectedRouteId) || safestRoute;

  const handleSelectAndMonitor = async (route) => {
    const started = await startLiveJourney(route);
    if (started) navigate('/live');
  };

  const handlePreview = (route) => {
    selectRoute(route.id);
    showToast({
      title: 'Map preview updated',
      message: `Showing ${route.name} on the comparison map.`,
      variant: 'info',
      duration: 2500,
    });
  };

  if (routes.length === 0) {
    return (
      <MainLayout>
        <div className="mx-auto max-w-xl space-y-4 rounded-xl border border-slate-200 bg-white p-6 text-center">
          <h1 className="font-display text-xl font-bold text-slate-900">No routes to compare</h1>
          <p className="text-sm text-slate-600">
            Plan a new journey to see route options. Routes from a finished journey are cleared.
          </p>
          <button
            type="button"
            onClick={() => navigate('/planner')}
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
          >
            Plan a journey
          </button>
        </div>
      </MainLayout>
    );
  }

  return (
    <MainLayout>
      <div className="space-y-6">
        <DemoRouteBanner searchResult={searchResult} />
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <button
              type="button"
              onClick={() => navigate('/planner')}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 mb-2"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Journey Planner
            </button>
            <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
              Compare Route Alternatives
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              {searchResult?.source?.label} → {searchResult?.destination?.label} ·{' '}
              <span className="font-semibold text-slate-800">{searchResult?.modeLabel}</span>
            </p>
          </div>
        </div>

        {searchResult?.source?.matched || searchResult?.destination?.matched ? (
          <p className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            <span className="font-semibold">Check the pins.</span> You typed{' '}
            {[searchResult.source?.matched ? 'the start' : null, searchResult.destination?.matched ? 'the destination' : null]
              .filter(Boolean)
              .join(' and ')}{' '}
            without picking a suggestion, so we used the best match:{' '}
            {searchResult.source?.matched ? <>start = <b>{searchResult.source.area}</b>. </> : null}
            {searchResult.destination?.matched ? <>destination = <b>{searchResult.destination.area}</b>. </> : null}
            If that is not the place you meant, go back and pick the exact place from the list.
          </p>
        ) : null}

        {/* Why Safer Route Is Recommended */}
        {safestRoute && fastestRoute ? (
          <section className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-5 sm:p-6">
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
              <div className="space-y-2 max-w-3xl">
                <div className="inline-flex items-center gap-2 text-xs font-bold text-emerald-800">
                  <ShieldCheck className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                  <span>Why the Safety-Prioritized Route Is Recommended</span>
                </div>
                <p className="text-sm text-slate-800 leading-relaxed">
                  {safestRoute.recommendationReason ||
                    (safestRoute.scoreBasis === 'heuristic'
                      ? 'This route scores best on our estimate, which looks at road types and time of day. It is not based on real lighting or crime data, so use your own judgement.'
                      : 'Highest estimated safety score of the options shown.')}
                </p>
                <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-1 text-xs text-slate-700">
                  {safestRoute.lightingCoveragePct != null ? (
                  <span className="inline-flex items-center gap-1.5">
                    <Lightbulb className="h-3.5 w-3.5 text-emerald-700" />
                    Lighting: <strong className="font-mono-tabular">{safestRoute.lightingCoveragePct}%</strong> vs{' '}
                    <span className="font-mono-tabular">{fastestRoute.lightingCoveragePct}%</span> on fastest
                  </span>
                  ) : null}
                  <span className="inline-flex items-center gap-1.5">
                    <Clock className="h-3.5 w-3.5 text-slate-600" />
                    Trade-off: <strong className="font-mono-tabular">+{safestRoute.additionalMinutes} min</strong> for{' '}
                    <strong className="font-mono-tabular text-emerald-700">
                      +{safestRoute.estimatedSafetyScore - fastestRoute.estimatedSafetyScore}
                    </strong>{' '}
                    estimated safety points
                  </span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => handleSelectAndMonitor(safestRoute)}
                className="px-5 py-3 text-sm font-semibold text-white bg-emerald-600 rounded-lg hover:bg-emerald-700 transition-colors whitespace-nowrap shrink-0"
              >
                Use Recommended Route
              </button>
            </div>
          </section>
        ) : null}

        {/* Interactive Map Preview */}
        <MapView
          source={searchResult?.source}
          destination={searchResult?.destination}
          routes={routes}
          selectedRouteId={activeRoute?.id}
          onSelectRoute={(id) => selectRoute(id)}
          facilities={activeRoute?.safetyFacilities || []}
          heightClass="h-[320px] sm:h-[360px]"
          showFacilityFilters={true}
        />

        {routes.length > 1 && routes.every((r) => r.scoreBasis === 'heuristic') ? (
          <p className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            Live map data (lights, shops, stations, 24/7 places) could not be loaded for this trip, so these scores use road
            types and time only. Routes on similar roads will then score alike. Try again in a minute.
          </p>
        ) : routes.length > 1 &&
          Math.max(...routes.map((r) => r.estimatedSafetyScore)) - Math.min(...routes.map((r) => r.estimatedSafetyScore)) <= 2 ? (
          <p className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700">
            These routes score almost the same because they run along similar roads with similar places around them. Use the
            table below to compare time, daylight, weather and nearby open places.
          </p>
        ) : null}

        <ComparisonTable routes={routes} activeId={activeRoute?.id} onPick={handlePreview} />

        {/* Route Comparison Cards */}
        <section aria-label="Route alternatives">
          <div className="grid grid-cols-1 lg:grid-cols-2 2xl:grid-cols-3 gap-5 items-stretch">
            {routes.map((route) => (
              <RouteCard
                key={route.id}
                route={route}
                isSelected={route.id === activeRoute?.id}
                onPreview={handlePreview}
                onSelectAndMonitor={handleSelectAndMonitor}
              />
            ))}
          </div>
        </section>

        <SafetyDisclaimer />
      </div>
    </MainLayout>
  );
}