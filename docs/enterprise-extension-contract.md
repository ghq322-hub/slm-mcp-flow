# 企业版闭源包 `slm_mcp_flow_enterprise` 对接约定

本文件描述开源骨架与企业版闭源扩展包之间的对接契约。开源仓库**不包含**任何闭源实现，
只保留配置占位、加载点、探测接口与兜底行为；企业增强能力随闭源包交付。

## 1. 包名与加载点

- 约定闭源包导入名：`slm_mcp_flow_enterprise`（Python 可导入模块或包）。
- 开源加载点：`backend/src/slm_mcp_flow/agent_runtime/enterprise.py`
  - `load_enterprise_extension()` 负责探测与导入，结果在进程内缓存一次。
  - 导入成功的模块对象缓存在内部 `_extension`，供后续闭源钩子挂载使用。

## 2. 配置开关契约

闭源能力由 `config.py` 中下列 `ENTERPRISE_*` 字段控制，可经 `.env` 覆盖：

| 字段 | 类型 | 默认 | 含义 |
| ---- | ---- | ---- | ---- |
| `ENTERPRISE_EDITION` | bool | `false` | 是否声明加载企业版模块；为 `false` 时不导入闭源包 |
| `ENTERPRISE_SLA` | bool | `false` | 企业级 SLA 保障等级与定制响应时效 |
| `ENTERPRISE_HA_CLUSTER` | bool | `false` | 高可用集群：多副本调度、故障转移与状态复制 |
| `ENTERPRISE_EXTERNAL_SSO` | bool | `false` | 外部 SSO 增强：多 IdP、SCIM 账号生命周期、群组映射 |
| `ENTERPRISE_SUPPORT_PLAN` | str | `""` | 专属技术支持档位（商业授权项，非布尔；非空视为启用） |

> 专属技术支持为商业授权项，不包含在开源代码内；该字段仅记录授权档位。

## 3. 加载与兜底行为

`load_enterprise_extension()` 的确定性行为：

1. **未声明企业版**：`ENTERPRISE_EDITION=false` → 不执行导入，返回 `None`。
2. **声明企业版**：调用 `importlib.import_module("slm_mcp_flow_enterprise")`。
3. **包缺失**：抛 `ImportError` → 记 `warning`（`enterprise_extension_missing`），返回 `None`，**不阻断主流程**。
4. **初始化异常**：导入期其他异常 → 记 `error`（`enterprise_extension_init_failed`），返回 `None`，**不拖垮服务**。
5. **缓存**：整个进程只探测一次；后续调用直接返回缓存结果。

闭源包必须保证：模块顶层执行的注册逻辑是幂等且快速的，导入期不得阻塞启动或依赖未就绪的外部资源。

## 4. 钩子注册契约

闭源包在导入时通过开源侧公开 API 完成自注册。当前开放的扩展点位于
`slm_mcp_flow.agent_runtime.plugins`：

### 4.1 自定义工具校验器

实现 `ToolValidator` 协议（`name: str` + `validate(ctx: ValidationContext) -> None`），
校验不通过抛 `PermissionError` 或 `ValueError`，再调用：

```python
from slm_mcp_flow.agent_runtime.plugins import register_validator

class EnterpriseAuditValidator:
    name = "enterprise-audit"

    def validate(self, ctx) -> None:
        # 合规审计、来源限制、参数脱敏等企业规则
        ...

register_validator(EnterpriseAuditValidator())
```

### 4.2 自定义成本策略

实现 `CostStrategy` 协议（`name: str` + `calc(prompt_tokens, completion_tokens, context) -> str`，
返回保留 6 位小数的十进制字符串），再调用：

```python
from slm_mcp_flow.agent_runtime.plugins import register_cost_strategy

class TieredStrategy:
    name = "tiered"

    def calc(self, prompt_tokens, completion_tokens, context=None):
        ...
        return "0.100000"

register_cost_strategy(TieredStrategy(), default=True)  # default=True 设为默认计价策略
```

### 4.3 自定义 SSO 身份映射器

