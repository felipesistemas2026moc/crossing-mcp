"""Converte estudos e arte já revisada em fichas imutáveis da conexão ativa.

Só usa poses efetivamente medidas. A dimensão de apoio é uma estimativa em
tela, não uma medição do contato físico. Não acessa vídeos nem treina pesos.
"""
from collections import Counter, defaultdict
from types import SimpleNamespace
import hashlib
import io
import json
import os
import re

import cv2 as cv
import numpy as np
from PIL import Image

import atlas
import captura
import curadoria
import esqueleto
import filme as f
import oficina
import pranchas
import referencias
import repertorio as r


_ERROS = (ValueError, OSError, KeyError, IndexError, TypeError, AttributeError,
          OverflowError, RuntimeError, cv.error, Image.DecompressionBombError)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _arquivos(nome, tamanho):
    pasta = f.HOME / nome
    if pasta.resolve() != pasta:
        raise ValueError('ACERVO_DIRETORIO: biblioteca redirecionada.')
    for p in sorted(pasta.glob('*.json')):
        if (re.fullmatch('[a-f0-9]{16}', p.stem) and p.resolve() == p and
                p.is_file() and 0 < p.stat().st_size <= tamanho):
            yield p


def vincular_registros(home, indice):
    """Atualize apenas a resposta de leitura dos modos estudos e trechos."""
    if (os.fspath(home) != os.fspath(f.HOME) or
            not (f.HOME / 'estudos').is_dir()):
        return {}
    pasta = f.HOME / 'repertorio'
    if pasta.resolve() != pasta:
        return {}
    validos = defaultdict(list)
    for p in _arquivos('repertorio', r._LIMITE):
        try:
            d = r._ler(p.stem)
            if d['tipo'] != 'movimento':
                continue
            info, _, _ = r._trecho(d['estudo'], d['trecho'])
            if not info['avisos'] and all(d[k] == valor for k, valor in info.items()):
                validos[d['estudo']].append(dict(trecho=d['trecho'], registro=p.stem))
        except _ERROS:
            continue
    fichas = {}
    for chave, valores in validos.items():
        valores.sort(key=lambda x: x['trecho'])
        fichas[chave] = dict(registro=valores[0]['registro'], registros=valores)
    for fonte in indice.get('fontes', []):
        for trecho in fonte.get('trechos', []):
            for e in trecho.get('estudos', []):
                if not e.get('alerta') and e['estudo'] in fichas:
                    for chave, valor in fichas[e['estudo']].items():
                        e.setdefault(chave, valor)
    return fichas


