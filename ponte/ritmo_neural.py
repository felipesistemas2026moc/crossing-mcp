"""Per-library shot pacing prior, learned offline from reviewed beat annotations.

Only the present, previous and next phase labels are inputs. Optical measures
are used for supervision, never required for a new script. Relative changes
in image intensity include camera movement and effects, not just acting.
"""
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np

import rede_plano as rp
import referencias

ARQUIVO = 'ritmo-neural-v1.json'
_FOLDS = 4
_SEED = 801


def _alvo(rows, fps):
    """Estimate seconds per shot and activity inside one annotated beat.

    A beat can span several camera cuts. Avoid counting the incoming cut,
    adjacent flashes, abrupt lighting changes or clusters as separate shots.
    These are proxies, not editorial ground truth or an optical-flow score.
    """
    s = rows[1:]
    if len(s) < 2:
        return None
    # Columns 0..2: mean absolute delta, signed luma shift, change flag.
    cuts = np.flatnonzero((s[:,2] > 0) & (s[:,0] >= 22.) &
                          (np.abs(s[:,1]) < .82*s[:,0]))
    gap = max(1, round(.16*fps))
    last, shots = -1, 1
    for k in cuts:
        if min(k-last, len(s)-k) >= gap:
            last, shots = k, shots+1
    usable = s[s[:,2] == 0, 0]
    if not len(usable):
        return None
    return np.log(len(rows)/fps/shots), float(np.mean(usable > 2.))


def _samples(home):
    seen, xx, yy, groups = set(), [], [], []
    analysed = 0
    for entry in referencias._ler(home, 'fontes-v1.json').get('fontes', []):
        sha = entry.get('sha256', '')
        if not re.fullmatch('[a-f0-9]{64}', sha) or sha in seen or not entry.get('trechos'):
            continue
        seen.add(sha)
        doc = referencias._ler(home, 'ritmo-'+sha+'.json')
        if doc.get('sha') != sha:
            raise ValueError('Métricas sem vínculo com o vídeo.')
        fps = float(entry['fps'])
        data = np.asarray(doc['dados'], float)
        if (data.ndim != 2 or data.shape[1] != 7 or not 0 < fps <= 240
                or not np.isfinite(data[:, :3]).all() or (data[:,0]<0).any()):
            raise ValueError('Medições de cadência inválidas.')
        sections = sorted(entry['trechos'], key=lambda e: e['quadros'][0])
        names = [''] + [t['fase'] for t in sections] + ['']
        features, raw = [], []
        last = 0
        for j,t in enumerate(sections, 1):
            a,b = t['quadros']
            if not last <= a < b <= len(data):
                raise ValueError('Trechos sobrepostos ou fora da faixa de medição.')
            last = b
            analysed += 1
            target = _alvo(data[a:b], fps)
            if target is not None:
                features.append(rp._x(names[j], names[j-1], names[j+1]))
                raw.append(target)
        if len(raw) < 3:
            continue
        # Remove video-specific tempo and compression bias from the labels.
        # No statistics cross a video boundary. Both targets are in [0,1].
        raw = np.asarray(raw)
        delta = (raw-raw.mean(axis=0))*[.5, 1.]
        xx.extend(features)
        yy.extend(.5 + np.clip(delta, -.5, .5))
        groups.extend([sha]*len(raw))
    return np.asarray(xx), np.asarray(yy), np.asarray(groups), analysed


def _validate(x, y, groups):
    ids = np.unique(groups)
    if len(ids)<12 or len(y)<120:
        raise ValueError('Poucas fontes independentes para aprender o ritmo.')
    phase = x[:, :rp._TAM].argmax(axis=1)
    pred, constant, simple = (np.empty_like(y) for _ in range(3))
    for held in np.array_split(np.random.default_rng(_SEED).permutation(ids), _FOLDS):
        test = np.isin(groups, held)
        constant[test] = simple[test] = y[~test].mean(axis=0)
        # A phase-only lookup is a stronger baseline than one constant.
        for key in np.unique(phase[test]):
            fit = (phase==key) & ~test
            if fit.any():
                simple[test & (phase==key)] = y[fit].mean(axis=0)
        pred[test] = rp._predict(x[test], rp._fit(x[~test], y[~test]))
    def mse(estimate):
        return ((estimate-y)**2).mean(axis=0).round(8).tolist()
    wins = sum(((pred[groups==u]-y[groups==u])**2).mean(axis=0) <
               ((constant[groups==u]-y[groups==u])**2).mean(axis=0) for u in ids)
    return dict(fontes=len(ids), trechos=len(y), grupos=_FOLDS, mse_media=mse(constant),
                mse_fase=mse(simple), mse_rede=mse(pred), vitorias_vs_media=wins.tolist())


def _approved(stats):
    values = [stats[k] for k in ('mse_rede','mse_media','mse_fase','vitorias_vs_media')]
    return (stats['fontes'] >= 12 and stats['trechos'] >= 120 and stats['grupos']==_FOLDS
            and all(len(v)==2 for v in values)
            and all(0 <= a < min(b,c) <= max(b,c) <= 1 and
                    stats['fontes']/2 < w <= stats['fontes'] for a,b,c,w in zip(*values)))


def treinar(home):
    """Return validation data and, only on success, a candidate. Never install it."""
    x,y,g,total = _samples(Path(home).resolve(strict=True))
    stats = _validate(x,y,g)
    stats.update(analisados=total, saidas=['duracao_relativa','atividade_relativa'])
    if not _approved(stats):
        return stats, None
    doc = dict(versao=1, tipo='ritmo', validacao=stats, pesos=[v.tolist() for v in rp._fit(x,y)])
    doc['id'] = rp._digest(doc)
    return stats, doc


@lru_cache(maxsize=8)
def _carregar(path, inode, mtime, size):
    if size>65536:
        return None
    obj = json.loads(path.read_bytes())
    key = obj.pop('id')
    if (obj['versao']!=1 or obj['tipo']!='ritmo' or rp._digest(obj)!=key
            or not _approved(obj['validacao'])):
        return None
    weights = tuple(np.asarray(a,float) for a in obj['pesos'])
    d,h,m = rp._DIM
    if tuple(a.shape for a in weights) != ((d,h), (h,), (h,m), (m,)):
        return None
    if not all(np.isfinite(a).all() and np.max(np.abs(a)) < 100 for a in weights):
        return None
    return key[:16], weights


def sugerir(home, fase, anterior='', seguinte=''):
    """Multiplier for discretionary frames only. The caller owns total duration."""
    if rp._id(fase) in (0, rp._TAM-1):
        return None
    path = Path(home)/'direcao'/ARQUIVO
    try:
        if not path.is_file() or path.resolve()!=path:
            return None
        st = path.stat()
        model = _carregar(path, st.st_ino, st.st_mtime_ns, st.st_size)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        return None
    if model is None:
        return None
    key, weights = model
    duration, activity = rp._predict(rp._x(fase,anterior,seguinte), weights)
    # Map normalized log-duration to a bounded pacing adjustment. Preserve
    # enough time to read anticipation, contacts and follow-through.
    factor = np.clip(np.exp(2*(duration-.5)), .65, 1.35)
    return dict(fator=round(float(factor),5), atividade=round(float(activity),5), modelo=key)
