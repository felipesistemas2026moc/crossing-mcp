"""Integration test for the pinned remote SDK. All HTTP requests stay in process."""
import asyncio
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

import httpx


async def verificar(root):
    os.environ.update(TRAVESSIA_MCP_HOME=str(root/'Filmes'), TRAVESSIA_HOME=str(root/'Studio'),
                      TRAVESSIA_MODELS=str(root/'modelos'), CROSSING_HOST='crossing.example.org',
                      CROSSING_TOOLS_ALLOW='perfil_crossing,diagnosticar,tarefa,ler_material,oficina_codigo',
                      CROSSING_TOOLS_DENY='tarefa,ler_material')
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import servico as s

    s.oficina.ACL = root/'editor.id'
    cofre = s.Cofre(root/'contas')
    headers = {'Authorization':'Bearer '+cofre.emitir_chave('test'),
               'Accept':'application/json, text/event-stream'}
    app = s.criar(cofre)
    async with app.app.app.router.lifespan_context(app.app.app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=s.ORIGEM) as cl:
            async def rpc(name='', **args):
                body = dict(jsonrpc='2.0',id=1,method='tools/call' if name else 'tools/list',
                            params=dict(name=name,arguments=args) if name else {})
                response = await cl.post('/mcp',headers=headers,json=body)
                assert response.status_code == 200
                return response.json()['result']

            # Listing a workshop name in ALLOW must not grant editor access.
            allowed = {'perfil_crossing','diagnosticar'}
            assert {t['name'] for t in (await rpc())['tools']} == allowed
            assert (await rpc('oficina_codigo'))['isError']
            for profile in ('rapido','completo'):
                assert not (await rpc('perfil_crossing',modo=profile)).get('isError')
                expected = {'perfil_crossing'} if profile=='rapido' else allowed
                assert {t['name'] for t in (await rpc())['tools']} == expected
                for name in ('ler_material','tarefa','recursos'):
                    result = await rpc(name)
                    assert result['isError'] and 'FERRAMENTA_INDISPONIVEL' in result['content'][0]['text']
                    assert (await cl.post('/v1/tools/'+name,headers=headers,json={})).status_code == 404
            tools = (await cl.get('/v1/tools',headers=headers)).json()['tools']
            assert {t['function']['name'] for t in tools} == allowed
            doc = (await cl.get('/openapi.json',headers=headers)).json()
            assert '/v1/tools/tarefa' not in doc['paths']
            assert '/v1/videos/{grupo}/{nome}' not in doc['paths']
            with patch.object(s.api_local,'baixar',side_effect=AssertionError) as download:
                for path in ('/mcp/videos/gerados/test.mp4','/v1/videos/gerados/test.mp4'):
                    assert (await cl.get(path)).status_code == 401
                    assert (await cl.get(path,headers=headers)).status_code == 404
                download.assert_not_called()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='crossing-permissions-') as tmp:
        asyncio.run(verificar(Path(tmp).resolve()))
    print('Remote tool limits, profile changes, grants, REST and video routes OK')
