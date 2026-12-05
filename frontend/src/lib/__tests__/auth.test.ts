// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clearToken, exchangeCallbackCode, getToken, setToken } from "../auth";

const TOKEN_KEY = "slm_mcp_flow_access_token";

beforeEach(() => {
  localStorage.clear();
  window.history.replaceState({}, "", "/");
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("token 存取", () => {
  it("setToken 后 getToken 可读回", () => {
    setToken("jwt-123");
    expect(getToken()).toBe("jwt-123");
    expect(localStorage.getItem(TOKEN_KEY)).toBe("jwt-123");
  });

  it("clearToken 移除已存 token", () => {
    setToken("jwt-123");
    clearToken();
    expect(getToken()).toBeNull();
  });
});

describe("OIDC 回调用一次性 code 兑换 token", () => {
  it("兑换成功时落地 token 并清理地址栏", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ access_token: "jwt-from-code" }), { status: 200 }));
    window.history.replaceState({}, "", "/?code=one-time-code");

    await expect(exchangeCallbackCode()).resolves.toBe(true);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/auth/exchange");
    expect(JSON.parse(String(init?.body))).toEqual({ code: "one-time-code" });
    expect(getToken()).toBe("jwt-from-code");
    expect(window.location.search).toBe("");
  });

  it("兑换失败时不写入 token", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 400 }));
    window.history.replaceState({}, "", "/?code=expired-code");

    await expect(exchangeCallbackCode()).resolves.toBe(false);
    expect(getToken()).toBeNull();
    // 无论成败都先清掉地址栏里的 code
    expect(window.location.search).toBe("");
  });

  it("URL 无 code 时不发请求", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    await expect(exchangeCallbackCode()).resolves.toBe(false);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(getToken()).toBeNull();
  });

  it("URL 里的 access_token 不再被直接采纳", async () => {
    vi.spyOn(globalThis, "fetch");
    window.history.replaceState({}, "", "/?access_token=leaked-token");

    await expect(exchangeCallbackCode()).resolves.toBe(false);
    expect(getToken()).toBeNull();
  });
});