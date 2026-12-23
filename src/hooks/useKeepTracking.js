import { useEffect, useRef, useState } from 'react';

/**
 * Helps a web page keep tracking until the journey ends.
 *
 * What a web page CAN do: keep the screen awake (Screen Wake Lock) while it is visible, and
 * warn the user when the page is hidden. What it CANNOT do: keep running once the browser puts
 * the page to sleep (phone locked, another app in front). That limit is real, so the server also
 * texts contacts if no location arrives for several minutes.
 */
export function useKeepTracking(active) {
  const lockRef = useRef(null);
  const [wakeLock, setWakeLock] = useState('off'); // off | on | unsupported | failed
  const [hidden, setHidden] = useState(false);

  useEffect(() => {
    if (!active) return undefined;
    let cancelled = false;

    const acquire = async () => {
      if (!('wakeLock' in navigator)) {
        setWakeLock('unsupported');
        return;
      }
      try {
        const lock = await navigator.wakeLock.request('screen');
        if (cancelled) {
          lock.release().catch(() => {});
          return;
        }
        lockRef.current = lock;
        setWakeLock('on');
        lock.addEventListener('release', () => setWakeLock('off'));
      } catch {
        setWakeLock('failed');
      }
    };

    const onVisibility = () => {
      const isHidden = document.visibilityState === 'hidden';
      setHidden(isHidden);
      if (isHidden) {
        // Shown only if the page is still alive when the user switches away.
        if ('Notification' in window && Notification.permission === 'granted') {
          try {
            new Notification('SurakshaRoute needs to stay open', {
              body: 'Live tracking can pause while this page is in the background. Come back to keep sharing your location.',
              tag: 'suraksha-tracking',
            });
          } catch {
            // Some browsers only allow notifications from a service worker.
          }
        }
      } else {
        acquire(); // the lock is released whenever the page is hidden
      }
    };

    acquire();
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      cancelled = true;
      document.removeEventListener('visibilitychange', onVisibility);
      lockRef.current?.release().catch(() => {});
      lockRef.current = null;
      setWakeLock('off');
    };
  }, [active]);

  return { wakeLock, hidden };
}

/** Ask for everything tracking needs. Resolves to { location, notifications }. */
export async function requestTrackingPermissions() {
  const result = { location: 'unsupported', notifications: 'unsupported' };

  if (navigator.geolocation) {
    result.location = await new Promise((resolve) => {
      navigator.geolocation.getCurrentPosition(
        () => resolve('granted'),
        (error) => resolve(error.code === 1 ? 'denied' : 'granted'), // timeout/unavailable still means allowed
        { enableHighAccuracy: true, timeout: 20000, maximumAge: 10000 }
      );
    });
  }
  if ('Notification' in window) {
    result.notifications =
      Notification.permission === 'default' ? await Notification.requestPermission() : Notification.permission;
  }
  return result;
}
