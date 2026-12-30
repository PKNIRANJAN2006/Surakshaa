import {
  readStorage,
  writeStorage,
  STORAGE_KEYS,
  getAuthToken,
  setAuthToken,
} from '../utils/storage.js';
import {
  DEFAULT_USER_PROFILE,
  INITIAL_TRUSTED_CONTACTS,
} from '../data/sampleContacts.js';
import { INITIAL_SAMPLE_JOURNEYS } from '../data/sampleJourneys.js';
import { buildSampleRouteSearch, findSamplePlaces } from '../data/sampleRoutes.js';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

/**
 * With no backend configured the app runs as a self-contained demo using
 * sample data. When a backend URL is set, real sign-in is required.
 */
export const IS_DEMO_MODE = !API_BASE_URL;

/** Fired when the server says the current session is no longer valid. */
export const UNAUTHORIZED_EVENT = 'suraksha:unauthorized';

const REQUEST_TIMEOUT_MS = 10000;

function formatRetry(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) return '';
  if (seconds < 90) return ` Try again in ${seconds} seconds.`;
  return ` Try again in about ${Math.ceil(seconds / 60)} minutes.`;
}

function errorMessageFrom(data, response) {
  if (data && typeof data.detail === 'string') return data.detail;
  if (data && data.detail) return 'The request could not be processed.';
  return `Request failed with status ${response.status}`;
}

