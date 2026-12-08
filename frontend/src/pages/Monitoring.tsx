// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useCallback, useEffect, useState } from "react";
import { Badge, Button, Card, Col, Row, Space, Statistic, Switch, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import { CheckCircleOutlined, ReloadOutlined } from "@ant-design/icons";
import { api } from "../lib/api";
import type { AlertRow, ToolMetricRow } from "../types";

const LEVEL_COLOR: Record<string, string> = {
  critical: "red",
  error: "red",
  warning: "orange",
  info: "blue",
};

export function Monitoring() {
  const [metrics, setMetrics] = useState<ToolMetricRow[]>([]);
  const [alerts, setAlerts] = useState<AlertRow[]>([]);
  const [onlyUnacked, setOnlyUnacked] = useState(false);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [m, a] = await Promise.all([
        api.get<ToolMetricRow[]>("/monitoring/metrics", { params: { limit: 100 } }),
        api.get<AlertRow[]>("/monitoring/alerts", { params: { limit: 100, only_unacked: onlyUnacked } }),
      ]);
      setMetrics(m.data);
      setAlerts(a.data);
    } catch {
      // 监控接口异常时保持已有数据
    } finally {
      setLoading(false);
    }
  }, [onlyUnacked]);

  useEffect(() => {
    void load();
  }, [load]);

  const ack = async (id: number) => {
    await api.post(`/monitoring/alerts/${id}/ack`);
    void load();
  };

  const unacked = alerts.filter((a) => !a.acknowledged).length;
  const errorCalls = metrics.filter((m) => m.status !== "ok").length;
  const avgLatency = metrics.length
    ? Math.round(metrics.reduce((s, m) => s + (m.latency_ms ?? 0), 0) / metrics.length)
    : 0;

  const alertColumns: ColumnsType<AlertRow> = [
    {
      title: "级别",
      dataIndex: "level",
      width: 100,
      render: (v: string) => <Tag color={LEVEL_COLOR[v] ?? "default"}>{v}</Tag>,
    },
    { title: "工具", dataIndex: "tool_name", width: 140, render: (v) => v ?? "—" },
    { title: "内容", dataIndex: "message", ellipsis: true },
    {
      title: "时间",
      dataIndex: "created_at",
      width: 170,
      render: (v: string) => <Typography.Text type="secondary">{v?.replace("T", " ")}</Typography.Text>,
    },
    {
      title: "状态",
      dataIndex: "acknowledged",
      width: 110,
      render: (v: number) => (v ? <Tag color="green">已确认</Tag> : <Tag color="orange">未确认</Tag>),
    },
    {
      title: "操作",
      width: 100,
      render: (_, row) =>
        row.acknowledged ? null : (
          <Button size="small" icon={<CheckCircleOutlined />} onClick={() => void ack(row.id)}>
            确认
          </Button>
        ),
    },
  ];

  const metricColumns: ColumnsType<ToolMetricRow> = [
    {
      title: "时间",
      dataIndex: "created_at",
      width: 170,
      render: (v: string) => <Typography.Text type="secondary">{v?.replace("T", " ")}</Typography.Text>,
    },
    { title: "工具", dataIndex: "tool_name", width: 160, render: (v) => v ?? "—" },
    {
      title: "耗时 (ms)",
      dataIndex: "latency_ms",
      width: 120,
      render: (v: number) => (
        <Typography.Text type={v > 3000 ? "danger" : undefined}>{v}</Typography.Text>
      ),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (v: string) => <Tag color={v === "ok" ? "green" : "red"}>{v}</Tag>,
    },
    { title: "错误", dataIndex: "error", render: (v) => v ?? "—" },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Row gutter={[12, 12]}>
        <Col xs={8}>
          <Card size="small">
            <Statistic
              title="未确认告警"
              value={unacked}
              valueStyle={{ color: unacked ? "#dc2626" : undefined, fontSize: 22 }}
            />
          </Card>
        </Col>
        <Col xs={8}>
          <Card size="small">
            <Statistic title="异常调用（近 100 条）" value={errorCalls} valueStyle={{ fontSize: 22 }} />
          </Card>
        </Col>
        <Col xs={8}>
          <Card size="small">
            <Statistic title="平均耗时 (ms)" value={avgLatency} valueStyle={{ fontSize: 22 }} />
          </Card>
        </Col>
      </Row>

      <Card
        size="small"
        title={
          <Space size={8}>
            告警记录
            <Badge count={unacked} size="small" />
          </Space>
        }
        extra={
          <Space size={12}>
            <Space size={6}>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                仅看未确认
              </Typography.Text>
              <Switch size="small" checked={onlyUnacked} onChange={setOnlyUnacked} />
            </Space>
            <Button size="small" icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
          </Space>
        }
      >
        <Table<AlertRow>
          rowKey="id"
          size="small"
          columns={alertColumns}
          dataSource={alerts}
          pagination={{ pageSize: 8, showSizeChanger: false }}
          scroll={{ x: 900 }}
        />
      </Card>

      <Card size="small" title="工具调用指标">
        <Table<ToolMetricRow>
          rowKey="id"
          size="small"
          columns={metricColumns}
          dataSource={metrics}
          pagination={{ pageSize: 8, showSizeChanger: false }}
          scroll={{ x: 800 }}
        />
      </Card>
    </Space>
  );
}