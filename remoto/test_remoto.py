"""Exercita a aplicação isolada. Não segue redirecionamentos para a Meta."""
import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
from urllib.parse import urlsplit,parse_qs
import httpx

RETORNO='https://agent.meta.ai/api/hatch/oauth/callback'


async def verificar(s,cliente,aprovar,revogar,local=True,estender=None,ativar_teste=None):
    total=0
    async def pedir(metodo,url,status,**kwargs):
        nonlocal total
        r=await cliente.request(metodo,url,follow_redirects=False,**kwargs)
        if r.status_code not in status:
            raise RuntimeError(metodo+' '+urlsplit(url).path.split('/')[1]+' '+str(r.status_code)+' esperado '+str(status))
        total+=1
        return r
    r=await pedir('POST','/mcp',[401],json={})
    assert 'oauth-protected-resource/mcp' in r.headers['www-authenticate']
    await pedir('GET','/mcp/videos/exportados/exemplo.mp4',[401])
    for final in ('','/mcp'):
        r=await pedir('GET','/.well-known/oauth-protected-resource'+final,[200])
        assert r.json()['resource']==s.RECURSO
    r=await pedir('GET','/.well-known/oauth-authorization-server',[200])
    meta=r.json()
    assert meta['token_endpoint_auth_methods_supported']==['none','client_secret_post','client_secret_basic'] and meta['code_challenge_methods_supported']==['S256']
    assert meta['registration_endpoint']==s.ORIGEM+'/register'
    d=dict(client_name='Muse',redirect_uris=[RETORNO],grant_types=['authorization_code','refresh_token'],
           response_types=['code'],scope='mcp',token_endpoint_auth_method='none')
    await pedir('POST','/register',[400],json=dict(d,redirect_uris=['http://example.invalid/']))
    r=await pedir('POST','/register',[201],json=d)
    client_id=r.json()['client_id']
    verifier=secrets.token_urlsafe(48)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    state=secrets.token_urlsafe(23)
    auth=dict(response_type='code',client_id=client_id,redirect_uri=RETORNO,scope='mcp',state=state,
              code_challenge=challenge,code_challenge_method='S256',resource=s.RECURSO)
    r=await pedir('GET','/authorize',[302,303,307],params=auth)
    link=r.headers['location']
    assert link.startswith(s.ORIGEM+'/vincular/')
    r=await pedir('GET',link,[303])
    assert r.headers['location']==s.ORIGEM+'/consentir'
    await pedir('GET',link,[410])
    r=await pedir('GET','/consentir',[200])
    numero=re.search(r'<strong>([0-9 ]+)</strong>',r.text).group(1).replace(' ','')
    assert len(numero)==9
    csrf=re.search(r'name="csrf" value="([0-9a-f]{64})"',r.text).group(1)
    form={'acao':'aceitar','csrf':csrf}
    await pedir('POST','/consentir',[403],data=form,headers={'Origin':'https://example.invalid'})
    await pedir('POST','/consentir',[403],data=form,headers={'Origin':'null','Sec-Fetch-Site':'cross-site'})
    await pedir('POST','/consentir',[403],data={'acao':'aceitar'},headers={'Origin':'null'})
    await pedir('POST','/consentir',[403],data=dict(form,csrf='0'*64),headers={'Origin':s.ORIGEM})
    for h in ({'Origin':s.ORIGEM},{},{'Origin':'null','Sec-Fetch-Site':'same-origin'}):
        r=await pedir('POST','/consentir',[200],data=form,headers=h)
        assert 'Aguardando' in r.text
    assert aprovar(numero)
    assert not aprovar(numero)
    r=await pedir('POST','/consentir',[303],data=form,headers={'Origin':'null','Sec-Fetch-Site':'same-origin'})
    u=r.headers['location']
    assert u.startswith(RETORNO+'?')
    qs=parse_qs(urlsplit(u).query)
    assert qs['state']==[state]
    await pedir('GET','/consentir',[410])
    troca=dict(grant_type='authorization_code',client_id=client_id,code=qs['code'][0],
                redirect_uri=RETORNO,code_verifier=verifier,resource=s.RECURSO)
    await pedir('POST','/token',[400],data=dict(troca,resource='https://example.invalid/mcp'))
    await pedir('POST','/token',[400],data=dict(troca,code_verifier=secrets.token_urlsafe(48)))
    tokens=(await pedir('POST','/token',[200],data=troca)).json()
    await pedir('POST','/token',[400],data=troca)
    def cab(t):
        return {'Authorization':'Bearer '+t['access_token'],'Accept':'application/json, text/event-stream'}
    headers=cab(tokens)
    async def rpc(method,params=None):
        p=dict(jsonrpc='2.0',id=1,method=method,params=params or {})
        r=(await pedir('POST','/mcp',[200],headers=headers,json=p)).json()
        assert 'result' in r and not r['result'].get('isError'),method
        return r['result']
    a=await rpc('initialize',dict(protocolVersion='2025-06-18',capabilities={},clientInfo=dict(name='Teste Crossing',version='1')))
    assert a['serverInfo']['name']=='Crossing'
    await pedir('POST','/mcp',[202],headers=headers,json=dict(jsonrpc='2.0',method='notifications/initialized'))
    lista={t['name'] for t in (await rpc('tools/list'))['tools']}
    assert {'recursos_acao','criar_duelo','ler_material','exportar','avaliar_trabalho'}<=lista
    assert {'animar_tracos','animar_imagem','revisar_continuidade','recomendar_fluxo','montar_dialogo'}<=lista
    assert {'coreografar_3d','capturar_3d','avaliar_atores_3d','filmar_3d','redesenhar_video','exportar_rig_3d'}<=lista
    assert 'preparar_video_ia' not in lista
    if ativar_teste:
        assert not s.oficina.TOOLS & lista
    async def ferramenta(nome,**args):
        r=await rpc('tools/call',dict(name=nome,arguments=args))
        return r.get('structuredContent') or json.loads(r['content'][0]['text'])
    if local:
        assert (await ferramenta('perfil_crossing',modo='rapido'))['modo']=='rapido'
        curto={t['name'] for t in (await rpc('tools/list'))['tools']}
        assert {'produzir_autonomo','atualizar_acervo','tarefa','perfil_crossing'}<=curto and len(curto)<=12
        assert (await ferramenta('atualizar_acervo',validar_apenas=True))['validar_apenas']
        assert (await ferramenta('perfil_crossing',modo='anime'))['modo']=='anime'
        anime={t['name'] for t in (await rpc('tools/list'))['tools']}
        assert {'animar_coreografia','abrir_filme','capturar_movimento'}<=anime
        gesto=await ferramenta('animar_coreografia',modelo='confronto',internos=['hana','vesper'])
        assert gesto['quadros']==180 and len(gesto['contatos'])==3
        troca=await ferramenta('animar_coreografia',reutilizar_projeto=gesto['projeto'],
                               internos=['vesper','hana'],perfis=[{'braco':.8},{'braco':1.2}])
        assert troca['projeto']!=gesto['projeto'] and troca['contatos']==gesto['contatos']
        assert (await ferramenta('perfil_crossing',modo='completo'))['modo']=='completo'
        assert {t['name'] for t in (await rpc('tools/list'))['tools']}==lista
    diag=await ferramenta('diagnosticar')
    assert diag['direcao']=='cliente'
    info=await ferramenta('recursos_acao')
    print('MCP',diag['versao'],len(lista),'captura',info['captura']['disponivel'],'blender',info['previsao']['blender'])
    if local:
        assert {'motores_autonomos','produzir_autonomo'}<=lista
        plano=(await ferramenta('produzir_autonomo',prompt='Supernova | Planeta com satélite em órbita',
                                segundos=15,validar_apenas=True,refazer=[2]))['plano']
        assert [x['ligacao'] for x in plano['tomadas']]==['inicio','continua','corte','continua']
        assert sum(x['segundos'] for x in plano['tomadas'])==15
        assert (await ferramenta('motores_autonomos'))['limite_tomada']==7
        plano=await ferramenta('avaliar_trabalho',pedido='Coreografar luta de anime sem modelagem 3D')
        assert plano['execucao']['ferramentas_sugeridas'][0]=='animar_tracos'
        assert 'filmar_3d' not in plano['execucao']['ferramentas_sugeridas']
        desenho=await ferramenta('animar_tracos',tracos=dict(camadas=[dict(poses=[
            dict(segundo=0,caminho=[[0,.5],[.5,.1,1,.2,1,.5]]),
            dict(segundo=.4,caminho=[[0,.7],[.5,.8,1,.9,1,.2]])])]),duracao=.5)
        assert desenho['metodo']=='tracos_2d'
        await rpc('tools/call',dict(name='previa',arguments=dict(projeto=desenho['projeto'],segundo=.25)))
        seq=await ferramenta('coreografar_3d',fps=24)
        check=await ferramenta('avaliar_atores_3d',poses=seq['fonte'])
        assert len(check['atores'])==2 and check['quadros']==144
        assert {'validar_elenco','sonorizar_duelo','estudar_movimento','consultar_movimentos','transferir_estudo','registrar_atlas','consultar_atlas','entregar_prancha','caixa_de_arte','ficha_entrega','buscar_acervo','inspecionar_prancha','diagnosticar_entremeios','treinar_pranchas','sonorizar_cenas','catalogo_cenas','criar_sequencia','treinar_entremeios','consultar_entremeios','interpolar_desenhos'}<=lista
        assert (await ferramenta('caixa_de_arte'))['total']==0
        assert (await ferramenta('buscar_acervo'))['total']==0
        assert (await ferramenta('consultar_atlas'))['itens']==[]
        assert (await ferramenta('consultar_entremeios'))['modelos']==[]
        a=await ferramenta('catalogo_cenas')
        assert 'supernova' in a['planos']
        assert 'dirigir_tecnica' in lista and 'expansao' in a['direcao_tecnica']['estilos']
        valid=await ferramenta('criar_sequencia',planos=[dict(tipo='supernova',duracao=7)],validar_apenas=True)
        assert 'projeto' not in valid
        neg=(await pedir('POST','/mcp',[200],headers=headers,json=dict(jsonrpc='2.0',id=2,method='tools/call',
            params=dict(name='criar_sequencia',arguments=dict(planos=[dict(tipo='supernova',duracao=7,exigencias=['teleporte'])]))))).json()['result']
        assert neg['isError'] and 'PLANO_INDISPONIVEL' in neg['content'][0]['text']
        nova=await ferramenta('criar_sequencia',planos=[dict(tipo='supernova',duracao=7)],fps=30,resolucao='rascunho')
        assert nova['quadros']==210
        vista=await rpc('tools/call',dict(name='previa',arguments=dict(projeto=nova['projeto'],segundo=3.6)))
        assert vista['content'][0]['type']=='image'
        assert not (await ferramenta('consultar_movimentos'))['estudos']
        recusa=(await pedir('POST','/mcp',[200],headers=headers,json=dict(jsonrpc='2.0',id=2,method='tools/call',
            params=dict(name='criar_duelo',arguments=dict(renderizar=True))))).json()['result']
        assert recusa['isError'] and 'ELENCO_INCOMPLETO' in recusa['content'][0]['text']
        par=[]
        for i,b64 in enumerate(figuras()):
            m=await ferramenta('importar_midia',tipo='imagem',dados_base64=b64)
            assert m['transparencia']
            par.append(dict(nome='Ator '+str(i),imagem=m['fonte'],grade=[2,1]))
        resp=await ferramenta('validar_elenco',personagens=par)
        r=await ferramenta('criar_duelo',personagens=resp['personagens'],resolucao='rascunho')
        assert r['atores']==['Ator 0','Ator 1'] and not r['substituicoes']
        antes=await rpc('tools/call',dict(name='previa',arguments=dict(projeto=r['projeto'],segundo=1.2)))
        assert antes['content'][0]['type']=='image'
        r=await ferramenta('criar_duelo',usar_padrao=True,resolucao='rascunho')
        p=await rpc('tools/call',dict(name='previa',arguments=dict(projeto=r['projeto'],segundo=1.2)))
        assert p['content'][0]['type']=='image'
        pasta=s.BIBLIOTECA.raiz/next(s.BIBLIOTECA.raiz.iterdir()).name/'exportados'
        pasta.mkdir(exist_ok=True)
        dados=b'\0\0\0\x18ftypisom'+b'\0'*88
        (pasta/'exemplo.mp4').write_bytes(dados)
        r=await ferramenta('ler_material',fonte='exportados/exemplo.mp4',inicio=2,tamanho=14)
        assert base64.b64decode(r['dados_base64'])==dados[2:16]
        r=await pedir('GET',r['caminho'],[206],headers={**headers,'Range':'bytes=2-15'})
        assert r.content==dados[2:16]
    if ativar_teste:
        ativar_teste()
        catalogo=(await rpc('tools/list'))['tools']
        assert s.oficina.MAIL<={item['name'] for item in catalogo[:3]}
        recibo=await ferramenta('responder_proposta',proposta_id='TEST-1',mensagem='Primeiro parecer')
        assert recibo['estado']=='gravada'
    await pedir('POST','/mcp',[403],headers={**headers,'Origin':'https://example.invalid'},json={})
    renov=dict(client_id=client_id,grant_type='refresh_token',refresh_token=tokens['refresh_token'],resource=s.RECURSO)
    if estender:estender()
    nova=(await pedir('POST','/token',[200],data=renov)).json()
    if estender:estender(verificar=True)
    await pedir('POST','/mcp',[401],headers=headers,json={})
    headers=cab(nova)
    await ferramenta('diagnosticar')
    if ativar_teste:
        lida=await ferramenta('ler_conversa',proposta_id='TEST-1')
        assert lida['ultimo']==recibo['id'] and lida['mensagens'][0]['mensagem']=='Primeiro parecer'
        print('MCP OAuth: resposta e leitura com credencial renovada OK')
    if local:
        await pedir('POST','/token',[400],data=renov)
    else:
        await pedir('POST','/revoke',[200],data=dict(client_id=client_id,token=nova['refresh_token']))
    await pedir('POST','/mcp',[401],headers=headers,json={})
    if revogar:revogar()
    print(total,'respostas verificadas')


