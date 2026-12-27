"""Exercise private review, recut and sound through real MCP HTTP using only synthetic media."""
import asyncio
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time

import httpx
from PIL import Image


async def test(root):
    os.environ.update(TRAVESSIA_MCP_HOME=str(root/"Filmes"),TRAVESSIA_HOME=str(root/"Studio"))
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import servico as s, curadoria, canal_direcao as channel, ponte_codex as bridge
    from test_analise_tomada import TestShot as sample
    c=s.Cofre(root/"autorizacoes")
    owner=c.emitir_chave("Editor")
    other=c.emitir_chave("Outro")
    with c.abrir() as db:
        family=c.obter(db,"chave",owner)["familia"]
        db.execute("UPDATE conexoes SET origem=? WHERE familia=?",(channel.META,family))
        db.execute("INSERT INTO itens VALUES('fixture','renovar',?,'fixture',?,'{}')",(int(time.time())+600,family))
    key=hashlib.sha256(family.encode()).hexdigest()
    (root/"Oficinas"/key/"crossing.git").mkdir(parents=True)
    s.oficina.ACL=root/"editor.id"
    s.oficina.ACL.write_text(key)
    prior=s.BIBLIOTECA.selecionar(family)
    curadoria.publicar([],dict(revisao=1,conversa=dict(id="TEST")))
    s.BIBLIOTECA.restaurar(prior)
    app=s.criar(c)
    sample.setUpClass()
    async with app.app.app.router.lifespan_context(app.app.app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=s.ORIGEM) as client:
            async def call(name,token=owner,error=False,**args):
                res=await client.post("/mcp",json=dict(jsonrpc="2.0",id=1,method="tools/call",
                        params=dict(name=name,arguments=args)),headers={"Authorization":"Bearer "+token,
                        "Accept":"application/json, text/event-stream"})
                out=res.json()["result"]
                assert bool(out.get("isError"))==error,(name,str(out)[:390])
                if not error:
                    return out.get("structuredContent") or json.loads(out["content"][0]["text"])
            def x(req):
                return channel.dispatch(req,root,s.oficina.ACL,duration=0)
            def b64(data):
                return base64.b64encode(data).decode()
            await call("orientar_direcao",other,True)
            guide=await call("orientar_direcao")
            assert len(guide["licoes"])==6
            example=await call("orientar_direcao",modulo="exemplo")
            trial=example["auditar_continuidade_acao"]
            ok=await call("auditar_continuidade_acao",**trial)
            assert ok["estado"]=="sem_alertas_nas_medicoes",ok
            assert ok["impactos"][0]["deixa_sugerida"]["quadro"]==20
            for m in trial["marcas"]:
                if m["ator"]=="B" and m["quadro"]==21:
                    m["guarda"]=False
            bad=await call("auditar_continuidade_acao",**trial)
            assert any(issue["codigo"]=="guarda_tardia" for issue in bad["erros"])
            lesson=await call("orientar_direcao",modulo="coreografia",ensaio=example["ensaio"])
            assert not lesson["plano_de_revisao"]["correcoes"]
            assert x(dict(acao="estado"))["estado"]=="sem_pauta"
            sound=b64(sample.sound.read_bytes())
            fx=await call("importar_midia",tipo="video_revisao",dados_base64=sound)
            quiet=await call("importar_midia",tipo="video",dados_base64=sound)
            assert fx["audio"] and not quiet["audio"]
            motion=dict(video=fx["fonte"],faixas=[dict(nome="A",inicio=1,fim=30,caixa=[.16,.27,.21,.45])])
            await call("rastrear_acao",other,True,**motion)
            track=await call("rastrear_acao",**motion)
            assert track["faixas"][0]["regiao_fixa"]["pares_distintos"]>5
            audit=await call("auditar_continuidade_acao",marcas=[
                dict(ator="A",quadro=1,ancoras={"punho":[.33,.42]}),
                dict(ator="B",quadro=1,ancoras={"mao":[.6,.42]}),
                dict(ator="A",quadro=2,ancoras={"punho":[.6,.42]}),
                dict(ator="B",quadro=2,ancoras={"mao":[.6,.42]},guarda=True)],
                impactos=[dict(ator="A",outro="B",ancora="punho",oposta="mao",quadro=2,
                               bloqueio=True,transferir_peso=False)])
            assert audit["impactos"][0]["deixa_sugerida"]["quadro"]==1
            await call("importar_midia",error=True,tipo="video_revisao",dados_base64=b64(sample.pan.read_bytes()))
            req=dict(proposta_id="TEST",mensagem="Contato?",video=fx["fonte"],
                     eventos=[dict(segundo=1,tipo="passo",ganho=.8,panoramica=-.2)],
                     ensaio=dict(fps=24,apoio=7,guarda=15,contato=25,compressao=27,saida=33))
            await call("solicitar_revisao",error=True,**(req|dict(ensaio=example['ensaio'])))
            await call("solicitar_revisao",error=True,**(req|dict(ensaio=req['ensaio']|dict(fps=30))))
            assert x(dict(acao="estado"))["estado"] in ("sem_pauta","aguardando")
            await call("solicitar_revisao",other,True,**req)
            await call("solicitar_revisao",error=True,**(req|dict(video="../externo.mp4")))
            first=await call("solicitar_revisao",**req)
            assert len(first["amostras_s"])==24
            n=first["pedido"]
            assert (await call("solicitar_revisao",**req))["pedido"]==n
            await call("consultar_revisao",other,True,pedido=n)
            await call("memoria_direcao",other,True)
            await call("solicitar_revisao",error=True,**(req|dict(anterior=n)))
            assert (await call("consultar_revisao",pedido=n))["estado"]=="aguardando"
            assert "revisao" not in x(dict(acao="estado"))
            def check(item):
                evidence=item["revisao"]
                ex=evidence["analise"]["ensaio"]
                assert not ex["sem_amostra_exata"] and ex["ataque_proximo"]["estado"]=="próximo"
                assert ex["marcas_declaradas"]["contato"]==25
                assert len(evidence["analise"]["eventos_declarados"])==1
                assert evidence["analise"]["audio"]["estado"]=="medido"
                assert len(evidence["folhas"])==4 and evidence["sha256"]==first["sha256"]
                for jpg in evidence["folhas"]:
                    Image.open(io.BytesIO(base64.b64decode(jpg))).verify()
                return "Revisar contato em 1 s."
            try:
                x(dict(acao="responder",proposta_id="TEST",id=n,mensagem="Sem evidência"))
                raise AssertionError("Accepted reply without evidence")
            except ValueError:
                pass
            prior=s.BIBLIOTECA.selecionar(family)
            try:
                followup=s.oficina._send("cliente","E o vídeo que acabei de enviar?")["id"]
            finally:
                s.BIBLIOTECA.restaurar(prior)
            result=bridge.once(x,check)
            assert result["em_resposta_a"]==n
            item=x(dict(acao="esperar"))
            assert item["id"]==followup and "revisao" not in item
            evidence=item["pareceres_anteriores"][0]
            assert evidence["pedido"]==n and evidence["resposta"]>followup
            assert evidence["parecer"]=="Revisar contato em 1 s." and "folhas" not in evidence
            assert evidence["video"]==fx["fonte"] and evidence["amostras_s"]==first["amostras_s"]
            bridge.once(x,lambda item:"Veja o parecer anterior.")
            dbpath=root/"Filmes"/family/"direcao"/"conversa.sqlite3"
            with channel.closing(channel.sqlite3.connect(dbpath)) as db:
                assert db.execute("SELECT folhas FROM revisoes WHERE pedido=?",(n,)).fetchone()[0] is None
            assert (await call("consultar_revisao",pedido=n))["parecer"]=="Revisar contato em 1 s."
            lesson=await call("orientar_direcao",pedido=n,ensaio=req['ensaio'])
            assert lesson['revisao']['parecer']=="Revisar contato em 1 s."
            assert lesson['conferencia']['ataque_proximo']['estado']=='próximo'
            await call("orientar_direcao",other,True,pedido=n)
            await call("orientar_direcao",error=True,pedido=n,modulo="exemplo")
            second=await call("solicitar_revisao",**(req|dict(anterior=n,video=quiet["fonte"])))
            pair=dict(pedido=second["pedido"],anterior=n)
            await call("comparar_revisoes",other,True,**pair)
            comparison=await call("comparar_revisoes",**pair)
            assert comparison["comparavel"] and not comparison["mesmo_mp4"]
            assert comparison["audio_pcm_igual"] is None
            assert x(dict(acao="esperar"))["revisao"]["analise"]["comparacao"]["comparavel"]
            assert x(dict(acao="esperar"))["revisao"]["anterior"]["pedido"]==n
            assert (await call("memoria_direcao"))["revisoes"][0]["pedido"]==second["pedido"]
            bridge.once(x,lambda item:"Segunda leitura.")
            prior=s.BIBLIOTECA.selecionar(family)
            try:
                memo=s.oficina._send("direcao","Parecer do operador")["id"]
                entry=s.direcao.consultar_revisao(n)
                assert s.direcao._archive_operator_review(memo,fx["fonte"],entry["analise"],entry["sha256"])=="avaliada"
            finally:
                s.BIBLIOTECA.restaurar(prior)
            await call("solicitar_revisao",**(req|dict(anterior=memo,video=quiet["fonte"])))
            assert x(dict(acao="esperar"))["revisao"]["anterior"]["parecer"]=="Parecer do operador"
            print("Review: sound and silent imports, isolation, evidence, timestamp, duplicate, version comparison OK")
            async def art(width):
                img=Image.new("RGB",(width,48),"blue")
                if width==96:
                    img.paste("red",(48,0,96,48))
                else:
                    img.paste("green",(0,0,48,48))
                buf=io.BytesIO()
                img.save(buf,format="PNG")
                return (await call("importar_midia",tipo="imagem",dados_base64=b64(buf.getvalue())))["fonte"]
            sheet,replace=await art(96),await art(48)
            layer=dict(nome="A",papel="plano",imagem=sheet,grade=[2,1],poses=[
                dict(segundo=0,altura=1,celula=1),dict(segundo=.5,altura=1,celula=2)])
            await call("planejar_movimento",planos=[dict(quadros=48,atores=[dict(nome="A",acao="corrida",dx_m=5)])])
            await call("avaliar_movimento_2d",amostras=[dict(quadro=i,ator="A",ancoras={"sola":[100+i*3,450]},apoio="sola") for i in range(3)])
            await call("inspecionar_continuidade_arte",imagem=sheet,grade=[2,1])
            await call("interpolar_prancha",error=True,imagem=sheet,grade=[2,1],modelo="0"*16,pares=[1])
            reaction=await call("reagir_ambiente",plano=dict(tipo="anime",duracao=1,camadas=[layer]),
                                gatilhos=[dict(tipo="queda",superficie="poca",segundo=.5,ponto=[.5,.8])])
            assert reaction["eventos_sonoros"][0]["segundo"]==.5
            initial=await call("criar_sequencia",planos=[dict(tipo="anime",duracao=1,camadas=[layer])])
            fix=dict(imagem=sheet,grade=[2,1],trocas=[dict(celula=2,imagem=replace)])
            a=await call("reparar_prancha",**fix)
            b=await call("reparar_prancha",**fix,validar_apenas=False,revisao=a["revisao"])
            use=dict(projeto=initial["projeto"],cena=1,camada="A",imagem=b["fonte"])
            await call("aplicar_prancha",other,True,**use)
            await call("aplicar_prancha",error=True,**use,validar_apenas=False)
            validation=await call("aplicar_prancha",**use)
            new=await call("aplicar_prancha",**use,revisao=validation["revisao"],validar_apenas=False)
            assert new["anterior"]==initial["projeto"] and new["projeto"]!=initial["projeto"]
            for version,file in ((initial,sheet),(new,b["fonte"])):
                detail=await call("oficina_cena",projeto=version["projeto"],cena=1)
                assert detail["plano"]["camadas"][0]["imagem"]==file
            print("Review: validated cell replacement and non-destructive project version OK")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        try:
            asyncio.run(test(Path(tmp).resolve(strict=True)))
        finally:
            if "test_analise_tomada" in sys.modules:
                sys.modules["test_analise_tomada"].TestShot.doClassCleanups()
