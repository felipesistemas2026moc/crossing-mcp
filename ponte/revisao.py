"""Revisão de plano sem gravação e inspeção dos pixels e do áudio entregues."""
from __future__ import annotations

from functools import lru_cache
import math
import re
import subprocess
import time

import numpy as np
from PIL import Image

from desktop import projects
import filme
import midia


FALHAS = (OSError, ValueError, subprocess.SubprocessError, Image.DecompressionBombError)


def _ffmpeg(path, opcoes, *, inicio=0, cancel=lambda: False, limite=30, log='error'):
    """Saída limitada pelos argumentos internos. Nunca permite playlists ou URLs."""
    if cancel():
        raise InterruptedError('Revisão cancelada.')
    cmd = [midia.EXE, '-hide_banner', '-nostdin', '-nostats', '-loglevel', log, '-xerror',
           '-threads', '2', '-filter_threads', '1', *midia.entrada(path, inicio),
           '-map_metadata', '-1', '-map_chapters', '-1', *opcoes]
    fim = time.monotonic()+limite
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, creationflags=midia.FLAGS) as proc:
        try:
            while True:
                if cancel():
                    raise InterruptedError('Revisão cancelada.')
                if time.monotonic() > fim:
                    raise TimeoutError('Tempo de análise excedido.')
                try:
                    dados, info = proc.communicate(timeout=.25)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        if proc.returncode:
            raise ValueError('O FFmpeg não conseguiu decodificar a faixa solicitada.')
    return dados, info.decode('utf-8', 'replace')


def _audio(nome):
    path = filme.recurso(nome, filme.AUDIOS)
    dados, info = _ffmpeg(path, ['-map', '0:a:0', '-vn', '-t', '0.05', '-ac', '1',
                                 '-ar', '8000', '-f', 's16le', 'pipe:1'], log='info')
    if not dados:
        raise ValueError('Faixa de áudio vazia.')
    m = re.search(r'^\s*Duration: (\d+):(\d+):([\d.]+)', info, re.M)
    if m:
        return int(m[1])*3600 + int(m[2])*60 + float(m[3])
    return None


def _foto(path):
    projects._verify_image(path, path.suffix.lower())
    with Image.open(path) as img:
        return img.size[::-1] if img.getexif().get(274, 1) in (5, 6, 7, 8) else img.size


def _legendas(plano, avisos, erros):
    if not plano.legendas:
        return
    try:
        arquivo = filme.recurso(plano.legendas, ('.srt',))
        words = projects._srt(arquivo)
        # O leitor do Studio aproveita as entradas válidas mesmo em SRTs parciais.
        # Assinalar os blocos omitidos sem regravar o texto nem seus horários.
        with arquivo.open('rb') as src:
            texto = src.read(projects.MAX_JSON).decode('utf-8-sig', 'replace')
        texto = texto.replace('\r\r\n', '\n').replace('\r\n', '\n').replace('\r', '\n')
        ignorados = 0
        for bloco in re.split(r'\n[ \t]*\n+', texto):
            if not bloco.strip():
                continue
            m = projects._RANGE.search(bloco)
            if not m or not bloco[m.end():].strip():
                ignorados += 1
                continue
            t = tuple(map(int, m.groups()))
            if t[:4] >= t[4:] or projects._RANGE.search(bloco, m.end()):
                ignorados += 1
        if ignorados:
            avisos.append(f'Confira {ignorados} bloco(s) do SRT com intervalo inválido, '
                           'texto ausente ou separação incompleta.')
    except FALHAS as exc:
        erros.append(f'Legendas SRT inválidas. {exc}')
        return
    starts, counts, _ = plano.tempos()
    pares = [(w['inicio']+plano.inicio_voz, w['fim']+plano.inicio_voz) for w in words]
    if max(b for _, b in pares) > (starts[-1]+counts[-1]+1)/plano.fps:
        avisos.append('O SRT termina depois do filme. Confira o atraso da voz e a última legenda.')
    if any(b > c+.005 for (_, b), (c, _) in zip(pares, pares[1:])):
        avisos.append('Há intervalos simultâneos no SRT. Confira a ordem das palavras.')
    for i, c in enumerate(plano.cenas):
        if c.legenda and any(a*plano.fps < starts[i]+counts[i] and b*plano.fps > starts[i]
                             for a, b in pares):
            avisos.append(f'Cena {i+1} tem legenda no mesmo intervalo do SRT. Confira a sobreposição.')


