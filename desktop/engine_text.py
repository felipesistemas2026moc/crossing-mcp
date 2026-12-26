"""Tipografia, áreas seguras e legendas com tempos absolutos."""
from __future__ import annotations

import bisect
from functools import lru_cache
import re

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

if __package__:
    from .engine_assets import HOME
else:
    from engine_assets import HOME


@lru_cache(maxsize=64)
def font(px, bold):
    face = 'Anton-Regular.ttf' if bold else 'Inter-Regular.ttf'
    return ImageFont.truetype(str(HOME / 'fontes' / face), max(6, px), layout_engine=ImageFont.Layout.BASIC)


def wrap(s, face, width):
    lines = []
    for text in s.splitlines():
        words = text.split()
        x = 0
        line = []
        for word in words:
            span = face.getlength(word+' ')
            if line and span+x > width:
                lines.append(line)
                line, x = [], 0
            line.append(word)
            x += span
        if line:
            lines.append(line)
    return lines


def fit(s, size, width, max_lines, bold):
    min_size = max(6, round(size*.46))
    while True:
        face = font(size, bold)
        lines = wrap(s, face, width)
        if len(lines) <= max_lines and all(face.getlength(' '.join(line)) <= width for line in lines):
            break
        if size <= min_size:
            if len(lines) > max_lines:
                lines = lines[:max_lines]
                lines[-1][-1] += '…'
            # Um identificador sem espaços também deve respeitar a margem.
            for line in lines:
                if face.getlength(' '.join(line)) > width:
                    txt = ' '.join(line)
                    while txt and face.getlength(txt+'…') > width:
                        txt = txt[:-1]
                    line[:] = [txt+'…']
            break
        size = max(min_size, int(size*.91))
    return face, lines


def draw_text(canvas, text, x, y, size, max_lines, color, width, center=False,
              emphasis=-1, accent='white', bold=True, bottom=False):
    if not text:
        return y
    face, lines = fit(text, size, width, max_lines, bold)
    row_height = round(face.size*(1.34 if bold else 1.22))
    if bottom:
        y -= len(lines)*row_height
    ascent = -face.getbbox('ÁÉÚ', anchor='ls')[1]
    num = 0
    for line in lines:
        left = x - face.getlength(' '.join(line))*.5 if center else x
        for word in line:
            pos = int(left), int(y + ascent)
            canvas.text(pos, word, font=face, anchor='ls', stroke_width=max(1, round(face.size*.045)),
                        stroke_fill=(0, 0, 0, 182), fill=accent if num == emphasis else color)
            left += face.getlength(word+' ')
            num += 1
        y += row_height
    return y


def shade(w, h, start, alpha):
    a = np.linspace(start, alpha, h, dtype=np.uint8)[:, None]
    panel = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    panel.putalpha(Image.fromarray(np.repeat(a, w, axis=1)))
    return panel


@lru_cache(maxsize=8)
def hook(w, h, title, sub, accent):
    px = min(w, h)
    band = shade(w, round(h*.47), 112, 0)
    d = ImageDraw.Draw(band)
    x = round(w*.061)
    title_size = max(6, round(px*.097))
    sub_size = max(6, round(px*.061))
    top = round(h*.063)
    gap = round(px*.009)
    # Reservar a altura somada das duas caixas. Em vídeo horizontal, títulos
    # longos e subtítulos em duas linhas podiam escapar da faixa superior.
    def block_height(text, size):
        face, rows = fit(text, size, w-2*x, 2, True)
        return len(rows)*round(face.size*1.34)
    total = block_height(title, title_size) + block_height(sub, sub_size)
    available = band.height-top-gap-3
    while total > available and max(title_size, sub_size) > 6:
        title_size = max(6, int(title_size*.94))
        sub_size = max(6, int(sub_size*.94))
        total = block_height(title, title_size) + block_height(sub, sub_size)
    line = draw_text(d, title, x, top, title_size, 2, 'white', w-2*x)
    draw_text(d, sub, x, line+gap, sub_size, 2, accent, w-2*x)
    return band


@lru_cache(maxsize=10)
def footer(w, h, caption, current, accent, brand, label):
    px = min(w, h)
    band = shade(w, round(h*.42), 0, 204)
    d = ImageDraw.Draw(band)
    bottom = round(h*.361)
    if brand:
        draw_text(d, brand, w//2, bottom, round(px*.024), 1, (255,255,255,236),
                  int(w*.87), center=True, bold=False, bottom=True)
        bottom -= round(px*.054)
    if label:
        draw_text(d, label, w//2, bottom, round(px*.021), 1, (224,224,236,205),
                  int(w*.87), center=True, bold=False, bottom=True)
        bottom -= round(px*.046)
    draw_text(d, caption, w//2, min(bottom, round(h*.289)), round(px*.059), 3,
              'white', int(w*.87), center=True, emphasis=current, accent=accent, bottom=True)
    return band


def paste_frame(pic, panel, y, opacity):
    if opacity <= 0:
        return
    alpha = panel.getchannel('A')
    if opacity < .995:
        alpha = alpha.point(lambda a: int(a*opacity))
    pic.paste(panel, (0, y), alpha)


class Overlay:
    def __init__(self, config):
        self.style = config.get('estilo') or {}
        code = self.style.get('cor', '#FFC977')
        if not isinstance(code, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', code):
            code = '#FFC977'
        self.accent = ImageColor.getrgb(code)
        words = sorted(config.get('palavras') or [], key=lambda w: float(w['inicio']))
        self.words = [(float(w['inicio']), float(w['fim']), str(w['texto']).strip()) for w in words]
        self.starts = [w[0] for w in self.words]
        self.phrases = {}
        line = []
        natural = self.style.get('frases',False)
        for i, (_, end, txt) in enumerate(self.words):
            line.append(txt)
            cheio = len(line) >= (9 if natural else 6) or len(' '.join(line)) > (48 if natural else 32)
            if natural and i+1<len(words) and self.words[i+1][2].endswith(('.', '!', '?', '…')):
                cheio = False
            if (cheio or txt.endswith(('.', '!', '?', '…')) or i == len(words)-1
                    or self.starts[i+1]-end > .54):
                phrase = ' '.join(line)
                for j in range(len(line)):
                    self.phrases[i-len(line)+1+j] = (phrase, j)
                line = []

    def draw(self, frame, scene, index, local, t, opacity):
        w, h = frame.size
        style = self.style
        title = scene.get('titulo', style.get('titulo', '') if index == 0 else '')
        sub = scene.get('subtitulo', style.get('subtitulo', '') if index == 0 else '')
        if title or sub:
            panel = hook(w, h, str(title), str(sub), self.accent)
            paste_frame(frame, panel, 0, opacity)
        brand = str(style.get('marca') or '')
        label = str(style.get('aviso') or '')
        text, current = '', -1
        if style.get('legendas', True):
            if self.words and style.get('karaoke'):
                k = bisect.bisect_right(self.starts, t)-1
                if k >= 0 and t < self.words[k][1]+.16:
                    text, current = self.phrases[k]
                    if t >= self.words[k][1]:
                        current = -1
                opacity = 1.
            else:
                text = str(scene.get('legenda') or '')
                if scene.get('legenda2') and local >= scene['duracao']/2:
                    text = str(scene['legenda2'])
        if brand or label or text:
            panel = footer(w, h, text, current, self.accent, brand, label)
            paste_frame(frame, panel, h-panel.height, opacity)
        return frame
