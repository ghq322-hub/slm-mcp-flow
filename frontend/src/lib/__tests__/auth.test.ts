// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { beforeEach, describe, expect, it } from "vitest";
import { clearToken, consumeCallbackToken, getToken, setToken } from "../auth";

const TOKEN_KEY = "slm_mcp_flow_access_token";

beforeEach(() => {
  localStorage.clear();
  window.history.replaceState({}, "", "/");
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

describe("OIDC 回调消费 token", () => {
  it("URL 携带 access_token 时落地存储并清理地址栏", () => {
    window.history.replaceState({}, "", "/?access_token=callback-abc");
    expect(consumeCallbackToken()).toBe(true);
    expect(getToken()).toBe("callback-abc");
    expect(window.location.search).toBe("");
  });

  it("URL 无 access_token 时不写入", () => {
    window.history.replaceState({}, "", "/?code=xyz");
    expect(consumeCallbackToken()).toBe(false);
    expect(getToken()).toBeNull();
  });
});
