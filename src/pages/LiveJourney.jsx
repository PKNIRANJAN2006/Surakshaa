import React, { useState, useEffect, useMemo, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Play,
  Pause,
  RotateCcw,
  Share2,
  ShieldAlert,
  AlertTriangle,
  Flag,
  CheckCircle2,
  Send,
  LocateFixed,
  Link2Off,
} from 'lucide-react';
import {
  completeJourney as apiCompleteJourney,
  postJourneyLocation,
  triggerSos,
  startSharing,
  stopSharing,
} from '../services/api';
import MainLayout from '../layouts/MainLayout.jsx';
import TrackingConsent from '../components/journey/TrackingConsent.jsx';
import { useKeepTracking } from '../hooks/useKeepTracking.js';
import MapView from '../components/map/MapView.jsx';
import SafetyAlert from '../components/safety/SafetyAlert.jsx';
import SafetyScore from '../components/safety/SafetyScore.jsx';
import TrustedContactCard from '../components/profile/TrustedContactCard.jsx';
import ConfirmationModal from '../components/common/ConfirmationModal.jsx';
import SafetyDisclaimer from '../components/common/SafetyDisclaimer.jsx';
import { useApp } from '../context/AppContext.jsx';
import { reportJourneyIssue } from '../services/api.js';
import { formatDistance, formatDuration, formatTimeOnly } from '../utils/formatters.js';

function interpolateCoords(waypoints, progressFraction) {
  if (!waypoints || waypoints.length === 0) return [12.9716, 77.5946];
  if (waypoints.length === 1 || progressFraction <= 0) return waypoints[0];
  if (progressFraction >= 1) return waypoints[waypoints.length - 1];

  const totalSegments = waypoints.length - 1;
  const scaled = progressFraction * totalSegments;
  const segIndex = Math.min(totalSegments - 1, Math.floor(scaled));
  const localT = scaled - segIndex;
  const p1 = waypoints[segIndex];
  const p2 = waypoints[segIndex + 1];

  return [
    Number((p1[0] + (p2[0] - p1[0]) * localT).toFixed(5)),
    Number((p1[1] + (p2[1] - p1[1]) * localT).toFixed(5)),
  ];
}

function distanceKm(a, b) {
  const rad = Math.PI / 180;
  const dLat = (b[0] - a[0]) * rad;
  const dLon = (b[1] - a[1]) * rad;
  const h =
    Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin(dLon / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.sqrt(h));
}

const LOCATION_POST_INTERVAL_MS = 10000;

