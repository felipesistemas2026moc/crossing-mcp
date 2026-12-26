"""Montagem assistida local a partir da fala, textos e conteúdo das imagens."""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from copy import deepcopy
from functools import lru_cache
import math
import os
from pathlib import Path
import re
import subprocess
import threading
import unicodedata
import wave

import cv2 as cv
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageOps

if __package__:
    from .engine_assets import local_file, MODELS
else:
    from engine_assets import local_file, MODELS


# O texto em português é relacionado a conceitos visuais. Os termos em
# inglês também são os prompts visuais usados pelo CLIP original.
TOPICS = (
    ('buraco negro', 'black hole with a glowing accretion disk', 'disco',
     'buraco negro|buracos negros|black hole|acrecao|horizonte de eventos|ondas gravitacionais|ligo|singularidade'),
    ('galáxia', 'a spiral galaxy in outer space', 'galaxia',
     'galaxia|galaxias|galaxies|via lactea|andromeda|quasar|universo jovem|espiral galactica'),
    ('estrela', 'the burning surface of the sun and solar flares', 'estrela',
     'estrela|estrelas|supernova|sol|plasma|solar|erupcao solar|star'),
    ('telescópio', 'a space telescope with mirrors and solar panels', 'telescopio',
     'telescopio|telescopios|observatorio|webb|hubble|roman|gaia|satellite|satelite'),
    ('planeta', 'a planet or a moon seen from space', 'livre',
     'planeta|planetas|lua|marte|jupiter|orbita|sistema solar|saturno|moon|mars|earth'),
    ('espaço', 'a starry night sky with a colorful nebula', 'livre',
     'universo|cosmos|nebulosa|espaco sideral|estelar|astronomia|constelacao'),
    ('foguete', 'a rocket launch and a spaceship', 'nuvens',
     'foguete|foguetes|nave|astronauta|lancamento espacial|propulsor'),
    ('oceano', 'deep blue ocean waves', 'agua',
     'mar|mares|oceano|oceanos|onda|ondas|surf|marinha|sea|water|agua|aguas'),
    ('praia', 'a sandy tropical beach with palm trees', 'agua',
     'praia|praias|areia|litoral|costa|ilha|tropical'),
    ('rio', 'a river waterfall or lake in nature', 'agua',
     'rio|rios|lago|lagoa|represa|cachoeira|cascata|corredeira|quedas de agua'),
    ('nuvens', 'clouds in the sky and a sunset', 'nuvens',
     'ceu|nuvem|nuvens|por do sol|amanhecer|entardecer|aurora|sky'),
    ('tempestade', 'a storm with heavy rain and lightning', 'nuvens',
     'tempestade|chuva|furacao|raio|trovao|tornado|relampago|clima'),
    ('montanha', 'mountains and valleys with snow', 'paisagem',
     'montanha|montanhas|vale|serra|pico|neve|geleira|alpes|everest|trilha'),
    ('floresta', 'a green forest with trees', 'paisagem',
     'floresta|florestas|bosque|mata|arvore|arvores|amazonia|natureza|selva|woods'),
    ('campo', 'green farmland and crops', 'paisagem',
     'campo|fazenda|fazendas|agricultura|lavoura|plantacao|pasto|rural|colheita|agro'),
    ('deserto', 'a desert with sand dunes', 'paisagem',
     'deserto|duna|dunas|sahara|saara|aridez|miragem'),
    ('flores', 'a colorful flower in a garden', 'livre',
     'flor|flores|jardim|plantas|rosa|folhas|vegetacao|botanica'),
    ('animais', 'wild animals in nature', 'livre',
     'animal|animais|fauna|leao|elefante|tigre|urso|cavalo|macaco|girafa|onca|selvagem'),
    ('animais domésticos', 'a pet dog or a cat', 'retrato',
     'pet|pets|cao|caes|cachorro|cachorros|gato|gatos|filhote|gatinho|gatinha|dog|cat'),
    ('aves', 'birds in flight', 'livre',
     'passaro|passaros|ave|aves|aguia|papagaio|gaivota|asas|voar'),
    ('vida marinha', 'a fish or whale under water', 'agua',
     'peixe|peixes|baleia|golfinho|tubarao|coral|aquario|submarino'),
    ('retrato', 'a close up portrait of a human face', 'retrato',
     'retrato|rosto|homem|mulher|pessoa|pessoas|menina|menino|jovem|sorriso|selfie|olhos'),
    ('família', 'a family together with children', 'retrato',
     'familia|mae|pai|pais e filhos|filho|filha|filhos|bebe|crianca|criancas|amigos|irmaos|idosos'),
    ('saúde', 'a hospital with doctors and nurses', 'retrato',
     'saude|medico|medicos|medica|hospital|enfermagem|enfermeira|paciente|pacientes|clinica|tratamento|medicina'),
    ('ciência', 'a scientific laboratory and a microscope', 'livre',
     'cientista|cientistas|ciencia|pesquisa|laboratorio|microscopio|dna|celula|molecula|experimento'),
    ('cidade', 'a downtown city skyline and skyscrapers', 'paisagem',
     'cidade|cidades|urbano|urbana|avenida|rua|metropole|predios|edificios|arranha ceu|city'),
    ('arquitetura', 'architecture and a historic building', 'paisagem',
     'arquitetura|edificio|predio|ponte|igreja|catedral|castelo|construcao|torre|monumento'),
    ('interior', 'a home interior with furniture', 'livre',
     'casa|moradia|sala|quarto|apartamento|lar|decoracao|cozinha|moveis|interior'),
    ('estrada', 'a road or highway', 'paisagem',
     'estrada|rodovia|pista|caminho|asfalto|viagem'),
    ('veículo', 'a car truck or motorcycle', 'livre',
     'automovel|automoveis|carro|carros|onibus|veiculo|motor|moto|caminhao|transito'),
    ('aviação', 'an airplane in flight', 'livre',
     'aviao|avioes|aeronave|aeroporto|aviacao|voo|helicoptero|piloto'),
    ('embarcação', 'a ship at sea', 'livre',
     'navio|barco|veleiro|navegacao|embarcacao|porto|cruzeiro'),
    ('trem', 'a train on railway tracks', 'livre',
     'trem|metro|trilhos|ferrovia|locomotiva'),
    ('esporte', 'people playing sports in a stadium', 'livre',
     'esporte|esportes|atleta|futebol|time|gol|jogador|bola|corrida|estadio|olimpiadas|basquete'),
    ('comida', 'a plate of food in a restaurant', 'livre',
     'comida|alimento|alimentos|prato|restaurante|gastronomia|refeicao|pizza|bolo|receita|almoco|cafe|jantar'),
    ('tecnologia', 'a computer and electronic circuitry', 'livre',
     'tecnologia|computador|celular|chip|processador|telefone|smartphone|programacao|codigo|internet|software|digital'),
    ('robótica', 'a futuristic robot and artificial intelligence', 'livre',
     'robo|robos|robotica|ia|inteligencia artificial|aprendizado de maquina|automacao'),
    ('trabalho', 'a business team in an office', 'retrato',
     'trabalho|empresa|negocio|negocios|escritorio|equipe|profissional|reuniao|corporativo'),
    ('dinheiro', 'money, coins and finance charts', 'livre',
     'dinheiro|financas|economia|investimento|investimentos|mercado|banco|moeda|renda|lucro|bolsa'),
    ('educação', 'a classroom with books and students', 'livre',
     'educacao|ensino|aluno|alunos|escola|professor|universidade|aula|livro|livros|estudo|leitura'),
    ('música', 'a music concert with instruments and performers', 'livre',
     'musica|musico|musicos|guitarra|violao|canto|cantor|instrumento|piano|banda|concerto|palco'),
    ('história', 'ancient monuments and archaeological ruins', 'paisagem',
     'historia|historico|antiguidade|ruinas|egito|imperio|arqueologia|civilizacao|piramide'),
    ('produto', 'a studio product photograph', 'livre',
     'produto|produtos|marca|vitrine|preco|compra|compras|venda|vendas|loja|promocao'),
    ('arte', 'a colorful painting or an artwork', 'livre',
     'arte|pintura|museu|artista|escultura|ilustracao|desenho|quadro'),
)
IGNORE = set(('a as o os de do da dos das e em um uma para por no na nos nas sobre com esta este esse essa '
              'voce que seu sua suas seus foto imagem img video cena jpg jpeg png webp the and or of in a an').split())
