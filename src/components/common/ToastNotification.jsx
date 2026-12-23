import React from 'react';
import { CheckCircle2, AlertTriangle, Info, XCircle, X } from 'lucide-react';
import { useApp } from '../../context/AppContext.jsx';

const VARIANT_STYLES = {
  success: {
    container: 'bg-white border-emerald-200 text-slate-900',
    icon: <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />,
  },
  warning: {
    container: 'bg-white border-amber-200 text-slate-900',
    icon: <AlertTriangle className="h-5 w-5 text-amber-600 shrink-0" />,
  },
  error: {
    container: 'bg-white border-red-200 text-slate-900',
    icon: <XCircle className="h-5 w-5 text-red-600 shrink-0" />,
  },
  info: {
    container: 'bg-white border-slate-200 text-slate-900',
    icon: <Info className="h-5 w-5 text-slate-700 shrink-0" />,
  },
};

export default function ToastNotification() {
  const { toasts, dismissToast } = useApp();

  if (!toasts.length) return null;

  return (
    <div
      className="fixed bottom-4 right-4 z-[90] flex flex-col gap-2.5 w-full max-w-sm px-4 sm:px-0 pointer-events-none"
      aria-live="polite"
      aria-label="Notifications"
    >
      {toasts.map((toast) => {
        const style = VARIANT_STYLES[toast.variant] || VARIANT_STYLES.info;
        return (
          <div
            key={toast.id}
            role="status"
            className={`pointer-events-auto flex items-start gap-3 rounded-xl border p-3.5 shadow-lg transition-all duration-150 ${style.container}`}
          >
            <div className="mt-0.5">{style.icon}</div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-slate-900 leading-snug">{toast.title}</p>
              {toast.message ? (
                <p className="mt-0.5 text-xs text-slate-600 leading-relaxed">{toast.message}</p>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => dismissToast(toast.id)}
              aria-label="Dismiss notification"
              className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-900"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
