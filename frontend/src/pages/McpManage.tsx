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
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { PlusOutlined, ReloadOutlined, ToolOutlined } from "@ant-design/icons";
import { api } from "../lib/api";
import type { McpServer, McpTool } from "../types";

interface FormValues {
  name: string;
  transport_type: "stdio" | "sse";
  command?: string;
  args?: string;
  url?: string;
  allowed?: string;
}

const splitList = (v?: string) =>
  (v ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

export function McpManage() {
  const { message } = App.useApp();
  const [form] = Form.useForm<FormValues>();
  const transport = Form.useWatch("transport_type", form) ?? "stdio";

  const [servers, setServers] = useState<McpServer[]>([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const [toolsOf, setToolsOf] = useState<McpServer | null>(null);
  const [tools, setTools] = useState<McpTool[]>([]);
  const [toolsLoading, setToolsLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get<McpServer[]>("/mcp-servers/");
      setServers(data);
      setError("");
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const submit = async (values: FormValues) => {
    setSubmitting(true);
    setError("");
    const config =
      values.transport_type === "stdio"
        ? { command: values.command ?? "", args: splitList(values.args), env: {} }
        : { url: values.url ?? "" };
    const allowedTools = splitList(values.allowed);
    try {
      await api.post("/mcp-servers/", {
        name: values.name,
        transport_type: values.transport_type,
        config,
        allowed_tools: allowedTools.length ? allowedTools : null,
      });
      message.success(`已注册并连接：${values.name}`);
      form.resetFields(["name", "command", "args", "url", "allowed"]);
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    } finally {
      setSubmitting(false);
    }
  };

  const openTools = async (row: McpServer) => {
    setToolsOf(row);
    setTools([]);
    setToolsLoading(true);
    try {
      const { data } = await api.get<McpTool[]>(`/mcp-servers/${row.id}/tools`);
      setTools(data);
    } catch (e: any) {
      message.error(e?.response?.data?.detail ?? String(e));
    } finally {
      setToolsLoading(false);
    }
  };

  const columns: ColumnsType<McpServer> = [
    { title: "ID", dataIndex: "id", width: 70 },
    {
      title: "名称",
      dataIndex: "name",
      render: (v: string) => <Typography.Text strong>{v}</Typography.Text>,
    },
    {
      title: "传输",
      dataIndex: "transport_type",
      width: 100,
      render: (v: string) => <Tag color={v === "stdio" ? "geekblue" : "purple"}>{v}</Tag>,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 110,
      render: (v: string) => <Tag color={v === "running" ? "green" : "red"}>{v}</Tag>,
    },
    {
      title: "工具白名单",
      dataIndex: "allowed_tools",
      render: (v: string[] | null) =>
        v?.length ? (
          <Space size={4} wrap>
            {v.map((t) => (
              <Tag key={t}>{t}</Tag>
            ))}
          </Space>
        ) : (
          <Typography.Text type="secondary">全放行</Typography.Text>
        ),
    },
    {
      title: "创建时间",
      dataIndex: "created_at",
      width: 180,
      render: (v: string) => <Typography.Text type="secondary">{v?.replace("T", " ")}</Typography.Text>,
    },
    {
      title: "操作",
      width: 120,
      render: (_, row) => (
        <Button size="small" icon={<ToolOutlined />} onClick={() => openTools(row)}>
          查看工具
        </Button>
      ),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card
        size="small"
        title="注册 MCP 服务"
        extra={
          <Button size="small" icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
            刷新列表
          </Button>
        }
      >
        <Form<FormValues>
          form={form}
          layout="vertical"
          initialValues={{ transport_type: "stdio" }}
          onFinish={submit}
        >
          <Space size={12} wrap align="start">
            <Form.Item name="name" label="名称" rules={[{ required: true, message: "请输入名称" }]} style={{ width: 200 }}>
              <Input placeholder="demo-tools" />
            </Form.Item>
            <Form.Item name="transport_type" label="传输方式" style={{ width: 140 }}>
              <Select
                options={[
                  { value: "stdio", label: "stdio" },
                  { value: "sse", label: "sse" },
                ]}
              />
            </Form.Item>
            {transport === "stdio" ? (
              <>
                <Form.Item name="command" label="命令" style={{ width: 200 }}>
                  <Input placeholder="npx / python" />
                </Form.Item>
                <Form.Item
                  name="args"
                  label="参数（逗号分隔）"
                  style={{ width: 280 }}
                  tooltip="会按逗号拆成 argv，空项自动丢弃"
                >
                  <Input placeholder="/demo/demo_mcp_server.py" />
                </Form.Item>
              </>
            ) : (
              <Form.Item name="url" label="SSE URL" style={{ width: 360 }}>
                <Input placeholder="http://host:8000/sse" />
              </Form.Item>
            )}
            <Form.Item name="allowed" label="工具白名单（留空全放行）" style={{ width: 280 }}>
              <Input placeholder="calc,now" />
            </Form.Item>
            <Form.Item label=" ">
              <Button type="primary" htmlType="submit" icon={<PlusOutlined />} loading={submitting}>
                注册并连接
              </Button>
            </Form.Item>
          </Space>
        </Form>
        {error && <Alert type="error" showIcon message={error} style={{ marginTop: 8 }} />}
      </Card>

      <Card size="small" title={`已注册服务（${servers.length}）`}>
        <Table<McpServer>
          rowKey="id"
          size="small"
          loading={loading}
          columns={columns}
          dataSource={servers}
          pagination={false}
          scroll={{ x: 900 }}
        />
      </Card>

      <Modal
        open={!!toolsOf}
        title={`${toolsOf?.name ?? ""} 的工具`}
        onCancel={() => setToolsOf(null)}
        footer={null}
        width={760}
      >
        <Table<McpTool>
          rowKey="name"
          size="small"
          loading={toolsLoading}
          dataSource={tools}
          pagination={false}
          expandable={{
            expandedRowRender: (r) => (
              <pre style={{ margin: 0, fontSize: 12, background: "#fafafa", padding: 12, borderRadius: 6 }}>
                {JSON.stringify(r.inputSchema, null, 2)}
              </pre>
            ),
          }}
          columns={[
            { title: "工具名", dataIndex: "name", width: 160 },
            {
              title: "说明",
              dataIndex: "description",
              render: (v: string) => <Typography.Text type="secondary">{v}</Typography.Text>,
            },
          ]}
        />
      </Modal>
    </Space>
  );
}