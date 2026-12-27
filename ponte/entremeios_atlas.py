"""Selective private neural inbetweens. Preserve the frame clock and every original cel."""
import hashlib
import json
from typing import Annotated, Literal

import cv2 as cv
import numpy as np
from PIL import Image
from pydantic import Field

import atlas
import entremeios as e
import filme as f
from reparo_arte import Grade, Margem, HASH, _load, _tile


Index = Annotated[int, Field(ge=1, le=256, strict=True)]
Indices = Annotated[list[Index], Field(max_length=256)]
Hold = Annotated[int, Field(ge=1, le=600, strict=True)]


def _check(ok, msg):
    if not ok:
        raise ValueError('ENTREMEIO_ATLAS_' + msg)


def _positions(values, end):
    _check(len(values) <= end and all(type(i) is int and 1 <= i <= end for i in values)
           and len(set(values)) == len(values), f'INDICES: use posições únicas entre 1 e {end}.')
    return set(values)


def _layout(n, w, h):
    # Minimize unused slots first, then minimize the larger canvas dimension.
    options = []
    for cols in range(1, 17):
        rows = (n+cols-1)//cols
        side = max(cols*w, rows*h)
        if rows <= 16 and side <= 8192 and cols*rows*w*h <= 20_000_000:
            options.append((cols*rows-n, side, cols, rows))
    _check(options, 'TAMANHO: reduza a prancha ou os pares. Saída até 20 MP, 16×16 e 8192 px por lado.')
    return min(options)[2:]


def _timeline(holds, pairs):
    frames = []
    start = 0
    for cell, length in enumerate(holds, 1):
        kept = (length+1)//2 if cell in pairs else length
        frames.append(dict(celula=len(frames)+1, original=cell, inicio=start, quadros=kept))
        if kept < length:
            frames.append(dict(celula=len(frames)+1, par=cell, fracao=kept/length,
                               inicio=start+kept, quadros=length-kept))
        start += length
    return frames


