// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

const TENANT_KEY = "slm_mcp_flow_tenant";

export const DEFAULT_TENANT = "default";

export function getTenant(): string {
  return localStorage.getItem(TENANT_KEY) || DEFAULT_TENANT;
}

export function setTenant(tenant: string): void {
  if (tenant) localStorage.setItem(TENANT_KEY, tenant);
}