export default function LiveJourney() {
  const navigate = useNavigate();
  const {
    searchResult,
    selectedRoute,
    contacts,
    showToast,
    endJourney,
    addJourneyToHistory,
    activeJourney,
    isDemoMode,
  } = useApp();
  const [progress, setProgress] = useState(0.18);
  const [isPlaying, setIsPlaying] = useState(true);
  const [speedMultiplier, setSpeedMultiplier] = useState(1);
  const [isDeviated, setIsDeviated] = useState(false);
  const [sosModalOpen, setSosModalOpen] = useState(false);
  const [reportModalOpen, setReportModalOpen] = useState(false);
  const [reportCategory, setReportCategory] = useState('Broken Streetlight');
  const [reportNote, setReportNote] = useState('');

  const [realPosition, setRealPosition] = useState(null);
  const [gpsAccuracy, setGpsAccuracy] = useState(null);
  const [gpsError, setGpsError] = useState('');
  const [sosBusy, setSosBusy] = useState(false);
  const lastPostAt = useRef(0);
  const postFailureShown = useRef(false);

  // Real mode: a backend journey on a real (not sample) route. Otherwise this page is the demo simulation.
  const useRealGps = !isDemoMode && !searchResult?.isDemo && Boolean(activeJourney?.id);
  const journeyOpen = useRealGps && activeJourney?.status === 'In Progress';
  // The moving "demo" journey runs only in demo mode. With a real backend and no open journey,
  // nothing should move: the page shows that no journey is in progress instead.
  // Once a journey has ended the routes are cleared (searchResult is null), so nothing simulates.
  const useSim = !useRealGps && Boolean(searchResult) && (isDemoMode || Boolean(searchResult?.isDemo));
  const [consented, setConsented] = useState(false);
  const [consentDismissed, setConsentDismissed] = useState(false);
  const tracking = journeyOpen && consented;
  const { wakeLock } = useKeepTracking(tracking);

  const waypoints = selectedRoute?.waypoints || [];
  const completionStarted = useRef(false);

  useEffect(() => {
    if (!tracking) return undefined;
    if (!navigator.geolocation) {
      setGpsError('This browser cannot share your location, so live tracking is not possible.');
      return undefined;
    }
    const journeyId = activeJourney.id;
    const watchId = navigator.geolocation.watchPosition(
      (pos) => {
        const { latitude, longitude, accuracy, speed } = pos.coords;
        setRealPosition([latitude, longitude]);
        setGpsAccuracy(Math.round(accuracy));
        setGpsError('');
        const now = Date.now();
        if (now - lastPostAt.current < LOCATION_POST_INTERVAL_MS) return;
        lastPostAt.current = now;
        postJourneyLocation(journeyId, {
          lat: Number(latitude.toFixed(6)),
          lon: Number(longitude.toFixed(6)),
          accuracy: Math.round(accuracy),
          ...(Number.isFinite(speed) && speed >= 0 ? { speed: Number(speed.toFixed(1)) } : {}),
        })
          .then((res) => {
            postFailureShown.current = false;
            setIsDeviated(Boolean(res.offRoute));
          })
          .catch((error) => {
            if (error.status === 409) return; // journey already ended
            if (!postFailureShown.current) {
              postFailureShown.current = true;
              showToast({
                title: 'Location not reaching the server',
                message: 'Your contacts may not see your live position. Retrying automatically.',
                variant: 'warning',
              });
            }
          });
      },
      (error) => {
        setGpsError(
          error.code === 1
            ? 'Location permission was denied. Allow location access so your contacts can follow you.'
            : 'Waiting for a GPS signal…'
        );
      },
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 }
    );
    return () => navigator.geolocation.clearWatch(watchId);
  }, [tracking, activeJourney?.id, showToast]);
  useEffect(() => {
    if (!useSim || !isPlaying || progress >= 1) return undefined;
    const interval = setInterval(() => {
      setProgress((prev) => {
        const next = Math.min(1, prev + 0.015 * speedMultiplier);
        if (next >= 1) {
          setIsPlaying(false);
        }
        return next;
      });
    }, 900);
    return () => clearInterval(interval);
  }, [isPlaying, speedMultiplier, progress, useSim]);

  const destCoords = searchResult?.destination?.coords;
  const realRemainingKm =
    useRealGps && realPosition && destCoords ? distanceKm(realPosition, destCoords) : null;
  const realProgress =
    realRemainingKm !== null && selectedRoute?.distanceKm
      ? Math.min(1, Math.max(0, 1 - realRemainingKm / selectedRoute.distanceKm))
      : null;
  // With a real journey, progress comes only from real GPS. Before the first GPS position (or when
  // location sharing is off) it is 0, never the demo simulation's starting value.
  const shownProgress = useRealGps ? (realProgress ?? 0) : progress;
  const waitingForGps = useRealGps && realPosition === null;
  const trackingState = !useRealGps ? null : !consented ? 'off' : waitingForGps ? 'waiting' : 'live';

  const livePosition = useMemo(() => {
    if (useRealGps) return realPosition || waypoints[0] || [12.9716, 77.5946];
    const base = interpolateCoords(waypoints, progress);
    if (!isDeviated) return base;
    // Slight realistic side-street offset to visually demonstrate deviation on map
    return [Number((base[0] + 0.0038).toFixed(5)), Number((base[1] - 0.0041).toFixed(5))];
  }, [waypoints, progress, isDeviated, useRealGps, realPosition]);

  const remainingDistance = Number(
    (realRemainingKm ?? (selectedRoute?.distanceKm || 0) * (1 - (useRealGps ? 0 : progress))).toFixed(1)
  );
  const remainingMinutes = Math.max(
    0,
    Math.round((selectedRoute?.durationMin || 0) * (1 - shownProgress))
  );
  const etaString = useMemo(() => {
    const eta = new Date(Date.now() + remainingMinutes * 60000);
    return formatTimeOnly(eta);
  }, [remainingMinutes]);

  const progressPct = Math.round(shownProgress * 100);

  const handleSimulateDeviation = () => {
    setIsDeviated(true);
    setIsPlaying(false);
    showToast({
      title: 'Simulated route deviation triggered',
      message: 'Deviation warning banner is now active for demonstration.',
      variant: 'warning',
    });
  };

  const handleRecalculateSafe = () => {
    setIsDeviated(false);
    setIsPlaying(true);
    showToast({
      title: 'Returned to safety-prioritized corridor (Demo)',
      message: 'Simulated position aligned back onto the planned route.',
      variant: 'success',
    });
  };

  const handleConfirmSafe = () => {
    setIsDeviated(false);
    setIsPlaying(true);
    showToast({
      title: 'Safety check-in recorded',
      message: 'Deviation alert cleared. Resuming simulated journey monitoring.',
      variant: 'success',
    });
  };

  const handleShareJourney = async () => {
    if (useRealGps) {
      try {
        const res = await startSharing(activeJourney.id);
        let copied = false;
        try {
          await navigator.clipboard?.writeText(res.trackingUrl);
          copied = Boolean(navigator.clipboard);
        } catch {
          // Clipboard blocked; the link is shown in the toast instead.
        }
        showToast({
          title: copied ? 'Private tracking link copied' : 'Private tracking link',
          message: copied
            ? 'Anyone with this link can see your live position until you stop sharing or the journey ends.'
            : res.trackingUrl,
          variant: 'success',
          duration: 8000,
        });
      } catch (error) {
        showToast({ title: 'Could not create the link', message: error.message, variant: 'error' });
      }
      return;
    }
    const demoUrl = `${window.location.origin}/live?demoTrack=${selectedRoute?.id || 'route'}`;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(demoUrl);
      }
    } catch {
      // Clipboard blocked in sandbox; toast still confirms demo action
    }
    showToast({
      title: 'Demo tracking link copied',
      message: `Prepared share preview for ${contacts.filter((c) => c.notifyOnStart).length || contacts.length} trusted contacts.`,
      variant: 'success',
    });
  };

  const handleStopSharing = async () => {
    try {
      await stopSharing(activeJourney.id);
      showToast({
        title: 'Sharing stopped',
        message: 'Links you sent earlier no longer work. Use Share Journey to create a new one.',
        variant: 'info',
      });
    } catch (error) {
      showToast({ title: 'Could not stop sharing', message: error.message, variant: 'error' });
    }
  };

  const handleRealSos = async () => {
    setSosModalOpen(false);
    setSosBusy(true);
    try {
      const res = await triggerSos(
        activeJourney.id,
        realPosition ? { lat: realPosition[0], lon: realPosition[1] } : {}
      );
      showToast({
        title: res.alerting > 0 ? `SOS texts are going to ${res.alerting} contact${res.alerting === 1 ? '' : 's'}` : 'No contact could be alerted',
        message:
          (res.unverifiedContacts > 0
            ? `${res.unverifiedContacts} contact${res.unverifiedContacts === 1 ? ' is' : 's are'} not verified and will not get a message. `
            : '') + `This does NOT call the police. If you are in danger, call ${res.emergencyNumber} now.`,
        variant: 'error',
        duration: 15000,
      });
    } catch (error) {
      showToast({
        title: 'SOS could not be sent',
        message: `${error.message} If you are in danger, call 112 now.`,
        variant: 'error',
        duration: 15000,
      });
    } finally {
      setSosBusy(false);
    }
  };

  const handleConfirmSosDemo = () => {
    setSosModalOpen(false);
    addJourneyToHistory({
      id: `jrn-${Date.now()}`,
      source: searchResult?.source?.label || 'Indiranagar Metro Station',
      destination: searchResult?.destination?.label || 'Koramangala 4th Block',
      dateTime: new Date().toISOString().slice(0, 16),
      mode: selectedRoute?.mode || 'walking',
      modeLabel: selectedRoute?.modeLabel || 'Walking',
      routeName: selectedRoute?.name || 'Safety-Prioritized Arterial Corridor',
      distanceKm: selectedRoute?.distanceKm || 5.0,
      durationMin: selectedRoute?.durationMin || 25,
      additionalMinutes: selectedRoute?.additionalMinutes || 5,
      estimatedSafetyScore: selectedRoute?.estimatedSafetyScore || 88,
      riskLevel: selectedRoute?.riskLevel || 'Low',
      status: 'SOS Demo Tested',
      trustedNotified: contacts.map((c) => c.name),
      notes: 'Demo SOS confirmation modal tested during live simulation. No real emergency services were contacted.',
      highlights: ['Trusted contact notification preview verified in demo mode'],
    });
    showToast({
      title: 'Demo SOS Alert Triggered (Simulation Only)',
      message: `Simulated alert logged for ${contacts.length} trusted contacts. Real emergency dispatch was NOT contacted.`,
      variant: 'error',
      duration: 6000,
    });
  };

  const handleSendQuickCheckIn = () => {
    showToast({
      title: 'Demo check-in sent',
      message: `Notified ${contacts.map((c) => c.name).slice(0, 2).join(', ')} that you are on your planned corridor.`,
      variant: 'success',
    });
  };

  const handleSubmitReport = async () => {
    if (!activeJourney?.id) {
      showToast({
        title: 'Start a journey first',
        message: 'Reports are attached to a journey. Start one from Compare Routes, then report.',
        variant: 'warning',
      });
      return;
    }
    try {
      await reportJourneyIssue(activeJourney.id, {
        category: reportCategory,
        note: reportNote,
        coords: livePosition,
      });
      setReportModalOpen(false);
      setReportNote('');
      showToast({
        title: 'Corridor feedback logged',
        message: `Submitted "${reportCategory}" report.`,
        variant: 'success',
      });
    } catch (error) {
      showToast({
        title: 'Could not send report',
        message: error.message || 'Please try again.',
        variant: 'error',
      });
    }
  };