INDEX = {t[0]: i for i, t in enumerate(TOPICS)}
LOCK = threading.RLock()


def plain(text):
    chars = unicodedata.normalize('NFKD', str(text)).encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.findall(r'[a-z0-9]+', chars))


def meaningful(text):
    return {w for w in plain(text).split() if w not in IGNORE and not w.isdigit() and len(w) > 2}


def topics(text):
    s = ' ' + plain(text) + ' '
    vector = np.zeros(len(TOPICS), np.float32)
    for j, (_, phrase, _, aliases) in enumerate(TOPICS):
        choices = (aliases+'|'+ '|'.join(meaningful(phrase))).split('|')
        for name in choices:
            if name:
                count = s.count(' '+name+' ')
                if count:
                    vector[j] += (.85 + .7*name.count(' ')) * (1 + math.log(count))
    return vector / max(1., float(np.linalg.norm(vector)))


def check(cancelled):
    if cancelled():
        raise InterruptedError('Montagem cancelada.')


def audio_length(path):
    try:
        with wave.open(str(path), 'rb') as f:
            return f.getnframes()/f.getframerate()
    except (wave.Error, EOFError):
        pass
    p = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-hide_banner',
                        '-protocol_whitelist', 'file', '-i', str(path)], timeout=25,
                       capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    m = re.search(rb'Duration: (\d+):(\d+):([.\d]+)', p.stderr)
    return int(m[1])*3600 + int(m[2])*60 + float(m[3]) if m else 0.


