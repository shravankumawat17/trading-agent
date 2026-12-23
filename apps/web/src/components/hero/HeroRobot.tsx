"use client";

import { useEffect, useRef, useState } from "react";

const SPLINE_SCRIPT_URL = "https://unpkg.com/@splinetool/viewer@1.9.54/build/spline-viewer.js";
const SPLINE_SCENE_URL = "https://prod.spline.design/kZDDjO5HuC9GJUM2/scene.splinecode";

type RobotState = "fallback" | "loading" | "ready" | "error" | "paused";

function hasWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") || canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

export function HeroRobot() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<RobotState>("fallback");
  const [userOptedOut, setUserOptedOut] = useState(false);

  useEffect(() => {
    if (userOptedOut) {
      setState("paused");
      return;
    }

    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduced) {
      setState("fallback");
      return;
    }

    if (!hasWebGL()) {
      setState("error");
      return;
    }

    let cancelled = false;
    setState("loading");

    const mountViewer = () => {
      if (cancelled || !containerRef.current) return;
      const host = containerRef.current;
      host.innerHTML = "";
      const viewer = document.createElement("spline-viewer");
      viewer.setAttribute("url", SPLINE_SCENE_URL);
      viewer.style.width = "100%";
      viewer.style.height = "100%";
      viewer.style.display = "block";
      viewer.setAttribute("aria-label", "Interactive 3D investment research assistant");
      host.appendChild(viewer);

      const loadTimer = window.setTimeout(() => {
        if (!cancelled) {
          setState((prev) => (prev === "loading" ? "ready" : prev));
        }
      }, 1800);

      viewer.addEventListener("load-complete", () => {
        window.clearTimeout(loadTimer);
        if (!cancelled) setState("ready");
      });
    };

    if (typeof customElements !== "undefined" && customElements.get("spline-viewer")) {
      mountViewer();
      return () => {
        cancelled = true;
      };
    }

    let script = document.querySelector<HTMLScriptElement>('script[data-spline-viewer="1.9.54"]');
    const onLoad = () => {
      if (!cancelled) mountViewer();
    };
    const onError = () => {
      if (!cancelled) setState("error");
    };

    if (!script) {
      script = document.createElement("script");
      script.type = "module";
      script.src = SPLINE_SCRIPT_URL;
      script.dataset.splineViewer = "1.9.54";
      script.addEventListener("load", onLoad, { once: true });
      script.addEventListener("error", onError, { once: true });
      document.head.appendChild(script);
    } else {
      script.addEventListener("load", onLoad, { once: true });
      script.addEventListener("error", onError, { once: true });
    }

    const failSafe = window.setTimeout(() => {
      if (!cancelled && !(typeof customElements !== "undefined" && customElements.get("spline-viewer"))) {
        setState("error");
      }
    }, 6500);

    return () => {
      cancelled = true;
      window.clearTimeout(failSafe);
      script?.removeEventListener("load", onLoad);
      script?.removeEventListener("error", onError);
    };
  }, [userOptedOut]);

  const showFallback = state !== "ready" && state !== "loading";

  return (
    <section className="robot-stage" aria-label="3D research assistant showcase">
      <div
        ref={containerRef}
        style={{
          position: "absolute",
          inset: 0,
          width: "100%",
          height: "100%",
          opacity: state === "ready" ? 1 : 0,
          transition: "opacity 400ms cubic-bezier(0.22, 1, 0.36, 1)",
          pointerEvents: state === "ready" ? "auto" : "none",
        }}
      />

      {(showFallback || state === "loading") && (
        <div
          aria-hidden={false}
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            gap: 12,
            padding: 24,
            background: "radial-gradient(circle at 50% 42%, #18232c 0%, #0b0f14 70%)",
          }}
        >
          <svg
            width="136"
            height="136"
            viewBox="0 0 140 140"
            fill="none"
            role="img"
            aria-label="RupeeLens research core emblem (static fallback)"
          >
            <circle cx="70" cy="70" r="56" stroke="#2d4a4d" strokeWidth="1.2" strokeDasharray="4 4" />
            <circle cx="70" cy="70" r="42" fill="#101a20" stroke="#38a8a3" strokeWidth="1.5" strokeOpacity="0.65" />
            <rect x="44" y="48" width="52" height="36" rx="14" fill="#16252c" stroke="#5bd2cb" strokeWidth="1.5" />
            <circle cx="59" cy="66" r="5" fill="#5bd2cb" />
            <circle cx="81" cy="66" r="5" fill="#5bd2cb" />
            <path d="M58 92h24" stroke="#38a8a3" strokeWidth="2.5" strokeLinecap="round" />
            <path d="M70 34v14" stroke="#5bd2cb" strokeWidth="2" strokeLinecap="round" />
            <circle cx="70" cy="31" r="4" fill="#5bd2cb" />
            <path d="M36 62v8M104 62v8" stroke="#38a8a3" strokeWidth="3" strokeLinecap="round" />
          </svg>
          <span style={{ color: "#9db0bd", fontSize: 12, textAlign: "center" }}>
            {state === "loading"
              ? "Loading interactive 3D scene…"
              : state === "paused"
                ? "3D scene paused by preference"
                : state === "error"
                  ? "Offline fallback active (3D scene unavailable)"
                  : "Static fallback (reduced motion)"}
          </span>
        </div>
      )}

      <div className="robot-stage-controls">
        <span className="robot-stage-chip">
          <span
            aria-hidden="true"
            style={{
              width: 7,
              height: 7,
              borderRadius: "50%",
              background: state === "ready" ? "#34d399" : state === "loading" ? "#f59e0b" : "#94a3b8",
            }}
          />
          {state === "ready"
            ? "Interactive 3D · Spline"
            : state === "loading"
              ? "Connecting 3D"
              : "Static Fallback"}
        </span>
        <button
          type="button"
          className="robot-toggle-btn"
          onClick={() => setUserOptedOut((v) => !v)}
        >
          {userOptedOut ? "Load 3D" : "Static view"}
        </button>
      </div>
    </section>
  );
}
