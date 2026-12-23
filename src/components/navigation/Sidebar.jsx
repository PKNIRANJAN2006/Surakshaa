import React from 'react';
import { NavLink, Link } from 'react-router-dom';
import {
  Map,
  GitCompare,
  Navigation,
  History,
  UserCog,
  ArrowLeft,
  ShieldAlert,
} from 'lucide-react';
import { useApp } from '../../context/AppContext.jsx';

const NAV_ITEMS = [
  { to: '/planner', label: 'Journey Planner', icon: Map },
  { to: '/routes', label: 'Route Comparison', icon: GitCompare },
  { to: '/live', label: 'Live Journey', icon: Navigation },
  { to: '/history', label: 'Journey History', icon: History },
  { to: '/profile', label: 'Profile & Safety', icon: UserCog },
];

export default function Sidebar() {
  const { selectedRoute, searchResult } = useApp();

  return (
    <aside
      aria-label="Workspace navigation"
      className="hidden lg:flex lg:w-64 lg:flex-col lg:shrink-0 border-r border-slate-200 bg-white"
    >
      <div className="flex flex-1 flex-col justify-between p-4">
        <div className="space-y-6">
          <div className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors whitespace-nowrap ${
                      isActive
                        ? 'bg-slate-900 text-white font-semibold'
                        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </div>

          {selectedRoute && searchResult ? (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 space-y-2">
              <p className="text-xs font-semibold text-slate-500">Active Corridor</p>
              <p className="text-xs font-bold text-slate-900 leading-snug">
                {searchResult?.source?.label} → {searchResult?.destination?.label}
              </p>
              <div className="flex items-center justify-between text-xs text-slate-600 pt-1">
                <span>Est. Score</span>
                <span className="font-mono-tabular font-bold text-emerald-700">
                  {selectedRoute.estimatedSafetyScore}/100
                </span>
              </div>
              <Link
                to="/live"
                className="mt-1 inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-red-600 px-3 py-2 text-xs font-semibold text-white hover:bg-red-700 transition-colors whitespace-nowrap"
              >
                <ShieldAlert className="h-3.5 w-3.5" />
                Live SOS & Monitor
              </Link>
            </div>
          ) : null}
        </div>

        <div className="pt-4 border-t border-slate-100">
          <Link
            to="/"
            className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Homepage
          </Link>
        </div>
      </div>
    </aside>
  );
}
