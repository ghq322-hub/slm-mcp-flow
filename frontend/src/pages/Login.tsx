// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useState } from "react";
import { Alert, Button, Card, Divider, Form, Input, Space, Typography } from "antd";
import { ApiOutlined, LockOutlined, TeamOutlined, UserOutlined } from "@ant-design/icons";
import { ParticleField } from "../components/ParticleField";
import { loginWithPassword, type LoginUser } from "../lib/auth";

interface IdpOption {
  id: string;
  name: string;
  login_url: string;
}

interface Props {
  /** OIDC/SSO 是否可用；可用时在表单下方给跳转入口 */
  oidcEnabled: boolean;
  /** 企业版多 IdP（mode=multi）：有值时逐个列出身份源按钮 */
  idps?: IdpOption[];
  onSuccess: (user: LoginUser) => void;
}

export function Login({ oidcEnabled, idps = [], onSuccess }: Props) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const onFinish = async (values: { username: string; password: string; tenant?: string }) => {
    setLoading(true);
    setError("");
    try {
      const user = await loginWithPassword(values.username.trim(), values.password, values.tenant || "default");
      onSuccess(user);
    } catch (e: any) {
      setError(e?.message ?? String(e));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        position: "relative",
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        overflow: "hidden",
        background: "radial-gradient(circle at 20% 20%, #16233f 0%, #0b1220 45%, #060a12 100%)",
        padding: 24,
      }}
    >
      {/* 动态粒子网络：纯装饰，pointer-events:none 不挡表单交互 */}
      <ParticleField />

      {/* 中央光晕，把视线收拢到登录卡片 */}
      <div
        aria-hidden="true"
        style={{
          position: "absolute",
          width: 720,
          height: 720,
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(37,99,235,0.20) 0%, rgba(37,99,235,0.06) 40%, transparent 70%)",
          filter: "blur(8px)",
          pointerEvents: "none",
        }}
      />

      <Card
        style={{
          position: "relative",
          width: 400,
          background: "rgba(255,255,255,0.96)",
          boxShadow: "0 24px 64px rgba(0,0,0,0.45)",
          backdropFilter: "blur(6px)",
        }}
        styles={{ body: { padding: 32 } }}
      >
        <Space direction="vertical" size={4} style={{ width: "100%", marginBottom: 20 }}>
          <Space size={8}>
            <ApiOutlined style={{ fontSize: 22, color: "#2563eb" }} />
            <Typography.Title level={4} style={{ margin: 0 }}>
              SLM MCP Flow
            </Typography.Title>
          </Space>
          <Typography.Text type="secondary">登录到控制台</Typography.Text>
        </Space>

        {error && <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} />}

        <Form layout="vertical" onFinish={onFinish} initialValues={{ tenant: "default" }} requiredMark={false}>
          <Form.Item name="username" label="用户名" rules={[{ required: true, message: "请输入用户名" }]}>
            <Input prefix={<UserOutlined />} placeholder="admin" autoComplete="username" />
          </Form.Item>
          <Form.Item name="password" label="密码" rules={[{ required: true, message: "请输入密码" }]}>
            <Input.Password prefix={<LockOutlined />} placeholder="密码" autoComplete="current-password" />
          </Form.Item>
          <Form.Item name="tenant" label="租户">
            <Input placeholder="default" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={loading} size="large">
            登录
          </Button>
        </Form>

        {oidcEnabled && (
          <>
            <Divider plain style={{ margin: "18px 0 14px" }}>
              or
            </Divider>
            <Space direction="vertical" size={8} style={{ width: "100%" }}>
              {idps.length > 0 && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  企业身份源（{idps.length}）
                </Typography.Text>
              )}
              {idps.length > 0 ? (
                idps.map((p) => (
                  <Button
                    key={p.id}
                    block
                    size="large"
                    icon={<TeamOutlined />}
                    onClick={() => {
                      window.location.href = p.login_url;
                    }}
                  >
                    {p.name}
                  </Button>
                ))
              ) : (
                <Button block size="large" onClick={() => (window.location.href = "/api/auth/login")}>
                  使用企业 SSO 登录
                </Button>
              )}
            </Space>
          </>
        )}
      </Card>
    </div>
  );
}