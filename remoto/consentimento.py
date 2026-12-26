"""Aprovação local do proprietário e armazenamento de concessões OAuth do Crossing."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager

DURACAO_PEDIDO = 600
DURACAO_ACESSO = 3600
DURACAO_SESSAO = 30 * 86400
# Valor reservado de SQLite. Apenas a renovação de uma conexão aprovada pode recebê-lo.
SEM_PRAZO = (1 << 63) - 1


def resumo(valor):
    return hashlib.sha256(valor.encode('utf-8')).hexdigest()


def agora():
    return int(time.time())


class Cofre:
    def __init__(self, pasta):
        pasta = Path(pasta)
        pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.nome = pasta/'acesso.sqlite3'
        with self.abrir() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS itens(
              chave TEXT PRIMARY KEY, tipo TEXT NOT NULL, ate INTEGER NOT NULL,
              cliente TEXT NOT NULL, familia TEXT NOT NULL, dados TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS expira ON itens(ate);
            CREATE INDEX IF NOT EXISTS familia ON itens(familia);
            CREATE TABLE IF NOT EXISTS conexoes(
              familia TEXT PRIMARY KEY, rotulo TEXT NOT NULL, origem TEXT NOT NULL,
              inicio INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS pedidos(
              chave TEXT PRIMARY KEY, numero TEXT UNIQUE NOT NULL, ate INTEGER NOT NULL,
              cliente TEXT NOT NULL, parametros TEXT NOT NULL, navegador TEXT,
              aprovado INTEGER NOT NULL DEFAULT 0);
            """)
            self.limpar(db)

    @contextmanager
    def abrir(self):
        db=sqlite3.connect(self.nome, timeout=5, isolation_level=None)
        db.row_factory=sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        finally:
            db.close()

    def limpar(self,db):
        for tabela in ('itens','pedidos'):
            db.execute(f'DELETE FROM {tabela} WHERE ate<=?',(agora(),))

        db.execute("DELETE FROM conexoes WHERE familia NOT IN (SELECT familia FROM itens WHERE tipo IN ('acesso','renovar','chave'))")

    def obter(self, db, tipo, valor):
        return db.execute('SELECT * FROM itens WHERE chave=? AND tipo=? AND ate>?',
                          (resumo(valor),tipo,agora())).fetchone()

    def incluir(self,db,tipo,valor,ate,cliente,familia='',dados=None):
        db.execute('INSERT INTO itens VALUES (?,?,?,?,?,?)',
                   (resumo(valor),tipo,ate,cliente,familia,json.dumps(dados or {})))

    def pedido(self,cliente,parametros):
        chave=secrets.token_urlsafe(32)
        with self.abrir() as db:
            self.limpar(db)
            if db.execute('SELECT count(*) FROM pedidos').fetchone()[0]>=256:
                return None
            while True:
                numero=str(100000000+secrets.randbelow(900000000))
                if not db.execute('SELECT 1 FROM pedidos WHERE numero=?',(numero,)).fetchone():break
            db.execute('INSERT INTO pedidos VALUES(?,?,?,?,?,NULL,0)',
                     (resumo(chave),numero,agora()+DURACAO_PEDIDO,cliente,json.dumps(parametros)))
        return chave

    def vincular(self,chave):
        navegador=secrets.token_urlsafe(32)
        with self.abrir() as db:
            ok=db.execute('UPDATE pedidos SET navegador=? WHERE chave=? AND navegador IS NULL AND ate>?',
                          (resumo(navegador),resumo(chave),agora())).rowcount
            return navegador if ok else None

    def aprovar(self,numero):
        if not re.fullmatch(r'[0-9]{9}',numero):return False
        with self.abrir() as db:
            return bool(db.execute('UPDATE pedidos SET aprovado=1 WHERE numero=? AND navegador IS NOT NULL AND ate>? AND aprovado=0',
                                   (numero,agora())).rowcount)

    def consultar(self,navegador,acao='ler'):
        with self.abrir() as db:
            r=db.execute('SELECT * FROM pedidos WHERE navegador=? AND ate>?',(resumo(navegador),agora())).fetchone()
            if not r:return None
            if acao=='ler' or (acao=='aceitar' and not r['aprovado']):
                return dict(numero=r['numero'],aprovado=r['aprovado'],destino=json.loads(r['parametros'])['destino'])
            db.execute('DELETE FROM pedidos WHERE chave=?',(r['chave'],))
            p=json.loads(r['parametros'])
            if acao=='negar':return dict(cancelado=True)
            if acao!='aceitar' or not r['aprovado']:raise ValueError('Operação inválida.')
            code=secrets.token_urlsafe(42)
            self.incluir(db,'codigo',code,agora()+90,r['cliente'],dados=p)
            return dict(code=code,state=p['state'],retorno=p['redirect_uri'])

    def identificar(self,numero):
        with self.abrir() as db:
            r=db.execute('SELECT parametros FROM pedidos WHERE numero=? AND navegador IS NOT NULL AND ate>? AND aprovado=0',
                    (numero,agora())).fetchone()
            return json.loads(r['parametros']) if r else {}

    def conexao(self,db,rotulo,origem):
        familia=secrets.token_hex(20)
        db.execute('INSERT INTO conexoes VALUES(?,?,?,?)',(familia,rotulo,origem,agora()))
        return familia

    def emitir_chave(self,rotulo):
        if not re.fullmatch(r'[a-zA-Z0-9._ -]{1,48}',rotulo):raise ValueError('Nome inválido.')
        token='crs_'+secrets.token_urlsafe(42)
        with self.abrir() as db:
            self.limpar(db)
            familia=self.conexao(db,rotulo,'API')
            self.incluir(db,'chave',token,agora()+DURACAO_SESSAO,'key-'+familia[:12],familia)
        return token

    def listar(self):
        with self.abrir() as db:
            self.limpar(db)
            return db.execute("""SELECT substr(c.familia,1,12) AS id,c.rotulo,c.origem,max(i.ate) AS validade
               FROM conexoes c JOIN itens i USING(familia) WHERE tipo IN ('acesso','renovar','chave')
               GROUP BY c.familia ORDER BY c.inicio""").fetchall()

    def manter(self,ident):
        """Permite renovar este vínculo OAuth até revogação. Não altera chaves de API."""
        if not re.fullmatch(r'[a-f0-9]{12}',ident):return False
        with self.abrir() as db:
            self.limpar(db)
            rows=db.execute("""SELECT i.familia,i.cliente FROM itens i JOIN conexoes c USING(familia)
                         WHERE substr(i.familia,1,12)=? AND i.tipo='renovar'""",(ident,)).fetchall()
            if len(rows)!=1:return False
            familia,cliente=rows[0]
            if not self.obter(db,'cliente',cliente):return False
            db.execute("UPDATE itens SET ate=? WHERE tipo='cliente' AND cliente=?",(SEM_PRAZO,cliente))
            db.execute("UPDATE itens SET ate=? WHERE tipo='renovar' AND familia=?",(SEM_PRAZO,familia))
            return True

    def retirar(self,ident):
        if not re.fullmatch(r'[a-f0-9]{12}',ident):return False
        with self.abrir() as db:
            return bool(db.execute("DELETE FROM itens WHERE substr(familia,1,12)=?",(ident,)).rowcount)

    def revogar(self):
        with self.abrir() as db:
            db.execute('DELETE FROM pedidos')
            db.execute("DELETE FROM itens WHERE tipo!='cliente'")
            db.execute('DELETE FROM conexoes')

    def status(self):
        with self.abrir() as db:
            self.limpar(db)
            return db.execute("SELECT count(DISTINCT familia) FROM itens WHERE tipo IN ('acesso','renovar','chave')").fetchone()[0]


