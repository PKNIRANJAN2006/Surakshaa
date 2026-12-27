import React, { useEffect, useId, useRef, useState } from 'react';
import { MapPin } from 'lucide-react';
import { searchPlaces, IS_DEMO_MODE } from '../../services/api.js';

const MIN_CHARS = 3;
const DEBOUNCE_MS = 350;

/** Label put in the box when the start is the device's GPS position (no place lookup needed). */
export const CURRENT_LOCATION_LABEL = 'My current location';

/**
 * Text box with place suggestions from the backend geocoder. Picking a suggestion keeps its
 * coordinates, so the route search needs no second lookup. Typing again clears them.
 */
export default function PlaceInput({ id, value, onChange, placeholder, listId, near = null, picked = true }) {
  const [suggestions, setSuggestions] = useState([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [unavailable, setUnavailable] = useState(false);
  const skipNext = useRef(false);
  const listboxId = useId();

  useEffect(() => {
    if (IS_DEMO_MODE || skipNext.current) {
      skipNext.current = false;
      return undefined;
    }
    const text = value.trim();
    if (text === CURRENT_LOCATION_LABEL) {
      setSuggestions([]);
      setOpen(false);
      return undefined;
    }
    if (text.length < MIN_CHARS) {
      setSuggestions([]);
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const res = await searchPlaces(text, near);
        if (cancelled) return;
        setUnavailable(res.enabled === false);
        setSuggestions(res.places || []);
        setOpen((res.places || []).length > 0);
        setActive(-1);
      } catch {
        if (!cancelled) setSuggestions([]);
      }
    }, DEBOUNCE_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [value, near?.[0], near?.[1]]);

  const pick = (place) => {
    skipNext.current = true;
    onChange(place.label, [place.lat, place.lon]);
    setOpen(false);
    setSuggestions([]);
  };

  const onKeyDown = (e) => {
    if (!open || suggestions.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => (i + 1) % suggestions.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => (i <= 0 ? suggestions.length - 1 : i - 1));
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault();
      pick(suggestions[active]);
    } else if (e.key === 'Escape') {
      setOpen(false);
    }
  };

  return (
    <div className="relative">
      <input
        id={id}
        type="text"
        role="combobox"
        aria-expanded={open}
        aria-controls={listboxId}
        aria-autocomplete="list"
        autoComplete="off"
        list={IS_DEMO_MODE || unavailable ? listId : undefined}
        value={value}
        onChange={(e) => onChange(e.target.value, null)}
        onKeyDown={onKeyDown}
        onFocus={() => suggestions.length > 0 && setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        placeholder={placeholder}
        className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
      />
      {!picked && !open && suggestions.length > 0 && value.trim() !== CURRENT_LOCATION_LABEL ? (
        <p className="mt-1 text-xs font-medium text-amber-800">
          Pick one of the suggestions so the pin lands on the exact place.
        </p>
      ) : null}
      {open && suggestions.length > 0 ? (
        <ul
          id={listboxId}
          role="listbox"
          className="absolute z-30 mt-1 max-h-64 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
        >
          {suggestions.map((place, i) => (
            <li
              key={`${place.lat},${place.lon},${place.label}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(place);
              }}
              className={`flex cursor-pointer items-start gap-2 px-3 py-2 text-sm text-slate-800 ${
                i === active ? 'bg-slate-100' : 'hover:bg-slate-50'
              }`}
            >
              <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
              <span>{place.label}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}