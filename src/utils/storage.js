const KEYS = {
  AUTH_USER: 'suraksha_auth_user_v1',
  AUTH_TOKEN: 'suraksha_auth_token',
  PROFILE: 'suraksha_profile_v1',
  CONTACTS: 'suraksha_contacts_v1',
  JOURNEYS: 'suraksha_journeys_v1',
  LAST_SEARCH: 'suraksha_last_search_v1',
  ACTIVE_ROUTE: 'suraksha_active_route_v1',
};

export function readStorage(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw);
  } catch {
    return fallback;
  }
}

export function writeStorage(key, value) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota errors in restricted iframe environments
  }
}

export function removeStorage(key) {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // Ignore
  }
}

export const STORAGE_KEYS = KEYS;

/* ---------------------------------------------------------------------------
 * Auth token helpers
 * ------------------------------------------------------------------------- */

export function getAuthToken() {
  try {
    return window.localStorage.getItem(KEYS.AUTH_TOKEN);
  } catch {
    return null;
  }
}

export function setAuthToken(token) {
  try {
    window.localStorage.setItem(KEYS.AUTH_TOKEN, token);
  } catch {
    // Ignore
  }
}

/** Reads the `exp` claim (seconds since epoch) without verifying the signature. */
function readTokenExpiry(token) {
  try {
    const payload = token.split('.')[1];
    const json = atob(payload.replace(/-/g, '+').replace(/_/g, '/'));
    const exp = JSON.parse(json).exp;
    return typeof exp === 'number' ? exp : null;
  } catch {
    return null;
  }
}

/** Seconds until the token expires (negative if already expired, null if unreadable). */
export function tokenSecondsLeft(token) {
  if (!token) return null;
  const exp = readTokenExpiry(token);
  return exp === null ? null : exp - Math.floor(Date.now() / 1000);
}

export function hasValidToken() {
  const left = tokenSecondsLeft(getAuthToken());
  return left !== null && left > 0;
}

/**
 * Removes the token and every piece of personal data the app keeps in this
 * browser. Called on sign-out and when a session expires, so profile details,
 * trusted contacts and journey history don't linger on a shared device.
 */
export function clearAllSessionData() {
  Object.values(KEYS).forEach((key) => removeStorage(key));
}
