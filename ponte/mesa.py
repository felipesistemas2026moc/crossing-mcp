"""Local editor CLI. Use a trusted explicit TRAVESSIA_MCP_HOME. No public endpoint."""
from pathlib import Path
import hashlib
import io
import json
import os
import re
import sys
import struct
from PIL import Image

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
import filme as f
import curadoria as desk


def emit(manifest,stream):
    # The publication stream contains only bytes matching the signed-off local list.
    current=desk.index()
    for item in manifest:
        row=current.get(item['imagem'],{})
        if item['estado']!='aprovado':continue
        if row.get('estado')!='aprovado' or row['sha256']!=item['sha256']:
            raise ValueError('Missing approval or changed selection.')
        source=f.recurso(item['imagem'],f.FOTOS)
        if source.stat().st_nlink!=1 or source.parent!=f.pasta('midia'):
            raise ValueError('Expected a single original.')
        data=source.read_bytes()
        if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('Changed source.')
        stream.write(struct.pack('>I',len(data)))
        stream.write(data)


def receive(manifest,stream):
    items=[]
    base=f.pasta('midia')
    created=[]
    try:
        for item in manifest:
            if item['estado']!='aprovado':continue
            size,=struct.unpack('>I',stream.read(4))
            if not 0<size<=64*1024**2:raise ValueError('Invalid media size.')
            data=stream.read(size)
            sha=hashlib.sha256(data).hexdigest()
            if len(data)!=size or item['sha256']!=sha:raise ValueError('Incomplete or different media.')
            with Image.open(io.BytesIO(data),formats=['PNG','WEBP','JPEG']) as pic:
                ext={'PNG':'png','WEBP':'webp','JPEG':'jpg'}[pic.format]
                if pic.width*pic.height>20000000 or max(pic.size)>8192 or getattr(pic,'n_frames',1)!=1:
                    raise ValueError('Invalid dimensions.')
                pic.verify()
            path=base/('arte-'+sha[:24]+'.'+ext)
            if path.resolve()!=path:raise ValueError('Redirected destination.')
            if not path.exists():
                with path.open('xb') as out:
                    created.append(path)
                    out.write(data)
            if desk.digest(path)!=sha:raise ValueError('Destination conflict.')
            items.append(dict({k:v for k,v in item.items() if k in
                 ('nome','sha256','estado','categoria','fundo','grade','margem','etiquetas','parecer','origem','licenca')},
                 imagem='midia/'+path.name))
        if stream.read(1):raise ValueError('Unexpected data.')
        desk.publicar(items)
    except BaseException:
        for path in created:path.unlink(missing_ok=True)
        raise
    return dict(publicadas=len(items),novas=len(created))


def main():
    os.umask(0o077)
    if not os.environ.get('TRAVESSIA_MCP_HOME') or len(sys.argv)!=3 or not f.HOME.is_dir():
        raise SystemExit('Set TRAVESSIA_MCP_HOME and run mesa.py review|send|receive manifest.json')
    cmd=sys.argv[1]
    doc=json.loads(Path(sys.argv[2]).read_bytes())
    if cmd=='review':print(desk.publicar(doc['itens'],doc.get('pauta')))
    elif cmd=='send':emit(doc['itens'],sys.stdout.buffer)
    elif cmd=='receive':print(receive(doc['itens'],sys.stdin.buffer))
    else:raise ValueError('Invalid command.')


if __name__=='__main__':main()
