// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useState } from "react";
import type { FlowNodeType } from "../types";

export interface NestedNode {
  id: string;
  type: FlowNodeType;
  position?: { x: number; y: number };
  data: { label: string; config?: Record<string, any> };
}

export interface NestedEdge {
  source: string;
  target: string;
}

export interface NestedDefinition {
  nodes: NestedNode[];
  edges: NestedEdge[];
}

const NODE_TYPES: FlowNodeType[] = ["start", "llm", "tool", "condition", "subgraph", "loop"];

function parseConfig(text: string): Record<string, any> {
  const t = text.trim();
  if (!t) return {};
  try {
    return JSON.parse(t);
  } catch {
    return {};
  }
}

let seq = 0;

export function NestedDefinitionEditor({
  value,
  onChange,
}: {
  value: NestedDefinition;
  onChange: (def: NestedDefinition) => void;
}) {
  const [configText, setConfigText] = useState<Record<string, string>>({});

  const nodes = value.nodes ?? [];
  const edges = value.edges ?? [];

  const updateNode = (id: string, patchNode: Partial<NestedNode>) => {
    onChange({
      edges,
      nodes: nodes.map((n) => (n.id === id ? { ...n, ...patchNode } : n)),
    });
  };

  const updateNodeConfig = (id: string, config: Record<string, any>) => {
    const node = nodes.find((n) => n.id === id);
    if (!node) return;
    updateNode(id, { data: { ...node.data, config } });
  };

  const addNode = () => {
    const id = `s${seq++}`;
    const node: NestedNode = {
      id,
      type: "llm",
      data: { label: "节点" },
    };
    onChange({ edges, nodes: [...nodes, node] });
  };

  const removeNode = (id: string) => {
    onChange({
      edges: edges.filter((e) => e.source !== id && e.target !== id),
      nodes: nodes.filter((n) => n.id !== id),
    });
  };

  const addEdge = () => {
    onChange({ nodes, edges: [...edges, { source: "", target: "" }] });
  };

  const updateEdge = (idx: number, patchEdge: Partial<NestedEdge>) => {
    onChange({
      nodes,
      edges: edges.map((e, i) => (i === idx ? { ...e, ...patchEdge } : e)),
    });
  };

  const removeEdge = (idx: number) => {
    onChange({ nodes, edges: edges.filter((_, i) => i !== idx) });
  };

  return (
    <div className="space-y-3 border rounded p-2 bg-gray-50">
      <div className="text-xs font-semibold text-gray-600">子图节点（{nodes.length}）</div>
      {nodes.map((n) => {
        const cfgText = configText[n.id] ?? JSON.stringify(n.data.config ?? {}, null, 2);
        return (
          <div key={n.id} className="space-y-1 border rounded p-2 bg-white">
            <div className="flex gap-2 items-center">
              <select
                value={n.type}
                onChange={(e) => updateNode(n.id, { type: e.target.value as FlowNodeType })}
                className="border rounded px-1 py-0.5 text-xs"
              >
                {NODE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
              <input
                value={n.data.label}
                onChange={(e) => updateNode(n.id, { data: { ...n.data, label: e.target.value } })}
                className="border rounded px-1 py-0.5 text-xs flex-1"
                placeholder="标签"
              />
              <button onClick={() => removeNode(n.id)} className="text-xs text-red-600">
                删除
              </button>
            </div>
            <textarea
              value={cfgText}
              onChange={(e) => {
                setConfigText((m) => ({ ...m, [n.id]: e.target.value }));
                updateNodeConfig(n.id, parseConfig(e.target.value));
              }}
              rows={3}
              className="border rounded px-1 py-0.5 text-xs w-full font-mono"
              placeholder='config JSON，如 { "server_id": 1, "tool_name": "search" }'
            />
          </div>
        );
      })}
      <button onClick={addNode} className="text-xs border rounded px-2 py-0.5">
        + 节点
      </button>

      <div className="text-xs font-semibold text-gray-600 pt-1">连线（{edges.length}）</div>
      {edges.map((e, idx) => (
        <div key={idx} className="flex gap-2 items-center">
          <input
            value={e.source}
            onChange={(ev) => updateEdge(idx, { source: ev.target.value })}
            className="border rounded px-1 py-0.5 text-xs flex-1"
            placeholder="源节点 id"
          />
          <span className="text-xs">→</span>
          <input
            value={e.target}
            onChange={(ev) => updateEdge(idx, { target: ev.target.value })}
            className="border rounded px-1 py-0.5 text-xs flex-1"
            placeholder="目标节点 id"
          />
          <button onClick={() => removeEdge(idx)} className="text-xs text-red-600">
            删除
          </button>
        </div>
      ))}
      <button onClick={addEdge} className="text-xs border rounded px-2 py-0.5">
        + 连线
      </button>
    </div>
  );
}
