// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useState } from "react";
import { Button, Card, Divider, Input, Select, Space, Typography } from "antd";
import { DeleteOutlined, PlusOutlined } from "@ant-design/icons";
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
    onChange({
      edges,
      nodes: [...nodes, { id, type: "llm", data: { label: "节点" } }],
    });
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
    onChange({ nodes, edges: edges.map((e, i) => (i === idx ? { ...e, ...patchEdge } : e)) });
  };

  const removeEdge = (idx: number) => {
    onChange({ nodes, edges: edges.filter((_, i) => i !== idx) });
  };

  return (
    <Card size="small" style={{ background: "#fafafa" }} styles={{ body: { padding: 12 } }}>
      <Space direction="vertical" size={8} style={{ width: "100%" }}>
        <Typography.Text strong style={{ fontSize: 12 }}>
          子图节点（{nodes.length}）
        </Typography.Text>

        {nodes.map((n) => {
          const cfgText = configText[n.id] ?? JSON.stringify(n.data.config ?? {}, null, 2);
          return (
            <Card key={n.id} size="small" styles={{ body: { padding: 8 } }}>
              <Space direction="vertical" size={6} style={{ width: "100%" }}>
                <Space size={6} style={{ width: "100%" }}>
                  <Select
                    size="small"
                    value={n.type}
                    style={{ width: 116 }}
                    onChange={(v) => updateNode(n.id, { type: v as FlowNodeType })}
                    options={NODE_TYPES.map((t) => ({ value: t, label: t }))}
                  />
                  <Input
                    size="small"
                    value={n.data.label}
                    placeholder="标签"
                    onChange={(e) => updateNode(n.id, { data: { ...n.data, label: e.target.value } })}
                  />
                  <Button size="small" danger type="text" icon={<DeleteOutlined />} onClick={() => removeNode(n.id)} />
                </Space>
                <Input.TextArea
                  value={cfgText}
                  onChange={(e) => {
                    setConfigText((m) => ({ ...m, [n.id]: e.target.value }));
                    updateNodeConfig(n.id, parseConfig(e.target.value));
                  }}
                  autoSize={{ minRows: 2, maxRows: 6 }}
                  style={{ fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", fontSize: 12 }}
                  placeholder='config JSON，如 { "server_id": 1, "tool_name": "search" }'
                />
              </Space>
            </Card>
          );
        })}

        <Button size="small" icon={<PlusOutlined />} onClick={addNode} style={{ width: 96 }}>
          节点
        </Button>

        <Divider style={{ margin: "4px 0" }} />
        <Typography.Text strong style={{ fontSize: 12 }}>
          连线（{edges.length}）
        </Typography.Text>

        {edges.map((e, idx) => (
          <Space key={idx} size={6} style={{ width: "100%" }}>
            <Input
              size="small"
              value={e.source}
              placeholder="源节点 id"
              onChange={(ev) => updateEdge(idx, { source: ev.target.value })}
            />
            <Typography.Text type="secondary">→</Typography.Text>
            <Input
              size="small"
              value={e.target}
              placeholder="目标节点 id"
              onChange={(ev) => updateEdge(idx, { target: ev.target.value })}
            />
            <Button size="small" danger type="text" icon={<DeleteOutlined />} onClick={() => removeEdge(idx)} />
          </Space>
        ))}

        <Button size="small" icon={<PlusOutlined />} onClick={addEdge} style={{ width: 96 }}>
          连线
        </Button>
      </Space>
    </Card>
  );
}