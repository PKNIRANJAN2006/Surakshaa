import React from 'react';
import { Link } from 'react-router-dom';
import { ShieldCheck } from 'lucide-react';

export default function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-slate-950 text-slate-300">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-12">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-8">
          <div className="md:col-span-2 space-y-3">
            <div className="flex items-center gap-2 text-white font-extrabold text-lg">
              <ShieldCheck className="h-5 w-5 text-emerald-400" aria-hidden="true" />
              <span>SurakshaRoute</span>
            </div>
            <p className="text-sm text-slate-400 max-w-md leading-relaxed">
              Safety-first multimodal route planning and live journey monitoring prototype. Built to help commuters compare well-lit, transit-connected corridors over unlit shortcuts.
            </p>
            <p className="text-xs text-slate-400 leading-relaxed max-w-lg">
              Safety Notice: Estimated Safety Scores and Bengaluru facility locations in this frontend demonstration use sample data. Scores are estimates, never safety guarantees, and demo SOS actions do not contact real emergency dispatch.
            </p>
          </div>

          <div className="space-y-2.5">
            <h3 className="text-xs font-semibold text-white">Navigation</h3>
            <ul className="space-y-2 text-sm text-slate-400">
              <li>
                <Link to="/planner" className="hover:text-white transition-colors">
                  Journey Planner
                </Link>
              </li>
              <li>
                <Link to="/routes" className="hover:text-white transition-colors">
                  Route Comparison
                </Link>
              </li>
              <li>
                <Link to="/live" className="hover:text-white transition-colors">
                  Live Journey Monitor
                </Link>
              </li>
              <li>
                <Link to="/history" className="hover:text-white transition-colors">
                  Journey History
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-2.5">
            <h3 className="text-xs font-semibold text-white">Privacy & Contact</h3>
            <ul className="space-y-2 text-sm text-slate-400">
              <li>
                <Link to="/profile" className="hover:text-white transition-colors">
                  Privacy & Trusted Contacts
                </Link>
              </li>
              <li>support@suraksharoute.demo</li>
              <li>Bengaluru Safety Mobility Lab (Demo)</li>
              <li>LocalStorage Demo Persistence</li>
            </ul>
          </div>
        </div>

        <div className="mt-10 pt-6 border-t border-slate-800 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 text-xs text-slate-400">
          <p>© {new Date().getFullYear()} SurakshaRoute. Multimodal Safety Navigation Prototype.</p>
          <p>Map tiles &copy; OpenStreetMap contributors.</p>
        </div>
      </div>
    </footer>
  );
}
