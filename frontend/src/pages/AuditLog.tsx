// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useState } from "react";
import { Button, Card, Space, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import { ReloadOutlined } from "@ant-design/icons";
import { api } from "../lib/api";
import type { AuditRow } from "../types";

export function AuditLogPage() {
  const [logs, setLogs] = useState<AuditRow[]>([]);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get<AuditRow[]>("/audit/logs");
      setLogs(data);
    } catch {
      // 审计接口不可用时保持空表，不阻塞页面
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const columns: ColumnsType<AuditRow> = [
    { title: "ID", dataIndex: "id", width: 70 },
    {
      title: "类型",
      dataIndex: "kind",
      width: 130,
      render: (v: string) => <Tag color="geekblue">{v}</Tag>,
    },
    { title: "工具", dataIndex: "tool_name", width: 140, render: (v) => v ?? "—" },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (v: string) => <Tag color={v === "ok" || v === "success" ? "green" : "orange"}>{v}</Tag>,
    },
    { title: "用户", dataIndex: "user_id", width: 120, render: (v) => v ?? "—" },
    {
      title: "时间",
      dataIndex: "created_at",
      width: 180,
      render: (v: string) => <Typography.Text type="secondary">{v?.replace("T", " ")}</Typography.Text>,
    },
  ];

  return (
    <Card
      size="small"
      title={`审计日志（${logs.length}）`}
      extra={
        <Button size="small" icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
          刷新
        </Button>
      }
    >
      <Table<AuditRow>
        rowKey="id"
        size="small"
        loading={loading}
        columns={columns}
        dataSource={logs}
        scroll={{ x: 800 }}
        pagination={{ pageSize: 20, showSizeChanger: false }}
        expandable={{
          expandedRowRender: (row) => (
            <Space direction="vertical" size={4} style={{ width: "100%" }}>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                详情（已脱敏）
              </Typography.Text>
              <pre style={{ margin: 0, fontSize: 12, background: "#fafafa", padding: 12, borderRadius: 6 }}>
                {JSON.stringify(row.payload, null, 2)}
              </pre>
            </Space>
          ),
        }}
      />
    </Card>
  );
}