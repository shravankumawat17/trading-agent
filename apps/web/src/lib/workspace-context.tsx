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
  owner_consent?: boolean;
  upstox_status?: string | null;
  worker_required: boolean;
}

interface WorkspaceContextValue {
  mode: TransportMode;
  health: BackendHealthInfo | null;
  sessions: Session[];
  connectionError: string | null;
  refreshSessions: () => Promise<void>;
  resetDemo: () => void;
  setPreferredMode: (mode: "auto" | "demo") => void;
  preferredMode: "auto" | "demo";
}

const WorkspaceContext = createContext<WorkspaceContextValue>({
  mode: "checking",
  health: null,
  sessions: [],
  connectionError: null,
  refreshSessions: async () => {},
  resetDemo: () => {},
  setPreferredMode: () => {},
  preferredMode: "auto",
});

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [preferredMode, setPreferredModeState] = useState<"auto" | "demo">("auto");
  const [mode, setMode] = useState<TransportMode>("checking");
  const [health, setHealth] = useState<BackendHealthInfo | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  const refreshSessions = useCallback(async () => {
    const pref =
      typeof window !== "undefined" ? (window.localStorage.getItem("ira-mode") as "auto" | "demo" | null) : null;
    // Default to "auto" so real live Upstox + PostgreSQL + AI connects automatically when running
    const effectivePref = pref === "demo" ? "demo" : "auto";
    setPreferredModeState(effectivePref);

    if (effectivePref === "demo") {
      setMode("demo");
      setHealth(null);
      setConnectionError(null);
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
        setConnectionError(
          hRes.ok ? null : `Backend /health returned HTTP ${hRes.status}; provider status unavailable.`,
        );
        setSessions(sRes.data.items);
        return;
      }
      setConnectionError(
        `Backend API returned HTTP ${sRes.response.status}. Start the local backend or switch to Offline Demo in Settings.`,
      );
    } catch {
      setConnectionError(
        "Backend API is not reachable from this browser. Start the backend server or click Switch to Demo.",
      );
    }
    setHealth(null);
    setMode("live");
    setSessions([]);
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
        connectionError,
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