社区版默认按配置的 claim 名提取身份/角色/群组；企业版可实现开源公开协议
``slm_mcp_flow.security.sso.ClaimsMapper``（``name`` + ``map(claims, settings) -> SSOIdentity``），
在导入或 ``register(app)`` 阶段挂载：

```python
from slm_mcp_flow.security.sso import register_claims_mapper, SSOIdentity

class EnterpriseSSOMapper:
    name = "enterprise-sso"

    def map(self, claims, settings) -> SSOIdentity:
        # 多 IdP 识别、群组->角色映射、租户归属、首次建档等增强逻辑
        ...

register_claims_mapper(EnterpriseSSOMapper())
```

未注册自定义映射器时，回退社区版 ``DefaultClaimsMapper``；多 IdP 配置、SCIM 生命周期
同步等增强实现随闭源包交付，开源仓库不内置。

### 4.3b 多身份源（0.5.0 起）

`security/oidc.py` 提供 ``OidcProvider`` 与 ``register_oidc_provider_resolver()``。
闭源包实现 ``list_providers()`` / ``resolve(idp_id=, email=)`` 两个方法即可接管
「有哪些身份源、这个用户走哪个」；跳转、换 token、验签仍由开源 `api/auth.py` 执行，
闭源包不需要复制通用逻辑。未注册解析器时完全走社区版单 issuer 逻辑。

注意：state 记录里的 `idp` 决定回调去哪个 token 端点，不接受回调参数指定——
否则一个 IdP 的授权码可以被拿去另一个 IdP 换取 token。

### 4.4 扩展包建议结构（约定，非强制）

```
slm_mcp_flow_enterprise/
├── __init__.py          # 导入即完成自注册；可暴露 register(app) 供显式挂载
├── sla/                 # 企业级 SLA 保障实现
├── cluster/             # 高可用集群调度与故障转移
├── sso/                 # 多 IdP / SCIM / 群组映射
└── support/             # 支持档位与工单对接（商业项）
```

- 开源骨架当前不主动调用闭源包的函数；约定闭源包**导入即自注册**。
- 如需 FastAPI 路由挂载，闭源包可在 `register(app)` 内自行 `app.include_router(...)`，
  由部署侧在应用启动阶段显式调用；开源 `main.py` 不引用闭源符号。

## 5. 对外探测接口

| 接口 | 说明 |
| ---- | ---- |
| `GET /api/enterprise/features` | 返回版本（community/enterprise）、闭源扩展是否已加载、能力开关清单与归属 |
| `GET /api/plugins` | 只读列出已注册校验器、成本策略清单与当前默认策略 |

`/api/enterprise/features` 响应结构：

```json
{
  "edition": "enterprise",
  "enterprise_extension_loaded": true,
  "enterprise_package": "slm_mcp_flow_enterprise",
  "features": {
    "sla": { "enabled": true, "description": "...", "setting": "ENTERPRISE_SLA", "edition": "enterprise" },
    "ha_cluster": { "enabled": false, "description": "...", "setting": "ENTERPRISE_HA_CLUSTER", "edition": "open" },
    "external_sso": { "enabled": false, "description": "...", "setting": "ENTERPRISE_EXTERNAL_SSO", "edition": "open" },
    "support_plan": { "enabled": true, "description": "...", "setting": "ENTERPRISE_SUPPORT_PLAN", "edition": "enterprise" }
  }
}
```

## 6. 兼容与隔离边界

- 闭源包只允许依赖开源侧**公开符号**（无下划线前缀的模块、函数、类）；不得引用 `enterprise.py` / `plugins.py` 内部带下划线的私有状态。
- 开源版本升级时，公开注册 API（`register_validator`、`register_cost_strategy`、`ValidationContext`、`ToolValidator`、`CostStrategy`）保持向后兼容；私有实现可调整。
- 闭源包缺失或异常时，系统按社区版能力运行，现有开源功能不受影响。
- 企业版增值（SLA 协议、HA 集群、外部 SSO 增强、专属支持）的具体实现与授权条款随闭源包与商务合同交付，不在本开源仓库内。
