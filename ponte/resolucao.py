"""Operator policy for native inference, independent of delivery size."""
import re


def dimensoes(spec):
    if re.fullmatch(r'[1-9][0-9]{2,3}x[1-9][0-9]{2,3}',spec):
        w,h=map(int,spec.split('x'))
        if 128<=h<=w<=4096 and w%32==h%32==0 and w*h<=8294400:
            return w,h
    raise ValueError('Use LxA horizontal, múltiplos de 32, de 128 a 4096 e até 8.294.400 pixels.')
