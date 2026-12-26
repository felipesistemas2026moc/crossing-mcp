"""Entrada e saída de mídia do MCP no editor via túnel privado."""
import os
from pathlib import Path
import re
import shutil
import tempfile
import uuid

WEB=Path(__file__).resolve().parent/'web'
ROOT=Path(os.environ['TRAVESSIA_MCP_HOME']).resolve()
TIPOS={'.jpg','.png','.webp','.jpeg','.mp4','.mkv','.mov','.webm','.wav','.mp3','.m4a',
       '.ogg','.flac','.opus','.aac','.zip','.srt'}


def pasta(chave):
    if chave not in ('midia','exportados','gerados'):
        raise FileNotFoundError()
    p=ROOT/chave
    if p.resolve()!=p:raise FileNotFoundError()
    p.mkdir(parents=True,exist_ok=True)
    return p


def atender(req,rota,arg):
    if req.command in ('GET','HEAD'):
        if rota in ('/central','/central.js','/central.css'):
            return req.file(WEB/('central.html' if rota=='/central' else rota[1:]))
        if rota=='/central/arquivos':
            itens=[]
            for grupo in ('exportados','midia','gerados'):
                for item in pasta(grupo).iterdir():
                    if item.suffix.lower() in TIPOS and not item.is_symlink() and item.is_file():
                        st=item.stat()
                        itens.append(dict(nome=item.name,grupo=grupo,tamanho=st.st_size,data=st.st_mtime))
            return req.respond(sorted(itens,key=lambda a:a['data'],reverse=True)[:500])
        nome=arg['nome']
        if not nome or nome!=Path(nome).name or any(ch in nome for ch in '/\\:\x00'):
            raise FileNotFoundError()
        arquivo=pasta(arg['grupo'])/nome
        if arquivo.suffix.lower() not in TIPOS or arquivo.resolve()!=arquivo:raise FileNotFoundError()
        return req.file(arquivo,arg.get('baixar')=='1' or arquivo.suffix.lower() not in ('.mp4','.wav'))
    if req.headers.get('X-Travessia')!='1' or rota!='/central/midia':
        return req.respond({'error':'Requisição inválida.'},403)
    nome=Path(arg['nome'])
    ext=nome.suffix.lower()
    restante=int(req.headers.get('Content-Length','0'))
    destino=pasta('midia')
    if ext not in TIPOS or not 0<restante<=2*1024**3:
        raise ValueError('Verifique o tipo de mídia e o limite de 2 GiB por arquivo.')
    if shutil.disk_usage(destino).free<restante*2+1024**3:
        raise ValueError('Espaço livre insuficiente.')
    base=re.sub(r'[^A-Za-z0-9_À-ÿ-]+','-',nome.stem).strip('-')[:80] or 'material'
    final=destino/(base+'-'+uuid.uuid4().hex[:12]+ext)
    with tempfile.TemporaryDirectory(prefix='travessia-upload-') as tmp:
        arquivo=Path(tmp)/'dados'
        with arquivo.open('xb') as out:
            while restante:
                bloco=req.rfile.read(min(restante,1024*1024))
                if not bloco:raise ValueError('Transferência interrompida.')
                out.write(bloco)
                restante-=len(bloco)
        # O material só fica visível quando estiver totalmente recebido.
        if arquivo.stat().st_dev==destino.stat().st_dev:
            os.link(arquivo,final)
        else:
            parcial=final.with_suffix('.part')
            try:
                shutil.copyfile(arquivo,parcial)
                os.link(parcial,final)
            finally:
                parcial.unlink(missing_ok=True)
    return req.respond(dict(fonte='midia/'+final.name))
