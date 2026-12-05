#!/usr/bin/env python3
"""轻量压测脚本：闭环并发打目标接口，输出吞吐与延迟分位。

用法：
    python scripts/load_test.py --base-url http://localhost:18080 \
        --concurrency 20 --duration 15

不依赖 k6/Locust，只用 httpx（后端镜像已内置），便于在离线环境复现。
"""
from __future__ import annotations

import argparse
import asyncio
import statistics
import time
from dataclasses import dataclass, field

import httpx

# 覆盖三类典型路径：无依赖健康检查、多中间件就绪检查、数据库读接口
DEFAULT_ENDPOINTS = [
    "GET /health/live",
    "GET /health/ready",
    "GET /api/mcp-servers/",
    "GET /api/usage/quota",
    "GET /api/usage/summary",
]


@dataclass
class Stats:
    name: str
    latencies: list[float] = field(default_factory=list)
    errors: int = 0
    elapsed: float = 0.0

    def pct(self, p: float) -> float:
        if not self.latencies:
            return 0.0
        ordered = sorted(self.latencies)
        idx = min(int(round(p / 100 * (len(ordered) - 1))), len(ordered) - 1)
        return ordered[idx] * 1000  # ms

    @property
    def total(self) -> int:
        return len(self.latencies) + self.errors

    @property
    def rps(self) -> float:
        return self.total / self.elapsed if self.elapsed else 0.0

    @property
    def error_rate(self) -> float:
        return self.errors / self.total * 100 if self.total else 0.0


async def worker(client: httpx.AsyncClient, method: str, url: str, stats: Stats, deadline: float) -> None:
    while time.perf_counter() < deadline:
        started = time.perf_counter()
        try:
            resp = await client.request(method, url)
            cost = time.perf_counter() - started
            if resp.status_code >= 400:
                stats.errors += 1
            else:
                stats.latencies.append(cost)
        except Exception:  # 超时/连接错误都计入失败率
            stats.errors += 1


async def run_case(base_url: str, spec: str, concurrency: int, duration: int, timeout: float) -> Stats:
    method, path = spec.split(" ", 1)
    stats = Stats(name=spec)
    limits = httpx.Limits(max_connections=concurrency + 10, max_keepalive_connections=concurrency + 10)
    started = time.perf_counter()
    deadline = started + duration
    async with httpx.AsyncClient(base_url=base_url, limits=limits, timeout=timeout) as client:
        await asyncio.gather(*(worker(client, method, path, stats, deadline) for _ in range(concurrency)))
    stats.elapsed = time.perf_counter() - started
    return stats


def render(results: list[Stats], concurrency: int, duration: int) -> str:
    lines = [
        f"并发 {concurrency}，每接口持续 {duration}s\n",
        "| 接口 | 请求数 | RPS | 错误率 | P50 (ms) | P95 (ms) | P99 (ms) | 均值 (ms) |",
        "| ---- | ------ | --- | ------ | -------- | -------- | -------- | --------- |",
    ]
    for s in results:
        mean = statistics.fmean(s.latencies) * 1000 if s.latencies else 0.0
        lines.append(
            f"| `{s.name}` | {s.total} | {s.rps:.1f} | {s.error_rate:.2f}% | "
            f"{s.pct(50):.1f} | {s.pct(95):.1f} | {s.pct(99):.1f} | {mean:.1f} |"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:18080")
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--duration", type=int, default=15)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--endpoint", action="append", help="形如 'GET /health/live'，可多次指定")
    args = parser.parse_args()

    endpoints = args.endpoint or DEFAULT_ENDPOINTS
    results = []
    for spec in endpoints:
        stats = asyncio.run(run_case(args.base_url, spec, args.concurrency, args.duration, args.timeout))
        results.append(stats)
        print(f"完成 {spec}: {stats.total} 请求", flush=True)
    print()
    print(render(results, args.concurrency, args.duration))


if __name__ == "__main__":
    main()