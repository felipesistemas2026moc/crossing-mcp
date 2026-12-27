"""Operator-only mailbox adapter. Run as the service account over an existing SSH connection."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import equipe


ROOT = Path("/var/lib/crossing-muse")
ACL = Path(__file__).with_name("editor.id")
META = "https://agent.meta.ai"
PREFIX = "codex-auto-"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def regular(path):
    return path.resolve() == path and path.is_file() and path.stat().st_nlink == 1


def selected(root, acl, destination=None):
    if destination is not None:
        for family in equipe.membros(root,acl):
            if equipe.endereco(family)==destination:
                folder=root/"Filmes"/family/"direcao"
                require(folder.resolve()==folder,"diretorio")
                return folder
        raise ValueError("acesso_inativo")
    require(regular(acl), "acesso_inativo")
    digest = acl.read_text("ascii").strip()
    require(re.fullmatch("[0-9a-f]{64}", digest), "acesso_inativo")
    accounts = root / "autorizacoes" / "acesso.sqlite3"
    require(regular(accounts), "acesso_inativo")
    with closing(sqlite3.connect(accounts.as_uri()+"?mode=ro",uri=True)) as db:
        ids = db.execute("""SELECT DISTINCT c.familia FROM conexoes c JOIN itens i USING(familia)
          WHERE c.origem=? AND i.tipo IN ('acesso','renovar') AND i.ate>?""", (META,int(time.time())))
        for (family,) in ids:
            if re.fullmatch("[a-f0-9]{40}",family) and hashlib.sha256(family.encode()).hexdigest()==digest:
                folder = root/"Filmes"/family/"direcao"
                require(folder.resolve()==folder, "diretorio")
                return folder
    raise ValueError("acesso_inativo")


def proposal(folder):
    p = folder/"pauta.json"
    if not p.exists():
        return {}
    require(regular(p) and p.stat().st_size <= 16384,"pauta")
    q = json.loads(p.read_bytes()).get("conversa") or {}
    if q:
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}",q["id"]), "pauta")
    return q


def budget(db, now):
    # Hard rolling caps survive process restarts. Pending messages stay in the inbox.
    rows = [r[0] for r in db.execute("""SELECT criado FROM mensagens
        WHERE origem='direcao' AND chave GLOB 'codex-auto-*' AND criado>?
        ORDER BY criado DESC LIMIT 24""",(now-3600,))]
    return max([0]+[rows[n-1]+period-now for n,period in [(5,120),(24,3600)] if len(rows)>=n])


def evidence(db,number,topic,*,sending=False):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='revisoes'").fetchone():
        return None
    r=db.execute("SELECT * FROM revisoes WHERE pedido=?",(number,)).fetchone()
    if not r:
        return None
    require(r["folhas"],"sem_evidencia")
    if sending:
        return r["digest"]
    data=dict(sha256=r["digest"],analise=json.loads(r["dados"]),folhas=json.loads(r["folhas"]))
    if r["anterior"]:
        before=db.execute("""SELECT r.dados,m.mensagem FROM revisoes r JOIN mensagens m
                           ON (m.em_resposta_a=r.pedido OR m.id=r.pedido)
                           WHERE r.pedido=? AND m.assunto=? AND m.origem='direcao' ORDER BY m.id LIMIT 1""",
                          (r["anterior"],topic)).fetchone()
        if before:
            data["anterior"]=dict(pedido=r["anterior"],parecer=before["mensagem"],analise=json.loads(before["dados"]))
    return data


def recent_reviews(db,topic,number):
    """Earlier requests may have been answered *after* a follow-up was queued."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='revisoes'").fetchone():
        return []
    rows=db.execute("""SELECT r.pedido,r.video,r.dados,m.id AS resposta,substr(m.mensagem,1,1600) AS parecer
      FROM revisoes r JOIN mensagens q ON q.id=r.pedido
      JOIN mensagens m ON m.id=(SELECT min(d.id) FROM mensagens d
         WHERE d.assunto=q.assunto AND d.origem='direcao'
         AND (d.id=q.id OR d.em_resposta_a=q.id))
      WHERE q.assunto=? AND r.pedido<? ORDER BY r.pedido DESC LIMIT 6""",(topic,number))
    out=[]
    for row in rows:
        data=json.loads(row["dados"])
        out.append(dict(pedido=row["pedido"],video=row["video"],resposta=row["resposta"],
                        parecer=row["parecer"],amostras_s=data.get("amostras_s",[])[:24],
                        parcial=data.get("parcial"),inicio_s=data.get("inicio_s"),fim_s=data.get("fim_s")))
    return out


