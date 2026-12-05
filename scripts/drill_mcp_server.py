"""演练用最小 stdio MCP server：提供一个 echo 工具。

兼容 mcp 2.x（MCPServer）与 1.x（FastMCP）两种命名。
"""
try:  # mcp >= 2.0
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # pragma: no cover - mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

app = _Server("drill-server")


@app.tool()
def echo(text: str) -> str:
    """回显输入文本。"""
    return f"echo: {text}"


if __name__ == "__main__":
    app.run(transport="stdio")