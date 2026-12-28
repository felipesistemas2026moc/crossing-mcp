"""Operator tool limits with a real stdio child and isolated media directories."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp.exceptions import ToolError
from permissoes_mcp import MCPRestrito


class Permissions(unittest.IsolatedAsyncioTestCase):
    def server(self, allow=None, deny=None):
        with patch.dict(os.environ):
            for key, value in [('CROSSING_TOOLS_ALLOW', allow), ('CROSSING_TOOLS_DENY', deny)]:
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            server = MCPRestrito('test')
        self.calls = []

        @server.tool()
        def read() -> str:
            return 'ok'

        @server.tool()
        def write() -> str:
            self.calls.append('write')
            return 'ok'

        server.validar_permissoes()
        return server

    async def test_unset_keeps_defaults(self):
        mcp = self.server()
        self.assertEqual({t.name for t in await mcp.list_tools()}, {'read', 'write'})
        await mcp.call_tool('write', {})
        self.assertEqual(self.calls, ['write'])

    async def test_limited_even_without_discovery(self):
        for allow, deny in [('read', None), (None, 'write'), ('read, write', 'write')]:
            with self.subTest(allow=allow, deny=deny):
                mcp = self.server(allow, deny)
                with self.assertRaises(ToolError):
                    await mcp.call_tool('write', {})
                self.assertFalse(self.calls)
                self.assertEqual([t.name for t in await mcp.list_tools()], ['read'])
                await mcp.call_tool('read', {})

    async def test_empty_allow_closes_all(self):
        mcp = self.server('  ')
        self.assertEqual(await mcp.list_tools(), [])
        with self.assertRaises(ToolError):
            await mcp.call_tool('read', {})

    async def test_bad_policy_stops_startup(self):
        for key in ('allow', 'deny'):
            for bad in ('*', 'write,', 'read write', 'unknown'):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    self.server(**{key:bad})

    async def test_stdio_profiles_cannot_restore_denied_tools(self):
        with tempfile.TemporaryDirectory(prefix='crossing-permissions-') as tmp:
            env = dict(TRAVESSIA_MCP_HOME=str(Path(tmp)/'Filmes'), TRAVESSIA_HOME=str(Path(tmp)/'Studio'),
                       CROSSING_TOOLS_ALLOW='perfil_crossing,diagnosticar,tarefa',
                       CROSSING_TOOLS_DENY='tarefa', CROSSING_PERFIL='rapido')
            server = StdioServerParameters(command=sys.executable, args=['-IB', str(HERE/'servidor.py')], env=env)
            async with stdio_client(server) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    await client.initialize()
                    self.assertEqual([t.name for t in (await client.list_tools()).tools], ['perfil_crossing'])
                    result = await client.call_tool('perfil_crossing', {'modo':'completo'})
                    self.assertFalse(result.isError)
                    self.assertEqual({t.name for t in (await client.list_tools()).tools},
                                     {'perfil_crossing', 'diagnosticar'})
                    for name in ('tarefa', 'recursos'):
                        blocked = await client.call_tool(name, {})
                        self.assertTrue(blocked.isError)
                        self.assertIn('FERRAMENTA_INDISPONIVEL', blocked.content[0].text)


if __name__ == '__main__':
    unittest.main()
