// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { AxiosHeaders, type AxiosRequestConfig } from "axios";
import { beforeEach, describe, expect, it } from "vitest";
import { api } from "../api";
import { setTenant } from "../tenant";
import { setToken } from "../auth";

function runRequestInterceptor() {
  const handlers = (api.interceptors.request as unknown as {
    handlers: Array<{ fulfilled: (c: AxiosRequestConfig) => AxiosRequestConfig }>;
  }).handlers;
  const config = { headers: new AxiosHeaders() };
  return handlers[0].fulfilled(config) as { headers: AxiosHeaders };
}

beforeEach(() => {
  localStorage.clear();
});

describe("请求拦截器", () => {
  it("携带租户标识与会话 token", () => {
    setTenant("acme");
    setToken("jwt-123");
    const out = runRequestInterceptor();
    expect(out.headers.get("X-Tenant-Id")).toBe("acme");
    expect(out.headers.get("Authorization")).toBe("Bearer jwt-123");
  });

  it("无 token 时只带租户标识，不写 Authorization", () => {
    setTenant("globex");
    const out = runRequestInterceptor();
    expect(out.headers.get("X-Tenant-Id")).toBe("globex");
    expect(out.headers.has("Authorization")).toBe(false);
  });
});
