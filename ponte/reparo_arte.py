"""Immutable cel replacement and visual continuity triage in the selected private library."""
import hashlib
import io
import json
from typing import Annotated

import cv2 as cv
import numpy as np
from PIL import Image
from pydantic import Field

import atlas
import filme as f


Lado = Annotated[int, Field(ge=1, le=16, strict=True)]
Grade = tuple[Lado, Lado]
Celula = Annotated[int, Field(ge=1, le=256, strict=True)]
Margem = Annotated[int, Field(ge=0, le=64, strict=True)]
UV = tuple[f.Ponto, f.Ponto, f.Ponto, f.Ponto]
HASH = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]
INTEIRA = (0., 0., 1., 1.)


class Troca(f.Dados):
    celula: Celula = Field(description='Destino, começando em 1, em ordem de leitura.')
    imagem: f.Arquivo = Field(description='Desenho de reposição ou outra prancha da mesma biblioteca.')
    grade: Grade = (1, 1)
    origem: Celula = 1
    margem: Margem = 0
    ajustar: bool = Field(default=False, description='Permitir redimensionar sem recortar, com a mesma proporção.')


class Regiao(f.Dados):
    celula: Celula
    recorte: UV = Field(description='Região local [esquerda, topo, direita, base] entre 0 e 1.')


def _check(ok, reason):
    if not ok:
        raise ValueError('ARTE_' + reason)


def _load(name):
    _check(name.startswith(('midia/', 'gerados/')), 'FONTE: importe a imagem nesta biblioteca.')
    path = f.recurso(name, f.FOTOS)
    _check(path.stat().st_nlink == 1, 'FONTE: arquivo vinculado.')
    # Decode and hash the same snapshot, even if a file is replaced during the request.
    blob = path.read_bytes()
    _check(not (blob.startswith(b'\x89PNG') and blob[24:25] == b'\x10'),
           'BITS: converta a prancha de 16 bits para 8 bits por canal.')
    return atlas._source(io.BytesIO(blob)), hashlib.sha256(blob).hexdigest()


def _tile(sheet, grid, margin, index):
    h, w = sheet.shape[:2]
    cw, ch = atlas._dim(w, h, grid, margin, 1)
    cols, rows = grid
    _check(1 <= index <= cols * rows, f'CELULA: posição {index} fora de {cols}x{rows}.')
    # Match atlas.executar, including its rounding for non-divisible contact sheets.
    row, col = divmod(index - 1, cols)
    x = round(w * col / cols) + margin
    y = round(h * row / rows) + margin
    return sheet[y:y + ch, x:x + cw]


def _resize(cell, target, edit):
    h, w = cell.shape[:2]
    th, tw = target.shape[:2]
    if (h, w) == (th, tw):
        return cell
    _check(edit.ajustar and abs(w*th - h*tw) <= .01 * h*tw,
           f'TAMANHO: envie {tw}x{th} px para a célula {edit.celula}. '
           'Com ajustar=true, tolerância de 1% na proporção.')
    # Resize premultiplied alpha to prevent halos around antialiased ink.
    image = Image.fromarray(cell).convert('RGBa')
    return np.asarray(image.resize((tw, th), Image.Resampling.LANCZOS).convert('RGBA'))


def _write(canvas):
    out = f.pasta('gerados') / ('reparo-' + f.uid() + '.png')
    stream = out.open('xb')
    try:
        with stream:
            Image.fromarray(canvas).save(stream, format='PNG', compress_level=4)
        _check(out.stat().st_size <= 64*1024**2, 'TAMANHO: PNG acima de 64 MiB.')
        return dict(fonte=out.relative_to(f.HOME).as_posix(),
                    sha256=hashlib.sha256(out.read_bytes()).hexdigest())
    except BaseException:
        out.unlink(missing_ok=True)
        raise


