import React, { useEffect, useMemo, useState } from 'react';
import { useParams } from 'react-router-dom';
import { ShieldAlert, ShieldCheck, Phone } from 'lucide-react';
import MapView from '../components/map/MapView.jsx';
import { getTrackingView } from '../services/api.js';

const POLL_MS = 10000;

function timeAgo(iso) {
  if (!iso) return '';
  const seconds = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (seconds < 60) return 'just now';
  const minutes = Math.round(seconds / 60);
  return minutes === 1 ? '1 minute ago' : `${minutes} minutes ago`;
}

/**
 * Public page a trusted contact opens from the SMS link. No sign-in. It only ever
 * shows what the server returns for this one journey, and it stops when the link expires.
 */
export default function TrackPage() {
  const { token } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let timer;
    const load = async () => {
      try {
        const view = await getTrackingView(token);
        if (cancelled) return;
        setData(view);
        setError('');
        if (view.ended) return; // nothing more will change
      } catch (err) {
        if (cancelled) return;
        if (err.status === 404 || err.status === 422) {
          setData(null);
          setError(err.message);
          return; // dead link: stop polling
        }
        setError('Connection problem. Retrying…');
      }
      timer = setTimeout(load, POLL_MS);
    };
    load();
    const clock = setInterval(() => setTick((n) => n + 1), 30000);
    return () => {
      cancelled = true;
      clearTimeout(timer);
      clearInterval(clock);
    };
  }, [token]);

  const last = data?.lastLocation;
  const live = useMemo(() => (last ? [last.lat, last.lon] : null), [last?.lat, last?.lon]); // eslint-disable-line react-hooks/exhaustive-deps
  const route = useMemo(
    () =>
      data?.route && data.route.length > 1
        ? [{ id: 'planned', name: 'Planned route', type: 'safest', waypoints: data.route }]
        : [],
    [data?.route]
  );

  if (!data) {
    return (
      <main className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="max-w-sm rounded-xl border border-slate-200 bg-white p-6 text-center space-y-2">
          <h1 className="text-lg font-bold text-slate-900">Journey tracking</h1>
          <p className="text-sm text-slate-600">{error || 'Loading…'}</p>
        </div>
      </main>
    );
  }

  const ended = data.ended;
  return (
    <main className="min-h-screen bg-slate-50 p-4 sm:p-6">
      <div className="mx-auto max-w-3xl space-y-4">
        <header
          className={`rounded-xl border p-4 ${
            data.sosActive ? 'border-red-300 bg-red-50' : 'border-slate-200 bg-white'
          }`}
        >
          <div className="flex items-start gap-3">
            {data.sosActive ? (
              <ShieldAlert className="h-6 w-6 text-red-600 shrink-0" aria-hidden="true" />
            ) : (
              <ShieldCheck className="h-6 w-6 text-emerald-600 shrink-0" aria-hidden="true" />
            )}
            <div>
              <h1 className="text-lg font-bold text-slate-900">
                {data.traveller}
                {ended ? (data.status === 'Completed' ? ' has arrived' : ' ended the journey') : ' is on a journey'}
              </h1>
              <p className="text-sm text-slate-600">
                {data.modeLabel ? `${data.modeLabel}` : ''}
                {data.destination ? ` to ${data.destination}` : ''}
              </p>
              {data.sosActive ? (
                <p className="mt-2 text-sm font-semibold text-red-700">
                  {data.traveller} pressed the SOS button. Try calling them. If you think they are in danger, call{' '}
                  {data.emergencyNumber}.
                </p>
              ) : null}
            </div>
          </div>
        </header>

        {!ended && live ? (
          <MapView
            routes={route}
            selectedRouteId={route[0]?.id}
            livePosition={live}
            focusPoint={live}
            heightClass="h-[420px]"
            showLegend={false}
            showFacilityFilters={false}
          />
        ) : null}
        {!ended && !live ? (
          <p className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
            Waiting for the first location from {data.traveller}'s phone…
          </p>
        ) : null}

        <p className="text-xs text-slate-500" role="status">
          {ended
            ? 'This journey has ended. This page will stop working soon.'
            : last
              ? `Last location ${timeAgo(last.recordedAt)}${last.accuracyM ? `, accurate to about ${last.accuracyM} m` : ''}. Updates every few seconds while their phone has signal and battery.`
              : ''}
          {error ? ` ${error}` : ''}
        </p>

        <p className="flex items-center gap-1.5 text-xs text-slate-500">
          <Phone className="h-3.5 w-3.5" aria-hidden="true" />
          This page cannot call anyone for you. In an emergency call {data.emergencyNumber}.
        </p>
      </div>
    </main>
  );
}
