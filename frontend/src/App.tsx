// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useState } from "react";
import { ChatDebug } from "./pages/ChatDebug";
import { McpManage } from "./pages/McpManage";
import { AuditLogPage } from "./pages/AuditLog";
import { RbacAdmin } from "./pages/RbacAdmin";
import { UsageReport } from "./pages/UsageReport";
import { WorkflowCanvas } from "./pages/WorkflowCanvas";
import { Monitoring } from "./pages/Monitoring";
import { Enterprise } from "./pages/Enterprise";
import { Plugins } from "./pages/Plugins";
import { getTenant, setTenant } from "./lib/tenant";
import { clearToken, exchangeCallbackCode, getToken } from "./lib/auth";
import { api } from "./lib/api";
import type { EnterpriseFeatures, PluginRegistry } from "./types";

type Page = "chat" | "mcp" | "workflow" | "rbac" | "usage" | "audit" | "monitoring" | "enterprise" | "plugins";

interface AuthUser {
  username?: string;
  name?: string;
  sub?: string;
}

export default function App() {
  const [page, setPage] = useState<Page>("chat");
  const [tenant, setTenantState] = useState<string>(getTenant());
  const [oidcEnabled, setOidcEnabled] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ent, setEnt] = useState<EnterpriseFeatures | null>(null);
  const [reg, setReg] = useState<PluginRegistry | null>(null);

  useEffect(() => {
    // 回调页先拿一次性 code 换 token（token 不再走地址栏），再拉当前用户
    const bootstrapAuth = async () => {
      await exchangeCallbackCode();
      if (!getToken()) return;
      try {
        const r = await api.get("/auth/me");
        setUser(r.data);
      } catch {
        clearToken();
      }
    };
    void bootstrapAuth();
    api
      .get("/auth/config")
      .then((r) => setOidcEnabled(!!r.data.enabled))
      .catch(() => setOidcEnabled(false));
    api
      .get<EnterpriseFeatures>("/enterprise/features")
      .then((r) => setEnt(r.data))
      .catch(() => setEnt(null));
    api
      .get<PluginRegistry>("/plugins")
      .then((r) => setReg(r.data))
      .catch(() => setReg(null));
  }, []);

  const onTenantChange = (value: string) => {
    setTenant(value);
    setTenantState(value);
  };

  const onLogout = async () => {
    try {
      await api.post("/auth/logout");
    } catch {
      // 忽略后端吊销失败，本地仍清理登录态
    }
    clearToken();
    setUser(null);
  };

  const onLogin = () => {
    window.location.href = "/api/auth/login";
  };

  const overviewCards = [
    {
      label: "版本",
      value: ent ? (ent.edition === "enterprise" ? "企业版" : "社区版") : "—",
      sub: "企业版能力",
      target: "enterprise" as Page,
    },
    {
      label: "闭源扩展",
      value: ent ? (ent.enterprise_extension_loaded ? "已加载" : "未加载") : "—",
      sub: ent?.enterprise_package ?? "社区兜底",
      target: "enterprise" as Page,
    },
    {
      label: "校验器",
      value: reg ? `${reg.validators.length} 个` : "—",
      sub: "自定义工具校验器",
      target: "plugins" as Page,
    },
    {
      label: "成本策略",
      value: reg ? `${reg.cost_strategies.length} 个` : "—",
      sub: `默认 ${reg?.default_strategy ?? "default"}`,
      target: "plugins" as Page,
    },
  ];

  return (
    <main className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between mb-4">
        <h1 className="text-2xl font-bold">SLM MCP Flow Console</h1>
        <div className="flex items-center gap-3 text-sm">
          <label className="flex items-center gap-2">
            租户
            <input
              className="border rounded px-2 py-1 w-40"
              value={tenant}
              onChange={(e) => onTenantChange(e.target.value)}
              placeholder="default"
            />
          </label>
          {oidcEnabled &&
            (user ? (
              <>
                <span>当前用户：{user.name || user.username || user.sub}</span>
                <button onClick={onLogout} className="border rounded px-3 py-1">退出</button>
              </>
            ) : (
              <button onClick={onLogin} className="border rounded px-3 py-1">SSO 登录</button>
            ))}
        </div>
      </div>
      <div className="my-4 flex gap-3 flex-wrap">
        <button onClick={() => setPage("chat")} className="border rounded px-3 py-1">调试对话</button>
        <button onClick={() => setPage("mcp")} className="border rounded px-3 py-1">MCP 管理</button>
        <button onClick={() => setPage("workflow")} className="border rounded px-3 py-1">工作流画布</button>
        <button onClick={() => setPage("rbac")} className="border rounded px-3 py-1">权限管理</button>
        <button onClick={() => setPage("usage")} className="border rounded px-3 py-1">成本报表</button>
        <button onClick={() => setPage("audit")} className="border rounded px-3 py-1">审计日志</button>
        <button onClick={() => setPage("monitoring")} className="border rounded px-3 py-1">SLA 监控</button>
        <button onClick={() => setPage("plugins")} className="border rounded px-3 py-1">插件体系</button>
        <button onClick={() => setPage("enterprise")} className="border rounded px-3 py-1">企业版</button>
      </div>
      <div className="my-4 grid grid-cols-2 md:grid-cols-4 gap-3">
        {overviewCards.map((c) => (
          <button
            key={c.label}
            onClick={() => setPage(c.target)}
            className="border rounded p-3 text-left hover:bg-gray-50"
          >
            <div className="text-xs text-gray-500">{c.label}</div>
            <div className="font-semibold mt-1">{c.value}</div>
            <div className="text-xs text-gray-500 mt-0.5">{c.sub}</div>
          </button>
        ))}
      </div>
      {page === "chat" && <ChatDebug />}
      {page === "mcp" && <McpManage />}
      {page === "workflow" && <WorkflowCanvas />}
      {page === "rbac" && <RbacAdmin />}
      {page === "usage" && <UsageReport />}
      {page === "audit" && <AuditLogPage />}
      {page === "monitoring" && <Monitoring />}
      {page === "plugins" && <Plugins />}
      {page === "enterprise" && <Enterprise />}
    </main>
  );
}
