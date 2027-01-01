import React, {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  useRef,
} from 'react';
import { buildSampleRouteSearch } from '../data/sampleRoutes.js';
import { INITIAL_SAMPLE_JOURNEYS } from '../data/sampleJourneys.js';
import { DEFAULT_USER_PROFILE, INITIAL_TRUSTED_CONTACTS } from '../data/sampleContacts.js';
import {
  searchRoutes as apiSearchRoutes,
  startJourney as apiStartJourney,
  getUserProfile as apiGetUserProfile,
  updateUserProfile as apiUpdateUserProfile,
  getJourneys as apiGetJourneys,
  getActiveJourney as apiGetActiveJourney,
  loginUser as apiLoginUser,
  registerUser as apiRegisterUser,
  logoutUser as apiLogoutUser,
  refreshSession as apiRefreshSession,
  changePassword as apiChangePassword,
  deleteAccount as apiDeleteAccount,
  IS_DEMO_MODE,
  UNAUTHORIZED_EVENT,
} from '../services/api.js';
import {
  readStorage,
  writeStorage,
  removeStorage,
  STORAGE_KEYS,
  getAuthToken,
  hasValidToken,
  tokenSecondsLeft,
  clearAllSessionData,
} from '../utils/storage.js';

const AppContext = createContext(null);

// Refresh the access token when less than this many seconds are left.
const REFRESH_WHEN_SECONDS_LEFT = 10 * 60;
const SESSION_CHECK_INTERVAL_MS = 60 * 1000;

// With a real backend, start from empty data instead of the sample persona so a
// new account never briefly shows someone else's demo details.
const BLANK_PROFILE = {
  id: '',
  fullName: '',
  email: '',
  phone: '',
  city: '',
  emergencyNote: '',
  preferredMode: 'walking',
  maxAdditionalMinutes: 15,
  safetyPreferences: {},
  notificationPreferences: {},
  privacyPreferences: {},
};

