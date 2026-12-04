const TENANT_KEY = "mcflow_tenant";

export const DEFAULT_TENANT = "default";

export function getTenant(): string {
  return localStorage.getItem(TENANT_KEY) || DEFAULT_TENANT;
}

export function setTenant(tenant: string): void {
  if (tenant) localStorage.setItem(TENANT_KEY, tenant);
}
