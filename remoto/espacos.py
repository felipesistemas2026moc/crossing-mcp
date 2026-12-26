"""Uma biblioteca por concessão, com propagação para tarefas do motor."""
from contextvars import ContextVar
import os
import re

_atual=ContextVar('biblioteca_crossing')


class Biblioteca(os.PathLike):
    def __init__(self,raiz):
        self.raiz=raiz.resolve()

    def __fspath__(self):
        return str(_atual.get())

    def __str__(self):
        return self.__fspath__()

    def __truediv__(self,nome):
        return _atual.get()/nome

    def __eq__(self,outro):
        return _atual.get()==outro

    def __getattr__(self,chave):
        return getattr(_atual.get(),chave)

    def selecionar(self,ident):
        if not re.fullmatch('[0-9a-f]{40}',ident):raise ValueError('Espaço inválido.')
        raiz=self.raiz/ident
        if raiz.resolve()!=raiz:raise ValueError('Diretório inválido.')
        raiz.mkdir(mode=0o700,parents=True,exist_ok=True)
        return _atual.set(raiz)

    @staticmethod
    def restaurar(anterior):
        _atual.reset(anterior)

    def recuperar(self,funcao):
        if self.raiz.exists():
            for p in self.raiz.iterdir():
                if not re.fullmatch('[0-9a-f]{40}',p.name) or not p.is_dir() or p.is_symlink():continue
                anterior=self.selecionar(p.name)
                try:funcao()
                finally:self.restaurar(anterior)


class Separar:
    def __init__(self,app,cofre,biblioteca):
        self.app=app
        self.cofre=cofre
        self.biblioteca=biblioteca

    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        caminho=scope['path']
        api=caminho.startswith('/v1/') or caminho=='/openapi.json'
        if not (caminho.startswith('/mcp') or api):
            return await self.app(scope,receive,send)
        from starlette.requests import Request
        from starlette.responses import JSONResponse
        h=Request(scope).headers
        metodo,_,token=h.get('authorization','').partition(' ')
        chave=token.startswith('crs_')
        valida=None
        if metodo.lower()=='bearer' and len(token)<180 and (chave or not api):
            with self.cofre.abrir() as db:
                valida=self.cofre.obter(db,'chave' if chave else 'acesso',token)
        if not valida:
            if api:
                return await JSONResponse({'error':'invalid_token'},401,headers={'WWW-Authenticate':'Bearer'})(scope,receive,send)
            return await self.app(scope,receive,send)
        anterior=self.biblioteca.selecionar(valida['familia'])
        try:
            return await self.app(scope,receive,send)
        finally:
            self.biblioteca.restaurar(anterior)
