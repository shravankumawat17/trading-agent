"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import type { Session } from "@/api/client-wrapper/types";
import { demoAdapter, resetDemoState } from "./demo-adapter";

export type TransportMode = "checking" | "demo" | "live";

export interface BackendHealthInfo {
  status: string;
  mode: string;
  persistence: string;
  model_provider: string;
  data_provider: string;
  worker_required: boolean;
}

interface WorkspaceContextValue {
  mode: TransportMode;
  health: BackendHealthInfo | null;
  sessions: Session[];
  refreshSessions: () => Promise<void>;
  resetDemo: () => void;
  setPreferredMode: (mode: "auto" | "demo") => void;
  preferredMode: "auto" | "demo";
}

const WorkspaceContext = createContext<WorkspaceContextValue>({
  mode: "demo",
  health: null,
  sessions: [],
  refreshSessions: async () => {},
  resetDemo: () => {},
  setPreferredMode: () => {},
  preferredMode: "auto",
});

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [preferredMode, setPreferredModeState] = useState<"auto" | "demo">("demo");
  const [mode, setMode] = useState<TransportMode>("demo");
  const [health, setHealth] = useState<BackendHealthInfo | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);

  const refreshSessions = useCallback(async () => {
    const pref =
      typeof window !== "undefined" ? (window.localStorage.getItem("ira-mode") as "auto" | "demo" | null) : null;
    const effectivePref = pref === "auto" ? "auto" : "demo";
    setPreferredModeState(effectivePref);

    if (effectivePref === "demo") {
      setMode("demo");
      setHealth(null);
      setSessions(demoAdapter.listSessions());
      return;
    }

    try {
      const [hRes, sRes] = await Promise.all([
        fetch("/health", { cache: "no-store" }),
        createApiClient().GET("/api/v1/sessions"),
      ]);
      if (sRes.data) {
        const hJson = hRes.ok ? ((await hRes.json()) as BackendHealthInfo) : null;
        setHealth(hJson);
        setMode("live");
        setSessions(sRes.data.items);
        return;
      }
    } catch {
      // Backend disconnected — fall back cleanly to Demo mode
    }
    setHealth(null);
    setMode("demo");
    setSessions(demoAdapter.listSessions());
  }, []);

  useEffect(() => {
    refreshSessions();
  }, [refreshSessions]);

  const setPreferredMode = useCallback(
    (next: "auto" | "demo") => {
      if (typeof window !== "undefined") {
        window.localStorage.setItem("ira-mode", next);
      }
      setPreferredModeState(next);
      refreshSessions();
    },
    [refreshSessions],
  );

  const resetDemo = useCallback(() => {
    resetDemoState();
    refreshSessions();
  }, [refreshSessions]);

  return (
    <WorkspaceContext.Provider
      value={{
        mode,
        health,
        sessions,
        refreshSessions,
        resetDemo,
        setPreferredMode,
        preferredMode,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  return useContext(WorkspaceContext);
}
