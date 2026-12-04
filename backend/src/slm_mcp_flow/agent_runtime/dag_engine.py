# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""通用 DAG 工作流执行引擎。

把画布模板（ReactFlow nodes/edges）从“仅持久化”升级为可解释执行：
- start：入口节点，装载用户提问到上下文。
- llm：调用大模型，输出写入上下文 last_output 与消息历史。
- tool：经 ToolProxy 调用指定 MCP 工具，结果写入上下文变量。
- condition：按上下文变量/上一条输出做条件判断，沿 true/false 出边路由。
- subgraph：内联嵌套子图定义，递归执行并共享上下文。
- loop：重复执行嵌套 body 子图，直到退出条件成立或达最大迭代次数。

调度模型：
- 同层就绪节点并发执行（asyncio.gather fan-out），非条件节点的多条出边会并行展开；
  条件节点仍按分支单选；多前驱汇聚节点（join）需等待全部前驱完成后再调度。
- 保留防环步数上限；loop 为显式循环节点，其 body 在独立嵌套空间内迭代。

共享上下文竞态说明：并行分支共用同一份 context，`variables` 按工具名写入互不冲突；
`last_output` / `messages` 按完成先后覆盖，编排时并行分支不要互相覆盖关键输出。

tool 节点 config：{ server_id, tool_name, arguments }；
condition 节点 config：{ variable, op, value }，出边用 label=true/false 区分；
subgraph 节点 config：{ definition: <嵌套 DAG> }；
loop 节点 config：{ definition: <body DAG>, max_iterations, condition: { variable, op, value }, output_var? }。

