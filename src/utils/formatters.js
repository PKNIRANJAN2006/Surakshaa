export function formatDuration(minutes) {
  const mins = Math.max(0, Math.round(Number(minutes) || 0));
  if (mins < 60) return `${mins} min`;
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem === 0 ? `${hrs} hr` : `${hrs} hr ${rem} min`;
}

export function formatDistance(km) {
  const val = Number(km) || 0;
  return `${val.toFixed(1)} km`;
}

export function formatDateTime(isoString) {
  if (!isoString) return 'Not scheduled';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatTimeOnly(dateInput) {
  const date = dateInput instanceof Date ? dateInput : new Date(dateInput);
  if (Number.isNaN(date.getTime())) return '--:--';
  return date.toLocaleTimeString('en-IN', {
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function getRiskAppearance(riskLevel) {
  const normalized = (riskLevel || '').toLowerCase();
  if (!normalized) {
    return {
      label: 'Risk Not Rated',
      shortLabel: 'Not Rated',
      textClass: 'text-slate-600',
      bgClass: 'bg-slate-50',
      borderClass: 'border-slate-200',
      barClass: 'bg-slate-400',
    };
  }
  if (normalized === 'low') {
    return {
      label: 'Low Estimated Risk',
      shortLabel: 'Low Risk',
      textClass: 'text-emerald-700',
      bgClass: 'bg-emerald-50',
      borderClass: 'border-emerald-200',
      barClass: 'bg-emerald-600',
    };
  }
  if (normalized === 'moderate') {
    return {
      label: 'Moderate Estimated Risk',
      shortLabel: 'Moderate Risk',
      textClass: 'text-blue-700',
      bgClass: 'bg-blue-50',
      borderClass: 'border-blue-200',
      barClass: 'bg-blue-600',
    };
  }
  return {
    label: 'Elevated Estimated Risk',
    shortLabel: 'Elevated Risk',
    textClass: 'text-amber-800',
    bgClass: 'bg-amber-50',
    borderClass: 'border-amber-200',
    barClass: 'bg-amber-500',
  };
}