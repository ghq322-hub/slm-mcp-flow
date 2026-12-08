// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useCallback, useEffect, useState } from "react";
import { Alert, Card, Descriptions, Space, Spin, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import { api } from "../lib/api";
import type { EnterpriseFeatures, EnterpriseFeature } from "../types";

const FEATURE_LABELS: Record<string, string> = {
  sla: "企业级 SLA",
  ha_cluster: "高可用集群",
  external_sso: "外部 SSO 增强",
  support_plan: "专属技术支持",
};

export function Enterprise() {
  const [data, setData] = useState<EnterpriseFeatures | null>(null);
  const [error, setError] = useState<string>("");

  const load = useCallback(async () => {
    try {
      const r = await api.get<EnterpriseFeatures>("/enterprise/features");
      setData(r.data);
      setError("");
    } catch (e: any) {
      setError(e?.message ?? "加载失败");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) return <Alert type="error" showIcon message="企业版状态加载失败" description={error} />;
  if (!data)
    return (
      <Space style={{ padding: 24 }}>
        <Spin /> <Typography.Text type="secondary">加载中…</Typography.Text>
      </Space>
    );

  const entries = Object.entries(data.features) as [string, EnterpriseFeature][];

  const columns: ColumnsType<[string, EnterpriseFeature]> = [
    {
      title: "能力",
      width: 180,
      render: (_, [key]) => <Typography.Text strong>{FEATURE_LABELS[key] ?? key}</Typography.Text>,
    },
    { title: "说明", render: (_, [, f]) => <Typography.Text type="secondary">{f.description}</Typography.Text> },
    {
      title: "状态",
      width: 110,
      render: (_, [, f]) => <Tag color={f.enabled ? "green" : "default"}>{f.enabled ? "已启用" : "未启用"}</Tag>,
    },
    {
      title: "归属",
      width: 100,
      render: (_, [, f]) => <Tag color={f.edition === "enterprise" ? "gold" : "blue"}>{f.edition === "enterprise" ? "企业版" : "开源版"}</Tag>,
    },
    {
      title: "配置项",
      width: 240,
      render: (_, [, f]) => <Typography.Text code>{f.setting}</Typography.Text>,
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card size="small">
        <Descriptions column={{ xs: 1, md: 2 }} size="small">
          <Descriptions.Item label="版本">
            <Tag color={data.edition === "enterprise" ? "gold" : "blue"}>
              {data.edition === "enterprise" ? "企业版" : "社区开源版"}
            </Tag>
          </Descriptions.Item>
          <Descriptions.Item label="闭源扩展">
            {data.enterprise_extension_loaded ? (
              <Space size={6}>
                <Tag color="green">已加载</Tag>
                <Typography.Text code>{data.enterprise_package}</Typography.Text>
              </Space>
            ) : (
              <Tag>未加载（社区兜底）</Tag>
            )}
          </Descriptions.Item>
        </Descriptions>
      </Card>

      <Card size="small" title={`能力清单（${entries.length}）`}>
        <Table<[string, EnterpriseFeature]>
          rowKey={([key]) => key}
          size="small"
          columns={columns}
          dataSource={entries}
          pagination={false}
          scroll={{ x: 900 }}
        />
      </Card>

      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        专属技术支持为商业授权项，不包含在开源代码内；企业增强实现随闭源扩展包交付。
      </Typography.Text>
    </Space>
  );
}