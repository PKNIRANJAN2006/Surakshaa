import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ShieldCheck, Menu, X } from 'lucide-react';
import { useApp } from '../../context/AppContext.jsx';

export default function Navbar({ isLanding = false }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { authUser, logout } = useApp();
  const location = useLocation();
  const navigate = useNavigate();

  const handleAnchorOrRoute = (e, targetId) => {
    setMobileOpen(false);
    if (location.pathname !== '/') {
      e.preventDefault();
      navigate(`/${targetId}`);
      return;
    }
    const el = document.querySelector(targetId);
    if (el) {
      e.preventDefault();
      el.scrollIntoView({ behavior: 'smooth' });
    }
  };

  return (
    <header className="sticky top-0 z-50 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-8 px-4 sm:px-6 lg:px-8 h-16">
        <Link
          to="/"
          className="inline-flex items-center gap-2 text-lg font-extrabold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-emerald-400 shrink-0">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </span>
          <span>SurakshaRoute</span>
        </Link>

        <nav
          aria-label="Primary navigation"
          className="hidden md:flex items-center gap-7 text-sm font-medium text-slate-600"
        >
          {isLanding ? (
            <>
              <Link
                to="/"
                className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
              >
                Home
              </Link>
              <a
                href="#how-it-works"
                onClick={(e) => handleAnchorOrRoute(e, '#how-it-works')}
                className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
              >
                How It Works
              </a>
              <a
                href="#safety-features"
                onClick={(e) => handleAnchorOrRoute(e, '#safety-features')}
                className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
              >
                Safety Features
              </a>
              <a
                href="#about"
                onClick={(e) => handleAnchorOrRoute(e, '#about')}
                className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
              >
                About
              </a>
            </>
          ) : (
            <>
              <Link
                to="/planner"
                className={`hover:text-slate-900 transition-colors whitespace-nowrap shrink-0 ${
                  location.pathname === '/planner' ? 'text-slate-900 font-semibold' : ''
                }`}
              >
                Planner
              </Link>
              <Link
                to="/routes"
                className={`hover:text-slate-900 transition-colors whitespace-nowrap shrink-0 ${
                  location.pathname === '/routes' ? 'text-slate-900 font-semibold' : ''
                }`}
              >
                Compare Routes
              </Link>
              <Link
                to="/live"
                className={`hover:text-slate-900 transition-colors whitespace-nowrap shrink-0 ${
                  location.pathname === '/live' ? 'text-slate-900 font-semibold' : ''
                }`}
              >
                Live Journey
              </Link>
              <Link
                to="/history"
                className={`hover:text-slate-900 transition-colors whitespace-nowrap shrink-0 ${
                  location.pathname === '/history' ? 'text-slate-900 font-semibold' : ''
                }`}
              >
                History
              </Link>
            </>
          )}
        </nav>

        <div className="hidden md:flex items-center gap-3 shrink-0">
          {authUser ? (
            <>
              <Link
                to="/profile"
                className="text-sm font-medium text-slate-700 hover:text-slate-900 whitespace-nowrap shrink-0"
              >
                {authUser.name}
              </Link>
              {isLanding ? (
                <Link
                  to="/planner"
                  className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
                >
                  Open Planner
                </Link>
              ) : (
                <button
                  type="button"
                  onClick={logout}
                  className="px-3.5 py-2 text-xs font-semibold text-slate-700 border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0"
                >
                  Sign Out
                </button>
              )}
            </>
          ) : (
            <>
              <Link
                to="/login"
                className="px-3.5 py-2 text-xs font-semibold text-slate-700 hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
              >
                Login
              </Link>
              <Link
                to="/register"
                className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
              >
                Sign Up
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
          aria-expanded={mobileOpen}
          className="md:hidden rounded-lg p-2 text-slate-700 hover:bg-slate-100"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen ? (
        <div className="md:hidden border-t border-slate-200 bg-white px-4 py-4 space-y-3">
          <div className="flex flex-col space-y-2 text-sm font-medium text-slate-700">
            <Link to="/" onClick={() => setMobileOpen(false)} className="py-1.5">
              Home
            </Link>
            <Link to="/planner" onClick={() => setMobileOpen(false)} className="py-1.5">
              Journey Planner
            </Link>
            <Link to="/routes" onClick={() => setMobileOpen(false)} className="py-1.5">
              Compare Routes
            </Link>
            <Link to="/live" onClick={() => setMobileOpen(false)} className="py-1.5">
              Live Journey
            </Link>
            <Link to="/history" onClick={() => setMobileOpen(false)} className="py-1.5">
              Journey History
            </Link>
            <Link to="/profile" onClick={() => setMobileOpen(false)} className="py-1.5">
              Profile & Settings
            </Link>
          </div>
          <div className="pt-3 border-t border-slate-100 flex items-center gap-3">
            {authUser ? (
              <button
                type="button"
                onClick={() => {
                  logout();
                  setMobileOpen(false);
                }}
                className="w-full py-2 text-sm font-semibold text-slate-700 border border-slate-200 rounded-lg"
              >
                Sign Out ({authUser.name})
              </button>
            ) : (
              <>
                <Link
                  to="/login"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 text-center py-2 text-sm font-semibold text-slate-700 border border-slate-200 rounded-lg"
                >
                  Login
                </Link>
                <Link
                  to="/register"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 text-center py-2 text-sm font-semibold text-white bg-slate-900 rounded-lg"
                >
                  Sign Up
                </Link>
              </>
            )}
          </div>
        </div>
      ) : null}
    </header>
  );
}
