import React from 'react';
import { Info } from 'lucide-react';

export default function SafetyDisclaimer({ compact = false, customText }) {
  const copy =
    customText ||
    'Demo Estimate Notice: Estimated Safety Scores and corridor risk levels are illustrative demo estimates based on sample Bengaluru street-lighting and transit data. They do not guarantee safety or replace personal situational awareness.';

  return (
    <div
      className={`flex items-start gap-2.5 rounded-lg border border-slate-200 bg-slate-50 text-slate-600 ${
        compact ? 'px-3 py-2 text-xs' : 'px-4 py-3 text-xs sm:text-sm'
      }`}
    >
      <Info className="h-4 w-4 text-slate-500 shrink-0 mt-0.5" aria-hidden="true" />
      <p className="leading-relaxed">{copy}</p>
    </div>
  );
}
