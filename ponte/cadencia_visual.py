"""Inspect decoded frame cadence using the director's 160 x 90 BGR previews."""
from __future__ import annotations

from collections import deque
import math


_COPY = .25  # mean absolute difference on the 0..255 scale, with compression noise
_CHANGE = .55


def _oscillations(returns, fps):
    """Require sustained reversals, allowing an occasional compression outlier."""
    width = max(6, math.ceil(.25 * fps))
    streak = deque(maxlen=width)
    for number, returned in enumerate(returns, 2):
        if not returned:
            continue
        if streak and number - streak[-1] > 2:
            streak.clear()
        streak.append(number)
        if len(streak) >= width and streak[-1] - streak[-width] + 1 <= width * 1.25:
            # The first hit is the third decoded image in A-B-A.
            yield streak[-width] - 2, number


def _repetitions(diffs, fps):
    """Find regular exposure runs equivalent to at most ten drawings per second."""
    minimum = max(2, math.ceil(fps / 10))
    start = 1
    group = deque(maxlen=4)
    for frame in range(2, len(diffs) + 3):
        if frame <= len(diffs) + 1 and diffs[frame - 2] < _COPY:
            continue
        length = frame - start
        if length < minimum:
            group.clear()
        else:
            group.append((start, length))
            # Four adjacent poses with similar exposures. A long still, a brief
            # hit-stop and animation on twos at 24 fps do not meet this test.
            if len(group) >= 4:
                lengths = [n for _, n in group]
                if max(lengths) - min(lengths) <= 1:
                    yield group[-4][0], frame - 1
        start = frame


def _merged(windows):
    previous = None
    for start, end in windows:
        if previous and start <= previous[1] + 1:
            previous = previous[0], end
        else:
            if previous:
                yield previous
            previous = start, end
    if previous:
        yield previous


class CadenciaVisual:
    """Keep just the extra frame needed for an A-B-A comparison."""

    def __init__(self):
        self.diferencas = []
        self._retornos = bytearray()
        self._anterior = None

    def observar(self, atual, anterior):
        import cv2 as cv

        change = float(cv.absdiff(atual, anterior).mean())
        returned = False
        if self._anterior is not None:
            excursion = min(change, self.diferencas[-1])
            if excursion >= _CHANGE:
                error = float(cv.absdiff(atual, self._anterior).mean())
                returned = error <= min(2., max(_COPY, .15 * excursion))
        self._anterior = anterior
        self._retornos.append(returned)
        self.diferencas.append(change)
        return change

    def resumo(self, fps):
        diffs = self.diferencas
        frames = len(diffs) + 1
        flags, intervals = [], []
        oscillating = count = 0
        for code, windows in (
            ('OSCILACAO_ABA', _oscillations(self._retornos, fps)),
            ('REPETICAO_PERIODICA', _repetitions(diffs, fps)),
        ):
            for start, end in _merged(windows):
                if code not in flags:
                    flags.append(code)
                if code == 'OSCILACAO_ABA':
                    oscillating += sum(self._retornos[start:end - 1])
                count += 1
                if len(intervals) < 24:
                    intervals.append(dict(codigo=code, inicio_quadro=start, fim_quadro=end))
        changes = sum(d >= _CHANGE for d in diffs) - oscillating
        exposures = 1 + sum(d >= _COPY for d in diffs) - oscillating
        return dict(
            alertas=flags, intervalos=intervals, total_intervalos=count,
            retornos_aba_pct=round(100 * sum(self._retornos) / max(1, frames - 2), 2),
            variacao_sem_oscilacao=round(changes / max(1, len(diffs)), 4),
            fps_visuais_estimados=round(fps * exposures / frames, 2),
            metodo='Diferenças visuais e retornos A-B-A. Intervalos inclusivos a partir de 1. '
                   'Revisar se a exposição ou a oscilação foi intencional.',
        )
