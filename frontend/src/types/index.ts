// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

export interface McpServer {
  id: number;
  name: string;
  transport_type: "stdio" | "sse";
  config: Record<string, any>;
  allowed_tools: string[] | null;
  status: string;
  created_at: string;
}

export interface McpTool {
  name: string;
  description: string;
  inputSchema: Record<string, any>;
}

export interface AuditRow {
  id: number;
  kind: string;
  server_id: number | null;
  tool_name: string | null;
  user_id: string | null;
  status: string;
  payload: Record<string, any>;
  error: string | null;
  created_at: string;
}

export interface TaskEvent {
  type: "state" | "done" | "error";
  state?: any;
  task_id?: string;
  error?: string;
}

export interface RbacUser {
  id: number;
  username: string;
  display_name: string | null;
  roles: string[];
}

export interface RbacRole {
  id: number;
  code: string;
  name: string;
}

export interface RbacGrant {
  id: number;
  role_code: string;
  server_id: number | null;
  tool_name: string;
  created_at: string;
}

export interface UsageRecord {
  id: number;
  task_id: string | null;
  user_id: string | null;
  model: string | null;
  kind: string;
  tool_name: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost: string;
  created_at: string;
}

export interface UsageSummary {
  total_records: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  total_cost: string;
  by_group: { key: string; total_tokens: number; cost: string }[];
}

export type FlowNodeType = "start" | "llm" | "tool" | "condition" | "subgraph" | "loop";

export interface FlowNode {
  id: string;
  type: FlowNodeType;
  position: { x: number; y: number };
  data: { label: string; config?: Record<string, any> };
}

export interface FlowEdge {
  id: string;
  source: string;
  target: string;
}

export type WorkflowStatus = "draft" | "published" | "archived";

export interface WorkflowTemplate {
  id: number;
  tenant_id: string;
  name: string;
  description: string | null;
  definition: { nodes: FlowNode[]; edges: FlowEdge[] };
  version: number;
  status: WorkflowStatus;
  gray_percent: number;
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface QuotaSnapshot {
  tenant: string;
  date: string;
  limits: { daily_calls: number; daily_tokens: number; rate_per_minute: number };
  used: { calls: number; tokens: number };
  remaining: { calls: number; tokens: number };
}

export interface QuotaOverride {
  tenant_id: string;
  daily_calls: number | null;
  daily_tokens: number | null;
  rate_per_minute: number | null;
  updated_at: string;
}

export interface ToolMetricRow {
  id: number;
  server_id: number | null;
  tool_name: string | null;
  latency_ms: number;
  status: string;
  error: string | null;
  created_at: string;
}

export interface AlertRow {
  id: number;
  level: string;
  source: string;
  server_id: number | null;
  tool_name: string | null;
  message: string;
  acknowledged: number;
  created_at: string;
}

export interface EnterpriseFeature {
  enabled: boolean;
  description: string;
  setting: string;
  edition: "open" | "enterprise";
}

export interface EnterpriseFeatures {
  edition: "community" | "enterprise";
  enterprise_extension_loaded: boolean;
  enterprise_package: string | null;
  features: Record<string, EnterpriseFeature>;
}

export interface PluginInfo {
  name: string;
  default?: boolean;
}

export interface PluginRegistry {
  validators: PluginInfo[];
  cost_strategies: PluginInfo[];
  default_strategy: string;
}
