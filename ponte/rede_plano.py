"""Private movement prior for the 2D director. No frame generation.

The operator runs this offline against an authorised library. The targets
measure dominant flow (a camera proxy) and residual motion (which can also
include cloth and effects). An inference request never opens training data.
"""
import hashlib
import json
from functools import lru_cache
from pathlib import Path
import re
import unicodedata

import numpy as np


ARQUIVO = 'rede-plano-v1.json'
_FASES = {
    'preparo': 'preparacao preparo guarda carga acumulo antecipacao selo selos invocacao gesto pose ameaca',
    'detalhe': 'olho olhar detalhe rosto expressao venda sharingan perfil mao maos objeto arma alvo',
    'reacao': 'reacao resposta observador observacao contracampo revelacao',
    'pausa': 'pausa dialogo suspense desfecho memoria explicacao',
    'corrida': 'corrida passada deslocamento avanco investida movimento perseguicao impulso arrancada salto aproximacao velocidade voo aceleracao',
    'ataque': 'ataque golpe lamina soco giro chute acao acrobacia contragolpe virada lancamento',
    'impacto': 'impacto choque colisao contato troca cruzamento',
    'esquiva': 'esquiva desvio recuo',
    'defesa': 'defesa bloqueio protecao',
    'recuperacao': 'recuperacao queda apoio aterrissagem retorno',
    'poder': 'efeito poder tecnica fogo raio onda energia explosao eletricidade dispersao luz clarao destruicao',
    'cenario': 'camera ambiente escala multidao espaco distancia',
}
_MAPA = {tag: i for i, palavras in enumerate(_FASES.values(), 1) for tag in palavras.split()}
_TAM = len(_FASES) + 2  # start/end and unknown are separate
_DIM = (_TAM*3, 10, 2)
_FOLDS = 6
_SEED = 7183


def _id(phase):
    words = re.findall('[a-z]+', unicodedata.normalize('NFKD', phase.casefold()).encode('ascii','ignore').decode())
    return _MAPA.get(''.join(words), _MAPA.get(words[0], _TAM-1)) if words else 0


def _x(fase, anterior='', seguinte=''):
    # The current director already knows the next beat at planning time.
    x = np.zeros(_DIM[0])
    x[_id(fase)] = 1
    x[_TAM+_id(anterior)] = .25
    x[2*_TAM+_id(seguinte)] = .25
    return x


def _alvos(rows, fps, size):
    # Ignore the first delta (belongs to the previous shot), likely edits,
    # and frames with too few matches. Never read unavailable flow as a still.
    rows = rows[1:]
    mask = ((rows[:, 2] == 0) & (rows[:, 6] >= 10) & (rows[:, 5] >= 0)
            & np.isfinite(rows).all(axis=1))
    flow = rows[mask]
    if len(flow) < max(5, .20*len(rows)):
        return None
    speed = np.column_stack((np.hypot(flow[:, 3], flow[:, 4]), flow[:, 5]))
    # Fractions of the long edge per second. Robust to individual outliers.
    active = np.quantile(speed, .70, axis=0)*fps/size
    scales = np.array([.8, 1.8])
    return np.log1p(30*np.minimum(active, scales))/np.log1p(30*scales), len(flow)


def _samples(home):
    import referencias
    entries = referencias._ler(home, 'fontes-v1.json').get('fontes', [])
    inputs, targets, groups = [], [], []
    total = valid = 0
    seen = set()
    for entry in entries:
        sha = entry.get('sha256', '')
        if not re.fullmatch('[a-f0-9]{64}', sha) or sha in seen or not entry.get('trechos'):
            continue
        seen.add(sha)
        doc = referencias._ler(home, 'ritmo-'+sha+'.json')
        if doc.get('sha') != sha:
            raise ValueError('Métricas de ritmo ausentes ou de outra fonte.')
        data = np.asarray(doc['dados'], float)
        fps = float(entry['fps'])
        size = max(float(doc['largura']), float(doc['altura']))
        if data.ndim != 2 or data.shape[1] != 7 or not 0 < fps <= 240 or not 16 <= size <= 8192:
            raise ValueError('Medidas de referência inválidas.')
        sections = sorted(entry['trechos'], key=lambda e: e['quadros'][0])
        tags = ['']+[t['fase'] for t in sections]+['']
        last = 0
        for j, section in enumerate(sections, 1):
            start, end = section['quadros']
            if not last <= start < end <= len(data):
                raise ValueError('Trechos fora da ordem ou sobrepostos.')
            last = end
            total += 1
            y = _alvos(data[start:end], fps, size)
            if y is None:
                continue
            valid += y[1]
            inputs.append(_x(tags[j], tags[j-1], tags[j+1]))
            targets.append(y[0])
            groups.append(sha)
    return np.asarray(inputs), np.asarray(targets), np.asarray(groups), total, valid


