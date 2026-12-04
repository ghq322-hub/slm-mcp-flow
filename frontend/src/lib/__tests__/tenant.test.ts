// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { beforeEach, describe, expect, it } from "vitest";
import { DEFAULT_TENANT, getTenant, setTenant } from "../tenant";

beforeEach(() => {
  localStorage.clear();
});

describe("租户标识", () => {
  it("未设置时回落到 default", () => {
    expect(getTenant()).toBe(DEFAULT_TENANT);
  });

  it("setTenant 后可读回", () => {
    setTenant("acme");
    expect(getTenant()).toBe("acme");
  });

  it("空字符串不覆盖已有租户", () => {
    setTenant("acme");
    setTenant("");
    expect(getTenant()).toBe("acme");
  });
});