def split_points(scenes, words, audio, timing):
    durations = [max(.25, float(s.get('duracao', 5.))) for s in scenes]
    n = len(durations)
    if not timing:
        return np.cumsum([0., *durations]).tolist()
    spoken = words[-1][1] if words else 0.
    if not (audio or spoken):
        # Tempo de leitura para textos sem narração. Preservar a cena se
        # ela ainda não tiver legenda.
        for i, s in enumerate(scenes):
            text = ' '.join(str(s.get(k) or '') for k in ('legenda', 'legenda2')).strip()
            if text:
                durations[i] = min(45., max(2.5, .7+len(text)/14))
        return np.cumsum([0., *durations]).tolist()
    total = max(n*.25, audio or spoken)
    if total > n*3600:
        raise ValueError('Crie mais cenas para este áudio longo.')
    # As durações anteriores são uma indicação do ritmo editorial.
    weights = np.sqrt(np.array(durations, dtype=np.float64))
    targets = np.cumsum(weights / weights.sum() * total)
    moments, rewards = [], []
    for a,b in zip(words, words[1:]):
        pause = max(0., b[0]-a[1])
        punct = 1. if a[2].endswith(('.', '!', '?', '…')) else .43 if a[2].endswith((',', ':', ';')) else 0.
        moments.append((min(a[1], b[0])+b[0])/2)
        rewards.append(punct + min(pause*2.5, 1.))
    boundaries = [0.]
    for i, target in enumerate(targets[:-1]):
        remaining = n-i-1
        minimum = max(boundaries[-1]+.25, total-remaining*3600.)
        maximum = min(total-remaining*.25, boundaries[-1]+3600.)
        target = max(minimum, min(maximum, target))
        radius = min(4., .37*total/n)
        lower = bisect_left(moments, max(minimum, target-radius))
        upper = bisect_left(moments, min(maximum, target+radius))
        if upper > lower:
            def merit(j):
                return rewards[j] - 1.6*abs(moments[j]-target)/radius
            target = moments[max(range(lower, upper), key=merit)]
        boundaries.append(round(float(target), 5))
    boundaries.append(round(total, 5))
    return boundaries


def excerpt(words):
    """Escolher uma frase ou trecho literal. Não sintetizar fatos."""
    phrases, current = [], []
    for word in words:
        if current and (len(current) >= 10 or len(' '.join(current+[word])) > 55):
            phrases.append(' '.join(current))
            current = []
        current.append(word)
        if len(current) >= 3 and word.endswith(('.', '!', '?', '…')):
            phrases.append(' '.join(current))
            current = []
    if current:
        phrases.append(' '.join(current))
    if not phrases:
        return ''
    return max(phrases, key=lambda p: (.9*bool(topics(p).any()) + min(6, len(meaningful(p)))/6
                                       + .55*p.endswith(('.', '!', '?', '…'))))


