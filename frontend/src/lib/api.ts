import axios from "axios";
import { getTenant } from "./tenant";
import { getToken } from "./auth";

export const api = axios.create({
  baseURL: "/api",
});

// 所有请求统一带上当前租户标识与会话 token
api.interceptors.request.use((config) => {
  config.headers.set("X-Tenant-Id", getTenant());
  const token = getToken();
  if (token) config.headers.set("Authorization", `Bearer ${token}`);
  return config;
});