def _medir(seq, analise, fps, largura, altura):
    """COCO18. Usa a escala local do tronco em pixels para comparar distâncias."""
    n, atores = seq.shape[:2]
    if (atores not in (1, 2) or n < max(4, round(fps * .18)) or not np.isfinite(seq).all()
            or len(analise) != atores):
        raise ValueError('CURTO_OU_INVALIDO')
    vis = seq[:, :, :14, 2] > .1
    xy = seq[:, :, :14, :2] * (largura, altura)
    centro = (xy[:, :, 8] + xy[:, :, 11]) * .5
    tronco = np.linalg.norm(centro - xy[:, :, 1], axis=-1)
    if (tronco < 1).any() or not vis[:, :, [1, 8, 11]].all():
        raise ValueError('TRONCO_OCULTO')
    atores_qa = []
    for i, diagnostico in enumerate(analise):
        cobertura = float(vis[:, i].mean())
        completas = float(vis[:, i, [4, 7, 10, 13]].all(axis=1).mean())
        if cobertura < .90 or completas < .70:
            raise ValueError('COBERTURA_INSUFICIENTE')
        if diagnostico['intervalos_articulados'] < max(2, (n-1)*.25):
            raise ValueError('SEM_ARTICULACAO')
        escala = tronco[:, i]
        saltos = np.linalg.norm(np.diff(centro[:, i], axis=0), axis=1)
        if (saltos > 2.5 * np.maximum(escala[1:], escala[:-1])).any():
            raise ValueError('RASTRO_DESCONTINUO')
        apoios = {}
        for pe, outro, lado in ((10, 13, 'direito'), (13, 10, 'esquerdo')):
            # Requer os dois pés detectáveis, o candidato mais baixo e pouco
            # deslocamento por dois intervalos. Câmera móvel pode ocultar apoio.
            validos = (vis[:, i, pe] & vis[:, i, outro] &
                       (xy[:, i, pe, 1] >= xy[:, i, outro, 1] - .06 * escala))
            delta = np.linalg.norm(np.diff(xy[:, i, pe], axis=0), axis=1)
            fixo = validos[:-1] & validos[1:] & (delta*fps < escala[:-1]*.85)
            limites = np.flatnonzero(np.diff(np.r_[False, fixo, False])).reshape(-1, 2)
            apoios[lado] = [[int(a), int(b)] for a, b in limites if b-a >= 2]
        atores_qa.append(dict(ator=i+1, cobertura=round(cobertura, 3),
                              extremidades=round(completas, 3), apoios_provaveis=apoios))
    retorno = dict(atores=atores_qa)
    if atores == 2:
        # Identidades A/B não devem inverter espontaneamente num cruzamento.
        d = np.linalg.norm(np.diff(centro, axis=0), axis=2).sum(axis=1)
        cruzado = np.linalg.norm(centro[1:, ::-1] - centro[:-1], axis=2).sum(axis=1)
        if np.any(d > cruzado + .45 * tronco[:-1].mean(axis=1)):
            raise ValueError('CRUZAMENTO_AMBIGUO')
        extremidades = [4, 7, 10, 13]
        dist = np.linalg.norm(xy[:, 0, :, None] - xy[:, 1, None, :], axis=-1)
        validos = vis[:, 0, :, None] & vis[:, 1, None, :]
        extremas = np.isin(np.arange(14), extremidades)
        validos &= extremas[:, None] | extremas[None, :]
        dist = np.where(validos, dist, np.inf) / tronco.mean(axis=1)[:, None, None]
        t, a, b = np.unravel_index(dist.argmin(), dist.shape)
        retorno['aproximacao'] = dict(quadro=int(t), juntas=[int(a), int(b)],
                                       distancia_em_troncos=round(float(dist[t,a,b]), 3))
    return retorno


def _movimentos(conta, rejeitados, vistos, salvar):
    _, cadastro = referencias.cadastro(f.HOME, incluir_registros=False)
    for p in _arquivos('estudos', 1024**2):
        conta['estudos'] += 1
        try:
            # consultar_movimentos aplica também os pareceres de trechos sobrepostos.
            m = oficina.consultar_movimentos(p.stem)
            if m['estudo'] != p.stem or sum(t['quadros'] for t in m['trechos']) != m['quadros']:
                raise ValueError('Estudo inconsistente')
            conta['trechos'] += len(m['trechos'])
            if m['atores'] == 2:
                conta['trechos_de_dupla'] += len(m['trechos'])
            if m['janela'] or m.get('avisos') or cadastro.get(p.stem, {}).get('alerta'):
                rejeitados['close_ou_alerta'] += len(m['trechos'])
                continue
            if not m['guia'].startswith(('midia/', 'gerados/')):
                raise ValueError('Guia externa')
        except _ERROS:
            rejeitados['estudo_invalido'] += 1
            continue
        for k, parte in enumerate(m['trechos'], 1):
            if parte.get('uso') != 'corpo':
                rejeitados['referencia_visual'] += 1
                continue
            try:
                info, seq, analise = r._trecho(p.stem, k)
                if info['avisos'] or info['guia'] != m['guia']:
                    raise ValueError('Estudo alterado')
                # Desduplicar também importações repetidas com outro id de estudo.
                chave = (info['sha256'], info['inicio_quadro'], info['quadros'])
                if chave in vistos:
                    conta['movimentos_existentes'] += 1
                    continue
                arquivo = f.recurso(info['guia'], ('.json',))
                guia = json.loads(arquivo.read_bytes())
                qa = _medir(seq, analise, info['fps'], guia['largura'], guia['altura'])
                dupla = info['atores'] == 2
                tags = ['curadoria-auto', 'dupla' if dupla else 'solo']
                if all(any(a['apoios_provaveis'].values()) for a in qa['atores']):
                    tags.append('apoio-provavel')
                nome = ' '.join(info['acao'].split())[:55] or 'Movimento'
                dados = dict(info, tipo='movimento', nome=f'{nome} #{k}'[:60], etiquetas=tags,
                             analise_atores=analise, qualidade=qa)
                salvar('movimento', lambda: r._salvar(dados))
                vistos.add(chave)
                conta['duplas' if dupla else 'solos'] += 1
                conta['com_apoio_provavel'] += int('apoio-provavel' in tags)
            except _ERROS as erro:
                cod = str(erro).split(':', 1)[0]
                rejeitados[cod.lower() if re.fullmatch(r'[A-Z_]{4,40}', cod) else 'trecho_invalido'] += 1


