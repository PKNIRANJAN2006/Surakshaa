import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ShieldCheck,
  ArrowRight,
  Footprints,
  Car,
  Bike,
  Bus,
  Gauge,
  Sun,
  BellRing,
  MapPin,
  Users,
  Lock,
} from 'lucide-react';
import Navbar from '../components/navigation/Navbar.jsx';
import Footer from '../components/navigation/Footer.jsx';
import SafetyDisclaimer from '../components/common/SafetyDisclaimer.jsx';
import {
  TRANSPORT_MODES,
  SAMPLE_STATISTICS,
  DEMO_TESTIMONIALS,
} from '../data/sampleRoutes.js';

const MODE_ICONS = {
  walking: Footprints,
  cab: Car,
  scooter: Gauge,
  cycling: Bike,
  transit: Bus,
};

function PortraitImage({ src, alt, name }) {
  const [failed, setFailed] = useState(false);
  const initials = name
    .split(' ')
    .map((p) => p[0])
    .slice(0, 2)
    .join('');

  if (failed) {
    return (
      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-slate-900 text-white font-bold text-sm shrink-0">
        {initials}
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={alt}
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      className="h-12 w-12 rounded-full object-cover border border-slate-200 shrink-0"
    />
  );
}

export default function LandingPage() {
  const navigate = useNavigate();
  const [heroImgFailed, setHeroImgFailed] = useState(false);

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <Navbar isLanding={true} />

      <main className="flex-1">
        {/* Hero Section */}
        <section className="border-b border-slate-200 bg-white">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-12 lg:py-20">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-stretch">
              <div className="lg:col-span-6 flex flex-col justify-center space-y-6">
                <p className="text-xs sm:text-sm font-semibold text-emerald-700">
                  Safety-First Multimodal Navigation · Bengaluru Demo
                </p>

                <h1
                  className="font-display font-extrabold tracking-tight text-slate-900 text-balance leading-[1.08]"
                  style={{ fontSize: 'clamp(2.25rem, 4vw, 3.6rem)' }}
                >
                  Your Journey. Your Safety. Our Priority.
                </h1>

                <p className="text-base sm:text-lg text-slate-600 leading-relaxed max-w-xl">
                  Conventional maps optimize purely for the fewest minutes. SurakshaRoute helps women compare well-lit arterial corridors, staffed transit hubs, and emergency facility proximity—so you can choose a calmer, higher-visibility path even when it adds a few minutes.
                </p>

                <div className="flex flex-wrap items-center gap-3.5 pt-1">
                  <Link
                    to="/planner"
                    className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-6 py-3.5 text-sm font-semibold text-white hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
                  >
                    Plan a Safe Journey
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                  <a
                    href="#safety-features"
                    className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-5 py-3.5 text-sm font-semibold text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0"
                  >
                    Explore Features
                  </a>
                </div>

                <p className="text-xs text-slate-500 max-w-lg leading-relaxed">
                  Note: Estimated Safety Scores in this interactive prototype use sample Bengaluru demonstration data and represent relative estimates, never a safety guarantee.
                </p>
              </div>

              <div className="lg:col-span-6 flex flex-col">
                <div className="relative flex-1 min-h-[320px] lg:min-h-[430px] overflow-hidden rounded-2xl border border-slate-200 bg-slate-900 shadow-sm">
                  {!heroImgFailed ? (
                    <img
                      src="/src/assets/images/hero_safety_navigation_1795626878210.jpg"
                      alt="Illuminated evening city boulevard with wide sidewalks, transit station entrance, and safe pedestrian corridor"
                      referrerPolicy="no-referrer"
                      onError={() => setHeroImgFailed(true)}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="h-full w-full bg-gradient-to-br from-slate-900 via-slate-800 to-emerald-950 flex items-center justify-center p-8 text-white">
                      <div className="text-center space-y-2">
                        <ShieldCheck className="h-10 w-10 text-emerald-400 mx-auto" />
                        <p className="text-sm font-semibold">Bengaluru Safety Corridor Map</p>
                      </div>
                    </div>
                  )}

                  <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-slate-950/90 via-slate-950/55 to-transparent p-5 sm:p-6 text-white">
                    <div className="rounded-xl border border-white/15 bg-slate-950/80 backdrop-blur-sm p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="text-xs text-emerald-300 font-semibold">
                            Sample Route Comparison · Indiranagar to Koramangala
                          </p>
                          <p className="text-sm font-bold mt-0.5">
                            Safety-Prioritized Arterial Corridor
                          </p>
                        </div>
                        <div className="text-right">
                          <p className="font-mono-tabular text-lg font-bold text-emerald-400">
                            88/100
                          </p>
                          <p className="text-[11px] text-slate-300">Est. Safety Score (Demo)</p>
                        </div>
                      </div>
                      <div className="mt-3 pt-2.5 border-t border-white/10 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
                        <span>94% lit streetlamps · 400 m to police post</span>
                        <span className="font-mono-tabular font-semibold text-white">
                          +6 min vs. unlit shortcut
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Supported Transport Modes */}
        <section className="py-14 lg:py-16 border-b border-slate-200 bg-slate-50">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8">
              <div>
                <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
                  Multimodal Safety Across Every Commute
                </h2>
                <p className="mt-2 text-sm sm:text-base text-slate-600 max-w-2xl">
                  Select your travel mode to evaluate corridor lighting, traffic visibility, and transit access tailored to how you move.
                </p>
              </div>
              <Link
                to="/planner"
                className="text-sm font-semibold text-slate-900 hover:text-emerald-700 inline-flex items-center gap-1.5 whitespace-nowrap shrink-0"
              >
                Open Journey Planner
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
              {TRANSPORT_MODES.map((mode) => {
                const Icon = MODE_ICONS[mode.id] || Footprints;
                return (
                  <button
                    key={mode.id}
                    type="button"
                    onClick={() => navigate(`/planner?mode=${mode.id}`)}
                    className="group text-left rounded-xl border border-slate-200 bg-white p-5 hover:border-slate-900 transition-colors flex flex-col justify-between gap-4"
                  >
                    <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-900 text-emerald-400">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <div>
                      <h3 className="text-base font-bold text-slate-900 group-hover:text-emerald-700 transition-colors">
                        {mode.label}
                      </h3>
                      <p className="mt-1.5 text-xs text-slate-600 leading-relaxed">
                        {mode.description}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </section>

        {/* Core Safety Features (Asymmetric Bento Grid) */}
        <section id="safety-features" className="py-16 lg:py-20 border-b border-slate-200 bg-white">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="max-w-2xl mb-10">
              <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 text-balance">
                Transparent Safety Signals, Built for Real Trade-Offs
              </h2>
              <p className="mt-3 text-base text-slate-600 leading-relaxed">
                Instead of opaque ratings, SurakshaRoute surfaces the factors behind every route comparison and keeps emergency controls within one tap during active travel.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="md:col-span-2 rounded-xl border border-slate-200 bg-slate-50/70 p-6 sm:p-8 flex flex-col justify-between gap-6">
                <div className="space-y-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-600 text-white">
                    <Sun className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <h3 className="text-xl font-bold text-slate-900">
                    Lighting, Footfall & Corridor Scoring
                  </h3>
                  <p className="text-sm sm:text-base text-slate-600 leading-relaxed max-w-xl">
                    Compare estimated safety scores side-by-side against the fastest shortcut. See streetlamp coverage percentages, evening storefront activity, and exact extra travel minutes before deciding.
                  </p>
                </div>
                <div className="grid grid-cols-3 gap-4 pt-4 border-t border-slate-200 text-xs sm:text-sm">
                  <div>
                    <p className="text-slate-500">Arterial Lighting</p>
                    <p className="font-mono-tabular font-bold text-slate-900 mt-0.5">Weighted Factor</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Time Budget</p>
                    <p className="font-mono-tabular font-bold text-slate-900 mt-0.5">+5 to +30 min cap</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Output</p>
                    <p className="font-mono-tabular font-bold text-emerald-700 mt-0.5">0–100 Estimate</p>
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-6 sm:p-8 space-y-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-900 text-white">
                  <MapPin className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-lg font-bold text-slate-900">Nearby Safety Facilities</h3>
                <p className="text-sm text-slate-600 leading-relaxed">
                  Toggle police stations, 24/7 hospital emergency rooms, Namma Metro hubs, and lit help kiosks directly along your planned corridor on an interactive OpenStreetMap view.
                </p>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-6 sm:p-8 space-y-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-amber-500 text-white">
                  <BellRing className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-lg font-bold text-slate-900">Route Deviation Detection</h3>
                <p className="text-sm text-slate-600 leading-relaxed">
                  During live monitoring, simulated off-corridor movement triggers an immediate warning prompt to recalculate a safe route, confirm you are safe, or alert trusted contacts.
                </p>
              </div>

              <div className="md:col-span-2 rounded-xl border border-slate-200 bg-slate-900 text-white p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-6">
                <div className="space-y-2.5 max-w-lg">
                  <div className="flex items-center gap-2 text-emerald-400 text-xs font-semibold">
                    <Users className="h-4 w-4" aria-hidden="true" />
                    <span>Trusted Circle & Privacy Controls</span>
                  </div>
                  <h3 className="text-xl font-bold">
                    Always-Accessible SOS & Privacy-First Sharing
                  </h3>
                  <p className="text-sm text-slate-300 leading-relaxed">
                    Configure which contacts receive journey start or deviation notifications, mask your home address in shared links, and test the interactive SOS confirmation workflow safely in demo mode.
                  </p>
                </div>
                <Link
                  to="/live"
                  className="inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-500 transition-colors whitespace-nowrap shrink-0"
                >
                  Try Live Monitor Demo
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* How It Works */}
        <section id="how-it-works" className="py-16 lg:py-20 border-b border-slate-200 bg-slate-50">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="max-w-2xl mb-10">
              <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
                How SurakshaRoute Works
              </h2>
              <p className="mt-2 text-base text-slate-600">
                Three structured steps from route planning to arrival check-in.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="rounded-xl border border-slate-200 bg-white p-6 space-y-2.5">
                <p className="font-mono-tabular text-xs font-semibold text-emerald-700">01. Plan</p>
                <h3 className="text-lg font-bold text-slate-900">Enter Origin, Mode & Time Cap</h3>
                <p className="text-sm text-slate-600 leading-relaxed">
                  Choose your transport mode, departure window, and maximum extra minutes you are willing to spend to avoid unlit shortcuts.
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-6 space-y-2.5">
                <p className="font-mono-tabular text-xs font-semibold text-emerald-700">02. Compare</p>
                <h3 className="text-lg font-bold text-slate-900">Review Estimated Safety Scores</h3>
                <p className="text-sm text-slate-600 leading-relaxed">
                  Inspect fastest vs. safety-prioritized alternatives with transparent pros, caution notes, and nearby police or transit markers.
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-6 space-y-2.5">
                <p className="font-mono-tabular text-xs font-semibold text-emerald-700">03. Monitor</p>
                <h3 className="text-lg font-bold text-slate-900">Track Progress & Stay Connected</h3>
                <p className="text-sm text-slate-600 leading-relaxed">
                  Follow live simulated route progress with deviation warnings, trusted-contact check-ins, and one-tap SOS demo confirmation.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Sample Statistics & Demo Testimonials */}
        <section id="about" className="py-16 lg:py-20 bg-white">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-16">
            <div>
              <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-8">
                <div>
                  <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
                    Sample Bengaluru Corridor Benchmarks
                  </h2>
                  <p className="mt-1.5 text-sm text-slate-600">
                    Clearly labeled demonstration metrics illustrating how safety-prioritized routing evaluates urban corridors.
                  </p>
                </div>
                <span className="text-xs font-medium text-slate-500">
                  Sample Demonstration Data
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                {SAMPLE_STATISTICS.map((stat) => (
                  <div
                    key={stat.id}
                    className="rounded-xl border border-slate-200 bg-slate-50/70 p-5 space-y-1.5"
                  >
                    <p className="font-mono-tabular text-3xl font-extrabold text-slate-900">
                      {stat.value}
                    </p>
                    <p className="text-sm font-bold text-slate-800">{stat.label}</p>
                    <p className="text-xs text-slate-600 leading-relaxed">{stat.context}</p>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-8">
                <div>
                  <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
                    Commuter Perspectives
                  </h2>
                  <p className="mt-1.5 text-sm text-slate-600">
                    Fictional demo scenarios illustrating how women evaluate evening routes across Bengaluru.
                  </p>
                </div>
                <span className="text-xs font-medium text-slate-500">
                  Fictional Demo Content
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {DEMO_TESTIMONIALS.map((item) => (
                  <blockquote
                    key={item.id}
                    className="rounded-xl border border-slate-200 bg-white p-6 sm:p-7 flex flex-col justify-between gap-5"
                  >
                    <p className="text-sm sm:text-base text-slate-700 leading-relaxed">
                      “{item.quote}”
                    </p>
                    <footer className="flex items-center gap-3.5 pt-4 border-t border-slate-100">
                      <PortraitImage src={item.avatar} alt={item.name} name={item.name} />
                      <div>
                        <p className="text-sm font-bold text-slate-900">{item.name}</p>
                        <p className="text-xs text-slate-500">{item.role}</p>
                      </div>
                    </footer>
                  </blockquote>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50 p-6 sm:p-8 flex flex-col md:flex-row md:items-center justify-between gap-6">
              <div className="space-y-2 max-w-2xl">
                <div className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700">
                  <Lock className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                  <span>FastAPI & PostgreSQL Ready Architecture</span>
                </div>
                <h3 className="text-xl font-bold text-slate-900">
                  Ready to test safety-first navigation on the Bengaluru map?
                </h3>
                <p className="text-sm text-slate-600">
                  Start planning a multimodal journey right away—no API key required in demo mode.
                </p>
              </div>
              <Link
                to="/planner"
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 px-6 py-3 text-sm font-semibold text-white hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
              >
                Plan a Safe Journey
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>

            <SafetyDisclaimer />
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}
