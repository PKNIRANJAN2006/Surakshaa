import React, { useState } from 'react';
import { LocateFixed, BellRing, MonitorSmartphone, TriangleAlert } from 'lucide-react';
import { requestTrackingPermissions } from '../../hooks/useKeepTracking.js';

/**
 * Shown before real tracking starts. The browser's own permission prompts follow
 * only when the user taps the button, and nothing is shared before that.
 */
export default function TrackingConsent({ onAllow, onSkip }) {
  const [busy, setBusy] = useState(false);
  const [denied, setDenied] = useState(false);

  const allow = async () => {
    setBusy(true);
    const result = await requestTrackingPermissions();
    setBusy(false);
    if (result.location === 'denied') {
      setDenied(true);
      return;
    }
    onAllow(result);
  };

  return (
    <div className="fixed inset-0 z-[1000] flex items-end sm:items-center justify-center bg-slate-900/60 p-4" role="dialog" aria-modal="true" aria-labelledby="tc-title">
      <div className="w-full max-w-md rounded-2xl bg-white p-5 space-y-4 shadow-xl">
        <h2 id="tc-title" className="text-lg font-bold text-slate-900">Keep tracking until you arrive?</h2>
        <ul className="space-y-3 text-sm text-slate-700">
          <li className="flex gap-3">
            <LocateFixed className="h-5 w-5 text-emerald-700 shrink-0" aria-hidden="true" />
            <span><strong>Your location.</strong> Shared with your verified contacts through a private link until you arrive or tap stop.</span>
          </li>
          <li className="flex gap-3">
            <MonitorSmartphone className="h-5 w-5 text-emerald-700 shrink-0" aria-hidden="true" />
            <span><strong>Screen stays on</strong> while this page is open, so the phone does not sleep and stop tracking.</span>
          </li>
          <li className="flex gap-3">
            <BellRing className="h-5 w-5 text-emerald-700 shrink-0" aria-hidden="true" />
            <span><strong>Notifications</strong> remind you to come back if you switch to another app.</span>
          </li>
        </ul>
        <p className="flex gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
          <TriangleAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            A web page cannot run in the background. If the phone locks, loses signal or you close this page,
            tracking stops and your contacts are texted after about 10 minutes of silence.
          </span>
        </p>
        {denied ? (
          <p className="text-xs font-medium text-red-700" role="alert">
            Location is blocked for this site. Allow it in your browser's site settings, then try again.
          </p>
        ) : null}
        <div className="flex flex-col-reverse sm:flex-row gap-2 sm:justify-end">
          <button type="button" onClick={onSkip} className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700">
            Not now
          </button>
          <button type="button" onClick={allow} disabled={busy} className="rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-bold text-white disabled:opacity-60">
            {busy ? 'Waiting for permission…' : 'Allow and track until I arrive'}
          </button>
        </div>
      </div>
    </div>
  );
}
