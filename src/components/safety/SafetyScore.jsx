import React from 'react';
import { ShieldCheck, ShieldAlert, Shield } from 'lucide-react';

export default function SafetyScore({ score, size = 'md', showLabel = true }) {
  const numericScore = Math.max(0, Math.min(100, Math.round(Number(score) || 0)));

  let tone = {
    text: 'text-emerald-700',
    track: 'bg-emerald-100',
    fill: 'bg-emerald-600',
    icon: <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0" />,
    qualitative: 'Higher Estimated Safety',
  };

  // Same cut-offs as the backend: 75 and above is Low risk, 55 and above is Moderate.
  if (numericScore < 55) {
    tone = {
      text: 'text-amber-800',
      track: 'bg-amber-100',
      fill: 'bg-amber-500',
      icon: <ShieldAlert className="h-4 w-4 text-amber-600 shrink-0" />,
      qualitative: 'Elevated Risk Estimate',
    };
  } else if (numericScore < 75) {
    tone = {
      text: 'text-blue-700',
      track: 'bg-blue-100',
      fill: 'bg-blue-600',
      icon: <Shield className="h-4 w-4 text-blue-600 shrink-0" />,
      qualitative: 'Moderate Safety Estimate',
    };
  }

  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <div className="flex items-center gap-1.5">
          {tone.icon}
          {showLabel ? (
            <span className="text-xs font-medium text-slate-600">
              Estimated Safety Score
            </span>
          ) : null}
        </div>
        <div className={`font-mono-tabular font-bold ${tone.text} ${size === 'lg' ? 'text-2xl' : 'text-lg'}`}>
          {numericScore}
          <span className="text-xs font-normal text-slate-500">/100</span>
        </div>
      </div>
      <div
        className={`w-full overflow-hidden rounded-full ${tone.track} ${size === 'lg' ? 'h-2.5' : 'h-2'}`}
        role="progressbar"
        aria-valuenow={numericScore}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={`Estimated Safety Score ${numericScore} out of 100`}
      >
        <div
          className={`h-full rounded-full transition-all duration-300 ${tone.fill}`}
          style={{ width: `${numericScore}%` }}
        />
      </div>
    </div>
  );
}