def _predict(x, weights):
    w, b, v, c = weights
    return np.clip(np.tanh(x@w+b)@v+c, 0., 1.)


def _fit(x, y):
    rng = np.random.default_rng(_SEED)
    d, h, m = _DIM
    w = rng.normal(0., .15, (d, h))
    b = np.zeros(h)
    v = rng.normal(0., .12, (h, m))
    c = y.mean(axis=0)
    # Fixed full-batch optimiser and L2. No early stopping on held-out films.
    for _ in range(240):
        z = np.tanh(x@w+b)
        delta = (z@v+c-y)/len(x)
        back = (delta@v.T)*(1-z*z)
        w -= .7*(x.T@back+.004*w)
        v -= .7*(z.T@delta+.004*v)
        c -= .7*delta.sum(axis=0)
        b -= .7*back.sum(axis=0)
    return w, b, v, c


def _validate(x, y, groups):
    # Keep all sections derived from the same source hash in a single fold.
    ids = np.unique(groups)
    if len(ids) < 12 or len(y) < 120:
        raise ValueError('Poucas fontes independentes para testar a direção.')
    split = np.array_split(np.random.default_rng(_SEED).permutation(ids), _FOLDS)
    pred = np.zeros_like(y)
    constant = np.zeros_like(y)
    for held in split:
        test = np.isin(groups, held)
        constant[test] = y[~test].mean(axis=0)
        pred[test] = _predict(x[test], _fit(x[~test], y[~test]))
    def loss(z):
        return np.mean((z-y)**2, axis=0).round(8).tolist()
    return dict(fontes=len(ids), trechos=len(y), grupos=_FOLDS, mse_media=loss(constant),
                mse_rede=loss(pred))


def _approved(stats):
    return (stats['fontes'] >= 12 and stats['trechos'] >= 120 and stats['grupos'] == _FOLDS
            and len(stats['mse_media']) == len(stats['mse_rede']) == 2
            and all(0 <= a < b <= 1 for a, b in zip(stats['mse_rede'], stats['mse_media'])))


def _digest(doc):
    return hashlib.sha256(json.dumps(doc, sort_keys=True, allow_nan=False).encode()).hexdigest()


def treinar(home):
    x, y, groups, total, valid = _samples(Path(home).resolve(strict=True))
    stats = _validate(x, y, groups)
    stats.update(analisados=total, medidas=valid)
    if not _approved(stats):
        return stats, None
    doc = dict(versao=1, validacao=stats, pesos=[a.tolist() for a in _fit(x,y)])
    doc['id'] = _digest(doc)
    return stats, doc


@lru_cache(maxsize=8)
def _carregar(path, inode, mtime, size):
    if size > 65536:
        return None
    obj = json.loads(path.read_bytes())
    key = obj.pop('id')
    if obj['versao'] != 1 or _digest(obj) != key or not _approved(obj['validacao']):
        return None
    weights = tuple(np.asarray(a, float) for a in obj['pesos'])
    d, h, m = _DIM
    if tuple(a.shape for a in weights) != ((d,h), (h,), (h,m), (m,)):
        return None
    if not all(np.isfinite(a).all() and np.max(np.abs(a)) < 100 for a in weights):
        return None
    return key[:16], weights


def sugerir(home, fase, anterior='', seguinte=''):
    """Choose tracking and motion intensities in [0,1]. Optional per account."""
    path = Path(home)/'direcao'/ARQUIVO
    try:
        if not path.is_file() or path.resolve() != path:
            return None
        st = path.stat()
        model = _carregar(path, st.st_ino, st.st_mtime_ns, st.st_size)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        return None
    if not model:
        return None
    key, weights = model
    cam, motion = _predict(_x(fase, anterior, seguinte), weights)
    return dict(camera=round(float(cam),5), movimento=round(float(motion),5), modelo=key)


if __name__ == '__main__':
    import argparse
    import os
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    cli = argparse.ArgumentParser(description='Valide e grave um novo candidato privado, sem ativação automática.')
    cli.add_argument('biblioteca', type=Path)
    cli.add_argument('candidato', type=Path)
    args = cli.parse_args()
    metrics, candidate = treinar(args.biblioteca)
    print(json.dumps(metrics))
    if candidate is None:
        raise SystemExit('Candidato reprovado. Modelo atual preservado.')
    with open(args.candidato, 'x', encoding='utf8', opener=lambda p, flags: os.open(p, flags, 0o600)) as fp:
        json.dump(candidate, fp, allow_nan=False)