def figuras():
    from PIL import Image,ImageDraw
    import io
    for cor in ('#fd412a','#37eca7'):
        a=Image.new('RGBA',(180,120))
        d=ImageDraw.Draw(a)
        d.rectangle((25,12,57,103),fill=cor)
        d.ellipse((108,15,150,105),fill=cor)
        b=io.BytesIO()
        a.save(b,format='PNG')
        yield base64.b64encode(b.getvalue()).decode()


async def multiplos(cl,c):
    x=c.emitir_chave("Gemini")
    y=c.emitir_chave("DeepSeek")
    assert not c.manter(c.listar()[0]['id'])
    hx={'Authorization':'Bearer '+x}
    hy={'Authorization':'Bearer '+y}
    # Conhecer o ID de um cliente não concede acesso a operações protegidas.
    with c.abrir() as db:
        client_id=db.execute("SELECT cliente FROM itens WHERE tipo='cliente' LIMIT 1").fetchone()[0]
    for url in ('/mcp','/v1/tools','/openapi.json','/v1/tools/diagnosticar','/mcp/videos/exportados/x.mp4',
                '/v1/videos/exportados/x.mp4','/v1/artefatos/gerados/x.json'):
        for headers in ({},{'Authorization':'Bearer '+client_id}):
            if url=='/mcp' or url.endswith('/diagnosticar'):
                assert (await cl.post(url,json={},headers=headers)).status_code==401
            if not url.endswith('/diagnosticar'):
                assert (await cl.get(url,headers=headers)).status_code==401
    for formato in ('chat','responses','anthropic','gemini'):
        r=await cl.get('/v1/tools?formato='+formato,headers=hx)
        assert r.status_code==200 and r.json()['tools']
    assert (await cl.get('/openapi.json',headers=hy)).status_code==200
    async def fazer(cab,nome,**args):
        r=await cl.post('/v1/tools/'+nome,json=args,headers=cab)
        if r.status_code!=200:raise RuntimeError((nome,r.status_code,r.text[:110]))
        return r.json()['resultado']
    for cab,esperados in ((hx,0),(hy,0),(hx,1)):
        job=await fazer(cab,'produzir_autonomo',prompt='Estrela',segundos=1,semente=577)
        for _ in range(10):
            out=await fazer(cab,'tarefa',tarefa=job['tarefa'],esperar=5)
            if out['estado'] in ('erro','cancelada','concluida'):break
        assert out['estado']=='concluida',out.get('mensagem')
        assert out['resultado']['reutilizadas']==esperados
        assert out['resultado']['video_final']['quadros']==24
    print('REST autonomous rendering and per-library resume OK')
    par=[]
    bloqueada=await cl.post('/v1/tools/criar_sequencia',headers=hx,json=dict(planos=[dict(tipo='orbita',duracao=7,exigencias=['wormhole'])]))
    assert bloqueada.status_code==422 and 'PLANO_INDISPONIVEL' in bloqueada.text
    for n,b64 in enumerate(figuras()):
        m=await fazer(hx,'importar_midia',tipo='imagem',dados_base64=b64)
        par.append(dict(nome='Externo '+str(n),imagem=m['fonte'],grade=[2,1]))
    r=await fazer(hx,'criar_duelo',personagens=par,resolucao='rascunho')
    assert len(r['fontes'])==2
    for h,d in ((hy,dict(personagens=par)),(hx,dict(renderizar=True))):
        erro=await cl.post('/v1/tools/criar_duelo',json=d,headers=h)
        assert erro.status_code==422 and 'ELENCO_' in erro.json()['erro'],erro.text[:100]
    projeto=(await fazer(hx,'criar_filme',filme=dict(nome='Isolamento',cenas=[dict(fonte='@1',duracao=1)],
              resolucao='rascunho',fps=24)))['projeto']
    a,b=await asyncio.gather(fazer(hx,'recentes'),fazer(hy,'recentes'))
    assert projeto in a['projetos'] and projeto not in b['projetos']
    outra=await cl.post('/v1/tools/abrir_filme',headers=hy,json={'projeto':projeto})
    assert outra.status_code==422
    job=await fazer(hx,'exportar',projeto=projeto,rascunho=True)
    for _ in range(7):
        out=await fazer(hx,'tarefa',tarefa=job['tarefa'],esperar=6)
        if out['estado']=='concluida':break
        assert out['estado']!='erro',out.get('mensagem')
    assert out['estado']=='concluida'
    link='/v1/videos/'+out['resultado']['fonte']
    assert (await cl.get(link,headers=hy)).status_code==404
    assert (await cl.get(link,headers=hx)).content[4:8]==b'ftyp'
    assert c.retirar(next(r['id'] for r in c.listar() if r['rotulo']=='Gemini'))
    assert (await cl.get('/v1/tools',headers=hx)).status_code==401
    assert (await cl.get('/v1/tools',headers=hy)).status_code==200
    c.revogar()
    print('REST, quatro formatos, isolamento, MP4 e revogação individual OK')


