import type { NextConfig } from "next";

const isVercel = Boolean(process.env.VERCEL);
const configuredBackend = process.env.BACKEND_URL?.trim();

const config: NextConfig = {
  // Use standalone output for Docker / self-hosted Node; let Vercel use its native adapter.
  output: isVercel ? undefined : "standalone",
  poweredByHeader: false,
  async rewrites() {
    const backend = configuredBackend || (isVercel ? "" : "http://127.0.0.1:8000");
    if (!backend) return [];
    const base = backend.replace(/\/$/, "");
    return [
      { source: "/health", destination: `${base}/health` },
      { source: "/api/v1/:path*", destination: `${base}/api/v1/:path*` },
    ];
  },
};

export default config;