def _write(image):
    path = f.pasta('gerados')/('entremeios-atlas-'+f.uid()+'.png')
    stream = path.open('xb')
    try:
        with stream:
            Image.fromarray(image).save(stream, format='PNG', compress_level=3)
        _check(path.stat().st_size <= 64*1024**2, 'TAMANHO: divida o PNG em pranchas menores.')
        return path.relative_to(f.HOME).as_posix(), hashlib.sha256(path.read_bytes()).hexdigest()
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def interpolar_prancha(imagem: f.Arquivo, grade: Grade, modelo: f.Id, pares: Indices,
                       exposicoes: Annotated[list[Hold], Field(max_length=256)] | None = None,
                       fps: Literal[24,25,30,50,60] = 24, proteger: Indices | None = None,
                       impactos: Indices | None = None, margem: Margem = 0,
                       validar_apenas: bool = True, revisao: HASH | None = None,
                       perfil: Literal['classico','traco'] = 'classico') -> dict:
    """Use a rede privada de consultar_entremeios em desenhos opacos consecutivos [colunas,linhas].
    pares=[2] insere um desenho entre 2 e 3, dividindo a exposição de 2 sem alterar a duração.
    exposicoes traz quadros por célula (padrão 2). Marque os pares de corte e pausa em proteger
    e os números dos desenhos de impacto em impactos. Estes bloqueiam ambos os pares adjacentes.
    traco estima em dois sentidos com correção de contorno limitada. Compare em diagnosticar_entremeios.
    Valide antes e repita com revisao e validar_apenas=false. Use planos=[plano] e fps em criar_sequencia."""
    _check(perfil in ('classico','traco'), 'PERFIL: use classico ou traco.')
    cols, rows = grade
    count = cols*rows
    _check(1 <= cols <= 16 and 1 <= rows <= 16 and count >= 2 and pares,
           'GRADE: informe ao menos dois desenhos e um par.')
    selected = _positions(pares, count-1)
    cuts = _positions(proteger or [], count-1)
    hits = _positions(impactos or [], count)
    blocked = selected & (cuts | hits | {i-1 for i in hits})
    _check(not blocked, f'PROTEGIDO: remova os pares {sorted(blocked)} da seleção.')
    holds = [2]*count if exposicoes is None else exposicoes
    _check(len(holds) == count and all(type(i) is int and 1 <= i <= 600 for i in holds)
           and fps in (24,25,30,50,60) and .1 <= sum(holds)/fps <= 180,
           'EXPOSICAO: 1–600 quadros por célula, duração de 0,1 a 180 s e fps compatível com criar_sequencia.')
    _check(all(holds[i-1] >= 2 for i in selected), 'EXPOSICAO: cada par selecionado exige ao menos dois quadros na origem.')
    sheet, digest = _load(imagem)
    h, w = sheet.shape[:2]
    cw, ch = atlas._dim(w, h, grade, margem, 1)
    _check(np.min(sheet[:, :, 3]) == 255, 'ALFA: use uma prancha opaca já composta.')
    _check(min(cw,ch) >= 48 and max(cw,ch) <= 5*min(cw,ch) and cw*ch <= 2_100_000,
           'MEMORIA: células úteis de no mínimo 48 px, até 2,1 MP e proporção máxima 5:1.')
    timeline = _timeline(holds, selected)
    nx, ny = _layout(len(timeline), cw, ch)
    path = f.registro(modelo, 'entremeios')
    _check(path.is_file() and path.stat().st_nlink == 1, 'MODELO: rede privada ausente nesta conexão.')
    net = e.Rede(modelo)
    weights = hashlib.sha256(b''.join(a.tobytes() for a in net.ws)).hexdigest()
    config = dict(imagem=imagem, grade=grade, margem=margem, original_sha256=digest, modelo=modelo,
                  pesos_sha256=weights, versao=e.VERSION, pares=sorted(selected), exposicoes=holds,
                  fps=fps, proteger=sorted(cuts), impactos=sorted(hits))
    if perfil!='classico':
        config['perfil']=perfil
    signature = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    _check(revisao == signature or (validar_apenas and revisao is None),
           'REVISAO: valide e informe a revisão das mesmas fontes, modelo e parâmetros.')
    target = None if validar_apenas else np.zeros((ny*ch, nx*cw, 3), np.uint8)
    evidence = []
    for entry in timeline:
        dest = entry['celula']
        if 'original' in entry:
            if validar_apenas:
                continue
            image = _tile(sheet, grade, margem, entry['original'])[:, :, :3]
        else:
            i = entry['par']
            a, b = [cv.cvtColor(_tile(sheet, grade, margem, j), cv.COLOR_RGBA2BGR) for j in (i,i+1)]
            stats = dict(par=i)
            flow, state = e.motion(a, b, stats)
            _check(flow is not None and state == 'fluxo', f'PAR: {i}→{i+1} apresenta {state}. Retire o par ou forneça outra pose.')
            _check(abs(stats['luz']) < 30, f'FLASH: par {i} com mudança brusca de luz. Proteja a transição.')
            evidence.append(stats)
            if validar_apenas:
                del flow
                continue
            middle = net.quadro(a, b, flow, entry['fracao'],perfil)
            _check(not np.array_equal(middle,a) and not np.array_equal(middle,b),
                   f'REPETICAO: a rede repetiu uma extremidade no par {i}. Forneça outro desenho.')
            image = cv.cvtColor(middle, cv.COLOR_BGR2RGB)
            del flow, middle
        row, col = divmod(dest-1, nx)
        target[row*ch:(row+1)*ch, col*cw:(col+1)*cw] = image
    result = dict(validar_apenas=validar_apenas, motor='treinado', modelo=modelo, perfil=perfil,
                  passagens_rede=len(selected)*(2 if perfil=='traco' else 1),pesos_sha256=weights,
                  original_sha256=digest, revisao=signature, grade=[nx,ny], tamanho_celula=[cw,ch],
                  celulas_uteis=len(timeline), vazias_no_fim=nx*ny-len(timeline), fps=fps,
                  quadros=sum(holds), duracao=sum(holds)/fps, inferencias=len(selected), mapa=timeline,
                  diagnostico=evidence, substituicoes=[], limites=e.LIMITS,
                  protecao='Cortes, pausas e impactos intencionais devem ser declarados. Confira cada transição em prévia.')
    if validar_apenas:
        return dict(**result, uso='Repita com a revisão recebida e validar_apenas=false. Nenhuma imagem salva.')
    filename, sha = _write(target)
    poses = [dict(celula=m['celula'], segundo=m['inicio']/fps, altura=1, curva='segurar') for m in timeline]
    layer = dict(nome='entremeios', papel='plano', imagem=filename, grade=[nx,ny], sha256=sha, poses=poses)
    shot = dict(tipo='anime', duracao=result['duracao'], camadas=[layer])
    return dict(**result, fonte=filename, sha256=sha, camada=layer, plano=shot,
                uso='Em criar_sequencia use planos=[plano] com o mesmo fps. Para substituir em projeto existente '
                    'mantenha efeitos, áudio e câmera e remapeie âncoras com mapa. inicio começa em zero.')
