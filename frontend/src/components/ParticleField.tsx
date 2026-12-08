// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useRef } from "react";

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
}

interface Props {
  /** 粒子上限；按视口面积会再收敛一次 */
  maxParticles?: number;
  /** 连线距离阈值（CSS 像素） */
  linkDistance?: number;
  /** 主色，默认取主题蓝 */
  color?: string;
}

/**
 * 粒子网络背景：粒子随机漂移，距离小于阈值的两点之间画一条随距离衰减的线，
 * 鼠标附近的点额外连线到光标，做出"靠过去会聚拢"的交互感。
 *
 * 两个容易踩的坑，这里都处理了：
 * 1. requestAnimationFrame 在后台标签页、离屏渲染（headless / 部分远程桌面）里可能被
 *    完全节流 —— 只靠 rAF 会出现"画布在、但一个像素都没有"。因此先在挂载时同步画一帧，
 *    再用 setInterval 做兜底：只要 rAF 超过 500ms 没跑，就由定时器推动动画。
 * 2. 高分屏要按 devicePixelRatio 放大画布，否则线条发虚；坐标仍按 CSS 像素算。
 *
 * 可访问性：系统开启"减少动态效果"时只画一帧静态网络，不跑动画。
 */
export function ParticleField({
  maxParticles = 90,
  linkDistance = 140,
  color = "96, 165, 250",
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reduceMotion =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let width = 0;
    let height = 0;
    let particles: Particle[] = [];
    let rafId = 0;
    let watchdog = 0;
    let lastTick = 0;
    const pointer = { x: -9999, y: -9999 };

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      if (width === 0 || height === 0) return;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const count = Math.min(maxParticles, Math.round((width * height) / 16000));
      particles = Array.from({ length: count }, () => ({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.35,
        vy: (Math.random() - 0.5) * 0.35,
        r: Math.random() * 1.4 + 0.7,
      }));
    };

    const draw = () => {
      ctx.clearRect(0, 0, width, height);

      // 先画线、后画点：点更亮，层次更清楚
      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        for (let j = i + 1; j < particles.length; j++) {
          const q = particles[j];
          const dist = Math.hypot(p.x - q.x, p.y - q.y);
          if (dist > linkDistance) continue;
          ctx.strokeStyle = `rgba(${color}, ${(1 - dist / linkDistance) * 0.35})`;
          ctx.lineWidth = 0.7;
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(q.x, q.y);
          ctx.stroke();
        }

        const mouseDist = Math.hypot(p.x - pointer.x, p.y - pointer.y);
        if (mouseDist < linkDistance * 1.3) {
          ctx.strokeStyle = `rgba(${color}, ${(1 - mouseDist / (linkDistance * 1.3)) * 0.5})`;
          ctx.lineWidth = 0.8;
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(pointer.x, pointer.y);
          ctx.stroke();
        }
      }

      for (const p of particles) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${color}, 0.75)`;
        ctx.fill();
      }
    };

    const update = () => {
      for (const p of particles) {
        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0 || p.x > width) p.vx *= -1;
        if (p.y < 0 || p.y > height) p.vy *= -1;
        // 防止浮点误差把粒子留在边界外
        p.x = Math.max(0, Math.min(width, p.x));
        p.y = Math.max(0, Math.min(height, p.y));
      }
    };

    const tick = () => {
      lastTick = performance.now();
      update();
      draw();
      rafId = window.requestAnimationFrame(tick);
    };

    const onResize = () => {
      resize();
      update();
      draw();
    };
    const onPointerMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
    };
    const onPointerLeave = () => {
      pointer.x = -9999;
      pointer.y = -9999;
    };

    resize();
    // 挂载即出画面：不等下一帧，避免 rAF 被节流时整块画布空白
    update();
    draw();

    if (!reduceMotion) {
      lastTick = performance.now();
      rafId = window.requestAnimationFrame(tick);
      // 兜底：rAF 停摆（后台标签 / 离屏渲染）时改由定时器推进
      watchdog = window.setInterval(() => {
        if (performance.now() - lastTick > 500) {
          lastTick = performance.now();
          update();
          draw();
        }
      }, 250);
    }

    window.addEventListener("resize", onResize);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerleave", onPointerLeave);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.clearInterval(watchdog);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerleave", onPointerLeave);
    };
  }, [maxParticles, linkDistance, color]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        display: "block",
        pointerEvents: "none",
      }}
    />
  );
}