def _agrupar(rejeitados):
    """Exige nome editorial e hash da mídia. Não deduz identidade por arquivo."""
    if not (f.HOME / 'direcao' / 'selecao.json').is_file():
        return {}
    selecao = curadoria.index()
    grupos = defaultdict(lambda: {'referencias': {}, 'atlas': []})
    fichas = {}
    for caminho, v in sorted(selecao.items()):
        try:
            nome, sep, pose = v['nome'].partition(' • ')
            if (not sep or not 1 <= len(nome) <= 60 or not pose or v['imagem'] != caminho
                    or not caminho.startswith('midia/')):
                continue
            ref = (v['categoria'] == 'referencia' and v['estado'] == 'referencia'
                   and v['grade'] == [1, 1] and nome in v.get('etiquetas', []))
            if not ref and not (v['categoria'] == 'ator' and v['estado'] == 'aprovado'):
                continue
            if _sha(f.recurso(caminho, f.FOTOS).read_bytes()) != v['sha256']:
                raise ValueError('Imagem alterada')
            if ref:
                vista = r.Vista(vista='referencia', pose=pose[:60], imagem=caminho, uso='referencia')
                r._imagem(caminho)
                grupos[nome]['referencias'].setdefault(v['sha256'], vista)
            else:
                fichas[caminho] = (nome, v)
        except _ERROS:
            rejeitados['imagem_invalida'] += 1
    for p in _arquivos('atlas', 256*1024):
        try:
            a = json.loads(p.read_bytes())
            if set(t.casefold() for t in a.get('etiquetas',[])) & {'nao_revisado','unreviewed','refazer','duplicado'}:
                continue
            if a['imagem'] not in fichas or a['categoria'] != 'ator':
                continue
            nome, v = fichas[a['imagem']]
            if 'selecionar' in a:
                approved = (a.get('grade_origem') == v['grade']
                            and a['margem'] == v['margem']
                            and any(a['nome'] == seq['nome'] and a['selecionar'] == seq['selecionar']
                                    for seq in v.get('sequencias', [])))
            else:
                approved = not v.get('sequencias') and a['grade'] == v['grade'] and a['nome'] == v['nome']
            if (a['original_sha256'] != v['sha256'] or not approved
                    or a['fundo'] != v['fundo']
                    or a['fundo'] == 'inteiro' or a['atlas'] != p.stem
                    or a['fonte'] != f'gerados/atlas-{p.stem}.png'):
                raise ValueError('Atlas divergente')
            grupos[nome]['atlas'].append(a)
        except _ERROS:
            rejeitados['atlas_invalido'] += 1
    return grupos