// Ends the trip. Used by the "Mark Arrived" button, by the demo simulation reaching its end, and by
// real GPS reaching the destination, so all three behave the same.
const handleCompleteJourneyDemo = async (arrivedByGps = false) => {
  if (completionStarted.current && arrivedByGps) return;
  setProgress(1);
  setIsPlaying(false);
  completionStarted.current = true;

  // With a real backend a journey can only be saved if it was started through the API.
  if (!isDemoMode && !activeJourney?.id) {
    completionStarted.current = false;
    showToast({
      title: 'Journey not saved',
      message: 'Start a journey from Compare Routes so it can be saved to your history.',
      variant: 'warning',
    });
    return;
  }

  try {
    const res = await apiCompleteJourney({
      ...activeJourney,
      id: activeJourney?.id,
      status: 'Completed',
    });

    // Save the completed journey to history
    addJourneyToHistory({
      id: activeJourney?.id || `jrn-${Date.now()}`,
      source: searchResult?.source?.label || 'Indiranagar Metro Station',
      destination: searchResult?.destination?.label || 'Koramangala 4th Block',
      dateTime: new Date().toISOString().slice(0, 16),
      mode: selectedRoute?.mode || 'walking',
      modeLabel: selectedRoute?.modeLabel || 'Walking',
      routeName: selectedRoute?.name || 'Safety-Prioritized Arterial Corridor',
      distanceKm: selectedRoute?.distanceKm || 5.0,
      durationMin: selectedRoute?.durationMin || 25,
      additionalMinutes: selectedRoute?.additionalMinutes || 5,
      estimatedSafetyScore: selectedRoute?.estimatedSafetyScore || 88,
      riskLevel: selectedRoute?.riskLevel || 'Low',
      status: 'Completed',
      trustedNotified: contacts.filter((c) => c.notifyOnStart).map((c) => c.name),
      notes: 'Simulated live journey completed and saved to Journey History.',
      highlights: ['Arrived safely along safety-prioritized demo corridor'],
    });

    // Tracking and sharing stop (the journey is no longer "In Progress"), and the compared routes,
    // the chosen route and the Active Corridor card are cleared.
    endJourney(res.journey);

    showToast({
      title: arrivedByGps ? 'You have arrived' : 'Journey completed!',
      message: arrivedByGps
        ? 'You reached your destination. Tracking stopped and the journey was saved to history.'
        : 'Tracking stopped and your journey has been saved to history.',
      variant: 'success',
    });
  } catch (error) {
    // Let the person (or the GPS) try again.
    completionStarted.current = false;
    showToast({
      title: 'Could not save the journey',
      message: error.message || 'Please check your connection.',
      variant: 'error',
    });
  }
};
useEffect(() => {
  if (useSim && progress >= 1 && !completionStarted.current) {
    handleCompleteJourneyDemo();
  }
}, [progress]);

