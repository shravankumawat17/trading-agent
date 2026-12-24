"use client";

import { useEffect, useRef, useState } from "react";

const SPLINE_SCRIPT_URL = "https://unpkg.com/@splinetool/viewer@1.9.54/build/spline-viewer.js";
const SPLINE_SCENE_URL = "https://prod.spline.design/kZDDjO5HuC9GJUM2/scene.splinecode";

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
  const [fallback, setFallback] = useState(false);

  useEffect(() => {
    if (!hasWebGL()) {
      setFallback(true);
      return;
    }

    let cancelled = false;
    let shadowObserver: MutationObserver | null = null;

    const mountViewer = () => {
      if (cancelled || !containerRef.current) return;
      const host = containerRef.current;

      let viewer = host.querySelector<HTMLElement>("spline-viewer");
      if (!viewer) {
        viewer = document.createElement("spline-viewer");
        viewer.setAttribute("url", SPLINE_SCENE_URL);
        viewer.setAttribute("aria-label", "Interactive 3D investment research assistant");
        viewer.className = "hero-spline-viewer";
        viewer.style.width = "100%";
        viewer.style.height = "100%";
        viewer.style.display = "block";
        host.appendChild(viewer);
      }

      hideSplineWatermark(viewer);
      if (viewer.shadowRoot) {
        shadowObserver = new MutationObserver(() => {
          if (viewer) hideSplineWatermark(viewer);
        });
        shadowObserver.observe(viewer.shadowRoot, { childList: true, subtree: true });
      }

      viewer.addEventListener("load-complete", () => {
        if (viewer) hideSplineWatermark(viewer);
      });
    };

    if (!document.querySelector('script[data-spline-viewer="1.9.54"]')) {
      const script = document.createElement("script");
      script.type = "module";
      script.src = SPLINE_SCRIPT_URL;
      script.dataset.splineViewer = "1.9.54";
      script.addEventListener(
        "error",
        () => {
          if (!cancelled) setFallback(true);
        },
        { once: true },
      );
      document.head.appendChild(script);
    }

    if (typeof customElements !== "undefined") {
      if (customElements.get("spline-viewer")) {
        mountViewer();
      } else {
        customElements.whenDefined("spline-viewer").then(() => {
          if (!cancelled) mountViewer();
        });
      }
    } else {
      setFallback(true);
    }

    return () => {
      cancelled = true;
      shadowObserver?.disconnect();
    };
  }, []);

  return (
    <div className="hero-robot-stage" aria-hidden="true">
      <div className="hero-robot-aura" />
      <div ref={containerRef} className="hero-robot-canvas" />
      {fallback && (
        <div className="hero-robot-fallback">
          <div className="hero-robot-fallback-ring" />
          <div className="hero-robot-fallback-core" />
        </div>
      )}
    </div>
  );
}