loop 变量回写：每轮把当前迭代次数写入 variables['__iteration']（从 1 起），循环体写入的
variables 在迭代间保留；可选 output_var 把最终 last_output 回写到指定变量供外层取用。
条件/节点取值优先级：嵌套 variables > 顶层上下文键 > last_output。
"""
import asyncio
import json
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from slm_mcp_flow.config import settings
from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy

MAX_STEPS = 20
MAX_LOOP_ITERATIONS = 10


class DagError(Exception):
    pass


def _build_llm() -> ChatOpenAI:
    return ChatOpenAI(
        base_url=settings.OPENAI_BASE_URL,
        api_key=settings.OPENAI_API_KEY,
        model=settings.MODEL_NAME,
    )


def _index(definition: Dict[str, Any]) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]], Optional[str]]:
    nodes: Dict[str, Dict[str, Any]] = {}
    for n in definition.get("nodes", []) or []:
        nodes[str(n["id"])] = n
    edges = definition.get("edges", []) or []
    start = next((nid for nid, n in nodes.items() if n.get("type") == "start"), None)
    return nodes, edges, start


def _outgoing(edges: List[Dict[str, Any]], node_id: str) -> List[Dict[str, Any]]:
    return [e for e in edges if str(e.get("source")) == str(node_id)]


def _compare(actual: Any, op: str, value: str) -> bool:
    a = str(actual if actual is not None else "")
    if op == "eq":
        return a == str(value)
    if op == "contains":
        return str(value) in a
    if op in ("gt", "lt"):
        try:
            fa, fv = float(a), float(value)
            return fa > fv if op == "gt" else fa < fv
        except ValueError:
            return False
    return True  # default 直通


def _resolve_var(context: Dict[str, Any], variable: str) -> Any:
    """按优先级取上下文变量：嵌套 variables > 顶层上下文键（last_output/question 等）> last_output。

    loop 每轮会把当前迭代次数写入 variables['__iteration']，供退出条件或循环体内节点读取。
    """
    variables = context.get("variables", {})
    if variable in variables:
        return variables[variable]
    if variable in context:
        return context[variable]
    return context.get("last_output", "")


# 嵌套执行回调：跑一个内联子图定义，复用同一上下文
NestedRunner = Callable[[Dict[str, Any], Dict[str, Any], ToolProxy, ChatOpenAI], Awaitable[None]]


async def _run_node(
    node: Dict[str, Any],
    context: Dict[str, Any],
    proxy: ToolProxy,
    llm: ChatOpenAI,
    runner: NestedRunner,
) -> Dict[str, Any]:
    ntype = node.get("type")
    config = node.get("data", {}).get("config", {}) or {}

    if ntype == "start":
        context["last_output"] = context.get("question", "")
        return {"text": context["last_output"]}

    if ntype == "llm":
        messages: List[Any] = []
        if config.get("prompt"):
            messages.append(SystemMessage(content=str(config["prompt"])))
        history = [HumanMessage(content=context.get("question", ""))]
        messages.extend(history)
        response = await llm.ainvoke(messages)
        text = response.content or ""
        context["last_output"] = text
        context["messages"].append({"role": "ai", "content": text})
        return {"text": text}

    if ntype == "tool":
        server_id = config.get("server_id")
        tool_name = config.get("tool_name")
        arguments = config.get("arguments", {}) or {}
        if not server_id or not tool_name:
            raise DagError("tool node missing server_id or tool_name")
        result = await proxy.call_tool_with_retry(int(server_id), str(tool_name), arguments)
        context["last_output"] = json.dumps(result, ensure_ascii=False, default=str)
        context["variables"][str(tool_name)] = result
        return {"result": result}

    if ntype == "condition":
        variable = config.get("variable", "last_output")
        actual = _resolve_var(context, variable)
        branch = "true" if _compare(actual, config.get("op", "default"), str(config.get("value", ""))) else "false"
        context["last_branch"] = branch
        return {"branch": branch, "actual": actual}

    if ntype == "subgraph":
        body = config.get("definition")
        if not body:
            raise DagError("subgraph node missing definition")
        await runner(body, context, proxy, llm)
        return {"text": context["last_output"]}

    if ntype == "loop":
        body = config.get("definition")
        if not body:
            raise DagError("loop node missing body definition")
        max_iter = int(config.get("max_iterations", MAX_LOOP_ITERATIONS))
        cond = config.get("condition") or {}
        variable = cond.get("variable", "last_output")
        op = cond.get("op", "default")
        value = str(cond.get("value", ""))
        # 可选：循环结束后把最终输出回写到该变量，供外层节点取用
        output_var = config.get("output_var")
        iterations = 0
        while iterations < max_iter:
            iterations += 1
            # 暴露当前迭代次数（从 1 起）到共享上下文，供退出条件/循环体读取
            context["variables"]["__iteration"] = iterations
            await runner(body, context, proxy, llm)
            actual = _resolve_var(context, variable)
            if _compare(actual, op, value):
                break
        if output_var:
            context["variables"][str(output_var)] = context.get("last_output", "")
        return {"iterations": iterations, "text": context["last_output"]}

    raise DagError(f"unknown node type: {ntype}")


def _next_targets(
    node: Dict[str, Any],
    edges: List[Dict[str, Any]],
    context: Dict[str, Any],
) -> List[str]:
    """返回后继节点列表：条件节点单选分支，其余节点全部出边并行展开。"""
    outs = _outgoing(edges, str(node["id"]))
    if not outs:
        return []
    if node.get("type") == "condition":
        branch = context.get("last_branch", "true")
        labeled = [e for e in outs if str(e.get("label", "")).lower() == branch]
        chosen = labeled[0] if labeled else outs[0]
        return [str(chosen["target"])]
    return [str(e["target"]) for e in outs]


async def _run_nested(
    definition: Dict[str, Any],
    context: Dict[str, Any],
    proxy: ToolProxy,
    llm: ChatOpenAI,
) -> None:
    """执行嵌套子图定义，事件并入父上下文，不向外层逐条下发。"""
    nodes, edges, start = _index(definition)
    if not start:
        raise DagError("subgraph missing start node")
    await _schedule(nodes, edges, start, context, proxy, llm, _noop_emit)


async def _noop_emit(_event: Dict[str, Any]) -> None:
    return None


async def _schedule(
    nodes: Dict[str, Dict[str, Any]],
    edges: List[Dict[str, Any]],
    start: str,
    context: Dict[str, Any],
    proxy: ToolProxy,
    llm: ChatOpenAI,
    emit: Callable[[Dict[str, Any]], Any],
) -> int:
    # 入边计数：多前驱 join 节点等待全部前驱完成后再入就绪
    indeg: Dict[str, int] = {nid: 0 for nid in nodes}
    for e in edges:
        target = str(e["target"])
        indeg[target] = indeg.get(target, 0) + 1

    visited: set[str] = set()
    ready: List[str] = [start]
    steps = 0

    while ready and steps < MAX_STEPS:
        batch = [nid for nid in ready if nid not in visited]
        if not batch:
            break

        for nid in batch:
            visited.add(nid)
            steps += 1
            node = nodes.get(nid)
            if not node:
                raise DagError(f"node {nid} not found")
            await emit({"type": "node_start", "node_id": nid, "node_type": node.get("type")})

        async def _run_one(nid: str) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
            node = nodes[nid]
            result = await _run_node(node, context, proxy, llm, _run_nested)
            return nid, node, result

        gathered = await asyncio.gather(*[_run_one(nid) for nid in batch])

        next_ready: List[str] = []
        for nid, node, result in gathered:
            await emit({"type": "node_end", "node_id": nid, "node_type": node.get("type"), "result": result})
            for nxt in _next_targets(node, edges, context):
                if nxt not in indeg:
                    raise DagError(f"target node {nxt} not found")
                indeg[nxt] -= 1
                if indeg[nxt] <= 0 and nxt not in visited and nxt not in next_ready:
                    next_ready.append(nxt)

        ready = next_ready

    return steps


async def run_definition(
    definition: Dict[str, Any],
    user_query: str,
    proxy: ToolProxy,
):
    """异步生成器：逐层并发调度节点，逐节点 yield 执行事件。"""
    nodes, edges, start = _index(definition)
    if not start:
        raise DagError("no start node in workflow definition")

    llm = _build_llm()
    context: Dict[str, Any] = {
        "question": user_query,
        "variables": {},
        "messages": [],
        "last_output": "",
        "last_branch": None,
    }

    # 直接在本生成器内调度，逐事件向下游下发
    indeg: Dict[str, int] = {nid: 0 for nid in nodes}
    for e in edges:
        target = str(e["target"])
        indeg[target] = indeg.get(target, 0) + 1

    visited: set[str] = set()
    ready: List[str] = [start]
    steps = 0

    while ready and steps < MAX_STEPS:
        batch = [nid for nid in ready if nid not in visited]
        if not batch:
            break

        for nid in batch:
            visited.add(nid)
            steps += 1
            node = nodes.get(nid)
            if not node:
                raise DagError(f"node {nid} not found")
            yield {"type": "node_start", "node_id": nid, "node_type": node.get("type")}

        async def _run_one(nid: str) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
            node = nodes[nid]
            result = await _run_node(node, context, proxy, llm, _run_nested)
            return nid, node, result

        gathered = await asyncio.gather(*[_run_one(nid) for nid in batch])

        next_ready: List[str] = []
        for nid, node, result in gathered:
            yield {"type": "node_end", "node_id": nid, "node_type": node.get("type"), "result": result}
            for nxt in _next_targets(node, edges, context):
                if nxt not in indeg:
                    raise DagError(f"target node {nxt} not found")
                indeg[nxt] -= 1
                if indeg[nxt] <= 0 and nxt not in visited and nxt not in next_ready:
                    next_ready.append(nxt)

        ready = next_ready

    yield {"type": "done", "final_output": context.get("last_output", ""), "steps": steps}
