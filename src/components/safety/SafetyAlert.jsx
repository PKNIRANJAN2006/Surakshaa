import React from 'react';
import { AlertTriangle, CheckCircle2, Navigation, BellRing } from 'lucide-react';

export default function SafetyAlert({
  type = 'deviation',
  title,
  message,
  onRecalculate,
  onConfirmSafe,
  onNotifyContacts,
  onDismiss,
}) {
  const isDanger = type === 'sos';
  const isWarning = type === 'deviation';

  const containerStyle = isDanger
    ? 'border-red-300 bg-red-50 text-red-950'
    : isWarning
    ? 'border-amber-300 bg-amber-50 text-amber-950'
    : 'border-emerald-200 bg-emerald-50 text-emerald-950';

  const iconColor = isDanger
    ? 'text-red-600'
    : isWarning
    ? 'text-amber-600'
    : 'text-emerald-600';

  return (
    <div
      role="alert"
      className={`rounded-xl border p-4 transition-all duration-150 ${containerStyle}`}
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className={`h-5 w-5 shrink-0 mt-0.5 ${iconColor}`} aria-hidden="true" />
        <div className="flex-1 min-w-0">
          <div className="flex items-start justify-between gap-2">
            <h4 className="text-sm font-bold leading-snug">{title}</h4>
          </div>
          <p className="mt-1 text-xs sm:text-sm leading-relaxed opacity-90">{message}</p>

          <div className="mt-3 flex flex-wrap items-center gap-2">
            {onRecalculate ? (
              <button
                type="button"
                onClick={onRecalculate}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-slate-900 text-white hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
              >
                <Navigation className="h-3.5 w-3.5" />
                Recalculate Safe Route
              </button>
            ) : null}
            {onConfirmSafe ? (
              <button
                type="button"
                onClick={onConfirmSafe}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-white border border-slate-300 text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0"
              >
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                I Am Safe
              </button>
            ) : null}
            {onNotifyContacts ? (
              <button
                type="button"
                onClick={onNotifyContacts}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-white border border-amber-300 text-amber-900 hover:bg-amber-100/60 transition-colors whitespace-nowrap shrink-0"
              >
                <BellRing className="h-3.5 w-3.5" />
                Notify Trusted Contacts (Demo)
              </button>
            ) : null}
            {onDismiss ? (
              <button
                type="button"
                onClick={onDismiss}
                className="px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:underline whitespace-nowrap shrink-0"
              >
                Dismiss
              </button>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
