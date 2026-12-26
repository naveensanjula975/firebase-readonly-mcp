"""Smoke-test the packaged REST and MCP boundaries over a real loopback connection."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

TOOLS = {
    "list_collections", "describe_collection", "get_document", "list_documents",
    "query_documents", "count_documents", "aggregate_documents",
}


def require(condition: bool, stage: str) -> None:
    if not condition:
        raise RuntimeError(f"Smoke check failed during {stage}")


async def probe(port: int, token: str) -> None:
    url = f"http://127.0.0.1:{port}"
    async with httpx.AsyncClient(base_url=url, trust_env=False, timeout=5) as http:
        for _ in range(100):
            try:
                if (await http.get("/health")).status_code == 200:
                    break
            except httpx.ConnectError:
                pass
            await asyncio.sleep(0.2)
        else:
            raise RuntimeError("Server did not become healthy")
        require((await http.get("/api/v1/collections")).status_code == 401, "REST auth")
        require((await http.post("/mcp", json={})).status_code == 401, "MCP auth")
        http.headers["Authorization"] = f"Bearer {token}"
        collections = await http.get("/api/v1/collections")
        require(collections.status_code == 200 and "x-request-id" in collections.headers, "REST")
        async with streamable_http_client(
            url + "/mcp", http_client=http
        ) as (read, write, _), ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            require({tool.name for tool in tools} == TOOLS and len(tools) == len(TOOLS), "tools")
            for tool in tools:
                annotations = tool.annotations
                require(
                    annotations is not None and annotations.readOnlyHint is True
                    and annotations.destructiveHint is False,
                    "tool annotations",
                )
            result = await session.call_tool("list_collections", {})
            require(not result.isError and result.structuredContent == collections.json(), "parity")


if __name__ == "__main__":
    require(os.getuid() == 10001, "non-root process")
    require(not Path(".env").exists() and not Path("scripts").exists(), "image contents")
    asyncio.run(probe(8000, os.environ["MCP_API_KEY"]))
    print("Container startup, REST authentication and MCP smoke tests passed")
