import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useApp } from '../../context/AppContext.jsx';

/**
 * Sends signed-out visitors to the login page.
 *
 * This only controls what the UI shows. The real protection is on the server,
 * which rejects every API call that doesn't carry a valid token.
 */
export default function ProtectedRoute({ children }) {
  const { authUser, isDemoMode, sessionChecking } = useApp();
  const location = useLocation();

  // Right after a page load we are asking the server whether a journey is running.
  if (sessionChecking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600" role="status">
        Checking your session…
      </div>
    );
  }
  // The offline demo (no backend configured) has no accounts to protect.
  if (!authUser && !isDemoMode) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return children;
}