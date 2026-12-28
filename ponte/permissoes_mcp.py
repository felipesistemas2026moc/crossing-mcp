"""Process-wide operator limits, independent of client discovery profiles."""
from __future__ import annotations

import os
import re

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError


def _nomes(chave: str) -> frozenset[str] | None:
    valor = os.environ.get(chave)
    if valor is None:
        return None
    if not valor.strip():
        return frozenset()
    nomes = frozenset(parte.strip() for parte in valor.split(','))
    if any(not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', n) for n in nomes):
        raise ValueError(f'{chave}: use nomes exatos separados por vírgulas.')
    return nomes


class MCPRestrito(FastMCP):
    """Read the ceiling once, before MCP handlers are registered."""

    def __init__(self, *args, **kwargs):
        self._permitidas = _nomes('CROSSING_TOOLS_ALLOW')
        self._negadas = _nomes('CROSSING_TOOLS_DENY') or frozenset()
        super().__init__(*args, **kwargs)

    def validar_permissoes(self):
        """Reject typos against this transport's final registry at startup."""
        configuradas = (self._permitidas or frozenset()) | self._negadas
        if configuradas:
            desconhecidas = configuradas - {t.name for t in self._tool_manager.list_tools()}
            if desconhecidas:
                raise ValueError('CROSSING_TOOLS: ferramenta não registrada neste transporte: '
                                 + ', '.join(sorted(desconhecidas)))

    def permite(self, nome: str) -> bool:
        return nome not in self._negadas and (self._permitidas is None or nome in self._permitidas)

    async def list_tools(self):
        tools = await super().list_tools()
        return [t for t in tools if self.permite(t.name)]

    async def call_tool(self, name, arguments):
        # Clients can call tools by name without discovery, even after profile changes.
        if not self.permite(name):
            raise ToolError('FERRAMENTA_INDISPONIVEL: ferramenta indisponível.')
        return await super().call_tool(name, arguments)
