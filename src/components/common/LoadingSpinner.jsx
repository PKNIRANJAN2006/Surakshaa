import React from 'react';
import { Loader2 } from 'lucide-react';

export default function LoadingSpinner({ label = 'Calculating safety-scored corridors...', fullHeight = false }) {
  return (
    <div
      className={`flex flex-col items-center justify-center gap-3 p-6 text-center ${
        fullHeight ? 'min-h-[320px]' : ''
      }`}
      role="status"
      aria-live="polite"
    >
      <Loader2 className="h-7 w-7 animate-spin text-slate-800" />
      <p className="text-sm font-medium text-slate-600">{label}</p>
    </div>
  );
}
