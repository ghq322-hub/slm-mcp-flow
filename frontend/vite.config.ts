/// <reference types="vitest" />
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    proxy: {
      // docker-compose 部署：前端容器经服务名 backend 访问后端；
      // 若在宿主机本地 `npm run dev`，改回 http://localhost:8080。
      "/api": {
        target: "http://backend:8080",
        // 保持 Host 为 localhost:5173：否则后端 307 重定向会把内部服务名
        // （http://backend:8080/...）写进 Location，浏览器解析不到而请求失败。
        changeOrigin: false,
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
    css: false,
  },
});