@lru_cache(maxsize=1)
def _faces():
    folder = getattr(getattr(cv, 'data', None), 'haarcascades', '')
    path = Path(folder) / 'haarcascade_frontalface_default.xml'
    if not folder or not path.is_file():
        return None
    detector = cv.CascadeClassifier(str(path))
    return None if detector.empty() else detector


def visual(pic):
    """Posição de foco, pistas de composição e uma distribuição de assuntos."""
    im = np.asarray(pic)
    h, w = im.shape[:2]
    lum = cv.cvtColor(im, cv.COLOR_RGB2GRAY)
    hsv = cv.cvtColor(im, cv.COLOR_RGB2HSV)
    hue, sat, val = (hsv[..., j] for j in range(3))
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    y /= h
    x /= w
    # Saliência de cor e frequência com prior central leve.
    rgb = im.astype(np.float32)
    local = cv.GaussianBlur(rgb, (0,0), max(1., min(h,w)/16))
    energy = np.abs(rgb-local).mean(axis=2) + .14*sat + .09*val
    energy *= np.exp(-((x-.5)**2+(y-.5)**2)*1.65)
    weights = energy**2 + .001
    cx = float((x*weights).sum()/weights.sum())
    cy = float((y*weights).sum()/weights.sum())
    scores = np.zeros(len(TOPICS), np.float32)
    blue = (hue >= 83) & (hue < 128) & (sat > 48) & (val > 65)
    green = (hue >= 30) & (hue < 84) & (sat > 45)
    glow = (hue < 25) & (sat > 110) & (val > 145)
    upper, lower = blue[:h//2].mean(), blue[h//2:].mean()
    if upper > .33:
        scores[INDEX['nuvens']] = .49
    if lower > .36:
        scores[INDEX['oceano']] = .59
    if green.mean() > .3:
        scores[INDEX['floresta']] = .52
    if glow.mean() > .4 and (lum < 45).mean() > .10:
        scores[INDEX['estrela']] = .37
    if (lum < 64).mean() > .73 and (lum > 159).mean() > .012:
        scores[INDEX['espaço']] = .32
    face = False
    with LOCK:
        detector = _faces()
        if detector is not None and min(h, w) >= 56:
            faces = detector.detectMultiScale(lum, scaleFactor=1.15, minNeighbors=6, minSize=(36,36))
            if len(faces):
                fx, fy, fw, fh = max(faces, key=lambda v: v[2]*v[3])
                cx, cy = float((fx+.5*fw)/w), float((fy+.55*fh)/h)
                scores[INDEX['retrato']] = .99
                face = True
    return scores, (round(cx, 4), round(cy, 4)), face


def vision_input(pic):
    crop = ImageOps.fit(pic, (224,224), method=Image.Resampling.BICUBIC)
    pix = np.asarray(crop, np.float32)/255
    pix -= np.float32([.48145466, .4578275, .40821073])
    pix /= np.float32([.26862954, .26130258, .27577711])
    return np.ascontiguousarray(pix.transpose(2,0,1))


@lru_cache(maxsize=1)
def load_clip(signature):
    import onnxruntime as ort
    from tokenizers import Tokenizer
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = min(4, max(1, (os.cpu_count() or 2)-1))
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    sess = ort.InferenceSession(signature[0], sess_options=opts, providers=['CPUExecutionProvider'])
    tok = Tokenizer.from_file(signature[1])
    tok.enable_truncation(max_length=77)
    tok.enable_padding(length=77, pad_id=49407, pad_token='<|endoftext|>')
    run = ort.RunOptions()
    run.only_execute_path_to_fetches = True
    return sess, tok, run


def clip_similarity(pixels, phrases, progress, cancelled):
    # O grafo unificado do Xenova expõe os dois codificadores. Executar
    # apenas o ramo solicitado para cada lote evita repetir o custo do outro.
    graph, tokenizer = MODELS/'clip.onnx', MODELS/'tokenizer.json'
    if not (graph.is_file() and tokenizer.is_file()):
        return None
    signature = (str(graph), str(tokenizer), graph.stat().st_mtime_ns, tokenizer.stat().st_mtime_ns)
    with LOCK:
        sess, tok, run = load_clip(signature)
        inputs = {x.name:x.type for x in sess.get_inputs()}
        prompts = ['a photo of '+t[1] for t in TOPICS] + phrases
        encoded = [tok.encode(txt) for txt in prompts]
        dtype = np.int32 if 'int32' in inputs['input_ids'] else np.int64
        ids = np.asarray([item.ids for item in encoded], dtype)
        masks = np.asarray([item.attention_mask for item in encoded], dtype)

        def encode(name, start, count, images):
            check(cancelled)
            feed = {'pixel_values':np.stack(images), 'input_ids':ids[start:start+count]}
            if 'attention_mask' in inputs:
                feed['attention_mask'] = masks[start:start+count]
            if 'token_type_ids' in inputs:
                feed['token_type_ids'] = np.zeros_like(feed['input_ids'])
            vec = sess.run([name], feed, run)[0].astype(np.float32)
            if vec.ndim != 2 or not np.isfinite(vec).all():
                raise ValueError('Saída inválida no CLIP.')
            return vec / np.maximum(np.linalg.norm(vec, axis=-1, keepdims=True), 1e-6)

        text = []
        for j in range(0, len(prompts), 12):
            progress(.25 + .2*j/len(prompts), 'Relacionando a fala aos assuntos')
            text.append(encode('text_embeds', j, 12, pixels[:1]))
        images = []
        for j in range(0, len(pixels), 3):
            progress(.45 + .31*j/len(pixels), f'Analisando imagens com CLIP ({j+1}/{len(pixels)})')
            images.append(encode('image_embeds', 0, 1, pixels[j:j+3]))
        return np.concatenate(images) @ np.concatenate(text).T


def assignment(scores, cancelled):
    """Atribuição de maior peso. Preserva a quantidade de usos de cada imagem."""
    n = len(scores)
    if n > 180:
        remaining = np.ones(n, dtype=bool)
        order = [0]*n
        for i in np.argsort(-scores.max(axis=1), kind='stable'):
            check(cancelled)
            j = int(np.argmax(np.where(remaining, scores[i], -np.inf)))
            order[i] = j
            remaining[j] = False
        return order
    # Método húngaro, índices 1..n. Os potenciais preservam os empates.
    u, v = np.zeros(n+1), np.zeros(n+1)
    row, way = np.zeros(n+1, int), np.zeros(n+1, int)
    for i in range(1,n+1):
        check(cancelled)
        row[0] = i
        j = 0
        best, used = np.full(n+1, np.inf), np.zeros(n+1, bool)
        while row[j]:
            used[j] = True
            ri = row[j]
            avail = np.flatnonzero(~used)
            cost = -scores[ri-1,avail-1]-u[ri]-v[avail]
            improve = avail[cost < best[avail]]
            best[improve] = -scores[ri-1,improve-1]-u[ri]-v[improve]
            way[improve] = j
            j = avail[np.argmin(best[avail])]
            delta = best[j]
            u[row[used]] += delta
            v[used] -= delta
            best[~used] -= delta
        while j:
            k = way[j]
            row[j] = row[k]
            j = k
    order = [0]*n
    for j, i in enumerate(row[1:]):
        order[i-1] = j
    return order


def arrange(config, root, options, progress, cancelled):
    """As falas ficam na linha do tempo, as máscaras acompanham cada foto."""
    cfg = deepcopy(config)
    scenes = cfg['cenas']
    if not scenes:
        raise ValueError('Adicione uma imagem à sequência antes da montagem.')
    n = len(scenes)
    reorder = bool(options.get('reorder')) and n > 1
    effects = bool(options.get('effects'))
    timing = bool(options.get('timing'))
    progress(.02, 'Analisando os tempos da narração')
    check(cancelled)
    words = [(w['inicio'], w['fim'], w['texto']) for w in cfg.get('palavras', [])]
    length = audio_length(local_file(root, cfg['audio'])) if timing and cfg.get('audio') else 0.
    points = split_points(scenes, words, length, timing)
    report = []
    if timing:
        for i, s in enumerate(scenes):
            s['duracao'] = max(.25, min(3600., round(points[i+1]-points[i], 5)))
        report.append(f'{n} cenas em {points[-1]:.2f} s.')
    if not (reorder or effects):
        return cfg, ' '.join(report)

    lines = [[] for _ in scenes]
    for start, end, phrase in words:
        pos = (start+end)/2
        if pos <= points[-1]:
            lines[max(0, bisect_left(points, pos)-1)].append(phrase)
    phrases = []
    for s, line in zip(scenes, lines):
        caption = ' '.join(s.get(k, '') for k in ('legenda','legenda2','titulo','subtitulo'))
        phrases.append((' '.join(line) or caption).strip()[:1200])
    text = np.stack([topics(p) for p in phrases])
    # Uma única inferência por foto, inclusive nas cenas repetidas.
    indexes = list(dict.fromkeys(s['imagem'] for s in scenes))
    loc = {image:i for i,image in enumerate(indexes)}
    features, pixels, names = [], [], []
    for i, index in enumerate(indexes):
        check(cancelled)
        progress(.04+.20*i/len(indexes),f'Analisando o enquadramento {i+1}/{len(indexes)}')
        path = local_file(root, cfg['imagens'][index])
        with Image.open(path) as original:
            original.thumbnail((480,480), Image.Resampling.LANCZOS)
            frame = ImageOps.exif_transpose(original).convert('RGB')
            if min(frame.size)<8:
                frame=frame.resize(tuple(max(8,v) for v in frame.size))
            features.append(visual(frame))
            pixels.append(vision_input(frame))
        names.append(path.stem)
    try:
        similarity = clip_similarity(pixels, phrases, progress, cancelled)
    except InterruptedError:
        raise
    except Exception as exc:
        similarity = None
        report.append(f'CLIP indisponível ({type(exc).__name__}).')
    photo = np.stack([f[0] for f in features])*.50
    photo += np.stack([topics(p) for p in names])*.76
    if similarity is not None:
        raw = similarity[:, :len(TOPICS)]
        confidence = np.exp((raw-raw.max(axis=1, keepdims=True))*100)
        photo += confidence / np.linalg.norm(confidence, axis=1, keepdims=True)
        report.append('Análise visual com CLIP.')
    else:
        report.append('Análise por composição, cores, rostos e nomes de arquivos.')
    check(cancelled)
    progress(.81, 'Combinando os assuntos e os planos de câmera')
    positions = [loc[s['imagem']] for s in scenes]
    order = list(range(n))
    if reorder and any(phrases):
        scores = text @ photo.T
        tokens = [meaningful(p) for p in names]
        for i, phrase in enumerate(phrases):
            term = meaningful(phrase)
            scores[i] += [min(1., .46*len(term & t)) for t in tokens]
            if term and similarity is not None:
                direct = similarity[:,len(TOPICS)+i]
                scores[i] += np.clip((direct - direct.mean())*6, -.35, .35)
        scores = scores[:,positions]
        # Evitar mudanças por diferenças insignificantes ou falta de fala.
        scores -= .04*np.abs(np.subtract.outer(order, order))/n
        scores[np.diag_indices(n)] += [.055 if p else .15 for p in phrases]
        order = assignment(scores, cancelled)
        moved = sum(positions[i]!=positions[j] for i,j in enumerate(order))
        report.append(f'Imagens reposicionadas em {moved} cenas.')
    elif reorder:
        report.append('Sem fala nem legendas para orientar a ordem. A sequência foi preservada.')
    selected = Counter()
    originals = deepcopy(scenes)
    for i, j in enumerate(order):
        check(cancelled)
        s = scenes[i]
        if j != i:
            for key in ('imagem','objetos','mascara','mapa_local','centros','camera','camadas','foco','tipo','curva','anel','intensidade','obturador'):
                s.pop(key, None)
                if key in originals[j]:
                    s[key] = originals[j][key]
        if effects:
            k = positions[j]
            _, (x,y), face = features[k]
            match = photo[k] + .25*text[i]
            label, _, effect, _ = TOPICS[int(match.argmax())]
            if face:
                label, effect = 'retrato', 'retrato'
            elif match.max() < .40:
                label, effect = 'geral', 'livre'
            selected[label] += 1
            s['tipo'] = effect
            dx = .045 if i%2==0 else -.045
            a, b = (.99,.81) if i%3!=2 else (.81,.98)
            s['camera'] = [round(max(.05,min(.95,x-dx)),4), round(min(.95,y+.025),4),
                           x, y, a,b,0.,0. if face else round(dx*8,3)]
            s['curva'] = 'cinema'
            if not s.get('centros') and not cfg['centros'].get(str(s['imagem'])):
                s['centros'] = [[x,y]]
    if selected:
        report.append('Assuntos sugeridos — '+', '.join(f'{k} ({v})' for k,v in selected.most_common(12))+'.')
    progress(1., 'Montagem pronta para revisar')
    return cfg, ' '.join(report)
