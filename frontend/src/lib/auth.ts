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

/**
 * 消费 OIDC 回调 URL 上的一次性 code：清掉地址栏后向后端兑换会话 token。
 *
 * 安全：回调 URL 里只有 60s 有效、单次使用的 code，token 不再经过地址栏，
 * 不会留下浏览器历史、Referer 与代理日志痕迹。
 */
export async function exchangeCallbackCode(): Promise<boolean> {
  const params = new URLSearchParams(window.location.search);
  const code = params.get("code");
  if (!code) return false;
  // 立刻清理地址栏，避免 code 被复制/重放或随刷新残留
  window.history.replaceState({}, "", window.location.pathname);
  try {
    const resp = await fetch("/api/auth/exchange", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code }),
    });
    if (!resp.ok) return false;
    const data = (await resp.json()) as { access_token?: string };
    if (!data.access_token) return false;
    setToken(data.access_token);
    return true;
  } catch {
    return false;
  }
}
