// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useMemo, useState } from "react";
import {
  ApiOutlined,
  AppstoreOutlined,
  AuditOutlined,
  BarChartOutlined,
  CrownOutlined,
  DashboardOutlined,
  LogoutOutlined,
  MessageOutlined,
  PartitionOutlined,
  TeamOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Button, Card, Col, Input, Layout, Menu, Row, Space, Spin, Statistic, Tag, Typography } from "antd";
import type { MenuProps } from "antd";
import { Login } from "./pages/Login";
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

const { Header, Sider, Content } = Layout;

const MENU: MenuProps["items"] = [
  { key: "chat", icon: <MessageOutlined />, label: "调试对话" },
  { key: "mcp", icon: <ApiOutlined />, label: "MCP 管理" },
  { key: "workflow", icon: <PartitionOutlined />, label: "工作流画布" },
  { key: "usage", icon: <BarChartOutlined />, label: "成本报表" },
  { key: "monitoring", icon: <DashboardOutlined />, label: "SLA 监控" },
  { key: "audit", icon: <AuditOutlined />, label: "审计日志" },
  { key: "rbac", icon: <TeamOutlined />, label: "权限管理" },
  { key: "plugins", icon: <AppstoreOutlined />, label: "插件体系" },
  { key: "enterprise", icon: <CrownOutlined />, label: "企业版" },
];

export default function App() {
  const [page, setPage] = useState<Page>("chat");
  const [tenant, setTenantState] = useState<string>(getTenant());
  const [oidcEnabled, setOidcEnabled] = useState(false);
  // 企业版多 IdP：后端 mode=multi 时返回 providers 列表，登录页逐个列出
  const [idps, setIdps] = useState<{ id: string; name: string; login_url: string }[]>([]);
  // 本地账号密码登录开关（后端 LOCAL_AUTH_ENABLED）；开启时未登录先给登录页
  const [localEnabled, setLocalEnabled] = useState(false);
  const [booted, setBooted] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ent, setEnt] = useState<EnterpriseFeatures | null>(null);
  const [reg, setReg] = useState<PluginRegistry | null>(null);

  const loadMe = async () => {
    if (!getToken()) return;
    try {
      const r = await api.get("/auth/me");
      setUser(r.data);
    } catch {
      // token 过期或被吊销：清掉本地态，让登录页接管
      clearToken();
      setUser(null);
    }
  };

  useEffect(() => {
    // 回调页先拿一次性 code 换 token（token 不再走地址栏），再拉当前用户
    const bootstrap = async () => {
      await exchangeCallbackCode();
      await loadMe();
      setBooted(true);
    };
    void bootstrap();
    api
      .get<{
        enabled?: boolean;
        local_enabled?: boolean;
        providers?: { id: string; name: string; login_url: string }[];
      }>("/auth/config")
      .then((r) => {
        setOidcEnabled(!!r.data.enabled);
        setLocalEnabled(!!r.data.local_enabled);
        setIdps(r.data.providers ?? []);
      })
      .catch(() => {
        setOidcEnabled(false);
        setLocalEnabled(false);
        setIdps([]);
      });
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

  const overviewCards = useMemo(
    () => [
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
    ],
    [ent, reg]
  );

  const title = (MENU as { key: string; label: string }[]).find((m) => m.key === page)?.label ?? "";

  // 下面两个 early return 必须放在所有 hooks 之后：否则首渲染少跑 useMemo，
  // 状态更新后 Hook 数量变化会直接抛 "Rendered more hooks than during the previous render"。

  // 认证开关还没拿到时先转圈，避免后台页闪一下再跳登录
  if (!booted) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <Spin size="large" />
      </div>
    );
  }

  // 开启本地登录且当前没有会话：先登录再进后台
  if (localEnabled && !getToken()) {
    return <Login oidcEnabled={oidcEnabled} idps={idps} onSuccess={(u) => setUser(u)} />;
  }

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider breakpoint="lg" collapsedWidth={64} theme="dark" width={208}>
        <div
          style={{
            height: 56,
            display: "flex",
            alignItems: "center",
            gap: 8,
            padding: "0 16px",
            color: "#fff",
            fontWeight: 600,
            letterSpacing: 0.3,
          }}
        >
          <ApiOutlined style={{ fontSize: 18, color: "#60a5fa" }} />
          <span style={{ fontSize: 15 }}>SLM MCP Flow</span>
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[page]}
          items={MENU}
          onClick={({ key }) => setPage(key as Page)}
        />
      </Sider>

      <Layout>
        <Header
          style={{
            height: 56,
            lineHeight: "56px",
            padding: "0 20px",
            borderBottom: "1px solid #f0f0f0",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 16,
          }}
        >
          <Space size={12}>
            <Typography.Text strong style={{ fontSize: 16 }}>
              {title}
            </Typography.Text>
            <Tag color={ent?.edition === "enterprise" ? "gold" : "blue"}>
              {ent?.edition === "enterprise" ? "企业版" : "社区版"}
            </Tag>
          </Space>
          <Space size={12} wrap>
            <Space size={6}>
              <Typography.Text type="secondary">租户</Typography.Text>
              <Input
                size="small"
                style={{ width: 140 }}
                value={tenant}
                onChange={(e) => onTenantChange(e.target.value)}
                placeholder="default"
              />
            </Space>
            {user ? (
              <Space size={8}>
                <Tag icon={<UserOutlined />}>{user.name || user.username || user.sub}</Tag>
                <Button size="small" icon={<LogoutOutlined />} onClick={onLogout}>
                  退出
                </Button>
              </Space>
            ) : (
              oidcEnabled && (
                <Button size="small" type="primary" onClick={onLogin}>
                  SSO 登录
                </Button>
              )
            )}
          </Space>
        </Header>

        <Content style={{ padding: 20, background: "#f5f7fa" }}>
          <Row gutter={[12, 12]} style={{ marginBottom: 12 }}>
            {overviewCards.map((c) => (
              <Col key={c.label} xs={12} md={6}>
                <Card size="small" hoverable onClick={() => setPage(c.target)} styles={{ body: { padding: 16 } }}>
                  <Statistic title={c.label} value={c.value} valueStyle={{ fontSize: 18 }} />
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {c.sub}
                  </Typography.Text>
                </Card>
              </Col>
            ))}
          </Row>

          <div style={{ background: "#fff", borderRadius: 10, padding: 16, minHeight: 420 }}>
            {page === "chat" && <ChatDebug />}
            {page === "mcp" && <McpManage />}
            {page === "workflow" && <WorkflowCanvas />}
            {page === "rbac" && <RbacAdmin />}
            {page === "usage" && <UsageReport />}
            {page === "audit" && <AuditLogPage />}
            {page === "monitoring" && <Monitoring />}
            {page === "plugins" && <Plugins />}
            {page === "enterprise" && <Enterprise />}
          </div>
        </Content>
      </Layout>
    </Layout>
  );
}