def inspect(root, acl, request):
    dest=request.get('destino_interno')
    folder=selected(root,acl,dest)
    question=proposal(folder)
    topic=question.get("id")
    filename=folder/"conversa.sqlite3"
    action=request["acao"]
    sending=action=="responder"
    if not topic or not filename.exists():
        require(not sending,"pauta_inativa")
        return {"estado":"sem_pauta"}
    require(regular(filename),"caixa")
    with closing(sqlite3.connect(filename.as_uri()+("?mode=rw" if sending else "?mode=ro"),
                                 uri=True,timeout=5)) as db, db:
        db.row_factory=sqlite3.Row
        if sending:
            db.execute("BEGIN IMMEDIATE")
        now=int(time.time())
        wait=budget(db,now)
        if sending:
            number=request["id"]
            text=request["mensagem"].strip()
            require(type(number) is int and 0<number<2**63 and request["proposta_id"]==topic,"alvo")
            require(0<len(text)<=6000 and "\0" not in text, "mensagem")
            require(db.execute("SELECT 1 FROM mensagens WHERE assunto=? AND id=? AND origem='cliente'",
                               (topic,number)).fetchone(),"alvo")
            old=db.execute("""SELECT id FROM mensagens WHERE assunto=? AND origem='direcao'
                              AND em_resposta_a=? ORDER BY id LIMIT 1""",(topic,number)).fetchone()
            if old:
                return dict(estado="ja_respondida",id=old["id"],em_resposta_a=number)
            digest=evidence(db,number,topic,sending=True)
            require(digest==request.get("sha256"),"evidencia_alterada")
            if wait:
                return dict(estado="pausa",segundos=wait)
            require((db.execute("PRAGMA page_count").fetchone()[0]-db.execute("PRAGMA freelist_count").fetchone()[0])*db.execute("PRAGMA page_size").fetchone()[0]
                    < 64*1024*1024,"caixa_cheia")
            require(selected(root,acl,dest)==folder and proposal(folder).get("id")==topic,"pauta_alterada")
            receipt=db.execute("""INSERT INTO mensagens(assunto,origem,mensagem,em_resposta_a,criado,chave)
                       VALUES(?,'direcao',?,?,?,?)""",(topic,text,number,now,PREFIX+str(number))).lastrowid
            if digest:
                db.execute("UPDATE revisoes SET folhas=NULL WHERE pedido=?",(number,))
            return dict(estado="gravada",id=receipt,em_resposta_a=number,proposta_id=topic)
        if action=="historico":
            rows=db.execute("""SELECT id,origem,mensagem,em_resposta_a,criado FROM mensagens
                               WHERE assunto=? ORDER BY id DESC LIMIT 10""",(topic,)).fetchall()
            return dict(estado="historico",proposta_id=topic,mensagens=[dict(x) for x in rows[::-1]])
        if wait:
            return dict(estado="pausa",segundos=wait)
        pending=db.execute("""SELECT id,mensagem,em_resposta_a,criado FROM mensagens m
              WHERE m.assunto=? AND m.origem='cliente' AND NOT EXISTS (
                SELECT 1 FROM mensagens r WHERE r.assunto=m.assunto AND r.origem='direcao'
                AND r.em_resposta_a=m.id) ORDER BY id LIMIT 1""",(topic,)).fetchone()
        if not pending:
            return dict(estado="aguardando",proposta_id=topic)
        result=dict(estado="pendente",proposta_id=topic,id=pending["id"],criado=pending["criado"])
        if action=="estado":
            return result
        data=evidence(db,pending["id"],topic)
        if data:
            result["revisao"]=data
        history=db.execute("""SELECT id,origem,substr(mensagem,1,1800) AS mensagem FROM mensagens
                  WHERE assunto=? AND id<? ORDER BY id DESC LIMIT 6""",(topic,pending["id"])).fetchall()
        parent=db.execute("""SELECT id,origem,mensagem FROM mensagens WHERE id=? AND assunto=?""",
                          (pending["em_resposta_a"],topic)).fetchone()
        return dict(**result,pauta=question,historico=[dict(r) for r in history[::-1]],
                    pareceres_anteriores=recent_reviews(db,topic,pending["id"]),
                    referencia=dict(parent) if parent else None,mensagem=pending["mensagem"])


def dispatch(request, root=ROOT, acl=ACL, duration=240, interval=2):
    require(request["acao"] in ("esperar","estado","historico","responder"),"acao")
    deadline=time.monotonic()+duration
    while True:
        if request.get("equipe") and request["acao"]=="esperar":
            active=equipe.membros(root,acl)
            require(active,"acesso_inativo")
            ready=[]
            for family,role in active.items():
                dest=equipe.endereco(family)
                status=inspect(root,acl,dict(acao="estado",destino_interno=dest))
                if status["estado"]=="pendente":
                    ready.append((status["criado"],role,dest))
            if ready:
                _,role,dest=min(ready)
                result=inspect(root,acl,dict(request,destino_interno=dest))
                result.update(equipe=role,destino_interno=dest)
            else:
                result=dict(estado="aguardando")
        else:
            result=inspect(root,acl,request)
        if (request["acao"]!="esperar" or result["estado"] not in ("aguardando","sem_pauta")
                or time.monotonic()>=deadline):
            return result
        time.sleep(interval)


if __name__=="__main__":
    os.umask(0o077)
    try:
        req=json.loads(sys.stdin.buffer.read(64000))
        print(json.dumps(dispatch(req),ensure_ascii=True))
    except Exception as exc:
        print(json.dumps({"estado":"erro","motivo":"acesso_inativo" if str(exc)=="acesso_inativo" else "canal"}))
        sys.exit(1)
