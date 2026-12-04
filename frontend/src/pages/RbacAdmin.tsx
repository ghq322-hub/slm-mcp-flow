// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { RbacGrant, RbacRole, RbacUser } from "../types";

export function RbacAdmin() {
  const [users, setUsers] = useState<RbacUser[]>([]);
  const [roles, setRoles] = useState<RbacRole[]>([]);
  const [grants, setGrants] = useState<RbacGrant[]>([]);

  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [selectedRoles, setSelectedRoles] = useState<Record<string, string[]>>({});
  const [grantRole, setGrantRole] = useState("");
  const [grantServer, setGrantServer] = useState("");
  const [grantTool, setGrantTool] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    const [u, r, g] = await Promise.all([
      api.get<RbacUser[]>("/rbac/users"),
      api.get<RbacRole[]>("/rbac/roles"),
      api.get<RbacGrant[]>("/rbac/grants"),
    ]);
    setUsers(u.data);
    setRoles(r.data);
    setGrants(g.data);
    setSelectedRoles(Object.fromEntries(u.data.map((x) => [x.username, x.roles])));
  };

  useEffect(() => {
    load().catch((e) => setError(String(e)));
  }, []);

  const createUser = async () => {
    setError("");
    try {
      await api.post("/rbac/users", { username, display_name: displayName });
      setUsername("");
      setDisplayName("");
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    }
  };

  const assignRoles = async (name: string) => {
    setError("");
    try {
      await api.post(`/rbac/users/${name}/roles`, { roles: selectedRoles[name] ?? [] });
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    }
  };

  const createGrant = async () => {
    setError("");
    try {
      await api.post("/rbac/grants", {
        role_code: grantRole,
        server_id: grantServer ? Number(grantServer) : null,
        tool_name: grantTool,
      });
      setGrantRole("");
      setGrantServer("");
      setGrantTool("");
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    }
  };

  const toggleRole = (name: string, code: string) => {
    const cur = selectedRoles[name] ?? [];
    const next = cur.includes(code) ? cur.filter((r) => r !== code) : [...cur, code];
    setSelectedRoles((prev) => ({ ...prev, [name]: next }));
  };

  return (
    <div className="p-6 space-y-8">
      <h2 className="text-xl font-bold">RBAC 权限管理</h2>
      {error && <div className="text-red-600 text-sm">{error}</div>}

      <section className="border rounded p-4 space-y-3">
        <h3 className="font-semibold">新增用户</h3>
        <div className="grid grid-cols-3 gap-3">
          <input placeholder="用户名" value={username} onChange={(e) => setUsername(e.target.value)} />
          <input placeholder="显示名" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
          <button onClick={createUser} className="bg-blue-600 text-white rounded px-3 py-2">创建</button>
        </div>
      </section>

      <section className="border rounded p-4">
        <h3 className="font-semibold mb-3">用户与角色</h3>
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th className="border p-2">用户</th>
              <th className="border p-2">角色</th>
              <th className="border p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td className="border p-2">{u.username}</td>
                <td className="border p-2">
                  {roles.map((r) => (
                    <label key={r.code} className="mr-3">
                      <input
                        type="checkbox"
                        checked={(selectedRoles[u.username] ?? []).includes(r.code)}
                        onChange={() => toggleRole(u.username, r.code)}
                      />{" "}
                      {r.code}
                    </label>
                  ))}
                </td>
                <td className="border p-2">
                  <button onClick={() => assignRoles(u.username)}>保存角色</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="border rounded p-4 space-y-3">
        <h3 className="font-semibold">新增工具授权</h3>
        <div className="grid grid-cols-4 gap-3">
          <select value={grantRole} onChange={(e) => setGrantRole(e.target.value)}>
            <option value="">选择角色</option>
            {roles.map((r) => (
              <option key={r.code} value={r.code}>{r.code}</option>
            ))}
          </select>
          <input placeholder="Server ID（留空全局）" value={grantServer} onChange={(e) => setGrantServer(e.target.value)} />
          <input placeholder="工具名" value={grantTool} onChange={(e) => setGrantTool(e.target.value)} />
          <button onClick={createGrant} className="bg-blue-600 text-white rounded px-3 py-2">授权</button>
        </div>
        <table className="w-full text-sm mt-3">
          <thead>
            <tr>
              <th className="border p-2">角色</th>
              <th className="border p-2">Server</th>
              <th className="border p-2">工具</th>
            </tr>
          </thead>
          <tbody>
            {grants.map((g) => (
              <tr key={g.id}>
                <td className="border p-2">{g.role_code}</td>
                <td className="border p-2">{g.server_id ?? "全局"}</td>
                <td className="border p-2">{g.tool_name}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
