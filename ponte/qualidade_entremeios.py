"""Pixel and ink diagnostics for a held-out drawing. No model or file access.

MAE is in 8-bit RGB levels. The other scores are fractions in [0, 1].
An extra edge is a possible ghost, not a semantic diagnosis. Optical motion,
ink style and exposure can change these scores even on acceptable drawings.
"""
import math

import cv2 as cv
import numpy as np


def _validar(*images):
    shape = None
    for image in images:
        if (not isinstance(image, np.ndarray) or image.dtype != np.uint8
                or image.ndim != 3 or image.shape[2] != 3 or min(image.shape[:2]) < 3
                or (shape is not None and image.shape != shape)):
            raise ValueError('ENTREMEIO_RGB: use desenhos RGB uint8 do mesmo tamanho, de pelo menos 3×3 px.')
        shape = image.shape


def _contornos(rgb):
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    edges = cv.Canny(gray, 42, 108, L2gradient=True)
    # One pixel of localization error is allowed in either direction.
    return gray, edges, cv.dilate(edges, None), cv.countNonZero(edges)


def _nitidez(gray, region):
    # RMS of a four-neighbour Laplacian, normalized by its maximum magnitude.
    # Every candidate is sampled around the same ground-truth ink, so spurious
    # lines in the background cannot raise the apparent sharpness of a stroke.
    lap = cv.Laplacian(gray, cv.CV_16S, ksize=1)
    mean, std = cv.meanStdDev(lap, mask=region)
    return min(1., math.hypot(float(mean[0, 0]), float(std[0, 0])) / 1020.)


def _base(referencia):
    gray, edges, near, count = _contornos(referencia)
    region = cv.dilate(near, None) if count else None
    return referencia, edges, near, count, region, _nitidez(gray, region)


def _comparar(candidato, base):
    referencia, truth, support, ntrue, region, original = base
    gray, edges, near, count = _contornos(candidato)
    extra = cv.countNonZero(cv.bitwise_and(edges, cv.bitwise_not(support))) / count if count else 0.
    missed = cv.countNonZero(cv.bitwise_and(truth, cv.bitwise_not(near))) / ntrue if ntrue else 0.
    precision, recall = 1 - extra, 1 - missed
    f1 = 2*precision*recall/(precision+recall) if precision+recall else 0.
    sharp = _nitidez(gray, region)
    # Symmetric denominator and a one-level floor for nearly flat images.
    change = abs(sharp-original)/max(original, sharp, 1/1020.)
    mae = sum(cv.mean(cv.absdiff(candidato, referencia))[:3]) / 3
    return dict(mae=round(mae, 4), nitidez=round(sharp, 6),
                erro_nitidez=round(change, 5), f1_contornos=round(f1, 5),
                contornos_ausentes=round(missed, 5), linhas_fantasmas=round(extra, 5))


def medir(candidato, referencia):
    """Compare dois desenhos RGB uint8. F1 alto e erros baixos indicam maior fidelidade.

    linhas_fantasmas é a fração de bordas candidatas sem par na referência em 1 px.
    contornos_ausentes é a fração no sentido inverso. nitidez mede energia normalizada
    do laplaciano junto ao traço da referência. erro_nitidez mede o desvio relativo
    simétrico dessa energia. Em imagens lisas sem bordas o F1 é 1, sem provar qualidade.
    """
    _validar(candidato, referencia)
    return _comparar(candidato, _base(referencia))


def avaliar(candidato, referencia, anterior, seguinte, t=.5):
    """Meça o desenho previsto, a repetição do anterior e a dissolução no instante 0<t<1.

    A referência deve ser o quadro verdadeiro ocultado da inferência. Todos os arrays são
    RGB uint8 com o mesmo tamanho. Os alertas são critérios de triagem para revisão visual.
    """
    _validar(candidato, referencia, anterior, seguinte)
    if not isinstance(t, (int, float, np.integer, np.floating)) or not 0 < t < 1:
        raise ValueError('ENTREMEIO_INSTANTE: informe uma fração entre 0 e 1, sem os extremos.')
    base = _base(referencia)
    network = _comparar(candidato, base)
    hold = _comparar(anterior, base)
    dissolve = _comparar(cv.addWeighted(anterior, 1-float(t), seguinte, float(t), 0), base)
    warnings = []
    if not base[3]:
        warnings.append('referencia_sem_contornos')
    if network['linhas_fantasmas'] >= .10:
        warnings.append('linhas_fantasmas_possiveis')
    if network['contornos_ausentes'] >= .10:
        warnings.append('contornos_ausentes')
    if network['erro_nitidez'] >= .20:
        warnings.append('perda_de_nitidez' if network['nitidez'] < base[5] else 'nitidez_excessiva')
    if network['mae'] > min(hold['mae'], dissolve['mae']):
        warnings.append('mae_pior_que_base')
    if network['f1_contornos'] + .01 < max(hold['f1_contornos'], dissolve['f1_contornos']):
        warnings.append('contornos_piores_que_base')
    return dict(rede=network, repetir=hold, dissolucao=dissolve,
                nitidez_referencia=round(base[5], 6), pixels_contorno_referencia=base[3], alertas=warnings)
