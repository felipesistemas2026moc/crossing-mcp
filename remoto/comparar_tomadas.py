"""Compare two analise_tomada reports without reopening either source."""
import math
import re


MOTION = ('centro_relativo_p90_px', 'camera_p90_px', 'deriva_borda_p75_px')


def _number(value):
    if type(value) not in (float,int) or abs(value)>1e9 or not math.isfinite(value):
        raise ValueError('COMPARACAO_DADO: medida inválida.')
    return value


def _summary(report):
    try:
        seconds = _number(report['fim_s']) - _number(report['inicio_s'])
        fps = _number(report['fps'])
        n = _number(report['quadros'])
        total = _number(report['quadros_total'])
        motion = report['movimento']
        counts = report['exposicoes']
        spans = sum(_number(counts[k]) for k in ('um','dois','tres_ou_mais'))
        cuts = _number(report['possiveis_cortes'])
        # The analyzer counts all transitions, including cuts, as distinct pairs.
        eligible = _number(motion['pares_distintos']) - cuts
        tracked = _number(motion['pares_estimados'])
        if not (0 < seconds <= 31 and 1 <= fps <= 240 and 2 <= n <= total
                and 1 <= spans <= n and 0 <= cuts < spans and 0 <= tracked <= eligible < n):
            raise ValueError('COMPARACAO_DADO: contagens ou duração inconsistentes.')
        partial = report['parcial'] is not False or n != total
        return dict(parcial=partial, duracao_analisada_s=round(seconds,4), fps=fps,
                    exposicoes=spans, exposicoes_s=round(spans/seconds,4), cortes=cuts,
                    pares_avaliaveis=eligible, pares_estimados=tracked,
                    cobertura_fluxo=round(tracked/eligible,4) if eligible else None,
                    movimento={key: _number(motion[key]) if tracked and key in motion else None
                               for key in MOTION})
    except (TypeError, KeyError, AttributeError):
        raise ValueError('COMPARACAO_DADO: confirme os dois relatórios de analise_tomada.') from None


def _different_cuts(a, b):
    if a['possiveis_cortes'] != b['possiveis_cortes']:
        return True
    x, y = a.get('cortes_s',[]), b.get('cortes_s',[])
    # Rounded PTS differing by less than half a frame represent the same edit.
    tolerance = .5/min(a['fps'],b['fps']) + .0001
    if any(abs(_number(i)-_number(j))>tolerance for i,j in zip(x,y)):
        return True
    if min(len(x),len(y)) < a['possiveis_cortes']:
        return None  # The analyzer stores at most fourteen cut timestamps.
    return False


def _pcm(report):
    audio = report.get('audio') or {}
    value = audio.get('sha256_pcm')
    if (audio.get('estado','medido')=='medido' and isinstance(value,str)
            and re.fullmatch('[0-9a-fA-F]{64}',value)):
        return value.lower()
    return None


def comparar(atual: dict, anterior: dict) -> dict:
    """Compare complete takes. A positive delta means more of a quantity, not higher quality."""
    a, b = _summary(atual), _summary(anterior)
    warnings = []
    complete = not (a['parcial'] or b['parcial'])
    delta = same_audio = different = None
    for label, shot in (('Atual',a), ('Anterior',b)):
        if shot['cobertura_fluxo'] is None:
            warnings.append(f'{label} sem pares distintos fora dos cortes para estimar movimento.')
        elif shot['cobertura_fluxo'] < .5:
            warnings.append(f'{label} com baixa cobertura de fluxo ({shot["pares_estimados"]}/'
                            f'{shot["pares_avaliaveis"]} pares). Confira a ação visualmente.')
    if not complete:
        warnings.append('Janela parcial. Analise ambas as tomadas completas antes de comparar versões.')
    else:
        different = _different_cuts(atual,anterior)
        pcm_a, pcm_b = _pcm(atual), _pcm(anterior)
        if pcm_a and pcm_b:
            same_audio = pcm_a == pcm_b
        if same_audio and different:
            warnings.append('Mesmo áudio PCM com possíveis cortes diferentes. O reuso pode ser intencional. '
                            'Confira se os ataques ainda coincidem com os impactos.')
        elif same_audio:
            x,y=(r.get('mudancas_fortes_s',[]) for r in (atual,anterior))
            if x and y and any(min(abs(_number(i)-_number(j)) for j in y)>2/min(a['fps'],b['fps']) for i in x):
                warnings.append('Mesmo áudio mono com picos de mudança visual em outros instantes. '
                                'Confira a sincronização em cada cena. Esses picos podem ser efeitos de luz.')
        if abs(a['duracao_analisada_s']-b['duracao_analisada_s']) > 1/min(a['fps'],b['fps']):
            warnings.append('Durações diferentes. Compare o ritmo por segundo e confira a mesma ação.')
        reliable = all((shot['cobertura_fluxo'] or 0) >= .5 for shot in (a,b))
        same_grid = (atual['movimento'].get('base_px') is not None and
                     atual['movimento'].get('base_px') == anterior['movimento'].get('base_px'))
        if not same_grid:
            warnings.append('Bases de análise diferentes ou ausentes. Deslocamentos em pixels não comparados.')
        delta = dict(exposicoes_s=round(a['exposicoes_s']-b['exposicoes_s'],4),
                     cortes=a['cortes']-b['cortes'], movimento={})
        for key in MOTION:
            now, before = a['movimento'][key], b['movimento'][key]
            change = None
            if reliable and same_grid and now is not None and before is not None:
                change = round(now-before, 3)
            delta['movimento'][key] = change
        center = delta['movimento']['centro_relativo_p90_px']
        camera = delta['movimento']['camera_p90_px']
        drift = delta['movimento']['deriva_borda_p75_px']
        if center is not None and center <= -1 and camera is not None and camera >= 1:
            warnings.append('Menos movimento relativo no centro e mais deslocamento de câmera. '
                            'Confira se a câmera está encobrindo uma pose rígida.')
        if drift is not None and drift >= 1:
            warnings.append('A deriva nas bordas aumentou. Confira a estabilidade do cenário.')
    return dict(comparavel=complete, atual=a, anterior=b, delta=delta,
                audio_pcm_igual=same_audio, cortes_diferentes=different, alertas=warnings,
                limites='Triagem sem bloqueio. Delta indica atual menos anterior. Exposições são grupos de '
                        'quadros semelhantes. Fluxo em pixels por transição estimada. Pausas podem ser '
                        'intencionais. Valores nulos indicam comparação indisponível.')
