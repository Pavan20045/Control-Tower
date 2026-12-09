import "@testing-library/jest-dom/vitest";

const OrigRequest = globalThis.Request;
globalThis.Request = class extends OrigRequest {
  constructor(input: RequestInfo | URL, init?: RequestInit) {
    const url =
      typeof input === "string" && input.startsWith("/") ? `http://localhost${input}` : input;
    const rest = init ? { ...init } : {};
    delete rest.signal;
    super(url, rest);
  }
} as typeof Request;