def _ajustar_final(plano, fim, foto, corrigir, r):
    starts, counts, _ = plano.tempos()
    fps = plano.fps
    total = (starts[-1]+counts[-1])/fps
    if fim <= total+.01:
        if fim > total-plano.fade+.08:
            r['avisos'].append('O fim da voz entra na redução gradual do volume. Confira a última frase.')
        return
    alvo = math.ceil(fim*fps-1e-7)
    teto = min(1800*fps, starts[-1]+180*fps)
    if corrigir and foto and alvo <= teto:
        # Reservar a redução de volume depois da fala sempre que houver espaço.
        quadros = min(teto, math.ceil((fim+plano.fade)*fps-1e-7)) - starts[-1]
        plano.cenas[-1].duracao = quadros/fps
        r['alteracoes'].append(f'Foto final ampliada de {counts[-1]/fps:.3f} s para '
                               f'{quadros/fps:.3f} s para preservar a narração.')
        if (starts[-1]+quadros)/fps + .01 < fim+plano.fade:
            r['avisos'].append('O limite da foto final deixa parte da voz na redução gradual do volume.')
    else:
        r['avisos'].append(f'A voz ultrapassa o filme em {fim-total:.2f} s. '
                            'Confira a duração da última cena ou o início da voz.')


def analisar(plano: filme.Filme, corrigir: bool = False):
    """Mantém o plano recebido e os arquivos intactos, inclusive ao sugerir reparos."""
    novo = plano.model_copy(deep=True)
    alteracoes, avisos, erros = [], [], []
    r = dict(alteracoes=alteracoes, avisos=avisos, erros=erros)
    foto = lru_cache(maxsize=101)(_foto)
    video = lru_cache(maxsize=100)(midia.sondar)
    audio = lru_cache(maxsize=103)(_audio)
    try:
        starts, counts, _ = novo.tempos()
    except ValueError as exc:
        erros.append(str(exc))
        return novo, r
    w, h = novo.dimensoes()
    fim_voz = None
    ultima_foto, efeitos = False, []
    if novo.referencia_cor:
        try:
            foto(filme.recurso(novo.referencia_cor, filme.FOTOS))
        except FALHAS:
            erros.append('Não foi possível ler a referência de cor.')
    for nome, path, ganho in (('Voz', novo.voz, novo.volume_voz), ('Trilha', novo.trilha, novo.volume_trilha),
                              ('Ambiente', novo.ambiente, novo.volume_ambiente)):
        if not path:
            continue
        if not ganho:
            avisos.append(f'{nome} com volume zero.')
            continue
        try:
            dur = audio(path)
            if nome == 'Voz':
                if dur is None:
                    avisos.append('Não foi possível medir a duração da voz.')
                else:
                    fim_voz = novo.inicio_voz+dur
            elif novo.voz and novo.volume_voz and ganho >= .65*novo.volume_voz:
                if nome != 'Trilha' or not novo.ducking:
                    avisos.append(f'{nome} pode encobrir a fala. Confira os volumes na mixagem.')
        except FALHAS:
            erros.append(f'{nome} sem faixa de áudio decodificável.')

    for i, c in enumerate(novo.cenas):
        nome = f'Cena {i+1}'
        dur = counts[i]/novo.fps
        inicio = starts[i]/novo.fps
        fala = fim_voz is not None and inicio < fim_voz and inicio+dur > novo.inicio_voz
        if c.som_efeito and c.volume_efeito:
            try:
                efeitos.append((i, c.instante_efeito, audio(c.som_efeito)))
            except FALHAS:
                erros.append(f'{nome} tem efeito sonoro inválido.')
        try:
            path = c.arquivo()
            if not path:
                continue
            clipe = path.suffix.lower() in filme.VIDEOS
            if clipe:
                meta = video(path)
                x, y = meta['largura'], meta['altura']
                sobra = meta['duracao'] - c.inicio
                if sobra <= 0 or dur*c.velocidade > sobra+.065:
                    vel = math.floor(sobra/dur*1e8 + 1e-7)/1e8
                    if corrigir and .25 <= vel < c.velocidade:
                        alteracoes.append(f'{nome} teve velocidade ajustada de {c.velocidade:g}× para '
                                          f'{vel:.5g}× para caber no clipe.')
                        c.velocidade = vel
                    else:
                        erros.append(f'{nome} ultrapassa o clipe de {meta["duracao"]:.3f} s. '
                                     'Confira entrada, duração e velocidade.')
                if fala and meta['audio'] and c.som >= .65*novo.volume_voz:
                    avisos.append(f'{nome} mistura voz e áudio original do clipe em volumes próximos.')
            else:
                x, y = foto(path)
                ultima_foto = i == len(novo.cenas)-1
            escala = min if clipe and c.ajuste == 'conter' else max
            if escala(w/x, h/y) > 1.01:
                avisos.append(f'{nome} amplia a fonte de {x}×{y} para a saída de {w}×{h}.')
            if escala is max and min(x*h/(y*w), y*w/(x*h)) < .54:
                avisos.append(f'{nome} tem proporção muito diferente da saída. Confira o enquadramento.')
        except FALHAS:
            erros.append(f'{nome} tem fonte ausente ou sem imagem decodificável.')
    if fim_voz is not None:
        _ajustar_final(novo, fim_voz, ultima_foto, corrigir, r)
    _, counts, _ = novo.tempos()
    for i, instante, dur_efeito in efeitos:
        dur = counts[i]/novo.fps
        if instante >= dur:
            erros.append(f'Cena {i+1} tem efeito sonoro após o último quadro.')
        elif dur_efeito and instante + dur_efeito > dur+.05:
            avisos.append(f'Cena {i+1} corta o fim do efeito sonoro.')
    _legendas(novo, avisos, erros)
    return novo, r


