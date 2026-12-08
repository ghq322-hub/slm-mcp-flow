// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useState } from "react";
import {
  App,
  Button,
  Card,
  Col,
  Divider,
  InputNumber,
  Progress,
  Row,
  Segmented,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { DeleteOutlined, SaveOutlined } from "@ant-design/icons";
import { api } from "../lib/api";
import type { QuotaOverride, QuotaSnapshot, UsageRecord, UsageSummary } from "../types";

type GroupBy = "day" | "user" | "tool";

const fmtLimit = (v: number) => (v < 0 ? "不限" : String(v));

function usagePercent(used: number, limit: number) {
  if (limit < 0) return 0;
  if (limit === 0) return 100;
  return Math.min(100, Math.round((used / limit) * 100));
}

export function UsageReport() {
  const { message } = App.useApp();
  const [summary, setSummary] = useState<UsageSummary | null>(null);
  const [records, setRecords] = useState<UsageRecord[]>([]);
  const [quota, setQuota] = useState<QuotaSnapshot | null>(null);
  const [groupBy, setGroupBy] = useState<GroupBy>("day");
  const [override, setOverride] = useState<QuotaOverride | null>(null);
  const [callsInput, setCallsInput] = useState<number | null>(null);
  const [tokensInput, setTokensInput] = useState<number | null>(null);
  const [rateInput, setRateInput] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);

  const fillOverride = (o: QuotaOverride | null) => {
    setOverride(o);
    setCallsInput(o?.daily_calls ?? null);
    setTokensInput(o?.daily_tokens ?? null);
    setRateInput(o?.rate_per_minute ?? null);
  };

  const load = async () => {
    const [s, r, q, o] = await Promise.all([
      api.get<UsageSummary>("/usage/summary", { params: { group_by: groupBy } }),
      api.get<UsageRecord[]>("/usage/records", { params: { limit: 100 } }),
      api.get<QuotaSnapshot>("/usage/quota"),
      api.get<QuotaOverride[]>("/quota/overrides"),
    ]);
    setSummary(s.data);
    setRecords(r.data);
    setQuota(q.data);
    fillOverride(o.data[0] ?? null);
  };

  useEffect(() => {
    load().catch(() => undefined);
  }, [groupBy]);

  const saveOverride = async () => {
    setSaving(true);
    try {
      const res = await api.put<QuotaOverride>("/quota/overrides", {
        daily_calls: callsInput,
        daily_tokens: tokensInput,
        rate_per_minute: rateInput,
      });
      fillOverride(res.data);
      message.success("配额覆盖已保存");
      await load();
    } catch (e: any) {
      message.error(e?.response?.data?.detail ?? String(e));
    } finally {
      setSaving(false);
    }
  };

  const clearOverride = async () => {
    if (!override) return;
    await api.delete(`/quota/overrides/${override.tenant_id}`);
    fillOverride(null);
    message.success("已恢复继承全局配额");
    await load();
  };

  const groupColumns: ColumnsType<{ key: string; total_tokens: number; cost: string }> = [
    { title: "分组", dataIndex: "key" },
    { title: "tokens", dataIndex: "total_tokens", align: "right" },
    { title: "成本", dataIndex: "cost", align: "right", render: (v: string) => `¥${v}` },
  ];

  const recordColumns: ColumnsType<UsageRecord> = [
    {
      title: "时间",
      dataIndex: "created_at",
      width: 170,
      render: (v: string) => <Typography.Text type="secondary">{v?.replace("T", " ")}</Typography.Text>,
    },
    { title: "用户", dataIndex: "user_id", width: 120, render: (v) => v ?? "—" },
    {
      title: "模型 / 工具",
      width: 200,
      render: (_, r) => (r.tool_name ? <Tag color="green">{r.tool_name}</Tag> : <Tag>{r.model ?? "—"}</Tag>),
    },
    { title: "输入", dataIndex: "prompt_tokens", align: "right", width: 100 },
    { title: "输出", dataIndex: "completion_tokens", align: "right", width: 100 },
    { title: "成本", dataIndex: "cost", align: "right", width: 100, render: (v: string) => `¥${v}` },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Row gutter={[12, 12]}>
        <Col xs={12} md={6}>
          <Card size="small">
            <Statistic title="记录数" value={summary?.total_records ?? 0} />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small">
            <Statistic title="输入 tokens" value={summary?.total_prompt_tokens ?? 0} />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small">
            <Statistic title="输出 tokens" value={summary?.total_completion_tokens ?? 0} />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small">
            <Statistic title="总成本" value={summary?.total_cost ?? "0"} prefix="¥" precision={4} />
          </Card>
        </Col>
      </Row>

      {quota && (
        <Card size="small" title={`当日配额（${quota.date}）`}>
          <Row gutter={24}>
            <Col xs={24} md={12}>
              <Typography.Text type="secondary">调用次数</Typography.Text>
              <Progress
                percent={usagePercent(quota.used.calls, quota.limits.daily_calls)}
                status={quota.limits.daily_calls >= 0 && quota.used.calls >= quota.limits.daily_calls ? "exception" : "active"}
                format={() => `${quota.used.calls} / ${fmtLimit(quota.limits.daily_calls)}`}
              />
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                剩余 {fmtLimit(quota.remaining.calls)}
              </Typography.Text>
            </Col>
            <Col xs={24} md={12}>
              <Typography.Text type="secondary">Token 总量</Typography.Text>
              <Progress
                percent={usagePercent(quota.used.tokens, quota.limits.daily_tokens)}
                status={
                  quota.limits.daily_tokens >= 0 && quota.used.tokens >= quota.limits.daily_tokens
                    ? "exception"
                    : "active"
                }
                format={() => `${quota.used.tokens} / ${fmtLimit(quota.limits.daily_tokens)}`}
              />
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                剩余 {fmtLimit(quota.remaining.tokens)}
              </Typography.Text>
            </Col>
          </Row>
        </Card>
      )}

      <Card size="small" title="租户配额覆盖">
        <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginBottom: 12 }}>
          留空表示继承全局默认；-1 表示不限。仅作用于当前租户。
        </Typography.Paragraph>
        <Space size={16} wrap align="end">
          <Space direction="vertical" size={4}>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              每日调用上限
            </Typography.Text>
            <InputNumber value={callsInput} onChange={setCallsInput} style={{ width: 180 }} placeholder="继承全局" />
          </Space>
          <Space direction="vertical" size={4}>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              每日 Token 上限
            </Typography.Text>
            <InputNumber value={tokensInput} onChange={setTokensInput} style={{ width: 180 }} placeholder="继承全局" />
          </Space>
          <Space direction="vertical" size={4}>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              每分钟请求上限
            </Typography.Text>
            <InputNumber value={rateInput} onChange={setRateInput} style={{ width: 180 }} placeholder="继承全局" />
          </Space>
          <Space>
            <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={() => void saveOverride()}>
              保存覆盖
            </Button>
            {override && (
              <Button danger icon={<DeleteOutlined />} onClick={() => void clearOverride()}>
                清除覆盖（继承全局）
              </Button>
            )}
          </Space>
        </Space>
      </Card>

      <Card
        size="small"
        title="用量分组"
        extra={
          <Segmented
            size="small"
            value={groupBy}
            onChange={(v) => setGroupBy(v as GroupBy)}
            options={[
              { value: "day", label: "按天" },
              { value: "user", label: "按用户" },
              { value: "tool", label: "按工具/模型" },
            ]}
          />
        }
      >
        <Table
          rowKey="key"
          size="small"
          columns={groupColumns}
          dataSource={summary?.by_group ?? []}
          pagination={false}
        />
      </Card>

      <Card size="small" title="最近明细">
        <Table<UsageRecord>
          rowKey="id"
          size="small"
          columns={recordColumns}
          dataSource={records}
          pagination={{ pageSize: 10, showSizeChanger: false }}
          scroll={{ x: 900 }}
        />
      </Card>
    </Space>
  );
}