def reparar_prancha(imagem: f.Arquivo, grade: Grade,
                    trocas: Annotated[list[Troca], Field(min_length=1, max_length=256)],
                    margem: Margem = 0, validar_apenas: bool = True,
                    sha256: HASH | None = None, revisao: HASH | None = None) -> dict:
    """Troque desenhos pontuais de uma prancha opaca ou com alfa. Grade [colunas,linhas], células desde 1.
    Exemplo de trocas [{"celula":6,"imagem":"midia/novo.png"}]. Use grade, origem e margem dentro
    da troca para extrair uma célula de outra folha. Valide e repita com revisao e validar_apenas=false.
    Salva outro PNG preservando margens, ordem e demais células. Não modifica projetos ou aprova a arte."""
    _check(1 <= len(trocas) <= min(256, grade[0]*grade[1]), 'LOTE: confira o número de células.')
    edits = sorted([Troca.model_validate(t) for t in trocas], key=lambda t: t.celula)
    _check(len({t.celula for t in edits}) == len(edits), 'REPETIDA: apenas uma troca por célula.')
    original, digest = _load(imagem)
    _check(sha256 is None or sha256 == digest, 'ALTERADA: confira a prancha de origem.')
    h, w = original.shape[:2]
    cw, ch = atlas._dim(w, h, grade, margem, 1)
    opaque = bool(np.min(original[:, :, 3]) == 255)
    canvas = original.copy()
    by_source = {}
    for edit in edits:
        by_source.setdefault(edit.imagem, []).append(edit)
    sources = {}
    changed = []
    pixels = 0
    for name, batch in by_source.items():
        sheet, sources[name] = (original, digest) if name == imagem else _load(name)
        pixels += sheet.shape[0]*sheet.shape[1]
        _check(pixels <= 80_000_000, 'LOTE: divida as reposições em blocos de até 80 MP.')
        for edit in batch:
            dst = _tile(canvas, grade, margem, edit.celula)
            src = _tile(sheet, edit.grade, edit.margem, edit.origem)
            new = _resize(src, dst, edit)
            alpha = new[:, :, 3]
            _check(np.count_nonzero(alpha > 50) >= 12, f'VAZIA: célula {edit.celula}.')
            _check(np.min(alpha) == 255 if opaque else (alpha < 20).mean() >= .012,
                   f'ALFA: a reposição da célula {edit.celula} precisa ser ' +
                   ('opaca.' if opaque else 'um recorte com transparência real.'))
            if not np.array_equal(dst, new):
                dst[:] = new
                changed.append(edit.celula)
        del sheet, src, new, alpha
    fingerprint = dict(imagem=imagem, original_sha256=digest, grade=grade, margem=margem,
                       fontes_sha256=sources, trocas=[e.model_dump() for e in edits])
    signature = hashlib.sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest()
    _check(revisao is None or revisao == signature, 'ALTERADA: valide as fontes e trocas novamente.')
    _check(changed, 'SEM_MUDANCA: as células já são idênticas.')
    direct = margem == 0 and w % grade[0] == 0 and h % grade[1] == 0
    result = dict(validar_apenas=validar_apenas, revisao=signature, original_sha256=digest,
                  grade=grade, margem=margem, tamanho_celula=[cw, ch], alteradas=sorted(changed),
                  fundo='inteiro' if opaque else 'alfa', requer_atlas=not direct)
    if validar_apenas:
        return dict(**result, uso='Repita os mesmos dados com revisao e validar_apenas=false.')
    _check(revisao == signature, 'REVISAO: informe a revisão recebida na validação.')
    result.update(_write(canvas))
    if direct:
        result['camada'] = dict(imagem=result['fonte'], sha256=result['sha256'], grade=grade)
        result['uso'] = ('Em criar_sequencia atualize imagem, sha256 e grade da camada. Mantenha poses e âncoras. '
                         'Use papel plano para arte opaca, ator ou efeito para transparência. Confira a prévia.')
    else:
        result['uso'] = ('Antes de criar_sequencia, use registrar_atlas com imagem=fonte, grade, margem e fundo '
                         'desta revisão. Use a saída do atlas para excluir margens e regularizar a divisão.')
    return result