def principal():
    os.umask(0o077)
    base=os.getenv('CROSSING_STATE','/var/lib/crossing-muse')
    cofre=Cofre(Path(base)/'autorizacoes')
    print('\n  Crossing  /  Conexões de IA\n')
    print('Conexões válidas:',cofre.status())
    print('1. Aprovar um código de conexão OAuth')
    print('2. Listar ou revogar uma conexão')
    print('3. Gerar chave individual de API ou MCP')
    print('4. Revogar todos os acessos')
    print('5. Manter uma conexão OAuth ativa até revogação')
    print('0. Sair')
    acao=input('\nEscolha uma opção: ').strip()
    if acao=='1':
        print('\nConfira o domínio do seu servidor na página de aprovação.')
        numero=input('Digite os nove números exibidos na página: ').replace(' ','').strip()
        p=cofre.identificar(numero)
        if not p:
            print('Pedido inexistente, expirado ou já aprovado.')
            return
        print('\nAplicativo declarado:',p['rotulo'])
        print('O código de acesso será entregue a',p['destino'])
        print('O aplicativo poderá criar e ler os arquivos do espaço dele durante até 30 dias.')
        print('Cancele se o endereço acima não pertencer ao cliente que você está conectando.')
        if input('Aprovar essa conexão? [S/N] ').strip().lower()!='s':return
        if cofre.aprovar(numero):print('\nAprovado. Volte à página e clique em Concluir conexão.')
        else:print('Pedido expirou. Tente novamente.')
    elif acao in ('2','5'):
        for r in cofre.listar():
            data='revogação' if r['validade']==SEM_PRAZO else time.strftime('%d/%m/%Y %H:%M UTC',time.gmtime(r['validade']))
            print(r['id'],r['rotulo'],r['origem'],'até',data)
        if acao=='5':
            ident=input('ID da conexão OAuth a manter, ou Enter para sair: ').strip()
            if ident and input('Permitir renovação até revogação? [S/N] ').strip().lower()=='s':
                print('Vínculo mantido até revogação.' if cofre.manter(ident) else 'Conexão OAuth ativa não encontrada.')
            return
        ident=input('ID a revogar, ou Enter para sair: ').strip()
        if ident and input('Revogar esse acesso? [S/N] ').strip().lower()=='s':
            print('Revogado.' if cofre.retirar(ident) else 'ID inválido.')
    elif acao=='3':
        nome=input('Nome do aplicativo, sem acentos: ').strip()
        if not re.fullmatch(r'[a-zA-Z0-9._ -]{1,48}',nome):
            print('Use até 48 letras, números, espaços, pontos, hífens ou sublinhados.')
            return
        print('Chave válida por 30 dias. Guarde no cofre de credenciais do aplicativo.')
        print('A chave só aparece uma vez. Nunca a cole em conversas nem em links.\n')
        print(cofre.emitir_chave(nome))
    elif acao=='4':
        if input('Digite REVOGAR para encerrar todos os acessos e pedidos: ').strip()=='REVOGAR':
            cofre.revogar()
            print('Acessos revogados. Os projetos e vídeos permanecem intactos.')


if __name__=='__main__':
    principal()
