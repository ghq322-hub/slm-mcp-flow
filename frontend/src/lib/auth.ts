// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

const TOKEN_KEY = "slm_mcp_flow_access_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

/** 从 OIDC 回调 URL 解析 access_token 并落地存储，返回是否已消费。 */
export function consumeCallbackToken(): boolean {
  const params = new URLSearchParams(window.location.search);
  const token = params.get("access_token");
  if (token) {
    setToken(token);
    // 清理地址栏中的 token
    window.history.replaceState({}, "", window.location.pathname);
    return true;
  }
  return false;
}
