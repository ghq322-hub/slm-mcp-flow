# `enterprise/` — 闭源扩展包骨架（不随开源仓库分发）

本目录存放企业版闭源包 `slm_mcp_flow_enterprise` 的**对接骨架与占位**，用于明确加载点、
分区结构与 License 校验接口契约。**正式商业实现独立打包交付，不进入开源发行包。**

## 目录结构

```
enterprise/
└── slm_mcp_flow_enterprise/
    ├── __init__.py          # 包元信息 + register(app) 挂载钩子位
    ├── license.py           # License 校验占位（待接入真实签发/验签）
    ├── sla/                 # 企业级 SLA 保障实现位
    ├── cluster/             # 高可用集群实现位
    ├── sso/                 # 多 IdP / SCIM / 群组映射实现位
    └── support/             # 专属技术支持与工单对接实现位
```

## 与开源侧的对接关系

- 开源加载点：`slm_mcp_flow.agent_runtime.enterprise.load_enterprise_extension()`，
  约定导入名 `slm_mcp_flow_enterprise`；开启 `ENTERPRISE_EDITION` 后尝试导入，缺失或异常时回退社区版。
- 闭源包通过开源公开 API 挂载扩展：`register_validator(...)`、`register_cost_strategy(...)`
  （见 `slm_mcp_flow.agent_runtime.plugins`），不得引用开源内部带下划线的私有符号。
- 对接契约详见 [`../docs/enterprise-extension-contract.md`](../docs/enterprise-extension-contract.md)。

## 打包与发布约定

- 开源后端打包配置（`backend/pyproject.toml` 的 `packages.find`）仅扫描 `backend/src`，
  本目录**不会**被打进开源发行包。
- 闭源包正式交付时应：
  1. 在本骨架基础上补齐 `sla / cluster / sso / support` 真实实现；
  2. 接入 `license.py` 的真实签发/验签、有效期与主体绑定校验；
  3. 独立构建为私有 Python 包或私有镜像，随商务授权交付。

## 当前占位状态

| 模块 | 状态 |
| ---- | ---- |
| `license.py` | 仅空值与未配置占位，无真实验签 |
| `sla / cluster / support` | 空实现位，无商业逻辑 |
| `sso` | 空实现位 + 对齐开源 `ClaimsMapper` 协议的占位签名；多 IdP/SCIM/群组映射实现随闭源包交付 |
| `register(app)` | 空钩子，不注册任何路由或策略 |
