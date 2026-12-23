import createClient, { type ClientOptions } from "openapi-fetch";
import type { paths } from "../generated/schema";

/** Construct a typed client using the canonical OpenAPI paths. */
export function createApiClient(options: ClientOptions = {}) {
  const baseUrl = options.baseUrl ??
    (typeof window === "undefined" ? "" : window.location.origin);

  return createClient<paths>({
    ...options,
    baseUrl,
  });
}
