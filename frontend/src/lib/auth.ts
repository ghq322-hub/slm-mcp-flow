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

export interface LoginUser {
  username: string;
  name?: string;
  tenant?: string;
  roles?: string[];
}

/**
 * 本地账号密码登录：成功后把内部会话 JWT 存进 localStorage。
 *
 * 服务端做的校验见 backend `api/auth.py::local_login`（PBKDF2 校验 + 审计 + 签发 JWT）。
 * 这里不缓存密码，也不把凭据写进 URL。
 */
export async function loginWithPassword(
  username: string,
  password: string,
  tenant = "default"
): Promise<LoginUser> {
  const resp = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password, tenant }),
  });
  const data = (await resp.json().catch(() => ({}))) as {
    access_token?: string;
    user?: LoginUser;
    detail?: string;
  };
  if (!resp.ok || !data.access_token) {
    throw new Error(data.detail || "登录失败，请检查用户名与密码");
  }
  setToken(data.access_token);
  return data.user ?? { username };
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