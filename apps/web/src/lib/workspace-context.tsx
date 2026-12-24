"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import type { Session } from "@/api/client-wrapper/types";
import { demoAdapter, resetDemoState } from "./demo-adapter";

export type TransportMode = "checking" | "demo" | "live";

export type ConnectionState =
  | "checking"
  | "connected_live"
  | "connected_fixture"
  | "demo"
  | "auth_required"
  | "unavailable";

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
  connectionState: ConnectionState;
  health: BackendHealthInfo | null;
  sessions: Session[];
  sessionsLoading: boolean;
  connectionError: string | null;
  refreshSessions: () => Promise<void>;
  resetDemo: () => void;
  setPreferredMode: (mode: "auto" | "demo") => void;
  preferredMode: "auto" | "demo";
}

const WorkspaceContext = createContext<WorkspaceContextValue>({
  mode: "checking",
  connectionState: "checking",
  health: null,
  sessions: [],
  sessionsLoading: true,
  connectionError: null,
  refreshSessions: async () => {},
  resetDemo: () => {},
  setPreferredMode: () => {},
  preferredMode: "auto",
});

function deriveConnectionState(
  mode: TransportMode,
  health: BackendHealthInfo | null,
  connectionError: string | null,
): ConnectionState {
  if (mode === "checking") return "checking";
  if (mode === "demo") return "demo";
  if (connectionError && !health) return "unavailable";
  if (health?.data_provider === "upstox" && health.upstox_status !== "connected") {
    return "auth_required";
  }
  if (
    health?.persistence === "postgresql" ||
    (health?.data_provider === "upstox" && health?.upstox_status === "connected")
  ) {
    return "connected_live";
  }
  if (health) return "connected_fixture";
  return "unavailable";
}

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [preferredMode, setPreferredModeState] = useState<"auto" | "demo">("auto");
  const [mode, setMode] = useState<TransportMode>("checking");
  const [health, setHealth] = useState<BackendHealthInfo | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState<boolean>(true);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  const refreshSessions = useCallback(async () => {
    const pref =
      typeof window !== "undefined" ? (window.localStorage.getItem("ira-mode") as "auto" | "demo" | null) : null;
    // Default to "auto" so real live Upstox + PostgreSQL + AI connects automatically when running
    const effectivePref = pref === "demo" ? "demo" : "auto";
    setPreferredModeState(effectivePref);
    setSessionsLoading(true);

    if (effectivePref === "demo") {
      setMode("demo");
      setHealth(null);
      setConnectionError(null);
      setSessions(demoAdapter.listSessions());
      setSessionsLoading(false);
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
        setSessionsLoading(false);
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
    setSessionsLoading(false);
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

  const connectionState = deriveConnectionState(mode, health, connectionError);

  return (
    <WorkspaceContext.Provider
      value={{
        mode,
        connectionState,
        health,
        sessions,
        sessionsLoading,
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
