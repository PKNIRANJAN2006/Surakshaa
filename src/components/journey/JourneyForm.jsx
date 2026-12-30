import React, { useState, useEffect } from 'react';
import { ArrowUpDown, Crosshair, Search, Clock, Calendar } from 'lucide-react';
import PlaceInput, { CURRENT_LOCATION_LABEL } from './PlaceInput.jsx';
import TransportSelector from './TransportSelector.jsx';
import { BENGALURU_LOCATIONS, QUICK_CORRIDORS } from '../../data/sampleRoutes.js';
import { IS_DEMO_MODE, searchPlaces } from '../../services/api.js';

function defaultTravelTime() {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16); // local time, as the date-time field expects
}

const EXTRA_TIME_OPTIONS = [5, 10, 15, 20, 30];

export default function JourneyForm({
  initialValues,
  onSearch,
  isSearching = false,
  onUseCurrentLocation,
}) {
  // Real accounts start with empty boxes; sample places belong to the offline demo only.
  const [source, setSource] = useState(initialValues?.source || '');
  const [destination, setDestination] = useState(initialValues?.destination || '');
  const [locating, setLocating] = useState(false);
  // Last real GPS fix: used only to rank place suggestions (nearest first).
  const [homeCoords, setHomeCoords] = useState(null);
  const [mode, setMode] = useState(initialValues?.mode || 'walking');
  const [travelDateTime, setTravelDateTime] = useState(
    initialValues?.travelDateTime || defaultTravelTime()
  );
  const [maxExtraMinutes, setMaxExtraMinutes] = useState(
    initialValues?.maxExtraMinutes || 15
  );
  const [sourceCoords, setSourceCoords] = useState(null);
  const [destinationCoords, setDestinationCoords] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    if (initialValues?.mode) {
      setMode(initialValues.mode);
    }
    // A place set from outside (a saved search, a shortcut) comes with its own exact point, or none.
    // Never keep the point of a different place that was typed before.
    if (initialValues?.source) {
      setSource(initialValues.source);
      setSourceCoords(initialValues.sourceCoords || null);
    }
    if (initialValues?.destination) {
      setDestination(initialValues.destination);
      setDestinationCoords(initialValues.destinationCoords || null);
    }
  }, [initialValues?.mode, initialValues?.source, initialValues?.destination]);

  const handleSwap = () => {
    setSource(destination);
    setDestination(source);
    setSourceCoords(destinationCoords);
    setDestinationCoords(sourceCoords);
    setError('');
  };

  const handleCurrentLocation = () => {
    setError('');

    // Offline demo: no backend and no real map, so use a fixed sample place.
    if (IS_DEMO_MODE) {
      const demoSpot = 'Indiranagar Metro Station';
      setSource(demoSpot);
      setSourceCoords(null);
      onUseCurrentLocation?.({ demo: true, name: demoSpot });
      return;
    }

    if (!navigator.geolocation) {
      setError('This browser cannot share your location. Type a starting point instead.');
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        // Exact GPS fix: sent to the server as coordinates, so no place-name lookup can move it.
        setSource(CURRENT_LOCATION_LABEL);
        setSourceCoords([pos.coords.latitude, pos.coords.longitude]);
        setHomeCoords([pos.coords.latitude, pos.coords.longitude]);
        setLocating(false);
        onUseCurrentLocation?.({ demo: false, accuracyMeters: pos.coords.accuracy });
      },
      (err) => {
        setLocating(false);
        setError(
          err.code === 1
            ? 'Location permission was denied. Allow location for this site in your browser, or type a starting point.'
            : 'Could not get your location. Check that GPS is on and you have signal, or type a starting point.'
        );
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  };

  const handleApplyPreset = (corridor) => {
    setSource(corridor.source);
    setDestination(corridor.destination);
    setSourceCoords(null);
    setDestinationCoords(null);
    setError('');
    onSearch({
      source: corridor.source,
      destination: corridor.destination,
      sourceCoords: null,
      destinationCoords: null,
      mode,
      travelDateTime,
      maxExtraMinutes,
    });
  };

  /**
   * A place typed without picking a suggestion has no exact point. Look it up here: one match is
   * used as it is, several matches ask the traveller to choose, so we never guess between them.
   */
  const pin = async (text, coords, which) => {
    if (coords || IS_DEMO_MODE) return { coords, text };
    let res;
    try {
      res = await searchPlaces(text, homeCoords);
    } catch {
      return { coords: null, text }; // lookup not possible right now: let the server try
    }
    if (res.enabled === false) return { coords: null, text };
    const places = res.places || [];
    if (places.length === 0) {
      throw new Error(`Could not find "${text}" (${which}). Add the area or city, for example "${text}, Bengaluru".`);
    }
    if (places.length === 1) return { coords: [places[0].lat, places[0].lon], text: places[0].label };
    throw new Error(
      `"${text}" (${which}) matches several places: ${places.slice(0, 3).map((p) => p.label).join(' | ')}. ` +
        'Pick the right one from the list under the box.'
    );
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!source.trim() || !destination.trim()) {
      setError('Please enter both a starting location and destination.');
      return;
    }
    if (source.trim().toLowerCase() === destination.trim().toLowerCase()) {
      setError('Starting location and destination must be different.');
      return;
    }
    setError('');
    let from;
    let to;
    try {
      from = await pin(source.trim(), sourceCoords, 'start');
      to = await pin(destination.trim(), destinationCoords, 'destination');
    } catch (err) {
      setError(err.message);
      return;
    }
    if (from.coords && !sourceCoords) {
      setSource(from.text);
      setSourceCoords(from.coords);
    }
    if (to.coords && !destinationCoords) {
      setDestination(to.text);
      setDestinationCoords(to.coords);
    }
    onSearch({
      source: from.text,
      destination: to.text,
      sourceCoords: from.coords,
      destinationCoords: to.coords,
      mode,
      travelDateTime,
      maxExtraMinutes: Number(maxExtraMinutes),
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <div className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <label htmlFor="sr-source" className="text-xs font-semibold text-slate-700">
            Starting Location
          </label>
          <button
            type="button"
            onClick={handleCurrentLocation}
            disabled={locating}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700 hover:text-emerald-800 disabled:opacity-60 transition-colors whitespace-nowrap shrink-0"
          >
            <Crosshair className="h-3.5 w-3.5" />
            {locating
              ? 'Finding you…'
              : IS_DEMO_MODE
                ? 'Use Current Location (Demo)'
                : 'Use my current location'}
          </button>
        </div>

        <div className="relative flex flex-col gap-2.5">
          <PlaceInput
            id="sr-source"
            near={homeCoords}
            picked={Boolean(sourceCoords)}
            listId="bengaluru-locations-list"
            value={source}
            onChange={(text, coords) => {
              setSource(text);
              setSourceCoords(coords);
            }}
            placeholder="e.g., Indiranagar Metro Station"
          />

          <div className="flex items-center justify-between gap-3">
            <label htmlFor="sr-destination" className="text-xs font-semibold text-slate-700">
              Destination
            </label>
            <button
              type="button"
              onClick={handleSwap}
              aria-label="Swap starting location and destination"
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 transition-colors whitespace-nowrap shrink-0"
            >
              <ArrowUpDown className="h-3.5 w-3.5" />
              Swap
            </button>
          </div>

          <PlaceInput
            id="sr-destination"
            near={homeCoords}
            picked={Boolean(destinationCoords)}
            listId="bengaluru-locations-list"
            value={destination}
            onChange={(text, coords) => {
              setDestination(text);
              setDestinationCoords(coords);
            }}
            placeholder="e.g., Koramangala 4th Block"
          />
        </div>

        <datalist id="bengaluru-locations-list">
          {BENGALURU_LOCATIONS.map((loc) => (
            <option key={loc.id} value={loc.name}>
              {loc.area}
            </option>
          ))}
        </datalist>
      </div>

      <div className="space-y-2">
        <span className="block text-xs font-semibold text-slate-700">Transport Mode</span>
        <TransportSelector value={mode} onChange={setMode} />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div className="space-y-1.5">
          <label
            htmlFor="sr-datetime"
            className="flex items-center gap-1.5 text-xs font-semibold text-slate-700"
          >
            <Calendar className="h-3.5 w-3.5 text-slate-500" />
            Travel Date & Time
          </label>
          <input
            id="sr-datetime"
            type="datetime-local"
            value={travelDateTime}
            onChange={(e) => setTravelDateTime(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs sm:text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
          />
        </div>

        <div className="space-y-1.5">
          <label
            htmlFor="sr-extra-time"
            className="flex items-center gap-1.5 text-xs font-semibold text-slate-700"
          >
            <Clock className="h-3.5 w-3.5 text-slate-500" />
            Max Extra Travel Time
          </label>
          <select
            id="sr-extra-time"
            value={maxExtraMinutes}
            onChange={(e) => setMaxExtraMinutes(Number(e.target.value))}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs sm:text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
          >
            {EXTRA_TIME_OPTIONS.map((mins) => (
              <option key={mins} value={mins}>
                Up to +{mins} min for safer route
              </option>
            ))}
          </select>
        </div>
      </div>

      {error ? (
        <p role="alert" className="text-xs font-medium text-red-600">
          {error}
        </p>
      ) : null}

      <button
        type="submit"
        disabled={isSearching}
        className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 px-5 py-3 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60 transition-colors whitespace-nowrap"
      >
        <Search className="h-4 w-4" />
        {isSearching ? 'Evaluating Routes...' : 'Search Safe Routes'}
      </button>

      <div className="pt-2 border-t border-slate-200/80 space-y-2">
        <p className="text-xs font-medium text-slate-500">Quick Bengaluru Demo Corridors</p>
        <div className="flex flex-wrap gap-1.5">
          {QUICK_CORRIDORS.map((corridor) => (
            <button
              key={corridor.id}
              type="button"
              onClick={() => handleApplyPreset(corridor)}
              className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 hover:border-slate-300 transition-colors text-left"
            >
              {corridor.label}
            </button>
          ))}
        </div>
      </div>
    </form>
  );
}