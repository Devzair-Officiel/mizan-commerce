import { useCallback, useRef } from 'react';

/** Un geste à la fois : un double clic ne relance pas la requête en cours. */
export function useOnce() {
  const running = useRef(false);
  return useCallback(async (task: () => Promise<void>) => {
    if (running.current) return;
    running.current = true;
    try { await task(); } finally { running.current = false; }
  }, []);
}
