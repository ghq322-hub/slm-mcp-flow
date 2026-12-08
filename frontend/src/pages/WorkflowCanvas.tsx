// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useCallback, useEffect, useState } from "react";
import ReactFlow, {
  Background,
  Controls,
  Handle,
  Position,
  addEdge,
  useEdgesState,
  useNodesState,
  type Connection,
  type Edge,
  type Node,
} from "reactflow";
import "reactflow/dist/style.css";
import {
  App,
  Button,
  Card,
  Col,
  Divider,
  Input,
  InputNumber,
  Row,
  Select,
  Space,
  Tag,
  Typography,
} from "antd";
import {
  CloudUploadOutlined,
  CopyOutlined,
  FileAddOutlined,
  InboxOutlined,
  PlayCircleOutlined,
  SaveOutlined,
} from "@ant-design/icons";
import { api } from "../lib/api";
import { streamPost } from "../lib/sse";
import type { FlowNodeType, WorkflowTemplate } from "../types";
import { NestedDefinitionEditor, type NestedDefinition } from "./NestedDefinitionEditor";

let idSeq = 100;

const NODE_LABEL: Record<FlowNodeType, string> = {
  start: "开始",
  llm: "大模型",
  tool: "MCP 工具",
  condition: "条件分支",
  subgraph: "子图",
  loop: "循环",
};

const STATUS_LABEL: Record<string, string> = {
  draft: "草稿",
  published: "已发布",
  archived: "已归档",
};

const STATUS_COLOR: Record<string, string> = {
  draft: "default",
  published: "green",
  archived: "orange",
};

function CardNode({ data }: any) {
  return (
    <div
      style={{
        border: "1px solid #d9d9d9",
        borderRadius: 8,
        padding: "6px 10px",
        background: "#fff",
        boxShadow: "0 1px 3px rgba(0,0,0,0.08)",
        minWidth: 120,
      }}
    >
      <Handle type="target" position={Position.Left} />
      <div style={{ fontSize: 11, color: "#8c8c8c" }}>{data.type}</div>
      <div style={{ fontSize: 13, fontWeight: 600 }}>{data.label}</div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const nodeTypes = {
  start: CardNode,
  llm: CardNode,
  tool: CardNode,
  condition: CardNode,
  subgraph: CardNode,
  loop: CardNode,
};

type FlowNodeData = { type: FlowNodeType; label: string; config?: Record<string, any> };

const EMPTY_DEF: NestedDefinition = { nodes: [], edges: [] };
const COND_OPS = ["eq", "contains", "gt", "lt", "default"];

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <Space direction="vertical" size={2} style={{ width: "100%" }}>
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        {label}
      </Typography.Text>
      {children}
    </Space>
  );
}

