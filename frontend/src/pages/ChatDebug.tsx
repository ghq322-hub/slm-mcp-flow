// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useState } from "react";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Col,
  Collapse,
  Empty,
  Input,
  InputNumber,
  Row,
  Space,
  Tag,
  Typography,
} from "antd";
import { PlayCircleOutlined, ReloadOutlined, SendOutlined, ToolOutlined } from "@ant-design/icons";
import { api } from "../lib/api";
import { streamPost } from "../lib/sse";
import type { TaskEvent } from "../types";

type Msg = { role: string; content?: string; tool_calls?: { name: string; args: any }[]; name?: string };

const ROLE_TAG: Record<string, { color: string; label: string }> = {
  system: { color: "default", label: "系统" },
  human: { color: "blue", label: "用户" },
  ai: { color: "purple", label: "助手" },
  tool: { color: "green", label: "工具结果" },
};

function parseToolContent(content?: string) {
  if (!content) return content;
  try {
    const data = JSON.parse(content);
    const text = data?.result?.content?.[0]?.text;
    return typeof text === "string" ? text : content;
  } catch {
    return content;
  }
}

function Transcript({ messages }: { messages: Msg[] }) {
  return (
    <Space direction="vertical" size={10} style={{ width: "100%" }}>
      {messages.map((m, i) => {
        const meta = ROLE_TAG[m.role] ?? { color: "default", label: m.role };
        return (
          <div key={i} style={{ display: "flex", gap: 10 }}>
            <Avatar size={26} style={{ background: "#e6f0ff", color: "#2563eb", flex: "0 0 auto" }}>
              {meta.label.slice(0, 1)}
            </Avatar>
            <div style={{ flex: 1, minWidth: 0 }}>
              <Space size={6} style={{ marginBottom: 4 }}>
                <Tag color={meta.color} style={{ marginInlineEnd: 0 }}>
                  {meta.label}
                </Tag>
                {m.name && <Typography.Text type="secondary" style={{ fontSize: 12 }}>{m.name}</Typography.Text>}
              </Space>
              {m.tool_calls?.length ? (
                <Space direction="vertical" size={2} style={{ width: "100%" }}>
                  {m.tool_calls.map((c, j) => (
                    <div key={j} style={{ fontSize: 13 }}>
                      <ToolOutlined style={{ color: "#16a34a", marginRight: 6 }} />
                      <Typography.Text code>{c.name}</Typography.Text>
                      <Typography.Text type="secondary" style={{ marginLeft: 8, fontSize: 12 }}>
                        {JSON.stringify(c.args)}
                      </Typography.Text>
                    </div>
                  ))}
                </Space>
              ) : (
                <Typography.Paragraph style={{ marginBottom: 0, whiteSpace: "pre-wrap" }}>
                  {m.role === "tool" ? parseToolContent(m.content) : m.content || "…"}
                </Typography.Paragraph>
              )}
            </div>
          </div>
        );
      })}
    </Space>
  );
}

export function ChatDebug() {
  const [query, setQuery] = useState("");
  const [taskId, setTaskId] = useState("");
  const [serverId, setServerId] = useState<number>(1);
  const [userId, setUserId] = useState("");
  const [events, setEvents] = useState<TaskEvent[]>([]);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);

  // 取最后一次 state 事件里的消息，用来渲染成对话
  const messages: Msg[] = (() => {
    for (let i = events.length - 1; i >= 0; i--) {
      const st = events[i].state;
      if (st?.messages) return st.messages as Msg[];
    }
    return [];
  })();

  const run = async () => {
    setError("");
    setEvents([]);
    setRunning(true);
    await streamPost(
      "/api/tasks/run",
      {
        user_query: query,
        mcp_server_id: Number(serverId),
        task_id: taskId || undefined,
        user_id: userId || undefined,
      },
      (ev) => {
        setEvents((prev) => [...prev, ev]);
        if (ev.type === "done" && ev.task_id) setTaskId(ev.task_id);
        if (ev.type === "error") setError(ev.error ?? "运行失败");
      },
      (err) => setError(err),
      userId ? { "X-User-Id": userId } : undefined
    );
    setRunning(false);
  };

  const resume = async () => {
    setError("");
    try {
      const { data } = await api.get(`/tasks/${taskId}/resume`);
      setEvents([{ type: "state", state: data }]);
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    }
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card size="small" title="运行参数">
        <Space size={12} wrap>
          <Space size={6}>
            <Typography.Text type="secondary">MCP Server</Typography.Text>
            <InputNumber
              min={1}
              value={serverId}
              onChange={(v) => setServerId(Number(v ?? 1))}
              style={{ width: 100 }}
            />
          </Space>
          <Space size={6}>
            <Typography.Text type="secondary">用户 ID</Typography.Text>
            <Input value={userId} onChange={(e) => setUserId(e.target.value)} placeholder="demo" style={{ width: 140 }} />
          </Space>
          <Space size={6}>
            <Typography.Text type="secondary">task_id</Typography.Text>
            <Input
              value={taskId}
              onChange={(e) => setTaskId(e.target.value)}
              placeholder="留空新建"
              style={{ width: 260 }}
            />
          </Space>
        </Space>

        <Input.TextArea
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="输入提问，例如：现在几点？另外帮我算一下 128*7+36"
          autoSize={{ minRows: 2, maxRows: 4 }}
          style={{ marginTop: 12 }}
          onPressEnter={(e) => {
            if (!e.shiftKey) {
              e.preventDefault();
              if (!running && query.trim()) void run();
            }
          }}
        />

        <Space size={8} style={{ marginTop: 12 }}>
          <Button
            type="primary"
            icon={<SendOutlined />}
            loading={running}
            disabled={!query.trim()}
            onClick={() => void run()}
          >
            {running ? "运行中…" : "发送 / 新建任务"}
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => void resume()} disabled={!taskId}>
            仅恢复快照
          </Button>
        </Space>
      </Card>

      {error && <Alert type="error" showIcon message={error} />}

      <Row gutter={16}>
        <Col xs={24} lg={14}>
          <Card
            size="small"
            title="对话"
            styles={{ body: { maxHeight: 520, overflow: "auto", minHeight: 200 } }}
            extra={<Tag icon={<PlayCircleOutlined />}>{events.length} 个事件</Tag>}
          >
            {messages.length ? <Transcript messages={messages} /> : <Empty description="暂无对话，发一条试试" />}
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card size="small" title="原始 SSE 事件" styles={{ body: { maxHeight: 520, overflow: "auto" } }}>
            <Collapse
              size="small"
              items={events.map((ev, i) => ({
                key: String(i),
                label: (
                  <Space size={8}>
                    <Tag color={ev.type === "error" ? "red" : ev.type === "done" ? "green" : "blue"}>{ev.type}</Tag>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      #{i + 1}
                    </Typography.Text>
                  </Space>
                ),
                children: (
                  <pre style={{ margin: 0, fontSize: 12, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
                    {JSON.stringify(ev, null, 2)}
                  </pre>
                ),
              }))}
            />
          </Card>
        </Col>
      </Row>
    </Space>
  );
}