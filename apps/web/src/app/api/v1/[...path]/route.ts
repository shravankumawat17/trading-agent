import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";
export const maxDuration = 180;

const UPSTREAM_TIMEOUT_MS = 180_000;

function resolveBackendBase(): string | null {
  const isVercel = Boolean(process.env.VERCEL);
  const configured = process.env.BACKEND_URL?.trim();
  const raw = configured || (isVercel ? "" : "http://127.0.0.1:8000");
  return raw ? raw.replace(/\/$/, "") : null;
}

async function proxyRequest(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  const base = resolveBackendBase();
  if (!base) {
    return NextResponse.json(
      { code: "BACKEND_UNCONFIGURED", message: "BACKEND_URL is not configured." },
      { status: 503 },
    );
  }

  const { path } = await context.params;
  const targetUrl = `${base}/api/v1/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;

  const headers = new Headers();
  req.headers.forEach((value, key) => {
    const lower = key.toLowerCase();
    if (lower === "host" || lower === "connection" || lower === "content-length") {
      return;
    }
    headers.set(key, value);
  });

  const hasBody = req.method !== "GET" && req.method !== "HEAD";
  const body = hasBody ? await req.arrayBuffer() : undefined;

  try {
    const upstream = await fetch(targetUrl, {
      method: req.method,
      headers,
      body: body && body.byteLength > 0 ? body : undefined,
      signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
      cache: "no-store",
    });

    const responseHeaders = new Headers();
    upstream.headers.forEach((value, key) => {
      const lower = key.toLowerCase();
      if (
        lower === "transfer-encoding" ||
        lower === "connection" ||
        lower === "content-encoding" ||
        lower === "content-length"
      ) {
        return;
      }
      responseHeaders.set(key, value);
    });

    return new Response(upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: responseHeaders,
    });
  } catch (err) {
    const isTimeout =
      err instanceof Error && (err.name === "TimeoutError" || err.name === "AbortError");
    const message = err instanceof Error ? err.message : "Upstream backend request failed";
    return NextResponse.json(
      {
        code: isTimeout ? "UPSTREAM_TIMEOUT" : "UPSTREAM_ERROR",
        message: isTimeout
          ? "Backend request timed out after 180s."
          : `Backend proxy error: ${message}`,
      },
      { status: isTimeout ? 504 : 502 },
    );
  }
}

export const GET = proxyRequest;
export const POST = proxyRequest;
export const PUT = proxyRequest;
export const PATCH = proxyRequest;
export const DELETE = proxyRequest;
export const OPTIONS = proxyRequest;
export const HEAD = proxyRequest;
