"""Client MCP (langchain-mcp-adapters) : chaque appel porte l'identité signée de l'utilisateur."""
import asyncio
import json

from langchain_mcp_adapters.client import MultiServerMCPClient

from .approval import identity_token
from .config import Settings


class ToolRefused(Exception):
    pass


class MaintenanceClient:
    def __init__(self, s: Settings):
        self.s = s

    async def _call(self, username: str, name: str, args: dict) -> dict:
        client = MultiServerMCPClient({"maintenance": {
            "transport": "streamable_http", "url": self.s.mcp_url,
            "headers": {"Authorization": f"Bearer {identity_token(self.s, username)}"}}})
        async with client.session("maintenance") as session:
            res = await session.call_tool(name, args)
        text = "".join(getattr(c, "text", "") for c in res.content)
        if res.isError:
            raise ToolRefused(text)
        return json.loads(text)

    def call(self, username: str, name: str, **args) -> dict:
        return asyncio.run(asyncio.wait_for(self._call(username, name, args), 15))