/** Current local time in the format a datetime-local field expects (YYYY-MM-DDTHH:mm). */
function localNowInput() {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

const emptyProfile = () => (IS_DEMO_MODE ? DEFAULT_USER_PROFILE : BLANK_PROFILE);
const emptyContacts = () => (IS_DEMO_MODE ? INITIAL_TRUSTED_CONTACTS : []);
const emptyJourneys = () => (IS_DEMO_MODE ? INITIAL_SAMPLE_JOURNEYS : []);

function loadInitialAuthUser() {
  const saved = readStorage(STORAGE_KEYS.AUTH_USER, null);
  if (!saved) return null;
  if (saved.isDemoSession) {
    if (IS_DEMO_MODE) return saved;
  } else if (hasValidToken()) {
    return saved;
  }
  // Stale or expired session: don't leave personal data behind.
  clearAllSessionData();
  return null;
}

export function AppProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const [authUser, setAuthUser] = useState(loadInitialAuthUser);
  const [profile, setProfile] = useState(() => readStorage(STORAGE_KEYS.PROFILE, emptyProfile()));
  const [contacts, setContacts] = useState(() =>
    readStorage(STORAGE_KEYS.CONTACTS, emptyContacts())
  );
  const [journeys, setJourneys] = useState(() =>
    readStorage(STORAGE_KEYS.JOURNEYS, emptyJourneys())
  );

  const [searchParams, setSearchParams] = useState(() =>
    IS_DEMO_MODE
      ? {
          source: 'Indiranagar Metro Station',
          destination: 'Koramangala 4th Block',
          mode: 'walking',
          travelDateTime: '2026-11-25T20:30',
          maxExtraMinutes: 15,
        }
      : {
          // Real accounts: no pre-filled sample places, and the trip time starts as "now".
          source: '',
          destination: '',
          mode: 'walking',
          travelDateTime: localNowInput(),
          maxExtraMinutes: 15,
        }
  );

  const [searchResult, setSearchResult] = useState(() => {
    // Real accounts start with no routes: never show sample routes as if they were real.
    if (!IS_DEMO_MODE) return null;
    const saved = readStorage(STORAGE_KEYS.LAST_SEARCH, null);
    if (saved && saved.routes?.length) return saved;
    return buildSampleRouteSearch({
      source: 'Indiranagar Metro Station',
      destination: 'Koramangala 4th Block',
      mode: 'walking',
      travelDateTime: '2026-11-25T20:30',
      maxExtraMinutes: 15,
    });
  });
  const [activeJourney, setActiveJourney] = useState(null);
  // On a full page load with a saved sign-in we first ask the server whether a journey is running.
  // 'pending' holds the protected pages back until that is known.
  const [sessionCheck, setSessionCheck] = useState(() => {
    const saved = loadInitialAuthUser();
    return !IS_DEMO_MODE && saved && !saved.isDemoSession ? 'pending' : 'done';
  });

  const [selectedRouteId, setSelectedRouteId] = useState(() => {
    const savedRouteId = readStorage(STORAGE_KEYS.ACTIVE_ROUTE, null);
    return savedRouteId || 'route-safest-walking';
  });

  const [isSearching, setIsSearching] = useState(false);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    ({ title, message = '', variant = 'info', duration = 4200 }) => {
      const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      setToasts((prev) => [...prev.slice(-3), { id, title, message, variant }]);
      if (duration > 0) {
        setTimeout(() => {
          dismissToast(id);
        }, duration);
      }
      return id;
    },
    [dismissToast]
  );

  /* -------------------------------------------------------------------------
   * Session handling
   * ----------------------------------------------------------------------- */

  /** Forget the signed-in user and every bit of their data held in this browser. */
  const resetLocalSession = useCallback(() => {
    clearAllSessionData();
    setAuthUser(null);
    setProfile(emptyProfile());
    setContacts(emptyContacts());
    setJourneys(emptyJourneys());
    setActiveJourney(null);
    setSelectedRouteId('route-safest-walking');
  }, []);

  const authUserRef = useRef(authUser);
  authUserRef.current = authUser;

  // Page load (or refresh) with a saved sign-in:
  //  - a journey is running: stay signed in and pick it up again, as often as the page is refreshed;
  //  - nothing is running: sign out on this device and start from the fresh sign-in page.
  useEffect(() => {
    if (sessionCheck !== 'pending') return undefined;
    let active = true;
    apiGetActiveJourney()
      .then((res) => {
        if (!active) return;
        const j = res?.journey;
        if (j) {
          const wp = Array.isArray(j.waypoints) ? j.waypoints : [];
          const route = {
            id: j.routeId || 'route-restored',
            name: j.routeName,
            type: 'safest',
            mode: j.mode,
            modeLabel: j.modeLabel,
            waypoints: wp,
            distanceKm: j.distanceKm,
            durationMin: j.durationMin,
            additionalMinutes: j.additionalMinutes,
            estimatedSafetyScore: j.estimatedSafetyScore,
            riskLevel: j.riskLevel,
            segments: [],
            safetyFacilities: [],
          };
          setSearchResult({
            source: { label: j.source, area: '', coords: wp[0] },
            destination: { label: j.destination, area: '', coords: wp[wp.length - 1] },
            transport: j.mode,
            mode: j.mode,
            modeLabel: j.modeLabel,
            isDemo: false,
            routes: [route],
          });
          setSelectedRouteId(route.id);
          setActiveJourney(j);
        } else {
          // Signed out on this device only. The server token is not revoked, so other devices stay signed in.
          resetLocalSession();
          showToast({
            title: 'Signed out',
            message: 'The page was reloaded and no journey is running, so you were signed out.',
            variant: 'info',
            duration: 6000,
          });
        }
        setSessionCheck('done');
      })
      .catch(() => {
        // The server could not be reached, so we cannot tell. Keep the session rather than guess.
        if (active) setSessionCheck('done');
      });
    return () => {
      active = false;
    };
  }, [sessionCheck, resetLocalSession, showToast]);

  // The server rejected our token (expired, signed out elsewhere, password changed...).
  useEffect(() => {
    const handleUnauthorized = () => {
      if (!authUserRef.current || authUserRef.current.isDemoSession) return;
      resetLocalSession();
      showToast({
        title: 'Session expired',
        message: 'Please sign in again to continue.',
        variant: 'warning',
        duration: 6000,
      });
    };
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, [resetLocalSession, showToast]);

  // Keep a signed-in session alive: refresh the token before it runs out.
  useEffect(() => {
    if (!authUser || authUser.isDemoSession) return undefined;

    const checkSession = () => {
      const left = tokenSecondsLeft(getAuthToken());
      if (left === null || left <= 0) {
        window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
      } else if (left < REFRESH_WHEN_SECONDS_LEFT) {
        // A 401 here fires the unauthorized event by itself; other errors can wait for the next tick.
        apiRefreshSession().catch(() => {});
      }
    };

    checkSession();
    const interval = setInterval(checkSession, SESSION_CHECK_INTERVAL_MS);
    const onVisible = () => {
      if (document.visibilityState === 'visible') checkSession();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      clearInterval(interval);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [authUser]);

  /* -------------------------------------------------------------------------
   * Data loading (only when signed in, or in the offline demo)
   * ----------------------------------------------------------------------- */

  const userId = authUser?.id || null;
  const canLoadData = IS_DEMO_MODE || Boolean(authUser);

  /** The name in the top bar comes from the session; keep it equal to the saved profile name. */
  const syncDisplayName = useCallback((fullName) => {
    const name = typeof fullName === 'string' ? fullName.trim() : '';
    const current = authUserRef.current;
    if (!name || !current || current.name === name) return;
    const next = { ...current, name };
    authUserRef.current = next;
    setAuthUser(next);
    writeStorage(STORAGE_KEYS.AUTH_USER, next);
  }, []);

  useEffect(() => {
    if (!canLoadData) return undefined;
    let active = true;
    apiGetUserProfile()
      .then((res) => {
        if (!active) return;
        if (res?.profile) {
          setProfile(res.profile);
          syncDisplayName(res.profile.fullName);
        }
        if (res?.contacts) setContacts(res.contacts);
      })
      .catch(() => {
        // Offline or signed out; the session handlers above deal with expiry.
      });
    return () => {
      active = false;
    };
  }, [canLoadData, userId]);

  useEffect(() => {
    if (!canLoadData) return undefined;
    let active = true;
    apiGetJourneys()
      .then((res) => {
        if (active && res?.journeys) setJourneys(res.journeys);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [canLoadData, userId]);

  const selectedRoute =
    searchResult?.routes?.find((r) => r.id === selectedRouteId) ||
    searchResult?.routes?.[0] ||
    null;

  /* -------------------------------------------------------------------------
   * Routes & journeys
   * ----------------------------------------------------------------------- */

  const performRouteSearch = useCallback(
    async (params) => {
      setIsSearching(true);
      try {
        const merged = { ...searchParams, ...params };
        setSearchParams(merged);
        const result = await apiSearchRoutes(merged);
        setSearchResult(result);
        const recommended = result.routes.find((r) => r.isRecommended) || result.routes[0];
        if (recommended) {
          setSelectedRouteId(recommended.id);
          writeStorage(STORAGE_KEYS.ACTIVE_ROUTE, recommended.id);
        }
        return result;
      } finally {
        setIsSearching(false);
      }
    },
    [searchParams]
  );

  const selectRoute = useCallback((routeId) => {
    setSelectedRouteId(routeId);
    writeStorage(STORAGE_KEYS.ACTIVE_ROUTE, routeId);
  }, []);

  const startLiveJourney = useCallback(
    async (route) => {
      const targetRoute = route || selectedRoute;
      if (!targetRoute) return null;
      selectRoute(targetRoute.id);
      try {
        const res = await apiStartJourney({
          routeId: targetRoute.id,
          routeName: targetRoute.name,
          source: searchResult?.source?.label,
          destination: searchResult?.destination?.label,
          mode: targetRoute.mode || searchResult?.mode || searchResult?.transport || searchParams.mode,
          distanceKm: targetRoute.distanceKm,
          durationMin: targetRoute.durationMin,
          additionalMinutes: targetRoute.additionalMinutes,
          estimatedSafetyScore:
            targetRoute.estimatedSafetyScore === undefined
              ? undefined
              : Math.round(targetRoute.estimatedSafetyScore),
          riskLevel: targetRoute.riskLevel,
          // Demo routes are fake coordinates, so they must never be used to judge a real GPS position.
          waypoints: IS_DEMO_MODE || searchResult?.isDemo ? undefined : targetRoute.waypoints,
        });
        setActiveJourney(res.journey);
        if (res.isDemo || IS_DEMO_MODE) {
          showToast({
            title: 'Live journey simulation ready',
            message: `${targetRoute.name} loaded with demo GPS simulation.`,
            variant: 'success',
          });
        } else {
          const told = res.contactsVerified || 0;
          const waiting = res.contactsUnverified || 0;
          showToast({
            title: 'Journey started',
            message:
              told > 0
                ? `${told} trusted contact${told === 1 ? ' is' : 's are'} being texted a tracking link.` +
                  (waiting ? ` ${waiting} not verified yet, so no message goes to them.` : '')
                : 'No verified contacts yet, so nobody is being texted. Verify a contact in Profile.',
            variant: told > 0 ? 'success' : 'warning',
            duration: 6000,
          });
        }
        return res;
      } catch (error) {
        showToast({
          title: 'Could not start journey',
          message: error.message,
          variant: 'error',
        });
        return null;
      }
    },
    [selectedRoute, searchResult, searchParams.mode, selectRoute, showToast]
  );

  /**
   * The trip is over (Mark Arrived, or the GPS reached the destination).
   * Keeps the finished journey record so the Live page can say it ended, and drops everything that
   * belongs to a trip in progress: the compared routes, the chosen route and the "Active Corridor" card.
   */
  const endJourney = useCallback((finishedJourney) => {
    setActiveJourney(finishedJourney || null);
    setSearchResult(null);
    setSelectedRouteId('route-safest-walking');
    removeStorage(STORAGE_KEYS.LAST_SEARCH);
    removeStorage(STORAGE_KEYS.ACTIVE_ROUTE);
  }, []);

  const addJourneyToHistory = useCallback((entry) => {
    setJourneys((prev) => {
      // Replace an existing entry with the same id instead of listing it twice.
      const next = [entry, ...prev.filter((j) => j.id !== entry.id)];
      writeStorage(STORAGE_KEYS.JOURNEYS, next);
      return next;
    });
  }, []);

  /* -------------------------------------------------------------------------
   * Profile & trusted contacts
   * ----------------------------------------------------------------------- */

  const saveProfile = useCallback(
    async (updatedProfile) => {
      try {
        await apiUpdateUserProfile({
          profile: updatedProfile,
          contacts,
        });

        setProfile(updatedProfile);
        writeStorage(STORAGE_KEYS.PROFILE, updatedProfile);
        syncDisplayName(updatedProfile.fullName);

        showToast({
          title: 'Profile saved successfully',
          message: 'Your profile and safety preferences have been saved.',
          variant: 'success',
        });
      } catch (error) {
        showToast({
          title: 'Unable to save profile',
          message: error.message || 'Please try again.',
          variant: 'error',
        });
      }
    },
    [contacts, showToast, syncDisplayName]
  );

  const addContact = useCallback(
    async (newContact) => {
      const contactObj = {
        id: `contact-${Date.now()}`,
        notifyOnStart: true,
        notifyOnDeviation: true,
        emergencyPriority: 'Secondary',
        ...newContact,
      };

      const next = [...contacts, contactObj];

      try {
        const saved = await apiUpdateUserProfile({ profile, contacts: next });
        const finalContacts = Array.isArray(saved?.contacts) ? saved.contacts : next;

        setContacts(finalContacts);
        writeStorage(STORAGE_KEYS.CONTACTS, finalContacts);

        showToast({
          title: 'Trusted contact added',
          message: `${contactObj.name} has been added.`,
          variant: 'success',
        });

        return contactObj;
      } catch (error) {
        showToast({
          title: 'Unable to add contact',
          message: error.message || 'Please check your connection and try again.',
          variant: 'error',
        });
        return null;
      }
    },
    [contacts, profile, showToast]
  );

  const removeContact = useCallback(
    async (contactId) => {
      const target = contacts.find((c) => c.id === contactId);
      const next = contacts.filter((c) => c.id !== contactId);

      try {
        const saved = await apiUpdateUserProfile({ profile, contacts: next });
        const finalContacts = Array.isArray(saved?.contacts) ? saved.contacts : next;

        setContacts(finalContacts);
        writeStorage(STORAGE_KEYS.CONTACTS, finalContacts);

        showToast({
          title: 'Trusted contact removed',
          message: target ? `${target.name} removed from trusted contacts.` : 'Contact removed.',
          variant: 'info',
        });
      } catch (error) {
        showToast({
          title: 'Unable to remove contact',
          message: error.message || 'Please try again.',
          variant: 'error',
        });
      }
    },
    [contacts, profile, showToast]
  );

  const markContactVerified = useCallback((contactId) => {
    setContacts((prev) => {
      const next = prev.map((c) => (c.id === contactId ? { ...c, verified: true } : c));
      writeStorage(STORAGE_KEYS.CONTACTS, next);
      return next;
    });
  }, []);

  const toggleContactRule = useCallback(
    async (contactId, field) => {
      const next = contacts.map((c) => (c.id === contactId ? { ...c, [field]: !c[field] } : c));

      try {
        const saved = await apiUpdateUserProfile({ profile, contacts: next });
        const finalContacts = Array.isArray(saved?.contacts) ? saved.contacts : next;

        setContacts(finalContacts);
        writeStorage(STORAGE_KEYS.CONTACTS, finalContacts);
      } catch (error) {
        showToast({
          title: 'Unable to update settings',
          message: error.message || 'Please try again.',
          variant: 'error',
        });
      }
    },
    [contacts, profile, showToast]
  );

  /* -------------------------------------------------------------------------
   * Sign in / sign up / sign out
   * ----------------------------------------------------------------------- */

  /** Offline demo only: no backend, no real account. */
  const loginDemo = useCallback(
    (userInfo) => {
      if (!IS_DEMO_MODE) return;
      const sessionUser = {
        name: userInfo?.name || profile.fullName,
        email: userInfo?.email || profile.email,
        loggedInAt: new Date().toISOString(),
        isDemoSession: true,
      };
      setAuthUser(sessionUser);
      writeStorage(STORAGE_KEYS.AUTH_USER, sessionUser);
      if (userInfo?.name && userInfo.name !== profile.fullName) {
        const updated = { ...profile, fullName: userInfo.name, email: sessionUser.email };
        setProfile(updated);
        writeStorage(STORAGE_KEYS.PROFILE, updated);
      }
      showToast({
        title: `Welcome, ${sessionUser.name}`,
        message: 'Signed into SurakshaRoute demo session.',
        variant: 'success',
      });
    },
    [profile, showToast]
  );

  const loginWithBackend = useCallback(
    async (credentials) => {
      const result = await apiLoginUser({
        email: credentials.email,
        password: credentials.password,
      });

      const sessionUser = {
        id: result.user.id,
        name: result.user.fullName,
        email: result.user.email,
        phone: result.user.phone,
        loggedInAt: new Date().toISOString(),
        isDemoSession: false,
      };

      setAuthUser(sessionUser);
      writeStorage(STORAGE_KEYS.AUTH_USER, sessionUser);

      showToast({
        title: `Welcome, ${sessionUser.name}`,
        message: 'Successfully signed into SurakshaRoute.',
        variant: 'success',
      });

      return result;
    },
    [showToast]
  );

  const registerWithBackend = useCallback(
    async ({ fullName, email, phone, password }) => {
      await apiRegisterUser({ fullName, email, phone, password });
      return loginWithBackend({ email, password });
    },
    [loginWithBackend]
  );

  const logout = useCallback(async () => {
    if (authUserRef.current && !authUserRef.current.isDemoSession) {
      // Invalidates the token on the server too, so a copied token stops working.
      await apiLogoutUser();
    }
    resetLocalSession();
    showToast({
      title: 'Signed out',
      message: 'You have been signed out and local data was cleared.',
      variant: 'info',
    });
  }, [resetLocalSession, showToast]);

  const changeUserPassword = useCallback(
    async (currentPassword, newPassword) => {
      await apiChangePassword({ currentPassword, newPassword });
      showToast({
        title: 'Password changed',
        message: 'You have been signed out on your other devices.',
        variant: 'success',
      });
    },
    [showToast]
  );

  const deleteUserAccount = useCallback(
    async (password) => {
      await apiDeleteAccount(password);
      resetLocalSession();
      showToast({
        title: 'Account deleted',
        message: 'Your account and all of its data were permanently removed.',
        variant: 'info',
        duration: 6000,
      });
    },
    [resetLocalSession, showToast]
  );

  return (
    <AppContext.Provider
      value={{
        isDemoMode: IS_DEMO_MODE,
        sessionChecking: sessionCheck === 'pending',
        authUser,
        profile,
        contacts,
        journeys,
        searchParams,
        setSearchParams,
        searchResult,
        activeJourney,
        setActiveJourney,
        selectedRouteId,
        selectedRoute,
        isSearching,
        toasts,
        showToast,
        dismissToast,
        performRouteSearch,
        selectRoute,
        startLiveJourney,
        endJourney,
        addJourneyToHistory,
        saveProfile,
        addContact,
        removeContact,
        toggleContactRule,
        markContactVerified,
        loginDemo,
        loginWithBackend,
        registerWithBackend,
        logout,
        changeUserPassword,
        deleteUserAccount,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}