def _vista(im, modelo):
    """O mesmo COCO18 do elenco. Nenhuma junta preenchida manualmente."""
    alfa = im[:, :, 3:4].astype(np.float32) / 255
    rgb = np.uint8(alfa*im[:, :, :3] + (1-alfa)*202)
    caixa = cv.boundingRect(np.uint8(im[:, :, 3] > 82))
    x, y, dx, dy = caixa
    h, w = im.shape[:2]
    if min(x, y, w-dx-x, h-dy-y) < 1 or dy < 90 or dx < 32:
        raise ValueError('Figura pequena ou recortada')
    pontos = modelo.corpo(rgb, caixa)
    if not np.isfinite(pontos).all() or min(pontos[:14, 2]) < .17:
        raise ValueError('DWPose inconclusivo')
    juntas = pontos[:, :2]
    if (abs(juntas[4, 0]-juntas[7, 0])*w < .18*dy or
            abs(juntas[10, 0]-juntas[13, 0])*w < .10*dy or
            min(juntas[10, 1], juntas[13, 1])*h < y+.66*dy):
        raise ValueError('Membros sobrepostos ou pose incompatível')
    for u, v in juntas[:14]:
        i, j, raio = round(u*w), round(v*h), max(2, round(.05*h))
        if not np.any(im[max(0,j-raio):j+raio+1, max(0,i-raio):i+raio+1, 3] > 42):
            raise ValueError('Pivô fora da silhueta')
    buf = io.BytesIO()
    Image.fromarray(im).save(buf, format='PNG')
    raw = buf.getvalue()
    img = 'gerados/vista-' + _sha(raw)[:24] + '.png'
    v = r.Vista(vista='base', pose='neutra', imagem=img, uso='articular', juntas=juntas.tolist())
    # Pré-validação só em memória. O registro valida o Desenho e o PNG em disco.
    rig = esqueleto.Marionete(im, SimpleNamespace(juntas=v.juntas, guia=None))
    if rig.avisos or any(not np.any(parte[:, :, 3] > 90) for _, _, _, parte in rig.partes):
        raise ValueError('Segmentos insuficientes')
    return v, raw


def _selecionar(itens, modelo, rejeitados):
    for item in sorted(itens, key=lambda a: (a['fundo'] != 'alfa', a['atlas'])):
        try:
            a = atlas.consultar_atlas(atlas=item['atlas'])
            if a != item:
                raise ValueError('Metadados alterados')
            im = pranchas.carregar(a['fonte'])
            nx, ny = a['grade']
            h, w = im.shape[:2]
            if not (1 <= nx <= 16 and 1 <= ny <= 16 and nx*ny <= 64) or w % nx or h % ny:
                raise ValueError('Grade incompatível')
            dh, dw = h//ny, w//nx
        except _ERROS:
            rejeitados['atlas_invalido'] += 1
            continue
        for k in range(nx*ny):
            y, x = divmod(k, nx)
            celula = im[y*dh:(y+1)*dh, x*dw:(x+1)*dw]
            try:
                v, raw = _vista(celula, modelo)
                return v, raw, a['atlas'], k+1
            except _ERROS:
                rejeitados['celula_sem_rig_seguro'] += 1
    return None


def _registrar(nome, vistas, origem, base):
    if base:
        v, raw, _, _ = base
        final = f.pasta('gerados') / v.imagem.partition('/')[2]
        if final.is_symlink() or final.resolve() != final:
            raise ValueError('Destino inválido')
        if final.exists():
            if final.stat().st_size != len(raw) or final.read_bytes() != raw:
                raise ValueError('Imagem divergente')
        else:
            tmp = final.with_name(f.uid()+'.part')
            try:
                with tmp.open('xb') as arq:
                    arq.write(raw)
                os.replace(tmp, final)
            finally:
                tmp.unlink(missing_ok=True)
    return r.registrar_identidade(nome, vistas, origem=origem, etiquetas=['curadoria-auto'],
        descricao='Seleção privada. Base com pivôs estimados por DWPose quando disponível. '
                  'Revisar apoios e oclusões na prévia. Sem treino.')