def _features(tile, uv):
    h, w = tile.shape[:2]
    x0, y0, x1, y1 = uv
    _check(0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1, 'RECORTE: use [x0,y0,x1,y1] normalizado.')
    crop = tile[round(h*y0):round(h*y1), round(w*x0):round(w*x1)]
    _check(min(crop.shape[:2]) >= 8, 'RECORTE: a região deve ter pelo menos 8x8 px.')
    # Normalize each region independently. Ignore RGB stored underneath invisible pixels.
    small = np.array(Image.fromarray(crop).resize((96, 96), Image.Resampling.BILINEAR))
    mask = small[:, :, 3] > 48
    if mask.sum() < 12:
        return None
    small[~mask] = 0
    lab = cv.cvtColor(small[:, :, :3], cv.COLOR_RGB2LAB)
    hist = np.array([np.bincount(channel[mask] // 8, minlength=32) for channel in lab.transpose(2, 0, 1)])
    cdf = np.cumsum(hist / mask.sum(), axis=1)
    gray = cv.cvtColor(small, cv.COLOR_RGBA2GRAY)
    edges = cv.Canny(gray, 42, 108) > 0
    _, _, bw, bh = cv.boundingRect(np.uint8(mask))
    return dict(cdf=cdf, traces=float(edges[mask].mean()), height=bh/96, width=bw/96,
                coverage=float(mask.mean()), signature=hashlib.sha256(small.tobytes()).digest())


def inspecionar_continuidade_arte(imagem: f.Arquivo, grade: Grade, referencia: f.Arquivo | None = None,
                                 grade_referencia: Grade = (1, 1), celula_referencia: Celula = 1,
                                 margem: Margem = 0, margem_referencia: Margem = 0,
                                 recorte_referencia: UV = INTEIRA,
                                 regioes: Annotated[list[Regiao], Field(min_length=1, max_length=256)] | None = None) -> dict:
    """Compare cor, escala aparente da silhueta e densidade de traços com uma referência, sem aprovar identidade.
    Sem referencia, usa uma célula da própria grade. Em planos opacos marque a mesma parte do personagem
    em cada célula com regioes=[{"celula":1,"recorte":[x0,y0,x1,y1]}] e recorte_referencia, em UV de 0 a 1.
    Com regioes avalia só as células indicadas. Repita por personagem. A revisão visual decide o que corrigir."""
    sheet, digest = _load(imagem)
    _check(regioes is None or 1 <= len(regioes) <= 256, 'REGIOES: use de 1 a 256 regiões.')
    areas = [Regiao.model_validate(r) for r in (regioes or [])]
    crops = {area.celula: area.recorte for area in areas}
    _check(len(crops) == len(areas), 'REGIOES: escolha um recorte por célula.')
    if referencia is None:
        ref, ref_hash = sheet, digest
        grade_referencia, margem_referencia = grade, margem
        if recorte_referencia == INTEIRA:
            recorte_referencia = crops.get(celula_referencia, INTEIRA)
    else:
        ref, ref_hash = _load(referencia)
    base = _features(_tile(ref, grade_referencia, margem_referencia, celula_referencia), recorte_referencia)
    _check(base is not None, 'REFERENCIA: forneça um desenho visível.')
    history = {}
    report = []
    for index in sorted(crops) if crops else range(1, grade[0]*grade[1]+1):
        region = crops.get(index, INTEIRA)
        desc = _features(_tile(sheet, grade, margem, index), region)
        alerts = []
        row = dict(celula=index, recorte=region, alertas=alerts)
        if desc is None:
            alerts.append('sem_desenho_visivel')
        else:
            # Approximate independent-channel Earth Mover distances on binned Lab values.
            channel = np.abs(desc['cdf']-base['cdf']).sum(axis=1)/31
            color = float(np.linalg.norm(channel[1:]))
            ink = abs(desc['traces']-base['traces'])
            row.update(distancia_cor=round(color, 4), diferenca_luz=round(float(channel[0]), 4),
                       diferenca_tracos=round(ink, 4), ocupacao=round(desc['coverage'], 4))
            if color > .105:
                alerts.append('paleta')
            if channel[0] > .20:
                alerts.append('luz')
            if ink > .09:
                alerts.append('tracos')
            if min(base['coverage'], desc['coverage']) < .98:
                scale = desc['height']/base['height']
                row['altura_relativa'] = round(scale, 3)
                if not .72 <= scale <= 1.38:
                    alerts.append('escala_ou_pose')
            similar = history.setdefault(desc['signature'], index)
            if similar != index:
                row['miniatura_igual_a'] = similar
                alerts.append('repeticao_possivel')
        report.append(row)
    return dict(imagem=imagem, sha256=digest, grade=grade, referencia=referencia or imagem,
                referencia_sha256=ref_hash, celula_referencia=celula_referencia,
                recorte_referencia=recorte_referencia, celulas=report,
                revisar=[item['celula'] for item in report if item['alertas']],
                nota='Triagem visual, sem reconhecimento de rosto ou identidade. Luz, pose, fundo e pausas '
                     'intencionais podem gerar alertas. Compare os desenhos antes de usar reparar_prancha.')
