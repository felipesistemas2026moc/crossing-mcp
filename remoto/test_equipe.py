"""Two isolated OAuth production grants, separate from a third reader. No live requests."""
import asyncio,json,os,sys,tempfile,time
from pathlib import Path
import httpx
sys.path.insert(0,str(Path(__file__).resolve().parent))

async def test(root):
    os.environ.update(TRAVESSIA_MCP_HOME=str(root/"Filmes"),TRAVESSIA_HOME=str(root/"Studio"))
    import servico as s, canal_direcao as channel, equipe, ponte_codex
    cofre=s.Cofre(root/"autorizacoes")
    acl=root/'editor.id'
    s.oficina.ACL=acl
    grants=[]
    with cofre.abrir() as db:
        for i,client in enumerate(['first','dynamic-second','third-party','dynamic-second']):
            family=cofre.conexao(db,'Muse',equipe.META if i!=3 else 'https://other.example')
            grants.append(family)
            cofre.incluir(db,'acesso','fixture'+str(i),int(time.time())+300,client,family)
    acl.write_text(equipe.endereco(grants[0]),encoding='ascii')
    assert equipe.membros(root,acl)=={grants[0]:1}
    acl.with_name('producao2.id').write_text(equipe.endereco(grants[3]),encoding='ascii')
    assert equipe.membros(root,acl)=={grants[0]:1}
    acl.with_name('producao2.id').write_text(equipe.endereco(grants[1]),encoding='ascii')
    assert equipe.membros(root,acl)=={grants[0]:1,grants[1]:2}
    first=root/'Filmes'/grants[0]/'direcao'
    first.mkdir(parents=True)
    (first/'pauta.json').write_text(json.dumps(dict(conversa=dict(id='A-01',mensagem='A'))))
    app=s.criar(cofre)
    async with app.app.app.router.lifespan_context(app.app.app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=s.ORIGEM) as client:
            async def rpc(i,name='',error=False,**args):
                method='tools/call' if name else 'tools/list'
                res=await client.post('/mcp',json=dict(jsonrpc='2.0',id=1,method=method,
                     params=dict(name=name,arguments=args) if name else {}),
                     headers={'Authorization':'Bearer fixture'+str(i),'Accept':'application/json, text/event-stream'})
                r=res.json()['result']
                assert bool(r.get('isError'))==error,(i,name,str(r)[:200])
                if not name:return {t['name'] for t in r['tools']}
                if not error:return r.get('structuredContent') or json.loads(r['content'][0]['text'])
            a,b,c,d=await asyncio.gather(*[rpc(i) for i in range(4)])
            assert a-b==s.oficina.CODE and b-c==s.oficina.TOOLS-s.oficina.CODE and c==d
            assert {'animar_ambiente','aplicar_movimento','animar_elenco_neural','exportar_anime_revisado'}<=b
            await rpc(1,'oficina_codigo',True)
            for i in (0,1,2):
                await rpc(i,'perfil_crossing',modo='cosmos')
                nomes=await rpc(i)
                assert {'produzir_cosmos','catalogo_cosmos','transcrever','legendas_cosmos'}<=nomes
                assert ('editar_codigo' in nomes)==(i==0)
                await rpc(i,'perfil_crossing',modo='completo')
            await rpc(2,'treinar_direcao',True)
            await rpc(2,'treinar_direcao',True,capitulo='completo')
            await rpc(1,'perfil_crossing',modo='imagem')
            lite=await rpc(1)
            assert {'gerar_imagem','perfil_crossing','tarefa'}<=lite and len(lite)<=9
            assert await rpc(0)==a and await rpc(2)==c
            await rpc(1,'perfil_crossing',modo='anime')
            anime=await rpc(1)
            assert {'montar_acao_anime','dirigir_tecnica','catalogo_cenas'}<=anime and not s.oficina.CODE & anime
            assert 'dirigir_tecnica' in a and 'dirigir_tecnica' not in lite
            assert {'receber_lote_cpu','entregar_lote_cpu','catalogo_coreografias','transferir_coreografia','treinar_trajetoria'}<=anime
            assert 'receber_lote_cpu' not in c
            await rpc(2,'receber_lote_cpu',True)
            import prova_cpu
            for actor in (0,1):
                batch=await rpc(actor,'receber_lote_cpu')
                assert batch['entrada']['equipe']==actor+1 and not batch['entregue']
                result=prova_cpu.medir(batch['entrada'])
                await rpc(1-actor,'entregar_lote_cpu',True,**result)
                await rpc(actor,'entregar_lote_cpu',True,**dict(result,blocos=[[0,0,0]]*16))
                assert (await rpc(actor,'entregar_lote_cpu',**result))['amostras']==1920
                assert (await rpc(actor,'receber_lote_cpu'))['entregue']
            await rpc(1,'perfil_crossing',modo='completo')
            assert await rpc(1)==b
            print('Schemas on secondary connection',len(b),len(lite),len(anime))
            for i,topic in enumerate(['A-01','ANIME-B-01']):
                training=await rpc(i,'treinar_direcao')
                guide=training['caderno']
                assert guide['edicao']=='DIRECAO-01' and len(guide['indice'])==15
                full=await rpc(i,'treinar_direcao',capitulo='completo')
                content=full['caderno']['capitulos']
                assert full['equipe']==i+1 and set(content)==set(guide['indice'])
                for key,title in guide['indice'].items():
                    part=await rpc(i,'treinar_direcao',capitulo=key)
                    assert part['caderno']['capitulos']=={key:content[key]}
                    assert content[key]['titulo']==title and len(content[key]['texto'])>500
                await rpc(i,'treinar_direcao',True,capitulo='../nao_existe')
                assert '119–135' in content['estudo']['texto']
                assert 'funcao_gesto' in training['tecnica']['reuso']
                assert training['equipe']==i+1 and training['conversa']['proposta_id']==topic
                assert training['ensaio']['batidas']['contato']==30
                demo=training['montagem']
                assert demo['fps']==24 and demo['quadros']==168 and len(demo['planos'])==11
                assert demo['enquadramentos']==16 and demo['contatos']==[69,158]
                release=demo['planos'][8]
                assert release['inicio']==demo['lancamento']['inicio']
                assert sum(demo['lancamento']['exposicoes_fonte'])==release['quadros']
                await rpc(i,'responder_proposta',proposta_id=topic,mensagem=f'Teste isolado {i+1}')
            invoke=lambda req:channel.dispatch(req,root,acl,duration=0)
            def respond(item):
                assert 'destino_interno' not in item
                assert item['mensagem']==f"Teste isolado {item['equipe']}"
                return 'Retorno '+str(item['equipe'])
            for _ in (1,2):
                assert ponte_codex.once(invoke,respond)['estado']=='gravada'
            for i in (0,1):
                rows=(await rpc(i,'ler_conversa'))['mensagens']
                assert [r['mensagem'] for r in rows]==[f'Teste isolado {i+1}',f'Retorno {i+1}']
            assert invoke(dict(acao='esperar',equipe=True))['estado']=='aguardando'
            await rpc(1,'responder_proposta',proposta_id='ANIME-B-01',mensagem='Recebido!')
            assert ponte_codex.once(invoke,lambda msg:1/0)['estado']=='gravada'
            with cofre.abrir() as db:db.execute('DELETE FROM itens WHERE familia=?',(grants[1],))
            assert equipe.membros(root,acl)=={grants[0]:1}
            try:channel.selected(root,acl,equipe.endereco(grants[1]))
            except ValueError:pass
            else:raise AssertionError('revocation')
            print('Two OAuth grants, two distinct replies, role checks, ordinary user, origin, revocation OK')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='crossing-team-') as folder:
        asyncio.run(test(Path(folder).resolve()))