def _instantes(plano):
    """Um centro por cena, completando com quadros distribuídos fora dos fades."""
    starts, counts, sobre = plano.tempos()
    total = starts[-1]+counts[-1]
    n = min(total, 8, max(3, len(starts), math.ceil(total/(10*plano.fps))))
    centros = [a+(b+sobre[i-1]-sobre[i])//2 for i, (a, b) in enumerate(zip(starts, counts))]
    if len(centros) >= n:
        return [centros[i] for i in np.linspace(0, len(centros)-1, n, dtype=int)]
    pontos = set(centros)
    margem = min(round(plano.fade*plano.fps), (total-n)//2)
    while len(pontos) < n:
        # Maior distância dos pontos já analisados. No máximo oito escolhas.
        grade = np.linspace(margem, total-1-margem, min(65, total-2*margem), dtype=int)
        opcoes = (int(x) for x in grade if x not in pontos)
        pontos.add(max(opcoes, key=lambda x: min(abs(x-y) for y in pontos)))
    return sorted(pontos)


def _som_esperado(plano, cancel):
    if (plano.voz and plano.volume_voz or plano.trilha and plano.volume_trilha
            or plano.ambiente and plano.volume_ambiente):
        return True
    sondar = lru_cache(maxsize=100)(midia.sondar)
    for c in plano.cenas:
        if cancel():
            raise InterruptedError('Revisão cancelada.')
        if c.som_efeito and c.volume_efeito:
            return True
        if c.som and c.fonte.lower().endswith(filme.VIDEOS):
            try:
                if sondar(c.video())['audio']:
                    return True
            except FALHAS:
                continue
    return False


def _medir_audio(path, meta, cancel, r):
    # Medir a faixa completa de até 30 minutos sem enviar PCM ao processo Python.
    _, info = _ffmpeg(path, ['-map', '0:a:0', '-vn', '-sn', '-dn', '-t', '1801',
                             '-af', 'aformat=sample_rates=48000:channel_layouts=stereo,volumedetect',
                             '-f', 'null', '-'], log='info', cancel=cancel, limite=120)
    # O FFmpeg pode registrar uma instância inicial vazia ao negociar o formato.
    # Usar a última medição, sem interpretar os metadados embutidos no arquivo.
    prefixo = r'^\[Parsed_volumedetect_[^\]]+\]\s+'
    amostras = re.findall(prefixo+r'n_samples:\s*(\d+)', info, re.M)
    pico = re.findall(prefixo+r'max_volume:\s*(-?[\d.]+) dB', info, re.M)
    media = re.findall(prefixo+r'mean_volume:\s*(-?[\d.]+) dB', info, re.M)
    if amostras and not int(amostras[-1]):
        r['erros'].append('O MP4 possui faixa de áudio sem amostras.')
        return
    if not (pico and media and amostras):
        r['avisos'].append('Não foi possível medir o nível da faixa de áudio.')
        return
    segundos = int(amostras[-1])/96000
    maximo, medio = float(pico[-1]), float(media[-1])
    meta.update(pico_dbfs=maximo, media_dbfs=medio, duracao_audio=round(segundos, 4))
    if segundos+.15 < meta['duracao']:
        r['erros'].append('A faixa de áudio entregue termina antes do vídeo.')
    if maximo <= -80:
        r['avisos'].append('A faixa de áudio está praticamente silenciosa.')
    elif medio <= -42:
        r['avisos'].append('O nível médio do áudio está baixo. Confira as pausas e a fala.')
    if maximo >= -.2:
        r['avisos'].append('Há picos de áudio próximos de 0 dBFS. Confira possíveis distorções.')


def _medir_imagem(path, plano, meta, cancel, r):
    w, h = meta['largura'], meta['altura']
    x, y = (144, 144) if h == w else ((192, 108) if w > h else (108, 192))
    anterior, mudancas = None, []
    pontos = _instantes(plano)
    medidas = meta['quadros']
    for n in pontos:
        # Um pequeno recuo evita pular o último quadro por arredondamento da busca.
        pos = max(0, (n-.2)/plano.fps)
        dados, log = _ffmpeg(path, ['-map', '0:v:0', '-an', '-sn', '-dn', '-frames:v', '1',
                             '-vf', f'scale={x}:{y}:flags=area,format=gray',
                             '-f', 'rawvideo', 'pipe:1'], inicio=pos, cancel=cancel,
                             log='info' if anterior is None else 'error')
        if len(dados) != x*y:
            raise ValueError('Quadro incompleto.')
        if anterior is None:
            video = next((s for s in log.splitlines() if 'Video:' in s), '')
            fps = re.search(r'\b([\d.]+) fps\b', video)
            if fps:
                meta['fps'] = float(fps[1])
                if abs(meta['fps']-plano.fps) > .01:
                    r['erros'].append('A taxa de quadros do MP4 diverge do projeto.')
        luma = np.frombuffer(dados, np.uint8).astype(np.float32)
        dados_q = dict(quadro=n, segundo=round(n/plano.fps, 4), brilho=round(float(luma.mean()), 2),
                       contraste=round(float(luma.std()), 2),
                       preto_pct=round(float((luma <= 5).mean()*100), 2),
                       branco_pct=round(float((luma >= 250).mean()*100), 2))
        if anterior is not None:
            mudancas.append(float(np.abs(luma-anterior).mean()))
        anterior = luma
        medidas.append(dados_q)
        r['amostras'] = len(medidas)
    for campo, nome in [('preto_pct', 'escuros'), ('branco_pct', 'claros')]:
        instantes = [f'{q["segundo"]:.2f} s' for q in medidas if q[campo] >= 99.5]
        if instantes:
            r['avisos'].append(f'Quadros quase totalmente {nome} em {", ".join(instantes)}. '
                               'Confira se o efeito é intencional.')
    if mudancas:
        meta['variacao_media'] = round(sum(mudancas)/len(mudancas), 3)
        if len(mudancas) >= 2 and max(mudancas) < .15:
            r['avisos'].append('As amostras são quase idênticas. Confira se o plano deveria ter movimento.')


def inspecionar(plano: filme.Filme, fonte: str, cancel=lambda: False):
    """Inspeciona o MP4 já codificado. Uma amostra estática ou escura é só um aviso."""
    if cancel():
        raise InterruptedError('Revisão cancelada.')
    meta = dict(quadros=[])
    r = dict(avisos=[], erros=[], amostras=0, metricas=meta)
    etapa = 'arquivo MP4'
    try:
        path = filme.recurso(fonte, ('.mp4',))
        meta.update(midia.sondar(path))
        if (meta['largura'], meta['altura']) != plano.dimensoes():
            r['erros'].append('As dimensões do MP4 divergem da resolução e do formato do projeto.')
        duracao = plano.resumo()['duracao']
        if abs(meta['duracao']-duracao) > 1/plano.fps+.015:
            r['erros'].append('A duração do MP4 diverge da linha do tempo.')
        etapa = 'vídeo'
        _medir_imagem(path, plano, meta, cancel, r)
        etapa = 'áudio'
        if meta['audio']:
            _medir_audio(path, meta, cancel, r)
        elif _som_esperado(plano, cancel):
            r['erros'].append('O MP4 não contém o áudio previsto no projeto.')
        if cancel():
            raise InterruptedError('Revisão cancelada.')
    except InterruptedError:
        raise
    except (subprocess.TimeoutExpired, TimeoutError):
        r['avisos'].append(f'A inspeção do {etapa} excedeu o tempo disponível.')
    except FALHAS:
        r['erros'].append(f'Não foi possível ler o {etapa} da exportação.')
    return r
