"""Provedor OAuth do SDK MCP. Cliente público, consentimento local e PKCE S256."""
import json
import re
from urllib.parse import urlsplit
import secrets
from mcp.server.auth.provider import (
    AuthorizationCode, AccessToken, RefreshToken, AuthorizeError, TokenError, RegistrationError,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from consentimento import agora, resumo, DURACAO_ACESSO, DURACAO_SESSAO, SEM_PRAZO


class Permissoes:
    def __init__(self, cofre, origem):
        self.cofre=cofre
        self.origem=origem
        self.recurso=origem+'/mcp'

    @staticmethod
    def destino(url):
        try:
            p=urlsplit(str(url))
            if (not p.hostname or p.fragment or p.username or p.password or '@' in p.netloc
                or len(str(url))>1600 or len(p.netloc)>255):return None
            if p.scheme!='https' and not (p.scheme=='http' and p.hostname in ('localhost','127.0.0.1','::1') and p.port):
                return None
            return p.scheme+'://'+p.netloc
        except ValueError:
            return None

    async def register_client(self,client_info):
        urls=client_info.redirect_uris
        if not urls or len(urls)>8 or not all(self.destino(x) for x in urls):
            raise RegistrationError('invalid_redirect_uri','Use HTTPS ou retorno local com porta.')
        if client_info.token_endpoint_auth_method not in ('none','client_secret_post','client_secret_basic') or client_info.scope!='mcp':
            raise RegistrationError('invalid_client_metadata','Use PKCE S256 e escopo mcp.')
        with self.cofre.abrir() as db:
            self.cofre.limpar(db)
            if db.execute("SELECT count(*) FROM itens WHERE tipo='cliente'").fetchone()[0]>=4096:
                raise RegistrationError('invalid_client_metadata','Limite de registros atingido.')
            ident=client_info.client_id
            dados=client_info.model_dump(mode='json',include={'client_id','client_secret','client_secret_expires_at',
                  'redirect_uris','token_endpoint_auth_method','grant_types','response_types','scope','client_name'})
            dados['client_name']=re.sub(r'[^a-zA-Z0-9._ -]','',dados.get('client_name') or '')[:48] or 'MCP'
            self.cofre.incluir(db,'cliente',ident,agora()+7*86400,ident,dados=dados)

    async def get_client(self,client_id):
        with self.cofre.abrir() as db:
            r=self.cofre.obter(db,'cliente',client_id)
            if not r or r['dados']=='{}':return None
        return OAuthClientInformationFull.model_validate_json(r['dados'])

    async def authorize(self,client,params):
        if params.resource not in (None,self.recurso) or str(params.redirect_uri) not in [str(x) for x in client.redirect_uris]:
            raise AuthorizeError('invalid_request','Destino inválido.')
        if not params.state or len(params.state)>2048 or not re.fullmatch('[a-zA-Z0-9_-]{43}',params.code_challenge):
            raise AuthorizeError('invalid_request','Use state e PKCE S256.')
        if params.scopes!=['mcp']:
            raise AuthorizeError('invalid_scope','Use o escopo mcp.')
        p=params.model_dump(mode='json')
        p.update(resource=self.recurso,rotulo=client.client_name,destino=self.destino(params.redirect_uri))
        key=self.cofre.pedido(client.client_id,p)
        if not key:raise AuthorizeError('temporarily_unavailable','Tente novamente mais tarde.')
        return self.origem+'/vincular/'+key

    async def load_authorization_code(self,client,authorization_code):
        with self.cofre.abrir() as db:
            r=self.cofre.obter(db,'codigo',authorization_code)
        if not r or r['cliente']!=client.client_id:return None
        p=json.loads(r['dados'])
        for k in ('state','rotulo','destino'):p.pop(k)
        return AuthorizationCode(code=authorization_code,client_id=r['cliente'],expires_at=r['ate'],
                                 subject='crossing',**p)

    def _emitir(self,db,cliente,familia,limite):
        acesso,renovar=secrets.token_urlsafe(42),secrets.token_urlsafe(52)
        duracao=min(DURACAO_ACESSO,limite-agora())
        if duracao<=0:raise TokenError('invalid_grant','Autorize novamente.')
        self.cofre.incluir(db,'acesso',acesso,agora()+duracao,cliente,familia)
        self.cofre.incluir(db,'renovar',renovar,limite,cliente,familia)
        return OAuthToken(access_token=acesso,refresh_token=renovar,token_type='Bearer',
                          expires_in=duracao,scope='mcp')

    async def exchange_authorization_code(self,client,authorization_code):
        with self.cofre.abrir() as db:
            self.cofre.limpar(db)
            if not db.execute("DELETE FROM itens WHERE chave=? AND tipo='codigo' AND cliente=?",
                       (resumo(authorization_code.code),client.client_id)).rowcount:
                raise TokenError('invalid_grant','Código inválido ou expirado.')
            limite=agora()+DURACAO_SESSAO
            db.execute("UPDATE itens SET ate=max(ate,?) WHERE tipo='cliente' AND cliente=?",(limite+86400,client.client_id))
            familia=self.cofre.conexao(db,client.client_name,self.destino(authorization_code.redirect_uri))
            return self._emitir(db,client.client_id,familia,limite)

    async def load_access_token(self,token):
        with self.cofre.abrir() as db:
            r=self.cofre.obter(db,'chave' if token.startswith('crs_') else 'acesso',token)
        if not r:return None
        return AccessToken(token=token,expires_at=r['ate'],client_id=r['cliente'],scopes=['mcp'],
                           resource=self.recurso,subject=r['familia'])

    async def load_refresh_token(self,client,refresh_token):
        with self.cofre.abrir() as db:
            r=self.cofre.obter(db,'renovar',refresh_token)
            if not r:
                antigo=self.cofre.obter(db,'usado',refresh_token)
                if antigo and antigo['cliente']==client.client_id:
                    db.execute('DELETE FROM itens WHERE familia=?',(antigo['familia'],))
                return None
        if r['cliente']!=client.client_id:return None
        return RefreshToken(token=refresh_token,expires_at=None if r['ate']==SEM_PRAZO else r['ate'],client_id=r['cliente'],
                            scopes=['mcp'],resource=self.recurso,subject=r['familia'])

    async def exchange_refresh_token(self,client,refresh_token,scopes):
        if scopes!=['mcp']:raise TokenError('invalid_scope','Use o escopo mcp.')
        with self.cofre.abrir() as db:
            r=self.cofre.obter(db,'renovar',refresh_token.token)
            if not r or r['cliente']!=client.client_id:
                raise TokenError('invalid_grant','Autorize novamente.')
            db.execute("UPDATE itens SET tipo='usado' WHERE chave=?",(resumo(refresh_token.token),))
            db.execute("DELETE FROM itens WHERE familia=? AND tipo='acesso'",(r['familia'],))
            return self._emitir(db,r['cliente'],r['familia'],r['ate'])

    async def revoke_token(self,token):
        with self.cofre.abrir() as db:
            db.execute("""DELETE FROM itens WHERE familia IN (SELECT familia FROM itens
                       WHERE chave=? AND cliente=? AND tipo IN ('acesso','renovar','chave'))""",
                       (resumo(token.token),token.client_id))
