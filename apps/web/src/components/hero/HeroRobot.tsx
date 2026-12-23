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
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    setReducedMotion(reduced);
    if (userOptedOut) {
      setState("paused");
      return;
    }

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
          setState((prev) => (prev === "loading" ? "error" : prev));
        }
      }, 9000);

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
    <>
      <div className="hero-robot-canvas">
        <div
          ref={containerRef}
          className="hero-robot-offset"
          style={{
            opacity: state === "ready" ? 1 : 0,
            transition: "opacity 600ms cubic-bezier(0.22, 1, 0.36, 1)",
            pointerEvents: state === "ready" ? "auto" : "none",
          }}
        />

        {(showFallback || state === "loading") && (
          <div
            style={{
              position: "absolute",
              inset: 0,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 16,
              padding: 32,
              background:
                "radial-gradient(ellipse 50% 50% at 62% 46%, rgba(212, 175, 106, 0.14) 0%, rgba(16, 24, 34, 0.45) 45%, #05070a 80%)",
            }}
          >
            <svg
              width="210"
              height="210"
              viewBox="0 0 220 220"
              fill="none"
              role="img"
              aria-label="RupeeLens orbital research emblem (static fallback)"
            >
              <defs>
                <radialGradient id="rl-core-glow" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stopColor="#d4af6a" stopOpacity="0.28" />
                  <stop offset="100%" stopColor="#d4af6a" stopOpacity="0" />
                </radialGradient>
              </defs>
              <circle cx="110" cy="110" r="98" fill="url(#rl-core-glow)" />
              <circle cx="110" cy="110" r="82" stroke="#d4af6a" strokeOpacity="0.25" strokeWidth="1" strokeDasharray="4 6" />
              <circle cx="110" cy="110" r="60" fill="#0d141d" stroke="#d4af6a" strokeOpacity="0.55" strokeWidth="1.25" />
              <rect x="74" y="80" width="72" height="50" rx="18" fill="#131c27" stroke="#e6c88a" strokeWidth="1.4" />
              <circle cx="95" cy="105" r="6.5" fill="#e6c88a" />
              <circle cx="125" cy="105" r="6.5" fill="#e6c88a" />
              <path d="M92 145h36" stroke="#d4af6a" strokeWidth="2.5" strokeLinecap="round" strokeOpacity="0.85" />
              <path d="M110 56v24" stroke="#e6c88a" strokeWidth="1.8" strokeLinecap="round" />
              <circle cx="110" cy="52" r="4.5" fill="#e6c88a" />
              <path d="M62 100v12M158 100v12" stroke="#d4af6a" strokeWidth="3" strokeLinecap="round" strokeOpacity="0.7" />
            </svg>
            <span style={{ color: "rgba(235, 231, 222, 0.58)", fontSize: 12.5, letterSpacing: "0.02em" }}>
              {state === "loading"
                ? "Initializing interactive 3D studio…"
                : state === "paused"
                  ? "3D studio paused · static emblem active"
                  : state === "error"
                    ? "3D scene unavailable (WebGL or network) · static emblem active"
                    : "Reduced motion preference active · static emblem shown"}
            </span>
          </div>
        )}
      </div>

      <div className="robot-controls-floating">
        <span className="robot-status-pill" aria-live="polite">
          <span
            aria-hidden="true"
            style={{
              width: 6,
              height: 6,
              borderRadius: "50%",
              background: state === "ready" ? "#2cc598" : state === "loading" ? "#d4af6a" : "#788496",
            }}
          />
          <span>
            {state === "ready" ? "Interactive 3D" : state === "loading" ? "Loading 3D" : "Static View"}
          </span>
        </span>
        <button
          type="button"
          className="robot-toggle-pill"
          aria-pressed={userOptedOut}
          disabled={reducedMotion}
          title={reducedMotion ? "Disabled because your system prefers reduced motion." : undefined}
          onClick={() => setUserOptedOut((v) => !v)}
        >
          {reducedMotion ? "Reduced Motion" : userOptedOut ? "Enable 3D" : "Pause 3D"}
        </button>
      </div>
    </>
  );
}