function NodeConfigPanel({
  node,
  onPatchNode,
  onPatchConfig,
}: {
  node: Node<FlowNodeData>;
  onPatchNode: (id: string, patch: Partial<FlowNodeData>) => void;
  onPatchConfig: (id: string, config: Record<string, any>) => void;
}) {
  const cfg = node.data.config ?? {};
  const setCfg = (patch: Record<string, any>) => onPatchConfig(node.id, { ...cfg, ...patch });
  const type = node.data.type;

  return (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Field label="标签">
        <Input
          size="small"
          value={node.data.label}
          onChange={(e) => onPatchNode(node.id, { label: e.target.value })}
        />
      </Field>

      {type === "llm" && (
        <Field label="系统提示词">
          <Input.TextArea
            value={cfg.prompt ?? ""}
            onChange={(e) => setCfg({ prompt: e.target.value })}
            autoSize={{ minRows: 4, maxRows: 8 }}
          />
        </Field>
      )}

      {type === "tool" && (
        <>
          <Row gutter={8}>
            <Col span={10}>
              <Field label="服务 ID">
                <InputNumber
                  size="small"
                  style={{ width: "100%" }}
                  value={cfg.server_id ?? null}
                  onChange={(v) => setCfg({ server_id: v === null ? undefined : Number(v) })}
                />
              </Field>
            </Col>
            <Col span={14}>
              <Field label="工具名">
                <Input
                  size="small"
                  value={cfg.tool_name ?? ""}
                  onChange={(e) => setCfg({ tool_name: e.target.value })}
                />
              </Field>
            </Col>
          </Row>
          <Field label="参数 JSON">
            <Input.TextArea
              value={JSON.stringify(cfg.arguments ?? {}, null, 2)}
              onChange={(e) => {
                try {
                  setCfg({ arguments: JSON.parse(e.target.value || "{}") });
                } catch {
                  /* 保留待修正 */
                }
              }}
              autoSize={{ minRows: 3, maxRows: 8 }}
              style={{ fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", fontSize: 12 }}
            />
          </Field>
        </>
      )}

      {type === "condition" && (
        <>
          <Field label="变量">
            <Input
              size="small"
              value={cfg.variable ?? "last_output"}
              onChange={(e) => setCfg({ variable: e.target.value })}
            />
          </Field>
          <Row gutter={8}>
            <Col span={10}>
              <Field label="比较">
                <Select
                  size="small"
                  style={{ width: "100%" }}
                  value={cfg.op ?? "default"}
                  onChange={(v) => setCfg({ op: v })}
                  options={COND_OPS.map((op) => ({ value: op, label: op }))}
                />
              </Field>
            </Col>
            <Col span={14}>
              <Field label="值">
                <Input size="small" value={cfg.value ?? ""} onChange={(e) => setCfg({ value: e.target.value })} />
              </Field>
            </Col>
          </Row>
        </>
      )}

      {type === "subgraph" && (
        <Field label="嵌套子图定义">
          <NestedDefinitionEditor
            value={cfg.definition ?? EMPTY_DEF}
            onChange={(definition) => setCfg({ definition })}
          />
        </Field>
      )}

      {type === "loop" && (
        <>
          <Field label="最大迭代">
            <InputNumber
              size="small"
              style={{ width: "100%" }}
              value={cfg.max_iterations ?? 10}
              onChange={(v) => setCfg({ max_iterations: Number(v ?? 10) })}
            />
          </Field>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            退出条件（满足即退出）
          </Typography.Text>
          <Space size={6} style={{ width: "100%" }}>
            <Input
              size="small"
              placeholder="变量"
              value={cfg.condition?.variable ?? "last_output"}
              onChange={(e) => setCfg({ condition: { ...(cfg.condition ?? {}), variable: e.target.value } })}
            />
            <Select
              size="small"
              style={{ width: 110 }}
              value={cfg.condition?.op ?? "default"}
              onChange={(v) => setCfg({ condition: { ...(cfg.condition ?? {}), op: v } })}
              options={COND_OPS.map((op) => ({ value: op, label: op }))}
            />
            <Input
              size="small"
              placeholder="值"
              value={cfg.condition?.value ?? ""}
              onChange={(e) => setCfg({ condition: { ...(cfg.condition ?? {}), value: e.target.value } })}
            />
          </Space>
          <Field label="循环体子图定义">
            <NestedDefinitionEditor
              value={cfg.definition ?? EMPTY_DEF}
              onChange={(definition) => setCfg({ definition })}
            />
          </Field>
        </>
      )}
    </Space>
  );
}

export function WorkflowCanvas() {
  const { message } = App.useApp();
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNodeData>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge[]>([]);
  const [name, setName] = useState("未命名流程");
  const [description, setDescription] = useState("");
  const [templates, setTemplates] = useState<WorkflowTemplate[]>([]);
  const [currentId, setCurrentId] = useState<number | null>(null);
  const [grayInput, setGrayInput] = useState<number>(0);
  const [runQuery, setRunQuery] = useState("");
  const [runLogs, setRunLogs] = useState<string[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const selected = nodes.find((n) => n.id === selectedId) ?? null;

  const patchNode = (id: string, patch: Partial<FlowNodeData>) =>
    setNodes((ns) => ns.map((n) => (n.id === id ? { ...n, data: { ...n.data, ...patch } } : n)));

  const patchConfig = (id: string, config: Record<string, any>) =>
    setNodes((ns) => ns.map((n) => (n.id === id ? { ...n, data: { ...n.data, config } } : n)));

  const loadTemplates = useCallback(async () => {
    const { data } = await api.get<WorkflowTemplate[]>("/workflows/");
    setTemplates(data);
  }, []);

  useEffect(() => {
    loadTemplates().catch(() => undefined);
  }, [loadTemplates]);

  const onConnect = useCallback(
    (conn: Connection) => setEdges((eds) => addEdge(conn, eds)),
    [setEdges]
  );

  const addNode = (type: FlowNodeType) => {
    const id = `n${idSeq++}`;
    const position = { x: 80 + nodes.length * 60, y: 80 + nodes.length * 60 };
    setNodes((ns) => [...ns, { id, type, position, data: { type, label: NODE_LABEL[type] } }]);
  };

  const save = async () => {
    const definition = {
      nodes: nodes.map((n) => ({ id: n.id, type: n.type, position: n.position, data: n.data })),
      edges: edges.map((e) => ({ id: e.id, source: e.source, target: e.target })),
    };
    const payload = { name, description, definition };
    try {
      if (currentId) {
        const { data } = await api.put<WorkflowTemplate>(`/workflows/${currentId}`, payload);
        setCurrentId(data.id);
      } else {
        const { data } = await api.post<WorkflowTemplate>("/workflows/", payload);
        setCurrentId(data.id);
      }
      message.success("已保存");
      await loadTemplates();
    } catch (e: any) {
      message.error(e?.response?.data?.detail ?? String(e));
    }
  };

  const load = async (id: number) => {
    const { data } = await api.get<WorkflowTemplate>(`/workflows/${id}`);
    setCurrentId(data.id);
    setName(data.name);
    setDescription(data.description ?? "");
    setGrayInput(Number(data.gray_percent ?? 0));
    setNodes(
      (data.definition.nodes ?? []).map((n) => ({
        id: n.id,
        type: n.type,
        position: n.position,
        data: { type: n.type, label: n.data.label, config: n.data.config },
      }))
    );
    setEdges((data.definition.edges ?? []).map((e) => ({ id: e.id, source: e.source, target: e.target })));
  };

  const run = async () => {
    const definition = {
      nodes: nodes.map((n) => ({ id: n.id, type: n.type, position: n.position, data: n.data })),
      edges: edges.map((e) => ({ id: e.id, source: e.source, target: e.target })),
    };
    setRunLogs([]);
    setRunning(true);
    await streamPost(
      "/api/workflows/run",
      { definition, user_query: runQuery },
      (ev) => setRunLogs((ls) => [...ls, JSON.stringify(ev)]),
      (err) => setRunLogs((ls) => [...ls, `error: ${err}`])
    );
    setRunning(false);
  };

  const publish = async () => {
    if (!currentId) return;
    const gray_percent = Math.max(0, Math.min(100, Number(grayInput) || 0));
    await api.post(`/workflows/${currentId}/publish`, { gray_percent });
    message.success("已发布");
    await loadTemplates();
  };

  const archive = async () => {
    if (!currentId) return;
    await api.post(`/workflows/${currentId}/archive`);
    message.success("已归档");
    await loadTemplates();
  };

  const cloneVersion = async () => {
    if (!currentId) return;
    const { data } = await api.post<WorkflowTemplate>(`/workflows/${currentId}/clone-version`);
    message.success(`已克隆为 v${data.version} 草稿`);
    await load(data.id);
  };

  const reset = () => {
    setCurrentId(null);
    setNodes([]);
    setEdges([]);
    setName("未命名流程");
    setDescription("");
    setSelectedId(null);
  };

  return (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Card size="small">
        <Space size={10} wrap>
          <Input value={name} onChange={(e) => setName(e.target.value)} style={{ width: 200 }} prefix="名称" />
          <Input
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="描述"
            style={{ width: 220 }}
          />
          <Select
            placeholder="加载已有模板"
            style={{ width: 260 }}
            value={currentId ?? undefined}
            onChange={(v) => void load(Number(v))}
            options={templates.map((t) => ({
              value: t.id,
              label: `${t.name} v${t.version}（${STATUS_LABEL[t.status] ?? t.status}）`,
            }))}
          />
          <Button type="primary" icon={<SaveOutlined />} onClick={() => void save()}>
            保存模板
          </Button>
          <Button icon={<FileAddOutlined />} onClick={reset}>
            新建
          </Button>
          <Space size={6}>
            <Typography.Text type="secondary">灰度%</Typography.Text>
            <InputNumber min={0} max={100} value={grayInput} onChange={(v) => setGrayInput(Number(v ?? 0))} style={{ width: 80 }} />
          </Space>
          <Button icon={<CloudUploadOutlined />} disabled={!currentId} onClick={() => void publish()}>
            发布
          </Button>
          <Button icon={<InboxOutlined />} disabled={!currentId} onClick={() => void archive()}>
            归档
          </Button>
          <Button icon={<CopyOutlined />} disabled={!currentId} onClick={() => void cloneVersion()}>
            克隆版本
          </Button>
          {currentId && <Tag color="blue">当前：#{currentId}</Tag>}
        </Space>
      </Card>

      <Row gutter={12}>
        <Col flex="150px">
          <Card
            size="small"
            title="节点面板"
            styles={{ body: { padding: 12 } }}
          >
            <Space direction="vertical" size={8} style={{ width: "100%" }}>
              {(["start", "llm", "tool", "condition", "subgraph", "loop"] as FlowNodeType[]).map((t) => (
                <Button key={t} block onClick={() => addNode(t)}>
                  {NODE_LABEL[t]}
                </Button>
              ))}
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                点击添加节点，拖拽手柄连线。
              </Typography.Text>
            </Space>
          </Card>
        </Col>

        <Col flex="auto">
          <Card size="small" styles={{ body: { padding: 0, height: 520 } }}>
            <ReactFlow
              nodes={nodes}
              edges={edges}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              onNodeClick={(_, node) => setSelectedId(node.id)}
              nodeTypes={nodeTypes}
              fitView
            >
              <Background />
              <Controls />
            </ReactFlow>
          </Card>
        </Col>

        <Col flex="320px">
          <Card
            size="small"
            title="节点配置"
            styles={{ body: { height: 480, overflow: "auto", padding: 12 } }}
          >
            {!selected && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                选中画布中的节点进行配置
              </Typography.Text>
            )}
            {selected && (
              <NodeConfigPanel node={selected} onPatchNode={patchNode} onPatchConfig={patchConfig} />
            )}
          </Card>
        </Col>
      </Row>

      <Card size="small" title="试运行当前画布">
        <div style={{ display: "flex", gap: 8 }}>
          <Input
            value={runQuery}
            onChange={(e) => setRunQuery(e.target.value)}
            placeholder="输入提问 / 触发词"
            onPressEnter={() => void run()}
          />
          <Button type="primary" icon={<PlayCircleOutlined />} loading={running} onClick={() => void run()}>
            运行
          </Button>
        </div>
        <Divider style={{ margin: "10px 0" }} />
        <pre
          style={{
            margin: 0,
            fontSize: 12,
            background: "#fafafa",
            border: "1px solid #f0f0f0",
            borderRadius: 6,
            padding: 10,
            height: 150,
            overflow: "auto",
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
          }}
        >
          {runLogs.length ? runLogs.join("\n") : "暂无执行事件"}
        </pre>
      </Card>
    </Space>
  );
}