async function requestWithFallback(endpoint, options = {}, fallbackFn) {
  if (IS_DEMO_MODE) {
    await new Promise((resolve) => setTimeout(resolve, 260));
    return {
      ...(await fallbackFn()),
      _source: 'demo-fallback',
    };
  }

  const token = getAuthToken();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  const headers = { ...(options.headers || {}) };
  // Only send Content-Type when there is a body; it avoids needless CORS preflights on GETs.
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${endpoint}`, {
      ...options,
      headers,
      signal: controller.signal,
    });
  } catch {
    throw new Error('Unable to reach the server. Check your connection and try again.');
  } finally {
    clearTimeout(timer);
  }

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    if (response.status === 401 && token && endpoint !== '/api/auth/login') {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    }
    let message = errorMessageFrom(data, response);
    if (response.status === 429) {
      message += formatRetry(Number(response.headers.get('Retry-After')));
    }
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }

  return {
    ...data,
    _source: 'fastapi-backend',
  };
}

/* ---------------------------------------------------------------------------
 * Routes
 * ------------------------------------------------------------------------- */

/** POST /api/routes/search */
export async function searchRoutes(searchParams) {
  return requestWithFallback(
    '/api/routes/search',
    {
      method: 'POST',
      body: JSON.stringify(searchParams),
    },
    () => {
      const result = buildSampleRouteSearch(searchParams);
      writeStorage(STORAGE_KEYS.LAST_SEARCH, result);
      return result;
    }
  );
}

/* ---------------------------------------------------------------------------
 * Journeys
 * ------------------------------------------------------------------------- */

/** GET /api/journeys/active — the signed-in user's running journey, or {journey: null}. */
export async function getActiveJourney() {
  return requestWithFallback('/api/journeys/active', { method: 'GET' }, () => ({ journey: null }));
}

/** POST /api/journeys/start */
export async function startJourney(journeyPayload) {
  return requestWithFallback(
    '/api/journeys/start',
    {
      method: 'POST',
      body: JSON.stringify(journeyPayload),
    },
    () => {
      const journeyRecord = {
        id: `jrn-${Date.now()}`,
        startedAt: new Date().toISOString(),
        status: 'In Progress (Demo)',
        ...journeyPayload,
      };
      return { journey: journeyRecord, isDemo: true };
    }
  );
}

/** GET /api/journeys/:id */
export async function getJourneyById(journeyId) {
  return requestWithFallback(
    `/api/journeys/${encodeURIComponent(journeyId)}`,
    { method: 'GET' },
    () => {
      const journeys = readStorage(STORAGE_KEYS.JOURNEYS, INITIAL_SAMPLE_JOURNEYS);
      const found = journeys.find((j) => j.id === journeyId) || journeys[0];
      return { journey: found };
    }
  );
}

/** POST /api/journeys/:id/report */
export async function reportJourneyIssue(journeyId, reportPayload) {
  return requestWithFallback(
    `/api/journeys/${encodeURIComponent(journeyId)}/report`,
    {
      method: 'POST',
      body: JSON.stringify(reportPayload),
    },
    () => ({
      reportId: `rep-${Date.now()}`,
      journeyId,
      receivedAt: new Date().toISOString(),
      status: 'Logged in Demo Session',
      ...reportPayload,
    })
  );
}

/** POST /api/journeys/complete */
export async function completeJourney(journeyPayload) {
  return requestWithFallback(
    '/api/journeys/complete',
    {
      method: 'POST',
      // The server only needs the id; it decides the status and timestamps itself.
      body: JSON.stringify({ id: journeyPayload?.id }),
    },
    () => ({
      journey: {
        ...journeyPayload,
        status: 'Completed',
        completedAt: new Date().toISOString(),
      },
      isDemo: true,
    })
  );
}

/** GET /api/journeys */
export async function getJourneys() {
  return requestWithFallback(
    '/api/journeys',
    { method: 'GET' },
    () => ({
      journeys: [],
      count: 0,
    })
  );
}

/* ---------------------------------------------------------------------------
 * Profile
 * ------------------------------------------------------------------------- */

/** GET /api/user/profile */
export async function getUserProfile() {
  return requestWithFallback(
    '/api/user/profile',
    { method: 'GET' },
    () => ({
      profile: readStorage(STORAGE_KEYS.PROFILE, DEFAULT_USER_PROFILE),
      contacts: readStorage(STORAGE_KEYS.CONTACTS, INITIAL_TRUSTED_CONTACTS),
    })
  );
}

/** PUT /api/user/profile */
export async function updateUserProfile(profilePayload) {
  return requestWithFallback(
    '/api/user/profile',
    {
      method: 'PUT',
      body: JSON.stringify(profilePayload),
    },
    () => {
      if (profilePayload.profile) {
        writeStorage(STORAGE_KEYS.PROFILE, profilePayload.profile);
      }
      if (profilePayload.contacts) {
        writeStorage(STORAGE_KEYS.CONTACTS, profilePayload.contacts);
      }
      return {
        success: true,
        profile: profilePayload.profile || readStorage(STORAGE_KEYS.PROFILE, DEFAULT_USER_PROFILE),
        contacts: profilePayload.contacts || readStorage(STORAGE_KEYS.CONTACTS, INITIAL_TRUSTED_CONTACTS),
      };
    }
  );
}

/* ---------------------------------------------------------------------------
 * Authentication & account
 * ------------------------------------------------------------------------- */

function requireBackend() {
  throw new Error('This action needs the backend. Set VITE_API_BASE_URL and start the API.');
}

/** POST /api/auth/register */
export async function registerUser(details) {
  return requestWithFallback(
    '/api/auth/register',
    { method: 'POST', body: JSON.stringify(details) },
    requireBackend
  );
}

/** POST /api/auth/login — stores the access token on success. */
export async function loginUser(credentials) {
  const result = await requestWithFallback(
    '/api/auth/login',
    { method: 'POST', body: JSON.stringify(credentials) },
    requireBackend
  );
  setAuthToken(result.access_token);
  return result;
}

/** POST /api/auth/refresh — swaps the token for a fresh one. */
export async function refreshSession() {
  const result = await requestWithFallback(
    '/api/auth/refresh',
    { method: 'POST' },
    () => ({})
  );
  if (result.access_token) setAuthToken(result.access_token);
  return result;
}

/** POST /api/auth/logout — signs out on every device. Failures are not fatal. */
export async function logoutUser() {
  try {
    await requestWithFallback('/api/auth/logout', { method: 'POST' }, () => ({}));
  } catch {
    // The local session is cleared regardless.
  }
}

/** POST /api/auth/change-password */
export async function changePassword({ currentPassword, newPassword }) {
  const result = await requestWithFallback(
    '/api/auth/change-password',
    { method: 'POST', body: JSON.stringify({ currentPassword, newPassword }) },
    requireBackend
  );
  if (result.access_token) setAuthToken(result.access_token);
  return result;
}

/** DELETE /api/user/account — permanently removes the account and its data. */
export async function deleteAccount(password) {
  return requestWithFallback(
    '/api/user/account',
    { method: 'DELETE', body: JSON.stringify({ password }) },
    requireBackend
  );
}

/* ---------------------------------------------------------------------------
 * Maps, contact verification, live tracking and SOS (real backend only)
 * ------------------------------------------------------------------------- */

/** GET /api/places/search?q= — suggestions for the place boxes. Empty in demo mode. */
export async function searchPlaces(query, near) {
  if (IS_DEMO_MODE) {
    // Offline demo: suggest only the built-in sample places, so every pin is a real, known spot.
    return { places: findSamplePlaces(query), enabled: true };
  }
  // `near` = [lat, lon]: the server then prefers places close to that point.
  const bias = Array.isArray(near) && near.length === 2 ? `&lat=${near[0]}&lon=${near[1]}` : '';
  return requestWithFallback(`/api/places/search?q=${encodeURIComponent(query)}${bias}`, { method: 'GET' }, requireBackend);
}

/** POST /api/contacts/:id/verification — texts a 6-digit code to the contact. */
export async function sendContactCode(contactId) {
  return requestWithFallback(
    `/api/contacts/${encodeURIComponent(contactId)}/verification`,
    { method: 'POST', body: JSON.stringify({}) },
    requireBackend
  );
}

/** POST /api/contacts/:id/verification/confirm */
export async function confirmContactCode(contactId, code) {
  return requestWithFallback(
    `/api/contacts/${encodeURIComponent(contactId)}/verification/confirm`,
    { method: 'POST', body: JSON.stringify({ code }) },
    requireBackend
  );
}

/** POST /api/journeys/:id/location */
export async function postJourneyLocation(journeyId, fix) {
  return requestWithFallback(
    `/api/journeys/${encodeURIComponent(journeyId)}/location`,
    { method: 'POST', body: JSON.stringify(fix) },
    requireBackend
  );
}

/** POST /api/journeys/:id/sos — texts verified contacts. Does NOT call emergency services. */
export async function triggerSos(journeyId, position) {
  return requestWithFallback(
    `/api/journeys/${encodeURIComponent(journeyId)}/sos`,
    { method: 'POST', body: JSON.stringify(position || {}) },
    requireBackend
  );
}

/** POST /api/journeys/:id/share */
export async function startSharing(journeyId) {
  return requestWithFallback(
    `/api/journeys/${encodeURIComponent(journeyId)}/share`,
    { method: 'POST', body: JSON.stringify({}) },
    requireBackend
  );
}

/** DELETE /api/journeys/:id/share */
export async function stopSharing(journeyId) {
  return requestWithFallback(
    `/api/journeys/${encodeURIComponent(journeyId)}/share`,
    { method: 'DELETE' },
    requireBackend
  );
}

/** GET /api/track/:token — public, no sign-in and no stored token is sent. */
export async function getTrackingView(token) {
  if (IS_DEMO_MODE) throw new Error('Tracking links need the backend.');
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/track/${encodeURIComponent(token)}`, { cache: 'no-store' });
  } catch {
    const error = new Error('Unable to reach the server.');
    error.status = 0;
    throw error;
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(
      response.status === 404 || response.status === 422
        ? 'This tracking link is not valid or has expired.'
        : 'Could not load the tracking page.'
    );
    error.status = response.status;
    throw error;
  }
  return data;
}