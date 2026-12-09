import { useCallback, useRef } from "react";

/**
 * Generates an Idempotency-Key (UUID) per submission attempt,
 * reuses it on retries, and renews it on success or explicit reset (form change).
 */
export function useIdempotentKey() {
  const keyRef = useRef<string>(crypto.randomUUID());

  const getKey = useCallback((): string => keyRef.current, []);

  const renewKey = useCallback((): void => {
    keyRef.current = crypto.randomUUID();
  }, []);

  return { getKey, renewKey };
}
