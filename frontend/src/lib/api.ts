// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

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
