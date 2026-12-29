"""Exercise private editing and ordinary grants through the stateless HTTP transport."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from unittest.mock import patch
import shutil

import httpx


@contextmanager
def test_git():
    """Run the Linux service integration test with native Git for Windows."""
    if os.name != 'nt':
        yield
        return
    executable = shutil.which('git.exe')
    assert executable, 'Git for Windows required'
    original = subprocess.run
    def run(cmd, *args, **kwargs):
        if isinstance(cmd, (tuple, list)) and cmd[0] == '/usr/bin/git':
            cmd = [executable, *cmd[1:]]
            kwargs['env'] = dict(kwargs['env'], SystemRoot=os.environ['SystemRoot'],
                                 PATH=str(Path(executable).parent))
        return original(cmd, *args, **kwargs)
    with patch.object(subprocess, 'run', run):
        yield


async def test(root):
    os.environ.update(TRAVESSIA_MCP_HOME=str(root/"Filmes"),TRAVESSIA_HOME=str(root/"Studio"))
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import servico as s
    from oficina_remota import git,oid,TOOLS
    c=s.Cofre(root/"accounts")
    owner=c.emitir_chave("Editor")
    other=c.emitir_chave("Viewer")
    with c.abrir() as db:
        family=c.obter(db,"chave",owner)["familia"]
    key=hashlib.sha256(family.encode("ascii")).hexdigest()
    repo=root/"Oficinas"/key/"crossing.git"
    repo.mkdir(parents=True)
    subprocess.run(["git","init","-q","--bare","-b","main",str(repo)],check=True)
    tree=oid(repo,"mktree")
    first=oid(repo,"commit-tree",tree,data=b"initial\n")
    for name in ("main","muse"):
        git(repo,"update-ref","refs/heads/"+name,first)
    s.oficina.ACL=root/"editor.id"
    app=s.criar(c)
    async with app.app.app.router.lifespan_context(app.app.app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=s.ORIGEM) as client:
            async def rpc(token,method,**args):
                res=await client.post("/mcp",json=dict(jsonrpc="2.0",id=1,method=method,params=args),
                        headers={"Authorization":"Bearer "+token,"Accept":"application/json, text/event-stream"})
                assert res.status_code==200
                return res.json()["result"]
            async def names(token):
                return {item["name"] for item in (await rpc(token,"tools/list"))["tools"]}
            async def call(name,token=owner,error=False,**args):
                r=await rpc(token,"tools/call",name=name,arguments=args)
                assert bool(r.get("isError"))==error,(name,str(r)[:220])
                if not error:
                    return r.get("structuredContent") or json.loads(r["content"][0]["text"])
            assert not TOOLS & await names(owner)
            s.oficina.ACL.write_text(key)
            a,b=await asyncio.gather(names(owner),names(other))
            assert a-b==TOOLS and not TOOLS & b
            specs=(await rpc(owner,"tools/list"))["tools"]
            assert {t["name"] for t in specs[:3]}==s.oficina.MAIL|{"caixa_de_arte"}
            tool=next(t for t in specs if t["name"]=="responder_proposta")
            assert set(tool["inputSchema"]["required"])=={"proposta_id","mensagem"}
            assert tool["inputSchema"]["properties"]["mensagem"]["maxLength"]==6000
            assert "id" in tool["outputSchema"]["properties"]
            assert not any(tool["annotations"][k] for k in ("readOnlyHint","destructiveHint","openWorldHint"))
            assert not (await call("ler_conversa"))["ativa"]
            assert "canal" not in await call("caixa_de_arte",other)
            msg=dict(proposta_id="RIO-01",mensagem="Parecer híbrido.")
            await call("responder_proposta",error=True,**msg)
            old=s.BIBLIOTECA.selecionar(family)
            try:
                import curadoria
                curadoria.publicar([],dict(revisao=1,conversa=dict(id="RIO-01")))
                seed=s.oficina._send("direcao","Pergunta",chave="q")
            finally:
                s.BIBLIOTECA.restaurar(old)
            await call("responder_proposta",other,True,**msg)
            await call("ler_conversa",other,True)
            for bad in [dict(mensagem=" "),dict(mensagem="a"*6001),dict(proposta_id="RIO-02"),
                        dict(em_resposta_a=888),dict(proposta_id="../out")]:
                await call("responder_proposta",error=True,**(msg|bad))
            assert (await call("ler_conversa"))["ultimo"]==seed["id"]
            answer=await call("responder_proposta",**msg)
            assert answer["origem"]=="cliente" and answer["estado"]=="gravada"
            again=await call("responder_proposta",**msg)
            assert again["duplicada"] and again["id"]==answer["id"]
            assert (await call("caixa_de_arte"))["canal"]["ultima"]["id"]==answer["id"]
            old=s.BIBLIOTECA.selecionar(family)
            try:
                inbox=s.oficina.ler_conversa(apos=seed["id"])
                assert inbox["mensagens"][0]["mensagem"]==msg["mensagem"] and inbox["ultimo"]==answer["id"]
                follow=s.oficina._send("direcao","Retorno",em_resposta_a=answer["id"])
            finally:
                s.BIBLIOTECA.restaurar(old)
            view=await call("ler_conversa",quantidade=1,apos=answer["id"])
            assert view["ultimo"]==follow["id"] and view["mensagens"][0]["em_resposta_a"]==answer["id"]
            assert (await call("ler_conversa",quantidade=1))["mais"]
            req_msg=dict(proposta_id="RIO-01",mensagem="Test",em_resposta_a=follow["id"],chave="r1")
            pair=await asyncio.gather(*(call("responder_proposta",**req_msg) for _ in range(2)))
            assert pair[0]["id"]==pair[1]["id"] and pair[0]["duplicada"]!=pair[1]["duplicada"]
            await call("responder_proposta",error=True,**(req_msg|dict(mensagem="Conflict")))
            print("MCP: private proposal schema, delivery, reply, isolation, receipts and deduplication OK")
            import canal_direcao as channel
            import ponte_codex as bridge
            import time
            accounts=root/"autorizacoes"
            accounts.mkdir()
            # Each account is synthetic. The monitor only accepts the configured, live Meta OAuth grant.
            with channel.closing(channel.sqlite3.connect(accounts/"acesso.sqlite3")) as db, db:
                db.executescript("""CREATE TABLE conexoes(familia TEXT, origem TEXT);
                     CREATE TABLE itens(familia TEXT, tipo TEXT, ate INTEGER);""")
                db.execute("INSERT INTO conexoes VALUES(?,?)",(family,channel.META))
                db.execute("INSERT INTO itens VALUES(?,'renovar',?)",(family,int(time.time())+600))
            def contact(req):
                return channel.dispatch(req,root,s.oficina.ACL,duration=.4,interval=.01)
            def blocked(req):
                try:
                    contact(req)
                except ValueError:
                    return
                raise AssertionError("unexpected access")
            assert contact(dict(acao="estado"))["id"]==pair[0]["id"]
            write=dict(acao="responder",proposta_id="RIO-01",id=pair[0]["id"],mensagem="Respondida")
            blocked(write|dict(id=seed["id"]))
            blocked(write|dict(proposta_id="outra"))
            replies=await asyncio.gather(*(asyncio.to_thread(contact,write) for _ in range(2)))
            assert replies[0]["id"]==replies[1]["id"]
            assert {v["estado"] for v in replies}=={"gravada","ja_respondida"}
            assert contact(dict(acao="estado"))["estado"]=="aguardando"
            listener=asyncio.create_task(asyncio.to_thread(bridge.once,contact,lambda item:"Análise de "+item["mensagem"]))
            await asyncio.sleep(.05)
            wake=await call("responder_proposta",proposta_id="RIO-01",mensagem="movimento")
            delivered=await listener
            assert delivered["em_resposta_a"]==wake["id"]
            results=(await call("ler_conversa",apos=wake["id"]))["mensagens"]
            assert len(results)==1 and results[0]["origem"]=="direcao" and results[0]["mensagem"]=="Análise de movimento"
            assert contact(dict(acao="estado"))["estado"]=="aguardando"
            late=await call("responder_proposta",proposta_id="RIO-01",mensagem="depois de uma falha")
            def failed(item):
                raise TimeoutError()
            try:
                bridge.once(contact,failed)
            except TimeoutError:
                pass
            else:
                raise AssertionError("timeout expected")
            assert bridge.once(contact,lambda item:"Retomada")["em_resposta_a"]==late["id"]
            for i in range(2):
                await call("responder_proposta",proposta_id="RIO-01",mensagem="lote"+str(i))
                assert bridge.once(contact,lambda item:"Ok")["estado"]=="gravada"
            assert contact(dict(acao="estado"))["estado"]=="pausa"
            with channel.closing(channel.sqlite3.connect(accounts/"acesso.sqlite3")) as db, db:
                db.execute("DELETE FROM itens")
            blocked(dict(acao="historico"))
            blocked(write)
            print("MCP: event wake, delivery, concurrent retry, restart, circuit breaker and OAuth revocation OK")
            await call("oficina_codigo",other,True)
            await call("oficina_cena",other,True,projeto="0"*16)
            req=dict(revisao=first,mensagem="Demo",mudancas=[dict(arquivo="ponte/demo.py",depois="a = 2\n")])
            await call("editar_codigo",other,True,**req,validar_apenas=False)
            assert not (await call("editar_codigo",**req))["gravado"]
            assert (await call("oficina_codigo"))["revisao"]==first
            for path in ("ponte/cosmos_atmosfera.py","desktop/speech.py","instalacao/Dockerfile",".github/workflows/testes.yml"):
                check=await call("editar_codigo",revisao=first,mensagem="Teste privado",
                                 mudancas=[dict(arquivo=path,depois="x=1\n")])
                assert not check["gravado"]
            for path,code in [("../x.py","x=1"),("ponte/b.py","if"),("ponte/a.json","{")]:
                await call("editar_codigo",error=True,revisao=first,mensagem="Test",
                           mudancas=[dict(arquivo=path,depois=code)],validar_apenas=False)
            a=await call("editar_codigo",**req,validar_apenas=False)
            await call("editar_codigo",error=True,**req,validar_apenas=False)
            b=await call("editar_codigo",revisao=a["revisao"],mensagem="Second",validar_apenas=False,
                         mudancas=[dict(arquivo="ponte/demo.py",antes="2",depois="3")])
            assert "a = 3" in (await call("oficina_codigo",acao="diferenca"))["texto"]
            d=await call("editar_codigo",revisao=b["revisao"],mensagem="Remove",validar_apenas=False,
                         mudancas=[dict(arquivo="ponte/demo.py",excluir=True)])
            await call("editar_codigo",revisao=d["revisao"],mensagem="Recover",validar_apenas=False,desfazer_ultimo=True)
            assert (await call("oficina_codigo",acao="ler",arquivo="ponte/demo.py"))["texto"]=="a = 3\n"
            assert oid(repo,"rev-parse","main")==first
            p=await call("criar_sequencia",planos=[dict(tipo="estrela",duracao=1)])
            ver=dict(projeto=p["projeto"],cena=1,plano=dict(semente=4521))
            assert not (await call("oficina_cena",**ver))["gravado"]
            saved=await call("oficina_cena",**ver,validar_apenas=False)
            assert saved["anterior"]==p["projeto"] and saved["projeto"]!=p["projeto"]
            assert (await call("oficina_cena",projeto=saved["projeto"],cena=1))["plano"]["semente"]==4521
            s.oficina.ACL.unlink()
            await call("ler_conversa",error=True)
            await call("responder_proposta",error=True,**msg)
            assert "canal" not in await call("caixa_de_arte")
            await call("oficina_codigo",error=True)
            assert not TOOLS & await names(owner)
            print("MCP: grant isolation, discovery, validation, commits, conflicts, undo, scene revision and removal OK")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp, test_git():
        asyncio.run(test(Path(tmp).resolve(strict=True)))
