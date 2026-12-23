import React from 'react';
import { AlertTriangle } from 'lucide-react';

/**
 * Shown when the server answered with fixed sample routes instead of real ones.
 * Without this the page looks normal but ignores the places the user typed.
 */
export default function DemoRouteBanner({ searchResult }) {
  if (!searchResult || searchResult.isDemo !== true) return null;
  return (
    <div
      role="alert"
      className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
    >
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <p>
        <strong>These are sample routes, not your real places.</strong> The server is not using the
        map service, so it always shows the same fixed example. Check that ORS_API_KEY is set on the
        backend and that it has been redeployed.
      </p>
    </div>
  );
}