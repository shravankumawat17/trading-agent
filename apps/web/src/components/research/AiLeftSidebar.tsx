"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  IconBrain,
  IconClock,
  IconCpu,
  IconMessage,
  IconPlus,
  IconSearch,
  IconSettings,
  IconX,
} from "@/components/ui/Icons";
import { formatTimestamp } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

export interface BackgroundTaskSummary {
  id: string;
  label: string;
  status: "running" | "queued" | "complete" | "failed";
  stage?: string;
  href?: string;
}

interface AiLeftSidebarProps {
  open: boolean;
  onClose: () => void;
  showBrain: boolean;
  onToggleBrain: (next: boolean) => void;
  backgroundTasks?: BackgroundTaskSummary[];
}

export function AiLeftSidebar({
  open,
  onClose,
  showBrain,
  onToggleBrain,
  backgroundTasks = [],
}: AiLeftSidebarProps) {
  const pathname = usePathname();
  const { mode, sessions, sessionsLoading, preferredMode, setPreferredMode } = useWorkspace();
  const [query, setQuery] = useState("");
  const [theme, setTheme] = useState<"light" | "dark">("light");

  useEffect(() => {
    const saved = window.localStorage.getItem("ira-theme-v3");
    setTheme(saved === "dark" ? "dark" : "light");
  }, []);

  const toggleTheme = () => {
    const next = theme === "light" ? "dark" : "light";
    setTheme(next);
    window.localStorage.setItem("ira-theme-v3", next);
    document.documentElement.setAttribute("data-theme", next);
  };

  const filteredSessions = sessions.filter(
    (s) => !query.trim() || s.title.toLowerCase().includes(query.trim().toLowerCase()),
  );

  if (!open) return null;

  return (
    <aside className="ai-env-sidebar" aria-label="AI Research history and controls">
      <div className="ai-env-sidebar-top">
        <Link href="/research" className="btn btn-primary" style={{ flex: 1, justifyContent: "center" }}>
          <IconPlus size={15} />
          <span>New Research</span>
        </Link>
        <button
          type="button"
          className="btn btn-sm btn-ghost ai-env-mobile-close"
          onClick={onClose}
          aria-label="Close research sidebar"
        >
          <IconX size={15} />
        </button>
      </div>

      <div className="ai-env-search-wrap">
        <IconSearch size={13} className="ai-env-search-icon" />
        <input
          type="text"
          className="ai-env-search-input"
          placeholder="Filter previous chats…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Filter previous research chats"
        />
      </div>

      <div className="ai-env-sidebar-scroll">
        {/* Background Tasks Section */}
        <div className="ai-env-section">
          <div className="ai-env-section-label">
            <IconCpu size={12} />
            <span>Background Tasks</span>
          </div>
          {backgroundTasks.length === 0 ? (
            <div className="ai-env-empty-note">
              No active background runs.
            </div>
          ) : (
            <div className="stack" style={{ gap: 4 }}>
              {backgroundTasks.map((task) => {
                const dotClass =
                  task.status === "running" || task.status === "queued"
                    ? "active"
                    : task.status === "complete"
                      ? "done"
                      : "error";
                if (task.href) {
                  return (
                    <Link key={task.id} href={task.href} className="ai-env-task-link">
                      <div className="ai-env-task-item">
                        <span className={`ai-env-task-dot ${dotClass}`} aria-hidden="true" />
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <div className="ai-env-task-title">{task.label}</div>
                          {task.stage && <div className="ai-env-task-meta">{task.stage}</div>}
                        </div>
                      </div>
                    </Link>
                  );
                }
                return (
                  <div key={task.id} className="ai-env-task-item">
                    <span className={`ai-env-task-dot ${dotClass}`} aria-hidden="true" />
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <div className="ai-env-task-title">{task.label}</div>
                      {task.stage && <div className="ai-env-task-meta">{task.stage}</div>}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Previous Chats / Research Works */}
        <div className="ai-env-section">
          <div className="ai-env-section-label">
            <IconClock size={12} />
            <span>Previous Research</span>
          </div>
          {sessionsLoading ? (
            <div className="ai-env-empty-note">Loading sessions…</div>
          ) : filteredSessions.length === 0 ? (
            <div className="ai-env-empty-note">
              {query.trim() ? "No matching chats." : "No saved chats yet."}
            </div>
          ) : (
            <div className="stack" style={{ gap: 2 }}>
              {filteredSessions.slice(0, 20).map((s) => {
                const href = `/sessions/${encodeURIComponent(s.id)}`;
                const active = pathname === href || pathname.startsWith(`${href}/`);
                return (
                  <Link
                    key={s.id}
                    href={href}
                    className={`ai-env-session-link ${active ? "active" : ""}`}
                    title={`${s.title} · ${formatTimestamp(s.created_at)}`}
                  >
                    <IconMessage size={13} style={{ flexShrink: 0, opacity: 0.7 }} />
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <div className="ai-env-session-title">{s.title}</div>
                      <div className="ai-env-session-time">{formatTimestamp(s.created_at)}</div>
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Quick Antigravity-Style Engine Settings */}
      <div className="ai-env-sidebar-footer">
        <div className="ai-env-section-label" style={{ padding: "0 2px 6px" }}>
          <IconBrain size={12} />
          <span>Engine Controls</span>
        </div>

        <button
          type="button"
          className="ai-env-setting-row"
          onClick={() => onToggleBrain(!showBrain)}
          aria-pressed={showBrain}
        >
          <span>Show AI Brain &amp; Stages</span>
          <span className={`ai-env-pill-toggle ${showBrain ? "on" : ""}`}>
            {showBrain ? "ON" : "OFF"}
          </span>
        </button>

        <button
          type="button"
          className="ai-env-setting-row"
          onClick={toggleTheme}
        >
          <span>Appearance</span>
          <span className="ai-env-pill-toggle">{theme === "dark" ? "Obsidian" : "Light"}</span>
        </button>

        <button
          type="button"
          className="ai-env-setting-row"
          onClick={() => setPreferredMode(preferredMode === "demo" ? "auto" : "demo")}
        >
          <span>Data Feed</span>
          <span className={`ai-env-pill-toggle ${mode === "live" ? "on" : ""}`}>
            {mode === "demo" ? "Demo" : "Live"}
          </span>
        </button>

        <Link href="/settings" className="ai-env-settings-link">
          <IconSettings size={13} />
          <span>All Settings &amp; Preferences</span>
        </Link>
      </div>
    </aside>
  );
}