// Real GPS: two fixes in a row at the destination end the journey by themselves, exactly like Mark Arrived.
const arrivalFixes = useRef(0);
useEffect(() => {
  if (!tracking || realRemainingKm === null) {
    arrivalFixes.current = 0;
    return;
  }
  const radiusKm = Math.min(150, Math.max(75, gpsAccuracy || 0)) / 1000;
  arrivalFixes.current = realRemainingKm <= radiusKm ? arrivalFixes.current + 1 : 0;
  if (arrivalFixes.current >= 2 && !completionStarted.current) {
    handleCompleteJourneyDemo(true);
  }
}, [realPosition]);

  if (!useSim && !journeyOpen) {
    const ended = Boolean(activeJourney?.status) && activeJourney.status !== 'In Progress';
    const arrived = ended && activeJourney.status === 'Completed';
    return (
      <MainLayout>
        <div className="mx-auto max-w-xl space-y-4 rounded-xl border border-slate-200 bg-white p-6 text-center">
          <h1 className="font-display text-xl font-bold text-slate-900">
            {arrived ? 'You have arrived' : ended ? 'This journey has ended' : 'No journey in progress'}
          </h1>
          <p className="text-sm text-slate-600">
            {arrived
              ? 'Tracking and sharing have stopped and the route comparison was cleared. The trip is saved in your Journey History.'
              : ended
              ? `Its status is "${activeJourney.status}". You can find it in your Journey History.`
              : 'Live tracking starts only after you pick a route and choose "Select & Monitor Journey". Nothing is being tracked or shared right now.'}
          </p>
          <div className="flex flex-wrap justify-center gap-2">
            <button
              type="button"
              onClick={() => navigate('/planner')}
              className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              Plan a journey
            </button>
            <button
              type="button"
              onClick={() => navigate('/history')}
              className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50"
            >
              Journey History
            </button>
          </div>
        </div>
      </MainLayout>
    );
  }

  return (
    <MainLayout>
      <div className="space-y-5">
        {/* Top Header + Always-Accessible Emergency SOS */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
          <div>
            <p className="text-xs font-semibold text-emerald-700">
              {useRealGps
                ? 'Live Journey: using your phone\'s GPS'
                : 'Simulated Live Journey Monitor (Demo GPS — No Real Tracking)'}
            </p>
            <h1 className="font-display text-xl sm:text-2xl font-bold text-slate-900 mt-0.5">
              {searchResult?.source?.label} → {searchResult?.destination?.label}
            </h1>
            <p className="text-xs text-slate-600 mt-0.5">
              {selectedRoute?.name} · Mode: <strong className="text-slate-800">{selectedRoute?.modeLabel}</strong>
            </p>
            {journeyOpen && !consented ? (
              <p className="text-xs mt-1 font-semibold text-amber-700">
                Location sharing is off, so your contacts cannot follow you.{' '}
                <button type="button" onClick={() => setConsentDismissed(false)} className="underline">Turn on</button>
              </p>
            ) : null}
            {tracking && wakeLock !== 'on' && wakeLock !== 'off' ? (
              <p className="text-xs mt-1 text-amber-700">
                This browser cannot keep the screen awake. Keep this page open and the phone unlocked.
              </p>
            ) : null}
            {tracking && (gpsError || gpsAccuracy !== null) ? (
              <p className={`text-xs mt-1 inline-flex items-center gap-1 ${gpsError ? 'text-amber-700' : 'text-slate-600'}`}>
                <LocateFixed className="h-3.5 w-3.5" aria-hidden="true" />
                {gpsError || `GPS accuracy about ${gpsAccuracy} m`}
              </p>
            ) : null}
            {activeJourney && (
              <p className={`text-xs font-medium mt-2 ${trackingState && trackingState !== 'live' ? 'text-amber-800' : 'text-emerald-700'}`}>
                Journey status: {activeJourney.status}
                {trackingState === 'off' ? ' · not tracking yet, location sharing is off' : null}
                {trackingState === 'waiting' ? ' · waiting for your first GPS position' : null}
                {trackingState === 'live' ? ' · live, sharing your position' : null}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={handleShareJourney}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap"
            >
              <Share2 className="h-4 w-4" />
              Share Journey
            </button>
            {useRealGps ? (
              <button
                type="button"
                onClick={handleStopSharing}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap"
              >
                <Link2Off className="h-4 w-4" />
                Stop sharing
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => setSosModalOpen(true)}
              disabled={sosBusy}
              className="inline-flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2.5 text-xs sm:text-sm font-bold text-white hover:bg-red-700 transition-colors shadow-sm whitespace-nowrap"
            >
              <ShieldAlert className="h-4 w-4" />
              {useRealGps ? 'Alert my contacts (SOS)' : 'Emergency SOS (Demo)'}
            </button>
          </div>
        </div>

        {/* Route Deviation Warning Banner */}
        {isDeviated && (useRealGps ? tracking : true) ? (
          <SafetyAlert
            type="deviation"
            title={useRealGps ? 'You appear to be off your planned route' : 'Simulated Route Deviation Detected'}
            message={
              useRealGps
                ? 'Your GPS position is away from the planned route. If this keeps up, your verified contacts get a text. If you are fine, you can ignore this.'
                : 'Your simulated position appears ~420 m off the planned arterial corridor onto an unlit side road. Choose an action below to resolve this demo alert.'
            }
            onRecalculate={handleRecalculateSafe}
            onConfirmSafe={handleConfirmSafe}
            onNotifyContacts={() => {
              showToast({
                title: 'Trusted contacts alerted (Demo)',
                message: `Sent simulated deviation alert to ${contacts.length} contacts.`,
                variant: 'warning',
              });
            }}
          />
        ) : null}

        {/* Metrics Strip */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">Remaining Distance</p>
            <p className="mt-1 font-mono-tabular text-2xl font-bold text-slate-900">
              {formatDistance(remainingDistance)}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">Estimated Arrival</p>
            <p className="mt-1 font-mono-tabular text-2xl font-bold text-slate-900">
              {waitingForGps ? '—' : etaString}
            </p>
            <p className="text-[11px] text-slate-500 font-mono-tabular">
              ~{formatDuration(remainingMinutes)} left
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Journey Progress</span>
              <span className="font-mono-tabular font-bold text-slate-900">{progressPct}%</span>
            </div>
            <div className="mt-2.5 h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className={`h-full rounded-full transition-all duration-300 ${
                  isDeviated ? 'bg-amber-500' : 'bg-emerald-600'
                }`}
                style={{ width: `${progressPct}%` }}
              />
            </div>
            <p className="mt-1.5 text-[11px] text-slate-500">
              {useRealGps
                ? trackingState === 'off'
                  ? 'Not tracking: turn on location sharing to follow your progress'
                  : trackingState === 'waiting'
                  ? 'Waiting for your first GPS position'
                  : 'Based on your live GPS position'
                : progress >= 1 ? 'Arrived at destination (Demo)' : isPlaying ? 'Simulating movement' : 'Simulation paused'}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 flex flex-col justify-center">
            <SafetyScore score={selectedRoute?.estimatedSafetyScore || 88} />
          </div>
        </div>

        {/* Main Monitoring Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div className="lg:col-span-8 space-y-4">
            <MapView
              source={searchResult?.source}
              destination={searchResult?.destination}
              routes={selectedRoute ? [selectedRoute] : []}
              selectedRouteId={selectedRoute?.id}
              facilities={selectedRoute?.safetyFacilities || []}
              livePosition={livePosition}
              isDeviated={isDeviated}
              heightClass="h-[420px] lg:h-[500px]"
            />

            {/* Simulation Controls */}
            <div className="rounded-xl border border-slate-200 bg-white p-4 flex flex-wrap items-center justify-between gap-3">
              {useRealGps ? (
                <p className="text-xs text-slate-600">Tracking uses your real location. Tap "Mark Arrived" when you get there.</p>
              ) : (
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setIsPlaying((p) => !p)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800 transition-colors whitespace-nowrap"
                >
                  {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                  {isPlaying ? 'Pause Simulation' : 'Resume Simulation'}
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setProgress(0.05);
                    setIsDeviated(false);
                    setIsPlaying(true);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors whitespace-nowrap"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Restart
                </button>

                <div className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50 p-0.5">
                  {[1, 2, 5].map((spd) => (
                    <button
                      key={spd}
                      type="button"
                      onClick={() => setSpeedMultiplier(spd)}
                      className={`px-2.5 py-1 text-xs font-mono-tabular font-semibold rounded-md transition-colors ${
                        speedMultiplier === spd
                          ? 'bg-white text-slate-900 shadow-sm'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {spd}x
                    </button>
                  ))}
                </div>
              </div>
              )}

              <div className="flex flex-wrap items-center gap-2">
                {!useRealGps ? (
                <button
                  type="button"
                  onClick={handleSimulateDeviation}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100 transition-colors whitespace-nowrap"
                >
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                  Simulate Deviation
                </button>
                ) : null}
                <button
                  type="button"
                  onClick={() => setReportModalOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors whitespace-nowrap"
                >
                  <Flag className="h-3.5 w-3.5" />
                  Report Issue
                </button>
                <button
                  type="button"
                  onClick={() => handleCompleteJourneyDemo()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700 transition-colors whitespace-nowrap"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Mark Arrived
                </button>
              </div>
            </div>
          </div>

          {/* Right Panel: Trusted Contacts & Corridor Segments */}
          <div className="lg:col-span-4 space-y-5">
            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-slate-900">Trusted Contacts</h2>
                <button
                  type="button"
                  onClick={() => navigate('/profile')}
                  className="text-xs font-semibold text-emerald-700 hover:underline"
                >
                  Manage
                </button>
              </div>

              <div className="space-y-3">
                {contacts.slice(0, 3).map((contact) => (
                  <TrustedContactCard key={contact.id} contact={contact} compact />
                ))}
              </div>

              {!useRealGps ? (
              <button
                type="button"
                onClick={handleSendQuickCheckIn}
                className="w-full inline-flex items-center justify-center gap-2 rounded-lg border border-slate-300 bg-slate-50 px-4 py-2.5 text-xs font-semibold text-slate-800 hover:bg-slate-100 transition-colors"
              >
                <Send className="h-3.5 w-3.5" />
                Send Safe Check-In (Demo)
              </button>
              ) : null}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Corridor Segments</h2>
              <div className="space-y-2.5">
                {(selectedRoute?.segments || []).map((seg, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 flex items-start justify-between gap-2"
                  >
                    <div>
                      <p className="text-xs font-bold text-slate-900">{seg.name}</p>
                      <p className="text-[11px] text-slate-600 mt-0.5">
                        Lighting: {seg.lighting} · Risk: {seg.risk}
                      </p>
                      {(seg.notes || []).map((n) => (
                        <p key={n} className="text-[11px] text-slate-500 mt-0.5">{n}</p>
                      ))}
                    </div>
                    <span className="font-mono-tabular text-xs font-semibold text-slate-700 shrink-0">
                      {seg.score ? `${seg.score}/100 · ` : ''}{seg.lengthKm} km
                    </span>
                  </div>
                ))}
              </div>
            </section>
          </div>
        </div>

        <SafetyDisclaimer
          customText={useRealGps
            ? 'Alerts are text messages to trusted contacts who verified their number. This app does not contact the police or ambulance: in an emergency call 112. GPS can be inaccurate and phones can lose signal or battery, so do not rely on this alone. Safety scores are estimates, not measured safety data.'
            : "Simulation Notice: Live GPS movement, route deviation alerts, and Emergency SOS triggers in this view are frontend demonstrations using sample Bengaluru coordinates. No real GPS tracking or emergency dispatch occurs."}
        />
      </div>

      {/* Emergency SOS Confirmation Modal */}
      {journeyOpen && !consented && !consentDismissed ? (
        <TrackingConsent
          onAllow={() => setConsented(true)}
          onSkip={() => setConsentDismissed(true)}
        />
      ) : null}

      <ConfirmationModal
        isOpen={sosModalOpen}
        onClose={() => setSosModalOpen(false)}
        onConfirm={useRealGps ? handleRealSos : handleConfirmSosDemo}
        variant="danger"
        title={useRealGps ? 'Alert your trusted contacts?' : 'Confirm Emergency SOS (Demo Action)'}
        description={useRealGps
          ? 'This sends an SMS with your live location link to every verified trusted contact. It does NOT contact the police or an ambulance: if you are in danger, call 112 yourself.'
          : 'This frontend prototype does NOT connect to real police, ambulance, or telecom dispatch. Confirming will simulate notifying your listed trusted contacts and log a Demo SOS drill in your Journey History.'}
        confirmLabel={useRealGps ? 'Send SOS texts' : 'Trigger Demo SOS Alert'}
        cancelLabel="Cancel"
      >
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900 space-y-1">
          <p className="font-semibold">{useRealGps ? 'What will be sent:' : 'Demo Payload Preview:'}</p>
          <p>
            Simulated Coords:{' '}
            <span className="font-mono-tabular">
              {livePosition[0]}, {livePosition[1]}
            </span>
          </p>
          <p>
            Contacts included:{' '}
            {(useRealGps ? contacts.filter((c) => c.verified) : contacts).map((c) => c.name).join(', ') || 'None verified'}
          </p>
        </div>
      </ConfirmationModal>

      {/* Report Corridor Issue Modal */}
      <ConfirmationModal
        isOpen={reportModalOpen}
        onClose={() => setReportModalOpen(false)}
        onConfirm={handleSubmitReport}
        title="Report Corridor Safety Observation (Demo)"
        description="Submit a demonstration safety report (e.g., broken streetlights or blocked sidewalk) to test the POST /api/journeys/:id/report endpoint."
        confirmLabel="Submit Demo Report"
        cancelLabel="Cancel"
      >
        <div className="space-y-3">
          <div className="space-y-1">
            <label htmlFor="sr-report-cat" className="text-xs font-semibold text-slate-700">
              Observation Category
            </label>
            <select
              id="sr-report-cat"
              value={reportCategory}
              onChange={(e) => setReportCategory(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            >
              <option value="Broken Streetlight">Broken Streetlight</option>
              <option value="Low Evening Footfall">Low Evening Footfall</option>
              <option value="Blocked / Unsafe Sidewalk">Blocked / Unsafe Sidewalk</option>
              <option value="Closed Transit Access">Closed Transit Access</option>
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="sr-report-note" className="text-xs font-semibold text-slate-700">
              Additional Details
            </label>
            <textarea
              id="sr-report-note"
              rows={3}
              value={reportNote}
              onChange={(e) => setReportNote(e.target.value)}
              placeholder="Describe junction or lighting condition..."
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            />
          </div>
        </div>
      </ConfirmationModal>
    </MainLayout>
  );
}