async def isolado():
    with tempfile.TemporaryDirectory(prefix='crossing-remoto-') as tmp:
        pasta=Path(tmp).resolve(strict=True)
        os.environ.update(TRAVESSIA_MCP_HOME=str(pasta/'Filmes'),TRAVESSIA_HOME=str(pasta/'Studio'),
                          TRAVESSIA_MODELS=str(pasta/'modelos'))
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import servico as s
        s.oficina.ACL=pasta/'editor.id'
        c=s.Cofre(pasta/'contas')
        app=s.criar(c)
        async with app.app.app.router.lifespan_context(app.app.app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=s.ORIGEM) as cl:
                def manter(verificar=False):
                    from consentimento import SEM_PRAZO,agora,DURACAO_ACESSO
                    registros=c.listar()
                    assert len(registros)==1
                    if not verificar:
                        assert registros[0]['validade']<SEM_PRAZO
                        assert c.manter(registros[0]['id'])
                    assert c.listar()[0]['validade']==SEM_PRAZO
                    with c.abrir() as db:
                        fim=db.execute("SELECT ate FROM itens WHERE tipo='acesso'").fetchone()[0]
                        assert agora()<fim<=agora()+DURACAO_ACESSO
                def ativar_teste():
                    import curadoria
                    with c.abrir() as db:
                        family,=db.execute("SELECT familia FROM itens WHERE tipo='acesso'").fetchone()
                    s.oficina.ACL.write_text(hashlib.sha256(family.encode('ascii')).hexdigest())
                    old=s.BIBLIOTECA.selecionar(family)
                    try:
                        curadoria.publicar([],dict(revisao=1,conversa=dict(id='TEST-1')))
                    finally:
                        s.BIBLIOTECA.restaurar(old)
                await verificar(s,cl,c.aprovar,c.revogar,estender=manter,ativar_teste=ativar_teste)
                assert c.status()==0
                await verificar(s,cl,c.aprovar,None,False)
                await multiplos(cl,c)
                assert c.status()==0


if __name__=='__main__':
    asyncio.run(isolado())
