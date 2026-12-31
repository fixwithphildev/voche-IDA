import { useEffect, useState } from 'react';
import { authService } from '../services/authService';

const SLOW_AFTER = 5_000;

/**
 * For the sign-up and login pages. The server sleeps when nobody visits, and needs up to a minute to start.
 * Wakes it as soon as the page opens, and says when someone has been waiting longer than usual.
 */
export function useServerWakeUp(isWaiting: boolean) {
  const [isSlow, setIsSlow] = useState(false);

  useEffect(() => { authService.wakeServer(); }, []);

  useEffect(() => {
    if (!isWaiting) return;
    const timer = setTimeout(() => setIsSlow(true), SLOW_AFTER);
    return () => { clearTimeout(timer); setIsSlow(false); };
  }, [isWaiting]);

  return isWaiting && isSlow;
}
