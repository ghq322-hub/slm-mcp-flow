// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useState } from "react";
import {
  App,
  Alert,
  Button,
  Card,
  Checkbox,
  Form,
  Input,
  InputNumber,
  Select,
  Space,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { SaveOutlined, UserAddOutlined, SafetyOutlined } from "@ant-design/icons";
import { api } from "../lib/api";
import type { RbacGrant, RbacRole, RbacUser } from "../types";

export function RbacAdmin() {
  const { message } = App.useApp();
  const [users, setUsers] = useState<RbacUser[]>([]);
  const [roles, setRoles] = useState<RbacRole[]>([]);
  const [grants, setGrants] = useState<RbacGrant[]>([]);

  const [selectedRoles, setSelectedRoles] = useState<Record<string, string[]>>({});
  const [error, setError] = useState("");
  const [saving, setSaving] = useState<string | null>(null);

  const [userForm] = Form.useForm<{ username: string; display_name?: string }>();
  const [grantForm] = Form.useForm<{ role_code: string; server_id?: number; tool_name: string }>();

  const load = async () => {
    const [u, r, g] = await Promise.all([
      api.get<RbacUser[]>("/rbac/users"),
      api.get<RbacRole[]>("/rbac/roles"),
      api.get<RbacGrant[]>("/rbac/grants"),
    ]);
    setUsers(u.data);
    setRoles(r.data);
    setGrants(g.data);
    setSelectedRoles(Object.fromEntries(u.data.map((x) => [x.username, x.roles])));
  };

  useEffect(() => {
    load().catch((e) => setError(e?.response?.data?.detail ?? String(e)));
  }, []);

  const createUser = async (values: { username: string; display_name?: string }) => {
    setError("");
    try {
      await api.post("/rbac/users", { username: values.username, display_name: values.display_name ?? "" });
      message.success(`已创建用户 ${values.username}`);
      userForm.resetFields();
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    }
  };

  const assignRoles = async (name: string) => {
    setError("");
    setSaving(name);
    try {
      await api.post(`/rbac/users/${name}/roles`, { roles: selectedRoles[name] ?? [] });
      message.success(`${name} 的角色已保存`);
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    } finally {
      setSaving(null);
    }
  };

  const createGrant = async (values: { role_code: string; server_id?: number; tool_name: string }) => {
    setError("");
    try {
      await api.post("/rbac/grants", {
        role_code: values.role_code,
        server_id: values.server_id ?? null,
        tool_name: values.tool_name,
      });
      message.success("已新增工具授权");
      grantForm.resetFields(["server_id", "tool_name"]);
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    }
  };

  const userColumns: ColumnsType<RbacUser> = [
    {
      title: "用户",
      dataIndex: "username",
      width: 180,
      render: (v: string, row) => (
        <Space size={6}>
          <span>{v}</span>
          {row.display_name && <Tag>{row.display_name}</Tag>}
        </Space>
      ),
    },
    {
      title: "角色",
      render: (_, row) => (
        <Checkbox.Group
          value={selectedRoles[row.username] ?? []}
          onChange={(vals) =>
            setSelectedRoles((prev) => ({ ...prev, [row.username]: vals as string[] }))
          }
          options={roles.map((r) => ({ label: r.code, value: r.code }))}
        />
      ),
    },
    {
      title: "操作",
      width: 130,
      render: (_, row) => (
        <Button
          size="small"
          icon={<SaveOutlined />}
          loading={saving === row.username}
          onClick={() => void assignRoles(row.username)}
        >
          保存角色
        </Button>
      ),
    },
  ];

  const grantColumns: ColumnsType<RbacGrant> = [
    { title: "角色", dataIndex: "role_code", width: 160, render: (v: string) => <Tag color="blue">{v}</Tag> },
    {
      title: "Server",
      dataIndex: "server_id",
      width: 110,
      render: (v: number | null) => (v == null ? <Tag>全局</Tag> : v),
    },
    { title: "工具", dataIndex: "tool_name", render: (v: string) => <code>{v}</code> },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      {error && <Alert type="error" showIcon message={error} closable onClose={() => setError("")} />}

      <Card size="small" title="新增用户">
        <Form form={userForm} layout="inline" onFinish={createUser}>
          <Form.Item name="username" rules={[{ required: true, message: "请输入用户名" }]}>
            <Input placeholder="用户名" style={{ width: 180 }} />
          </Form.Item>
          <Form.Item name="display_name">
            <Input placeholder="显示名（可选）" style={{ width: 200 }} />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" icon={<UserAddOutlined />}>
              创建
            </Button>
          </Form.Item>
        </Form>
      </Card>

      <Card size="small" title={`用户与角色（${users.length}）`}>
        <Table<RbacUser>
          rowKey="id"
          size="small"
          columns={userColumns}
          dataSource={users}
          pagination={false}
          scroll={{ x: 700 }}
        />
      </Card>

      <Card size="small" title="新增工具授权">
        <Form form={grantForm} layout="inline" onFinish={createGrant}>
          <Form.Item name="role_code" rules={[{ required: true, message: "请选择角色" }]}>
            <Select
              placeholder="选择角色"
              style={{ width: 180 }}
              options={roles.map((r) => ({ value: r.code, label: `${r.code}（${r.name}）` }))}
            />
          </Form.Item>
          <Form.Item name="server_id" tooltip="留空表示全局生效">
            <InputNumber placeholder="Server ID（留空全局）" style={{ width: 190 }} min={1} />
          </Form.Item>
          <Form.Item name="tool_name" rules={[{ required: true, message: "请输入工具名" }]}>
            <Input placeholder="工具名，如 calc" style={{ width: 200 }} />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" icon={<SafetyOutlined />}>
              授权
            </Button>
          </Form.Item>
        </Form>

        <Table<RbacGrant>
          rowKey="id"
          size="small"
          style={{ marginTop: 12 }}
          columns={grantColumns}
          dataSource={grants}
          pagination={false}
        />
      </Card>
    </Space>
  );
}