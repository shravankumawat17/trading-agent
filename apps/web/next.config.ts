import type { NextConfig } from "next";

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  async rewrites() {
    const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
    const base = backend.replace(/\/$/, "");
    return [
      { source: "/health", destination: `${base}/health` },
      { source: "/api/v1/:path*", destination: `${base}/api/v1/:path*` },
    ];
  },
};

export default config;
