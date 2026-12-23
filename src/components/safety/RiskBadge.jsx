import React from 'react';
import { ShieldCheck, AlertTriangle, ShieldAlert } from 'lucide-react';
import { getRiskAppearance } from '../../utils/formatters.js';

export default function RiskBadge({ riskLevel, compact = false }) {
  const appearance = getRiskAppearance(riskLevel);
  const normalized = (riskLevel || '').toLowerCase();

  const Icon =
    normalized === 'low'
      ? ShieldCheck
      : normalized === 'moderate'
      ? AlertTriangle
      : ShieldAlert;

  return (
    <span
      className={`inline-flex items-center gap-1.5 text-xs font-semibold whitespace-nowrap shrink-0 ${appearance.textClass}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{compact ? appearance.shortLabel : appearance.label}</span>
    </span>
  );
}
