import { afterEach, describe, expect, it, vi } from "vitest";
import { apiGet, apiPost, ApiError } from "../src/api/client";

function mockFetchOnce(response: { status: number; body: unknown }) {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(response.body), {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("apiGet", () => {
  it("sends the X-API-Key header and returns the parsed JSON body", async () => {
    const fetchMock = mockFetchOnce({ status: 200, body: { total: 2, items: [] } });

    const result = await apiGet<{ total: number; items: unknown[] }>("/rag-requests");

    expect(result).toEqual({ total: 2, items: [] });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/rag-requests");
    expect((init.headers as Record<string, string>)["X-API-Key"]).toBeTruthy();
  });

  it("serializes query params and omits undefined values", async () => {
    const fetchMock = mockFetchOnce({ status: 200, body: [] });

    await apiGet("/datasets/1.0/cases", { split: "dev", category: undefined });

    const [url] = fetchMock.mock.calls[0] as [string];
    expect(url).toContain("split=dev");
    expect(url).not.toContain("category");
  });

  it("throws an ApiError carrying the backend's detail message on a non-2xx response", async () => {
    mockFetchOnce({ status: 404, body: { detail: "No experiment found: abc" } });

    await expect(apiGet("/experiments/abc")).rejects.toMatchObject(
      new ApiError(404, "No experiment found: abc"),
    );
  });
});

describe("apiPost", () => {
  it("JSON-encodes the body and sets Content-Type", async () => {
    const fetchMock = mockFetchOnce({ status: 200, body: { request_id: "r1" } });

    await apiPost("/rag/ask", { question: "hi" });

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ question: "hi" }));
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });
});
