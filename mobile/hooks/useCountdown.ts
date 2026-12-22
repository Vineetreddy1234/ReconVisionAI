import { useEffect, useState } from "react";

/** Seconds left on a countdown, e.g. before "Resend code" is allowed again. `start(n)` restarts it (as on web). */
export function useCountdown() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (seconds <= 0) return;
    const timer = setTimeout(() => setSeconds((s) => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [seconds]);
  return { seconds, start: setSeconds };
}
