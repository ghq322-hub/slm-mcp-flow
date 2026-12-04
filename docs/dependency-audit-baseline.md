# 依赖审计基线

> 扫描日期：2026-12-04。每次发版前应复扫并更新本基线；高危/严重项需清零或有显式豁免说明。

## 后端（pip-audit）

- 命令：`pip-audit`
- 结果：当前已装环境**未发现已知漏洞**（No known vulnerabilities found）。
- 说明：后端锁定文件 `requirements-lock.txt` 尚未在 Linux/CI 环境生成（见 README 依赖锁定约定）；
  生产 Python 3.11 锁定依赖树需在 lock 生成后于 CI 复扫，本基线仅反映当前开发环境。

## 前端（npm audit）

### 生产 dependencies（进入浏览器包）

- 命令：`npm audit --omit=dev`
- 结果：**found 0 vulnerabilities**（axios / react / react-dom / reactflow 均干净）。
- CI 门禁对生产 dependencies 的 high / critical 漏洞阻断合并。

### 开发 / 测试工具链（devDependencies，不进生产 bundle）

全量 `npm audit` 报告 6 条告警，全部来自 dev 工具链传递依赖，仅作用于本地与 CI 的
测试/构建阶段，不打包进生产浏览器产物：

| 组件 | 严重度 | 来源 | 处置 |
|------|--------|------|------|
| esbuild <=0.24.2 | moderate | vite 传递依赖 | 随 vite 升级跟进 |
| vite <=6.4.3 | moderate | 直接 devDependency | 列入 P1 评估升级 v8 |
| vite-node <=2.2.0-beta.2 | moderate | vitest 传递依赖 | 随 vitest 升级跟进 |
| tinypool <=2.1.1 | critical | vitest 传递依赖（原型链污染/RCE gadget） | 仅测试 worker 环境；随 vitest 升级跟进 |
| vitest 相关 | high | 直接 devDependency | 列入 P1 评估升级 v5 |

- 升级到 vite 8 / vitest 5 为破坏性大版本，本期不强行升级；dev 告警在 CI 出报告但不阻断合并，
  生产 dependencies 高危才阻断。
- 复扫命令（镜像源不支持审计端点时，临时指定官方 registry）：
  `npm audit --omit=dev --registry=https://registry.npmjs.org`。
