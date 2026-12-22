import { useCallback, useEffect, useState } from "react";

import { api } from "../services/api";
import type { BackendStatus, HealthResponse } from "../types/api";

export function useBackendHealth() {
  const [status, setStatus] = useState<BackendStatus>("checking");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checkedAt, setCheckedAt] = useState<Date | null>(null);

  const check = useCallback(async () => {
    setStatus("checking");
    setError(null);
    try {
      const result = await api.getHealth();
      setHealth(result);
      setStatus(result.status === "healthy" ? "connected" : "unavailable");
    } catch (err) {
      setHealth(null);
      setError(err instanceof Error ? err.message : "Unknown error");
      setStatus("unavailable");
    } finally {
      setCheckedAt(new Date());
    }
  }, []);

  useEffect(() => {
    void check();
  }, [check]);

  return { status, health, error, checkedAt, check };
}
