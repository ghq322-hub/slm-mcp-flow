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

function CardNode({ data }: any) {
  return (
    <div className="border rounded px-3 py-2 bg-white shadow-sm min-w-[120px]">
      <Handle type="target" position={Position.Left} />
      <div className="text-xs text-gray-500">{data.type}</div>
      <div className="text-sm font-semibold">{data.label}</div>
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
    <div className="space-y-3">
      <div>
        <div className="text-xs text-gray-500 mb-1">标签</div>
        <input
          value={node.data.label}
          onChange={(e) => onPatchNode(node.id, { label: e.target.value })}
          className="border rounded px-2 py-1 text-sm w-full"
        />
      </div>

      {type === "llm" && (
        <div>
          <div className="text-xs text-gray-500 mb-1">系统提示词</div>
          <textarea
            value={cfg.prompt ?? ""}
            onChange={(e) => setCfg({ prompt: e.target.value })}
            rows={4}
            className="border rounded px-2 py-1 text-sm w-full"
          />
        </div>
      )}

      {type === "tool" && (
        <>
          <div className="flex gap-2">
            <div className="flex-1">
              <div className="text-xs text-gray-500 mb-1">服务 ID</div>
              <input
                type="number"
                value={cfg.server_id ?? ""}
                onChange={(e) => setCfg({ server_id: Number(e.target.value) })}
                className="border rounded px-2 py-1 text-sm w-full"
              />
            </div>
            <div className="flex-1">
              <div className="text-xs text-gray-500 mb-1">工具名</div>
              <input
                value={cfg.tool_name ?? ""}
                onChange={(e) => setCfg({ tool_name: e.target.value })}
                className="border rounded px-2 py-1 text-sm w-full"
              />
            </div>
          </div>
          <div>
            <div className="text-xs text-gray-500 mb-1">参数 JSON</div>
            <textarea
              value={JSON.stringify(cfg.arguments ?? {}, null, 2)}
              onChange={(e) => {
                try {
                  setCfg({ arguments: JSON.parse(e.target.value || "{}") });
                } catch {
                  /* 保留待修正 */
                }
              }}
              rows={3}
              className="border rounded px-2 py-1 text-sm w-full font-mono"
            />
          </div>
        </>
      )}

      {type === "condition" && (
        <div className="space-y-2">
          <div>
            <div className="text-xs text-gray-500 mb-1">变量</div>
            <input
              value={cfg.variable ?? "last_output"}
              onChange={(e) => setCfg({ variable: e.target.value })}
              className="border rounded px-2 py-1 text-sm w-full"
            />
          </div>
          <div className="flex gap-2">
            <div className="flex-1">
              <div className="text-xs text-gray-500 mb-1">比较</div>
              <select
                value={cfg.op ?? "default"}
                onChange={(e) => setCfg({ op: e.target.value })}
                className="border rounded px-1 py-1 text-sm w-full"
              >
                {COND_OPS.map((op) => (
                  <option key={op} value={op}>
                    {op}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex-1">
              <div className="text-xs text-gray-500 mb-1">值</div>
              <input
                value={cfg.value ?? ""}
                onChange={(e) => setCfg({ value: e.target.value })}
                className="border rounded px-2 py-1 text-sm w-full"
              />
            </div>
          </div>
        </div>
      )}

      {type === "subgraph" && (
        <div>
          <div className="text-xs text-gray-500 mb-1">嵌套子图定义</div>
          <NestedDefinitionEditor
            value={cfg.definition ?? EMPTY_DEF}
            onChange={(definition) => setCfg({ definition })}
          />
        </div>
      )}

      {type === "loop" && (
        <div className="space-y-2">
          <div className="flex gap-2 items-center">
            <div className="flex-1">
              <div className="text-xs text-gray-500 mb-1">最大迭代</div>
              <input
                type="number"
                value={cfg.max_iterations ?? 10}
                onChange={(e) => setCfg({ max_iterations: Number(e.target.value) })}
                className="border rounded px-2 py-1 text-sm w-full"
              />
            </div>
          </div>
          <div className="text-xs text-gray-500">退出条件（满足即退出）</div>
          <div className="flex gap-2">
            <input
              placeholder="变量"
              value={cfg.condition?.variable ?? "last_output"}
              onChange={(e) => setCfg({ condition: { ...(cfg.condition ?? {}), variable: e.target.value } })}
              className="border rounded px-1 py-1 text-sm flex-1"
            />
            <select
              value={cfg.condition?.op ?? "default"}
              onChange={(e) => setCfg({ condition: { ...(cfg.condition ?? {}), op: e.target.value } })}
              className="border rounded px-1 py-1 text-sm"
            >
              {COND_OPS.map((op) => (
                <option key={op} value={op}>
                  {op}
                </option>
              ))}
            </select>
            <input
              placeholder="值"
              value={cfg.condition?.value ?? ""}
              onChange={(e) => setCfg({ condition: { ...(cfg.condition ?? {}), value: e.target.value } })}
              className="border rounded px-1 py-1 text-sm flex-1"
            />
          </div>
          <div className="text-xs text-gray-500 mb-1">循环体子图定义</div>
          <NestedDefinitionEditor
            value={cfg.definition ?? EMPTY_DEF}
            onChange={(definition) => setCfg({ definition })}
          />
        </div>
      )}
    </div>
  );
}

export function WorkflowCanvas() {
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNodeData>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge[]>([]);
  const [name, setName] = useState("未命名流程");
  const [description, setDescription] = useState("");
  const [templates, setTemplates] = useState<WorkflowTemplate[]>([]);
  const [currentId, setCurrentId] = useState<number | null>(null);
  const [grayInput, setGrayInput] = useState("0");
  const [message, setMessage] = useState("");
  const [runQuery, setRunQuery] = useState("");
  const [runLogs, setRunLogs] = useState<string[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const selected = nodes.find((n) => n.id === selectedId) ?? null;

  const patchNode = (id: string, patch: Partial<FlowNodeData>) =>
    setNodes((ns) => ns.map((n) => (n.id === id ? { ...n, data: { ...n.data, ...patch } } : n)));

  const patchConfig = (id: string, config: Record<string, any>) =>
    setNodes((ns) =>
      ns.map((n) => (n.id === id ? { ...n, data: { ...n.data, config } } : n))
    );

  const getConfig = (): Record<string, any> => selected?.data.config ?? {};

  const loadTemplates = useCallback(async () => {
    const { data } = await api.get<WorkflowTemplate[]>("/workflows");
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
    const node: Node<FlowNodeData> = {
      id,
      type,
      position,
      data: { type, label: NODE_LABEL[type] },
    };
    setNodes((ns) => [...ns, node]);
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
        const { data } = await api.post<WorkflowTemplate>("/workflows", payload);
        setCurrentId(data.id);
      }
      setMessage("已保存");
      await loadTemplates();
    } catch (e: any) {
      setMessage(e?.response?.data?.detail ?? String(e));
    }
  };

  const load = async (id: number) => {
    const { data } = await api.get<WorkflowTemplate>(`/workflows/${id}`);
    setCurrentId(data.id);
    setName(data.name);
    setDescription(data.description ?? "");
    setGrayInput(String(data.gray_percent ?? 0));
    setNodes(
      (data.definition.nodes ?? []).map((n) => ({
        id: n.id,
        type: n.type,
        position: n.position,
        data: { type: n.type, label: n.data.label, config: n.data.config },
      }))
    );
    setEdges(
      (data.definition.edges ?? []).map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
      }))
    );
  };

  const run = async () => {
    const definition = {
      nodes: nodes.map((n) => ({ id: n.id, type: n.type, position: n.position, data: n.data })),
      edges: edges.map((e) => ({ id: e.id, source: e.source, target: e.target })),
    };
    setRunLogs([]);
    await streamPost(
      "/api/workflows/run",
      { definition, user_query: runQuery },
      (ev) => setRunLogs((ls) => [...ls, JSON.stringify(ev)]),
      (err) => setRunLogs((ls) => [...ls, `error: ${err}`])
    );
  };

  const publish = async () => {
    if (!currentId) return;
    const gray_percent = Math.max(0, Math.min(100, Number(grayInput) || 0));
    await api.post(`/workflows/${currentId}/publish`, { gray_percent });
    setMessage("已发布");
    await loadTemplates();
  };

  const archive = async () => {
    if (!currentId) return;
    await api.post(`/workflows/${currentId}/archive`);
    setMessage("已归档");
    await loadTemplates();
  };

  const cloneVersion = async () => {
    if (!currentId) return;
    const { data } = await api.post<WorkflowTemplate>(`/workflows/${currentId}/clone-version`);
    setMessage(`已克隆为 v${data.version} 草稿`);
    await load(data.id);
  };

  const reset = () => {
    setCurrentId(null);
    setNodes([]);
    setEdges([]);
    setName("未命名流程");
    setDescription("");
  };

  return (
    <div className="p-6 space-y-4">
      <h2 className="text-xl font-bold">工作流画布</h2>

      <div className="flex gap-3 items-center flex-wrap">
        <input value={name} onChange={(e) => setName(e.target.value)} className="border rounded px-2 py-1" />
        <input
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="描述"
          className="border rounded px-2 py-1"
        />
        <select onChange={(e) => e.target.value && load(Number(e.target.value))} value={currentId ?? ""}>
          <option value="">加载已有模板</option>
          {templates.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name} v{t.version}（{STATUS_LABEL[t.status] ?? t.status}）
            </option>
          ))}
        </select>
        <button onClick={save} className="bg-blue-600 text-white rounded px-3 py-1">保存模板</button>
        <button onClick={reset} className="border rounded px-3 py-1">新建</button>
        <label className="flex items-center gap-1 text-sm">
          灰度%
          <input
            type="number"
            min={0}
            max={100}
            value={grayInput}
            onChange={(e) => setGrayInput(e.target.value)}
            className="border rounded px-1 py-1 w-16"
          />
        </label>
        <button onClick={publish} disabled={!currentId} className="border rounded px-3 py-1 hover:bg-gray-50 disabled:opacity-40">发布</button>
        <button onClick={archive} disabled={!currentId} className="border rounded px-3 py-1 hover:bg-gray-50 disabled:opacity-40">归档</button>
        <button onClick={cloneVersion} disabled={!currentId} className="border rounded px-3 py-1 hover:bg-gray-50 disabled:opacity-40">克隆版本</button>
        {message && <span className="text-sm text-green-600">{message}</span>}
      </div>

      <div className="flex gap-4">
        <div className="w-40 border rounded p-3 space-y-2">
          <div className="text-sm font-semibold mb-2">节点面板</div>
          {(["start", "llm", "tool", "condition", "subgraph", "loop"] as FlowNodeType[]).map((t) => (
            <button
              key={t}
              onClick={() => addNode(t)}
              className="w-full border rounded px-2 py-1 text-left hover:bg-gray-50"
            >
              {NODE_LABEL[t]}
            </button>
          ))}
          <div className="text-xs text-gray-500 pt-2">点击添加节点，拖拽手柄连线。</div>
        </div>

        <div className="flex-1 border rounded" style={{ height: 520 }}>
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
        </div>

        <div className="w-72 border rounded p-3 space-y-2 overflow-auto" style={{ height: 520 }}>
          <div className="text-sm font-semibold">节点配置</div>
          {!selected && <div className="text-xs text-gray-500">选中画布中的节点进行配置</div>}
          {selected && (
            <NodeConfigPanel node={selected} onPatchNode={patchNode} onPatchConfig={patchConfig} />
          )}
        </div>
      </div>

      <div className="border rounded p-3 space-y-2">
        <div className="font-semibold text-sm">试运行当前画布</div>
        <div className="flex gap-2">
          <input
            value={runQuery}
            onChange={(e) => setRunQuery(e.target.value)}
            placeholder="输入提问 / 触发词"
            className="border rounded px-2 py-1 flex-1"
          />
          <button onClick={run} className="bg-green-600 text-white rounded px-3 py-1">运行</button>
        </div>
        <pre className="text-xs bg-gray-50 border rounded p-2 h-40 overflow-auto">
          {runLogs.length ? runLogs.join("\n") : "暂无执行事件"}
        </pre>
      </div>
    </div>
  );
}
