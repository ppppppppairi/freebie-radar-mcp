#!/usr/bin/env python3
"""Smoke test: spawn server.py over stdio and call its tools for real."""
import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["server.py"],
        # Pass the full environment through: if you use a proxy, the server
        # needs those env vars, and the SDK's default stdio environment is
        # a small whitelist that would drop them.
        env=dict(os.environ),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("TOOLS:", [t.name for t in tools.tools])

            for name, args in [
                ("list_categories", {}),
                ("list_deals", {"days": 7, "limit": 3}),
                ("search_deals", {"query": "AI", "limit": 3, "min_score": 60}),
                ("daily_digest", {}),
            ]:
                result = await session.call_tool(name, args)
                raw = result.content[0].text
                try:
                    payload = json.loads(raw)
                except Exception:
                    print(f"\n===== {name} RAW (isError={result.isError}) =====")
                    print(raw[:1200])
                    continue
                print(f"\n===== {name} {args} =====")
                print(json.dumps(payload, ensure_ascii=False, indent=2)[:1800])


if __name__ == "__main__":
    asyncio.run(main())
