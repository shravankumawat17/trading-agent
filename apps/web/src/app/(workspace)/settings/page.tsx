"use client";

import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/Badge";

export default function SettingsPage() {
  const [theme, setTheme] = useState<"system" | "light" | "dark">("system");
  const [density, setDensity] = useState<"comfortable" | "compact">("comfortable");

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("ira-theme");
    if (savedTheme === "light" || savedTheme === "dark") setTheme(savedTheme);
    const savedDensity = window.localStorage.getItem("ira-density");
    if (savedDensity === "compact" || savedDensity === "comfortable") setDensity(savedDensity);
  }, []);

  const applyTheme = (next: "system" | "light" | "dark") => {
    setTheme(next);
    if (next === "system") {
      window.localStorage.removeItem("ira-theme");
      document.documentElement.removeAttribute("data-theme");
    } else {
      window.localStorage.setItem("ira-theme", next);
      document.documentElement.setAttribute("data-theme", next);
    }
  };

  const applyDensity = (next: "comfortable" | "compact") => {
    setDensity(next);
    window.localStorage.setItem("ira-density", next);
    document.documentElement.setAttribute("data-density", next);
  };

  return (
    <div className="stack">
      <div>
        <h1>Settings</h1>
        <p className="muted">Local display preferences only. Credentials and API tokens are never stored here.</p>
      </div>

      <section className="card stack">
        <h2>Appearance</h2>
        <div className="grid-2">
          <div className="field">
            <label htmlFor="theme-select">Color Theme</label>
            <select
              id="theme-select"
              className="select"
              value={theme}
              onChange={(e) => applyTheme(e.target.value as "system" | "light" | "dark")}
            >
              <option value="system">System default</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="density-select">Table &amp; Card Density</label>
            <select
              id="density-select"
              className="select"
              value={density}
              onChange={(e) => applyDensity(e.target.value as "comfortable" | "compact")}
            >
              <option value="comfortable">Comfortable</option>
              <option value="compact">Compact</option>
            </select>
          </div>
        </div>
      </section>

      <section className="card stack">
        <h2>Runtime &amp; Data Safety</h2>
        <div className="row">
          <Badge label="API Contract v1.0.0" tone="info" />
          <Badge label="Synthetic Fixture Mode" tone="warning" />
          <Badge label="Paid Calls Disabled" tone="positive" />
          <Badge label="No Brokerage Execution" tone="positive" />
        </div>
        <p className="small muted">
          All backend communication stays on loopback via Next.js <span className="mono">/api/v1</span> rewrites.
          Provider entitlements and local model configuration are managed strictly on the backend.
        </p>
      </section>
    </div>
  );
}