def _identidades(conta, rejeitados, existentes, salvar):
    grupos = _agrupar(rejeitados)
    modelo = None
    disponivel = captura.diagnostico()['disponivel'] if grupos else False
    for nome, grupo in sorted(grupos.items()):
        try:
            refs, itens = grupo['referencias'], grupo['atlas']
            assinatura = _sha(json.dumps([nome, sorted(refs), [a['sha256'] for a in itens],
                                            bool(itens and disponivel)], ensure_ascii=False).encode())
            origem = 'curadoria-auto-v1/' + assinatura
            if origem in existentes:
                conta['identidades_existentes'] += 1
                continue
            if itens and disponivel and modelo is None:
                try:
                    modelo = captura._DWPose()
                except _ERROS + (ImportError,):
                    # Não cristalizar como definitiva uma falha temporária da sessão.
                    rejeitados['dwpose_indisponivel'] += 1
                    continue
            if itens and not disponivel:
                rejeitados['dwpose_indisponivel'] += 1
            base = _selecionar(itens, modelo, rejeitados) if modelo is not None else None
            vistas = []
            if base:
                origem += f'/atlas/{base[2]}/celula/{base[3]}'
                vistas.append(base[0])
            chaves = set()
            for v in refs.values():
                if len(vistas) == 16 or r._chave(v) in chaves:
                    rejeitados['vista_duplicada_ou_excedente'] += 1
                    continue
                chaves.add(r._chave(v))
                vistas.append(v)
            if vistas:
                salvar('identidade', lambda: _registrar(nome, vistas, origem, base))
                conta['articuladas' if base else 'so_referencia'] += 1
                conta['vistas_referencia'] += len(chaves)
            else:
                rejeitados['sem_vista_confiavel'] += 1
        except _ERROS:
            rejeitados['identidade_invalida'] += 1


def atualizar_acervo(validar_apenas: bool = True, limite: int = 128) -> dict:
    """Valide estudos corporais e vistas da biblioteca desta conexão. Para indexar,
    envie validar_apenas=false. Limite de novas fichas por chamada (1–256).
    Referências opacas servem apenas à direção. Não treina pesos nem altera originais."""
    if type(validar_apenas) is not bool or type(limite) is not int or not 1 <= limite <= 256:
        raise ValueError('ACERVO_PARAMETROS: use um booleano e um limite de 1 a 256.')
    conta, rejeitados = Counter(), Counter()
    vistos, existentes, registros = set(), set(), []
    for p in _arquivos('repertorio', r._LIMITE):
        try:
            d = r._ler(p.stem)
            if d['tipo'] == 'movimento':
                vistos.add((d['sha256'], d['inicio_quadro'], d['quadros']))
            else:
                existentes.add(d['origem'].split('/atlas/')[0])
        except _ERROS:
            rejeitados['registro_invalido'] += 1

    def salvar(tipo, registrar):
        if not validar_apenas and len(registros) < limite:
            registros.append(registrar()['registro'])
        conta[tipo] += 1

    _movimentos(conta, rejeitados, vistos, salvar)
    _identidades(conta, rejeitados, existentes, salvar)
    total = conta['movimento'] + conta['identidade']
    return dict(validar_apenas=validar_apenas, limite=limite, elegiveis=total,
                gravados=len(registros), registros=registros, excedentes=max(0, total-limite),
                resumo=dict(conta), impedimentos=dict(rejeitados),
                aviso='Dados privados. Apoios são estimativas e proximidade não comprova impacto. '
                      'Confira a prévia antes do uso. Nenhum peso foi treinado.')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gravar', action='store_true')
    parser.add_argument('--limite', type=int, default=128)
    args = parser.parse_args()
    print(json.dumps(atualizar_acervo(not args.gravar, args.limite), ensure_ascii=False))
