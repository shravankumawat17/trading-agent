"use client";

import { useEffect, useRef, useState } from "react";

const SPLINE_SCRIPT_URL = "https://unpkg.com/@splinetool/viewer@1.9.54/build/spline-viewer.js";
const SPLINE_SCENE_URL = "https://prod.spline.design/kZDDjO5HuC9GJUM2/scene.splinecode";

type RobotState = "loading" | "ready" | "fallback";

function hasWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") || canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

function hideSplineWatermark(viewer: HTMLElement) {
  const shadow = viewer.shadowRoot;
  if (!shadow) return;

  if (!shadow.querySelector("style[data-rl-hide-logo]")) {
    const style = document.createElement("style");
    style.dataset.rlHideLogo = "true";
    style.textContent = `
      #logo, a[href*="spline.design"] {
        display: none !important;
        opacity: 0 !important;
        visibility: hidden !important;
        pointer-events: none !important;
        width: 0 !important;
        height: 0 !important;
      }
    `;
    shadow.appendChild(style);
  }

  shadow.querySelector("#logo")?.remove();
  shadow.querySelector('a[href*="spline.design"]')?.remove();
}

export function HeroRobot() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<RobotState>("loading");

  useEffect(() => {
    if (!hasWebGL()) {
      setState("fallback");
      return;
    }

    let cancelled = false;
    let shadowObserver: MutationObserver | null = null;
    setState("loading");

    const mountViewer = () => {
      if (cancelled || !containerRef.current) return;
      const host = containerRef.current;
      host.innerHTML = "";

      const viewer = document.createElement("spline-viewer");
      viewer.setAttribute("url", SPLINE_SCENE_URL);
      viewer.setAttribute("aria-label", "Interactive 3D investment research assistant");
      viewer.className = "hero-spline-viewer";
      host.appendChild(viewer);

      hideSplineWatermark(viewer);
      if (viewer.shadowRoot) {
        shadowObserver = new MutationObserver(() => hideSplineWatermark(viewer));
        shadowObserver.observe(viewer.shadowRoot, { childList: true, subtree: true });
      }

      const loadTimer = window.setTimeout(() => {
        if (!cancelled) {
          setState((prev) => (prev === "loading" ? "fallback" : prev));
        }
      }, 10000);

      viewer.addEventListener("load-complete", () => {
        window.clearTimeout(loadTimer);
        hideSplineWatermark(viewer);
        if (!cancelled) setState("ready");
      });
    };

    if (typeof customElements !== "undefined" && customElements.get("spline-viewer")) {
      mountViewer();
      return () => {
        cancelled = true;
        shadowObserver?.disconnect();
      };
    }

    let script = document.querySelector<HTMLScriptElement>('script[data-spline-viewer="1.9.54"]');
    const onLoad = () => {
      if (!cancelled) mountViewer();
    };
    const onError = () => {
      if (!cancelled) setState("fallback");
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
        setState("fallback");
      }
    }, 7000);

    return () => {
      cancelled = true;
      window.clearTimeout(failSafe);
      shadowObserver?.disconnect();
      script?.removeEventListener("load", onLoad);
      script?.removeEventListener("error", onError);
    };
  }, []);

  return (
    <div className="hero-robot-stage" aria-hidden="true">
      <div className="hero-robot-aura" />
      <div
        ref={containerRef}
        className={`hero-robot-canvas ${state === "ready" ? "is-ready" : ""}`}
      />
      {state === "fallback" && (
        <div className="hero-robot-fallback">
          <div className="hero-robot-fallback-ring" />
          <div className="hero-robot-fallback-core" />
        </div>
      )}
    </div>
  );
}
