"""Exporta um rig 3D editável. O Blender nunca abre arquivos de cena do cliente."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np

import bloqueio
import captura3d
import elenco3d
import figurino3d
import filme
import objetiva3d


def _impactos(eventos):
    # Imported capture files may include arbitrary annotations. Only structured
    # numeric collision evidence crosses the Blender process boundary.
    result=[]
    for e in eventos:
        p=e.get('ponto')
        if (e.get('contato') is not True or not isinstance(p,(list,tuple)) or len(p)!=3
                or not all(captura3d._numero(x,-1000,1000) for x in p)):
            continue
        hit=dict(segundo=e['segundo'],ator=e['ator'],ponto=list(p),contato=True)
        for k,default in [('intensidade',1.),('impulso',0.)]:
            hit[k]=e[k] if captura3d._numero(e.get(k),0,1000) else default
        result.append(hit)
    return result


def _preparar(dados,expressoes,vento,raiz,progress,cancel,op=None):
    op=op or {}
    n = len(dados['quadros'])
    fps = dados['fps']
    quantidade = len(dados['quadros'][0])
    show=elenco3d.Espetaculo(dados,op.get('elenco'),op.get('tecnicas'))
    eventos=sorted(dados['eventos']+show.eventos,key=lambda e:e['segundo'])
    modelos = [figurino3d.Actor(i,perfil) for i,perfil in enumerate(show.perfis)]
    fixos = []
    doc = dict(fps=fps,quadros=n,atores=quantidade,objetos=[],
               ambiente=op.get('ambiente','estudio'),semente=op.get('semente',42),
               motor_blender=op.get('motor_blender','eevee'),vento=vento,camera_frames=[],
               impactos=_impactos(eventos),tecnicas=show.cues,
               eventos=[dict(segundo=e['segundo'],ator=e['ator']) for e in eventos])
    minimo,maximo = np.full(3,np.inf),np.full(3,-np.inf)
    with ExitStack() as pilha:
        arquivos = [pilha.enter_context((raiz/f'malha-{i}.bin').open('xb')) for i in range(quantidade)]
        poses = pilha.enter_context((raiz/'poses.jsonl').open('x',encoding='utf-8'))
        for k,quadro in enumerate(dados['quadros']):
            amostra = []
            atores=show.pose([{j:np.asarray(v,float) for j,v in p.items()} for p in quadro], k/fps)
            if op.get('camera'):
                cam=objetiva3d.camera(1920,1080,k/fps,atores,op['camera'])
                doc['camera_frames'].append(dict(eye=cam.eye.tolist(),basis=cam.basis.tolist(),
                                                 lente=float(cam.focal*36/1920)))
            for i,pose in enumerate(atores):
                bloqueio._parar(cancel)
                vertices,triangulos,cores = modelos[i].mesh(pose,k/fps,1/fps,eventos,expressoes,vento)
                if vertices.ndim!=2 or vertices.shape[1]!=3 or not np.isfinite(vertices).all():
                    raise ValueError('Malha com vértices inválidos.')
                if not k:
                    if triangulos.ndim!=2 or triangulos.shape[1]!=3 or len(triangulos)!=len(cores):
                        raise ValueError('Topologia de figurino inválida.')
                    if triangulos.min()<0 or triangulos.max()>=len(vertices):
                        raise ValueError('Índice de vértice inválido.')
                    np.save(raiz/f'faces-{i}.npy',np.asarray(triangulos,'<i4'),allow_pickle=False)
                    np.save(raiz/f'cores-{i}.npy',np.asarray(cores,'<u4'),allow_pickle=False)
                    fixos.append((len(vertices),triangulos.copy(),cores.copy()))
                    doc['objetos'].append(dict(vertices=len(vertices),faces=len(triangulos)))
                    if len(fixos)==quantidade:
                        necessario = sum(v for v,_,_ in fixos)*n*12
                        if shutil.disk_usage(raiz).free<necessario*2+32*1024**2:
                            raise OSError('Espaço temporário insuficiente para a geometria e o arquivo Blender.')
                else:
                    contagem,faces,paleta = fixos[i]
                    if contagem!=len(vertices) or not np.array_equal(faces,triangulos):
                        raise ValueError('A ordem dos vértices ou das faces do figurino mudou.')
                    if not np.array_equal(paleta,cores):
                        raise ValueError('A paleta por face mudou ao longo do figurino.')
                # Rotação de +90° em X, preservando a orientação das faces.
                v = np.ascontiguousarray(vertices[:,[0,2,1]],dtype='<f4')
                v[:,1] *= -1
                minimo = np.minimum(minimo,v.min(axis=0))
                maximo = np.maximum(maximo,v.max(axis=0))
                arquivos[i].write(v.tobytes())
                e = figurino3d.expression(k/fps,i,eventos,expressoes,show.perfis[i])
                amostra.append(dict(pose={j:pose[j].tolist() for j in captura3d.JUNTAS},expressao=e))
            poses.write(json.dumps(amostra,allow_nan=False,separators=(',',':'))+'\n')
            if k%max(1,n//100)==0 or k+1==n:
                progress(.02+.53*(k+1)/n,f'Calculando figurino e atuação {k+1}/{n}')
    doc.update(minimo=minimo.tolist(),maximo=maximo.tolist())
    (raiz/'rig.json').write_text(json.dumps(doc,allow_nan=False),encoding='utf-8')
    return doc


def _blender(exe,raiz,cancel):
    script = Path(__file__).resolve().with_name('blender_rig.py')
    if not script.is_file() or script.is_symlink():
        raise ValueError('Script de exportação do rig indisponível.')
    cmd = [str(exe),'--background','--factory-startup','--disable-autoexec',
           '--python-exit-code','7','--python',str(script),'--',str(raiz)]
    env = {k:v for k,v in os.environ.items() if not k.startswith(('BLENDER_','PYTHON'))}
    env.update(BLENDER_USER_CONFIG=str(raiz/'config'),BLENDER_USER_SCRIPTS=str(raiz/'scripts'),
               TMPDIR=str(raiz),TEMP=str(raiz),TMP=str(raiz),PYTHONDONTWRITEBYTECODE='1')
    log = raiz/'blender.log'
    with log.open('wb') as saida,ExitStack() as stack:
        proc = subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=saida,stderr=saida,
                                cwd=raiz,creationflags=bloqueio.FLAGS,env=env)
        stack.callback(bloqueio._fechar,proc)
        codigo = bloqueio._aguardar(proc,cancel,3600)
    produto = raiz/'rig.blend'
    if codigo or not produto.is_file() or produto.is_symlink() or produto.stat().st_size<1024:
        with log.open('rb') as entrada:
            entrada.seek(max(0,log.stat().st_size-4096))
            linhas = entrada.read().decode('utf8','replace').splitlines()
        causa = next((s for s in reversed(linhas) if 'Error:' in s),'')
        raise ValueError(f'Falha do Blender ao gerar rig (código {codigo}). {causa[:240]}'.strip())
    with produto.open('rb') as fp:
        if fp.read(7)!=b'BLENDER':
            raise ValueError('O resultado não contém o cabeçalho Blender esperado.')
    return produto


def executar(dados,expressoes,vento,progress=lambda v,m:None,cancel=lambda:False,op=None)->dict:
    """Gera uma cena independente com poses, controles IK opcionais e figurino animado."""
    bloqueio._parar(cancel)
    exe = bloqueio._blender()
    if not exe:
        raise ValueError('Configure CROSSING_BLENDER com o caminho absoluto do Blender do operador.')
    if not captura3d._numero(vento,-100,100):
        raise ValueError('Vento inválido.')
    dados = captura3d.validar(dados)
    controles = [e.model_dump(exclude_none=True) if hasattr(e,'model_dump') else e for e in (expressoes or [])]
    if len(controles)>1024 or any(not isinstance(e,dict) or type(e.get('ator')) is not int or
            e['ator'] not in (0,1) or not captura3d._numero(e.get('segundo'),0,120) or
            any(not captura3d._numero(x,-100,100) for x in e.values() if x is not None) for e in controles):
        raise ValueError('Expressões devem ser chaves numéricas com ator e segundo.')
    controles.sort(key=lambda e:e['segundo'])
    with tempfile.TemporaryDirectory(prefix='Crossing-rig-') as d:
        raiz = Path(d)
        meta = _preparar(dados,controles,vento,raiz,progress,cancel,op)
        bloqueio._parar(cancel)
        progress(.58,'Gerando ossos, curvas de pose e malha editável no Blender')
        produto = _blender(exe,raiz,cancel)
        progress(.97,'Salvando cena independente')
        tamanho = produto.stat().st_size
        r = bloqueio._publicar({'blend':produto},cancel)
    return dict(**r,bytes=tamanho,fps=meta['fps'],quadros=meta['quadros'],atores=meta['atores'],
                malhas=meta['objetos'],duracao=round(meta['quadros']/meta['fps'],6),
                ambiente=meta['ambiente'],motor_blender=meta['motor_blender'],
                camera_quadros=len(meta['camera_frames']),impactos=meta['impactos'],tecnicas=meta['tecnicas'],
                controles='FK animada por quadro, IK opcional de braços e pernas, correções de malha por shape keys.')
