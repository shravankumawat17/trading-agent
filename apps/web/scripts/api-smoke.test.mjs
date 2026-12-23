import assert from "node:assert/strict";
import test from "node:test";
import { createApiClient } from "../src/api/client-wrapper/client.ts";

test("uses generated API paths with an isolated fixture transport", async () => {
  const requests = [];
  const fixture = { items: [] };
  const client = createApiClient({
    baseUrl: "http://127.0.0.1:3000",
    fetch: async (request) => {
      requests.push(request);
      return Response.json(fixture);
    },
  });

  const result = await client.GET("/api/v1/sessions");
  assert.equal(requests.length, 1);
  assert.equal(new URL(requests[0].url).pathname, "/api/v1/sessions");
  assert.equal(requests[0].method, "GET");
  assert.deepEqual(result.data, fixture);
});
