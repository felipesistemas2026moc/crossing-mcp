"""Projetos locais e intercâmbio de dados entre Windows e Android.

Nenhum nome recebido de um ZIP é usado para criar um caminho no computador.
Os arquivos do pacote v13 são tratados apenas como dados. Scripts, fontes,
modelos e caches não são importados.
"""
from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import math
import os
import re
import shutil
import stat
import struct
import subprocess
import unicodedata
import uuid
import wave
import zipfile
import zlib

from PIL import Image
import imageio_ffmpeg


MIB = 1024 * 1024
MAX_ZIP = 768 * MIB
MAX_IMAGE = 64 * MIB
MAX_AUDIO = 256 * MIB
MAX_JSON = 4 * MIB
MAX_WORDS = 12000
MAX_SCENES = 250
IMAGES = {'.png': 'PNG', '.jpeg': 'JPEG', '.jpg': 'JPEG', '.webp': 'WEBP'}
AUDIO = {'.wav': 'wav', '.mp3': 'mp3', '.m4a': 'mov', '.mp4': 'mov',
         '.3gp': 'mov', '.aac': 'aac', '.ogg': 'ogg', '.oga': 'ogg',
         '.opus': 'ogg', '.flac': 'flac', '.amr': 'amr'}
EFFECTS = ('disco', 'galaxia', 'estrela', 'telescopio', 'paisagem', 'retrato',
           'agua', 'nuvens', 'livre', 'estatica')
TRANSITIONS = ('match_zoom', 'dark_travel', 'glow_travel', 'dissolve', 'corte')
DEFAULT_CAMERA = [.5, .5, .5, .5, 1., .83, 0., 0.]
DEMO_DIR = Path(__file__).resolve().parents[1] / 'demo'
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
INVALID_NAME = re.compile(r'[\x00-\x1f\x7f\\:*?"<>|]')
DEVICE = re.compile(r'(?:con|prn|aux|nul|clock\$|conin\$|conout\$|(?:lpt|com)[0-9¹²³])(?:\.|$)', re.I)


def _require(condition, message):
    if not condition:
        raise ValueError(message)


@contextmanager
def _invalid(message):
    try:
        yield
    except ValueError:
        raise
    except (OSError, RuntimeError, TypeError, EOFError, IndexError, UnicodeError,
            OverflowError, struct.error, zipfile.BadZipFile, zlib.error, wave.Error,
            Image.DecompressionBombError, SyntaxError) as e:
        raise ValueError(message) from e


def _parts(path, max_depth=6):
    _require(type(path) is str and 0 < len(path) <= 240, 'Caminho de mídia inválido.')
    parts = path.split('/')
    _require(len(parts) <= max_depth, 'Pastas demais no caminho da mídia.')
    for part in parts:
        normalized = unicodedata.normalize('NFKC', part)
        device = normalized.split('.', 1)[0].rstrip()
        _require(normalized and not normalized.startswith(('.', ' ')) and
                 not normalized.endswith(('.', ' ')) and '/' not in normalized and
                 not INVALID_NAME.search(normalized) and not DEVICE.match(device)
                 and not any(unicodedata.category(c) in ('Cf', 'Cs') for c in part),
                 'Caminho de arquivo não permitido.')
    return parts


def _relative(path, role=None):
    parts = _parts(path)
    _require(len(parts) >= 2 and parts[0] == 'assets', 'A mídia deve ficar em assets/.')
    ext = Path(parts[-1]).suffix.lower()
    kinds = AUDIO if role == 'audio' else IMAGES if role in ('imagem','máscara') else {'.png'} if role == 'mapa' else (IMAGES.keys() | AUDIO.keys())
    _require(ext in kinds, 'Formato de mídia inválido para o projeto.')
    return ext


def _stat(path, folder=False):
    """Não siga junctions, links, dispositivos ou outros pontos de nova análise."""
    try:
        s = path.lstat()
    except (OSError, ValueError) as e:
        raise ValueError(f'Arquivo ou pasta indisponível: {path.name}') from e
    _require(not stat.S_ISLNK(s.st_mode) and not getattr(s, 'st_file_attributes', 0)
             & stat.FILE_ATTRIBUTE_REPARSE_POINT,
             'Links e pontos de nova análise não são permitidos no projeto.')
    if folder:
        _require(stat.S_ISDIR(s.st_mode), 'Esperava uma pasta do projeto.')
    else:
        _require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, 'Arquivo de mídia inválido ou vinculado.')
    return s


def _root(root):
    root = Path(root).absolute()
    _stat(root, True)
    return root


def media(root: Path, relative: str) -> Path:
    """Aceita somente arquivos locais de mídia já existentes na pasta assets."""
    ext = _relative(relative)
    parts = relative.split('/')
    cursor = _root(root)
    for part in parts[:-1]:
        cursor = cursor / part
        _stat(cursor, True)
    target = cursor / parts[-1]
    size = _stat(target).st_size
    _require(0 < size <= (MAX_IMAGE if ext in IMAGES else MAX_AUDIO),
             'Mídia vazia ou acima do limite permitido.')
    return target


def _verify_image(path, ext):
    with _invalid('Não foi possível ler a imagem. Use JPG, PNG ou WebP de um quadro.'):
        _require(0 < _stat(path).st_size <= MAX_IMAGE, 'Use imagens de até 64 MiB.')
        with Image.open(path, formats=[IMAGES[ext]]) as image:
            w, h = image.size
            _require(min(w, h) >= 2 and max(w, h) <= 16384 and w*h <= 64000000,
                     'Use imagens de 2 a 16.384 pixels por lado e até 64 megapixels.')
            _require(not getattr(image, 'is_animated', False), 'Use uma imagem estática.')
            image.verify()
        with Image.open(path, formats=[IMAGES[ext]]) as image:
            image.load()


def _to_wav(source, ext, destination):
    """Escolha explícita do demuxer. Não aceite listas, URLs ou referências remotas."""
    _require(ext in AUDIO and 0 < _stat(source).st_size <= MAX_AUDIO,
             'Use um arquivo de áudio compatível de até 256 MiB.')
    executable = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [executable, '-nostdin', '-v', 'error', '-n', '-xerror',
           '-protocol_whitelist', 'file', '-f', AUDIO[ext], '-i', str(source.absolute()),
           '-map', '0:a:0', '-vn', '-sn', '-dn', '-map_metadata', '-1', '-map_chapters', '-1',
           '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le', '-fflags', '+bitexact',
           '-fs', str(MAX_AUDIO + 65536), '-f', 'wav', str(destination)]
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=180, creationflags=HIDDEN)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError('Falha ao converter a faixa de áudio com FFmpeg.') from e
    _require(p.returncode == 0 and destination.is_file(),
             'Não foi possível decodificar o áudio. Verifique o formato e o conteúdo.')
    _require(destination.stat().st_size < MAX_AUDIO,
             'A faixa excede 256 MiB convertida para WAV de 48 kHz.')
    return _pcm_duration(destination)


def _pcm_duration(file):
    with wave.open(str(file), 'rb') as wav:
        frames, rate = wav.getnframes(), wav.getframerate()
        _require(rate > 0 and frames > 0, 'O áudio está vazio.')
        wav.setpos(frames-1)
        _require(len(wav.readframes(1)) == wav.getsampwidth()*wav.getnchannels(),
                 'A faixa WAV está incompleta.')
        return frames / rate


def duration(file: Path) -> float:
    """Duração de uma faixa local em segundos, sem executar o conteúdo recebido."""
    path = Path(file)
    ext = path.suffix.lower()
    with _invalid('Áudio inválido ou incompleto.'):
        _require(0 < _stat(path).st_size <= MAX_AUDIO and ext in AUDIO, 'Áudio inválido ou muito grande.')
        if ext == '.wav':
            try:
                return _pcm_duration(path)
            except wave.Error:
                pass
        with TemporaryDirectory(prefix='travessia-audio-') as tmp:
            return _to_wav(path, ext, Path(tmp) / 'audio.wav')


@lru_cache(maxsize=2048)
def _validated(path, ext, identity):
    # A identidade inclui o arquivo e seus metadados para não decodificar
    # todas as mídias de novo a cada quadro da prévia.
    if ext in IMAGES:
        _verify_image(path, ext)
    else:
        duration(path)


def _local(root, path, role):
    ext = _relative(path, role)
    full = media(root, path)
    s = _stat(full)
    _validated(full, ext, (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns))
    return path


def _object(value):
    _require(type(value) is dict, 'Esperava um objeto JSON no projeto.')
    return value


def _items(value, count):
    _require(type(value) is list and len(value) <= count, f'Lista inválida ou acima de {count} itens.')
    return value


def _number(value, lo, hi, label, integer=False):
    _require(type(value) in (int, float) and lo <= value <= hi and math.isfinite(value)
             and (not integer or int(value) == value), f'{label} deve estar entre {lo} e {hi}.')
    return int(value) if integer else value


def _text(text, limit=500):
    _require(type(text) is str and len(text) <= limit and '\x00' not in text
             and not any(0xd800 <= ord(c) <= 0xdfff for c in text),
             f'Texto inválido ou acima de {limit} caracteres.')
    return text


def _choice(value, options):
    _require(value in options, 'Opção inválida. Escolha uma destas: ' + ', '.join(options) + '.')
    return value


def _flags(source, dest, defaults):
    for key, default in defaults.items():
        v = source.get(key, default)
        if default is None and v is None:
            continue
        _require(type(v) is bool, f'Valor inválido para {key}.')
        dest[key] = v


def _points(value):
    points = []
    for coord in _items(value, 8):
        _require(len(_items(coord, 2)) == 2, 'Use duas coordenadas em cada centro.')
        points.append([_number(x, 0, 1, 'Coordenada') for x in coord])
    return points


def _words(words):
    out = []
    for raw in _items(words, MAX_WORDS):
        w = _object(raw)
        start = _number(w.get('inicio'), 0, 900000, 'Início da palavra')
        end = _number(w.get('fim'), 0, 900000, 'Fim da palavra')
        text = _text(w.get('texto'), 160).strip()
        _require(start < end and text, 'Confira o texto e os tempos das palavras.')
        out.append(dict(texto=text, inicio=start, fim=end))
    return sorted(out, key=lambda w:w['inicio'])


def _scene(raw, image_count, resource):
    c = _object(raw)
    index = _number(c.get('imagem'), 0, image_count-1, 'Imagem da cena', True)
    seconds = _number(c.get('duracao', 5), .25, 3600, 'Duração da cena')
    out = dict(imagem=index, duracao=seconds, legenda=_text(c.get('legenda', '')),
               legenda2=_text(c.get('legenda2', '')), tipo=_choice(c.get('tipo', 'livre'), EFFECTS),
               intensidade=_number(c.get('intensidade', 1), 0, 2, 'Intensidade'),
               curva=_choice(c.get('curva', 'suave'), ('suave', 'linear', 'cinema')))
    cam = _items(c.get('camera', DEFAULT_CAMERA), 8)
    _require(len(cam) == 8, 'A câmera deve ter oito parâmetros.')
    out['camera'] = [_number(v, 0 if i<4 else .1 if i<6 else -45,
                             1 if i<4 else 1.1 if i<6 else 45, 'Câmera') for i,v in enumerate(cam)]
    focus = _items(c.get('foco', [.35, .75]), 2)
    _require(len(focus) == 2, 'Escolha dois planos de foco.')
    out['foco'] = [_number(x, 0, 1, 'Foco') for x in focus]
    _flags(c, out, dict(anel=False, camadas=None, obturador=None))
    for field in ('titulo', 'subtitulo'):
        if field in c:
            out[field] = _text(c[field], 150)
    if 'centros' in c:
        out['centros'] = _points(c['centros'])
    if c.get('mapa_local'):
        out['mapa_local'] = resource(c['mapa_local'], 'mapa')
    if c.get('mascara'):
        out['mascara'] = resource(c['mascara'], 'máscara')
    objects = _items(c.get('objetos', []), 6)
    if objects:
        _require(not out.get('mascara'), 'Use uma máscara ou a lista de objetos, não ambas.')
        out['objetos'] = []
        for i, item in enumerate(objects):
            obj = _object(item)
            out['objetos'].append(dict(
                mascara=resource(obj.get('mascara'), 'máscara'),
                velocidade=_number(obj.get('velocidade', 1 + .22*i), -6, 6, 'Velocidade'),
                dx=_number(obj.get('dx', 0), -1, 1, 'Deslocamento X'),
                dy=_number(obj.get('dy', 0), -1, 1, 'Deslocamento Y')))
    return out


def _config(value, resolve):
    data = _object(value)
    resources = {}

    def resource(path, role):
        _relative(path, role)
        if path not in resources:
            resources[path] = resolve(path, role)
        return resources[path]

    name = _text(data.get('nome', 'Sem título'), 100).strip() or 'Sem título'
    img = [resource(p, 'imagem') for p in _items(data.get('imagens', []), MAX_SCENES)]
    scenes = [_scene(c, len(img), resource) for c in _items(data.get('cenas', []), MAX_SCENES)]
    centers = {}
    for key, points in _object(data.get('centros', {})).items():
        _require(type(key) in (str, int) and re.fullmatch('[0-9]{1,3}', str(key))
                 and int(key)<len(img), 'Centro vinculado a uma imagem inexistente.')
        centers[str(int(key))] = _points(points)
    transitions = []
    src = _items(data.get('transicoes', []), max(0,len(scenes)-1))
    for i, scene in enumerate(scenes[:-1]):
        tr = _object(src[i]) if i < len(src) else {}
        kind = _choice(tr.get('tipo', 'dissolve'), TRANSITIONS)
        seconds = _number(tr.get('duracao', .65), 0, 3600, 'Transição')
        transitions.append(dict(tipo=kind, duracao=min(seconds, round(scene['duracao']*.9, 6))))
    raw = _object(data.get('saida', {}))
    width = _number(raw.get('largura', 1080), 16, 3840, 'Largura', True)
    height = _number(raw.get('altura', 1920), 16, 3840, 'Altura', True)
    _require(not (width % 2 or height % 2) and width*height <= 3840*2160 and
             max(width,height) <= 4*min(width,height), 'Use dimensões pares de até 4K e proporção máxima de 4 para 1.')
    output = dict(largura=width, altura=height,
                  fps=_number(raw.get('fps', 30), 12, 60, 'Quadros por segundo', True),
                  qualidade=_choice(raw.get('qualidade','alta'), ('rapida','alta','maxima')),
                  threads=_number(raw.get('threads', 2), 1, 16, 'Tarefas paralelas', True))
    _flags(raw, output, dict(interpolacao=None))
    style = _object(data.get('estilo', {}))
    visual = {key:_text(style.get(key, ''), 150) for key in ('titulo','subtitulo','marca','aviso')}
    color = _text(style.get('cor', '#FFC977'), 7)
    _require(re.fullmatch('#[0-9A-Fa-f]{6}', color), 'Cor inválida.')
    visual.update(cor=color, volume=_number(style.get('volume', 1), 0, 2, 'Volume'))
    _flags(style, visual, dict(legendas=True, estrelas=False, grao=True, luz=True, vinheta=None,
                               normalizar=True, karaoke=False))
    result = dict(nome=name, imagens=img, cenas=scenes, centros=centers, transicoes=transitions,
                  saida=output, estilo=visual, palavras=_words(data.get('palavras', [])))
    if data.get('audio'):
        result['audio'] = resource(data['audio'], 'audio')
    return result


def clean(config: dict, root: Path) -> dict:
    """Valida cada campo e referência, retornando uma cópia apenas com chaves conhecidas."""
    _root(root)
    return _config(config, lambda p,r:_local(root,p,r))


def new() -> dict:
    return _config({}, None)


def _json(doc):
    payload = json.dumps(doc, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    _require(len(payload) <= MAX_JSON, 'A descrição do projeto deve ocupar até 4 MiB.')
    return payload


@contextmanager
def _atomic(path):
    """O arquivo parcial fica no mesmo volume para que a troca seja atômica."""
    path = Path(path)
    _root(path.parent)
    if os.path.lexists(path):
        _stat(path)
    partial = path.with_name('.travessia-' + uuid.uuid4().hex + '.part')
    created = False
    try:
        with partial.open('xb') as f:
            created = True
            yield f
            f.flush()
            os.fsync(f.fileno())
        os.replace(partial, path)
    finally:
        if created:
            partial.unlink(missing_ok=True)


def save(config: dict, root: Path) -> None:
    payload = _json(clean(config, root))
    with _atomic(Path(root) / 'project.json') as dest:
        dest.write(payload)


def _pairs(items):
    obj = dict(items)
    _require(len(obj)==len(items), 'Chaves duplicadas no projeto.')
    return obj


def _manifest(data):
    _require(len(data) <= MAX_JSON, 'Arquivo de projeto acima de 4 MiB.')
    try:
        return _object(json.loads(data.decode('utf-8-sig'), object_pairs_hook=_pairs))
    except (ValueError, RecursionError) as e:
        raise ValueError('O JSON do projeto é inválido ou contém chaves duplicadas.') from e


def _v13(config):
    """Migra apenas as legendas e efeitos fixos demonstrados pelo pacote original."""
    if ('estilo' not in config and type(config.get('cenas')) is list
            and len(config['cenas']) == 6
            and all(type(c) is dict for c in config['cenas'])
            and [c.get('tipo') for c in config['cenas']] ==
            ['disco','galaxia','estrela','disco','telescopio','disco']
            and config['cenas'][4].get('legenda') == 'JAMES WEBB: O UNIVERSO JOVEM'):
        config['nome'] = 'Travessia • Buracos negros'
        config['estilo'] = dict(titulo='570 ANOS-LUZ', subtitulo='DOIS BURACOS NEGROS',
                                marca='TRAVESSIA', aviso='REPRESENTAÇÃO VISUAL · SIMULAÇÃO',
                                estrelas=True)
        config['cenas'][3]['anel'] = True
        config['cenas'][4]['legenda2'] = 'A PRÓXIMA GERAÇÃO VEM AÍ'
    return config


def _digest(file):
    with file.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


def _slug(name):
    name = unicodedata.normalize('NFKD', Path(name).stem).encode('ascii','ignore').decode()
    name = re.sub('^[a-f0-9]{20}-', '', name, flags=re.I)
    return re.sub('[^a-zA-Z0-9]+', '-', name).strip('-')[:52] or 'midia'


def _unique_path(file, original, ext):
    return f'assets/{_digest(file)[:20]}-{_slug(original)}{ext}'


def _commit(root, paths):
    """A mesma mídia pode ser reutilizada; nunca substitua arquivos anteriores."""
    assets = _root(root) / 'assets'
    assets.mkdir(exist_ok=True)
    _stat(assets,True)
    for path, source in paths.items():
        # Só persiste nomes gerados localmente e um único nível de pasta.
        _require(re.fullmatch(r'assets/[a-f0-9]{20}-[a-zA-Z0-9-]{1,52}\.[a-z0-9]+', path),
                 'Nome de mídia inválido.')
        dest = assets / path.split('/')[1]
        try:
            target = dest.open('xb')
        except FileExistsError:
            _stat(dest)
            _require(_digest(dest)==_digest(source), 'Conflito de nomes de mídia no projeto.')
            continue
        try:
            with target, source.open('rb') as stream:
                shutil.copyfileobj(stream, target, 1024*1024)
        except BaseException:
            dest.unlink(missing_ok=True)
            raise


def _load(config, source, root, tmp):
    """Resolve referências somente no pacote recebido; não busca itens ausentes no PC."""
    files = {}
    used = 0

    def register(path, role):
        nonlocal used
        ext = _relative(path, role)
        file = source(path, role)
        if role == 'audio':
            wav = tmp / 'track.wav'
            _to_wav(file, ext, wav)
            file,ext = wav,'.wav'
        else:
            _verify_image(file, ext)
        rel = _unique_path(file, path, ext)
        if rel not in files:
            used += file.stat().st_size
            _require(used <= MAX_ZIP, 'Projeto acima de 768 MiB.')
            files[rel] = file
        return rel

    result = _config(config, register)
    _json(result)
    _commit(root, files)
    return result


def demo(root: Path) -> dict:
    with _invalid('Demonstração indisponível ou incompleta.'):
        config = _manifest((DEMO_DIR/'config.json').read_bytes())
        with TemporaryDirectory(prefix='travessia-demo-') as tmp:
            return _load(config, lambda path,role:media(DEMO_DIR,path), root, Path(tmp))


def _preflight(file):
    # Limita o diretório central antes de criar objetos ZipInfo em memória.
    size = _stat(file).st_size
    _require(22 <= size <= MAX_ZIP + 8*MIB, 'Pacote ZIP inválido ou acima do limite.')
    with file.open('rb') as f:
        _require(f.read(4) == b'PK\x03\x04', 'Use um arquivo ZIP de projeto.')
        f.seek(max(0,size-65557))
        tail = f.read(65557)
    pos = tail.rfind(b'PK\x05\x06')
    _require(pos >= 0 and len(tail)-pos >= 22, 'ZIP incompleto.')
    _require(pos < 20 or tail[pos-20:pos-16] != b'PK\x06\x07',
             'O intercâmbio de projetos aceita ZIP convencional de até 768 MiB.')
    disk,cd_disk,on_disk,total,cd_size,cd_start,comment = struct.unpack_from('<4H2IH',tail,pos+4)
    _require(disk==cd_disk==0 and 0<on_disk==total<=2050 and cd_size<=2*MIB
             and len(tail)-pos==22+comment and cd_start+cd_size+22+comment==size,
             'Estrutura ZIP inválida, dividida ou extensa demais.')
    return total


def _entries(archive, expected):
    entries = {}
    seen = set()
    size = 0
    manifests = []
    _require(len(archive.infolist())==expected, 'Contagem de entradas ZIP inválida.')
    for member in archive.infolist():
        name = member.orig_filename
        _require(name==member.filename and '\x00' not in name, 'Nome inválido dentro do ZIP.')
        directory = member.is_dir()
        path = name[:-1] if directory else name
        parts = _parts(path,7)
        key = unicodedata.normalize('NFKC',path).casefold()
        _require(key not in seen, 'Entrada duplicada dentro do ZIP.')
        seen.add(key)
        mode = stat.S_IFMT(member.external_attr >> 16)
        _require(mode in (0, stat.S_IFDIR if directory else stat.S_IFREG) and
                 not (member.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT),
                 'O pacote não pode conter links nem arquivos especiais.')
        _require(not member.flag_bits & 1 and member.compress_type in
                 (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                 'Use ZIP sem senha e com compressão padrão.')
        _require((not directory or member.file_size==0) and 0 <= member.file_size <= MAX_AUDIO
                 and member.file_size <= max(MIB, member.compress_size*1100), 'Entrada ZIP inválida ou grande demais.')
        size += member.file_size
        _require(size <= MAX_ZIP, 'O ZIP ultrapassa 768 MiB após descompactar.')
        if directory:
            continue
        entries[path] = member
        if len(parts)<=2 and parts[-1] in ('project.json','config.json'):
            manifests.append(path)
    _require(len(manifests)==1, 'O ZIP deve conter apenas um project.json ou config.json na raiz ou na pasta do projeto.')
    return manifests[0], entries


def _from_zip(file, root):
    count = _preflight(file)
    with zipfile.ZipFile(file) as archive, TemporaryDirectory(prefix='travessia-zip-') as name:
        tmp = Path(name)
        manifest, entries = _entries(archive,count)
        prefix = manifest[:-len(manifest.rsplit('/',1)[-1])]
        meta = entries[manifest]
        _require(0<meta.file_size<=MAX_JSON, 'Descrição do projeto vazia ou acima de 4 MiB.')
        document = _manifest(archive.read(meta))
        _require('imagens' in document and 'cenas' in document, 'O ZIP não contém um projeto do Travessia.')
        if manifest.endswith('config.json'):
            _v13(document)

        def source(path, role):
            member = entries.get(prefix+path)
            _require(member is not None, f'Mídia ausente no pacote: {path}')
            bound = MAX_AUDIO if role=='audio' else MAX_IMAGE
            _require(0<member.file_size<=bound, 'Mídia vazia ou grande demais no ZIP.')
            target = tmp / (uuid.uuid4().hex + Path(path).suffix.lower())
            _require(shutil.disk_usage(tmp).free > member.file_size+32*MIB,
                     'Não há espaço temporário suficiente para abrir o ZIP.')
            with archive.open(member) as src, target.open('xb') as dst:
                copied = 0
                while block := src.read(256*1024):
                    copied += len(block)
                    _require(copied <= member.file_size, 'Entrada maior que a declarada pelo ZIP.')
                    dst.write(block)
                _require(copied==member.file_size, 'Mídia truncada no ZIP.')
            return target

        return _load(document,source,root,tmp)


_TIME = r'(\d{1,2}):([0-5]\d):([0-5]\d)[.,](\d{3})'
_RANGE = re.compile(r'(?m)^'+_TIME+r'[ \t]*-->[ \t]*'+_TIME+r'[^\n]*\n')


def _srt(file):
    _require(0<_stat(file).st_size<=MAX_JSON, 'Use um SRT de até 4 MiB.')
    raw = file.read_bytes()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp1252')

    def seconds(parts):
        h,m,s,ms = map(int,parts)
        return h*3600+m*60+s+ms/1000

    words = []
    normalized = text.replace('\r\r\n','\n').replace('\r\n','\n').replace('\r','\n')
    for block in re.split(r'\n[ \t]*\n+', normalized):
        m = _RANGE.search(block)
        if not m:
            continue
        a,b = seconds(m.groups()[:4]), seconds(m.groups()[4:])
        tokens = re.sub(r'<[^>\n]{0,140}>','',block[m.end():]).split(None,MAX_WORDS)
        if not tokens or b<=a:
            continue
        _require(len(tokens)+len(words)<=MAX_WORDS, 'O SRT excede 12.000 palavras.')
        step = (b-a)/len(tokens)
        for i,token in enumerate(tokens):
            words.append(dict(texto=token, inicio=a+i*step, fim=a+(i+1)*step))
    _require(words, 'Não encontrei intervalos válidos no arquivo SRT.')
    return _words(words)


def upload(file: Path, name: str, root: Path) -> dict:
    """Importa arquivos escolhidos pelo usuário sem executar scripts do pacote."""
    with _invalid('Não foi possível importar o arquivo. Confira o conteúdo e o espaço disponível.'):
        _root(root)
        file = Path(file)
        _stat(file)
        _parts(name,1)
        ext = Path(name).suffix.lower()
        if ext == '.zip':
            return {'config':_from_zip(file,root)}
        if ext == '.srt':
            return {'palavras':_srt(file)}
        with TemporaryDirectory(prefix='travessia-midia-') as tmp:
            if ext in IMAGES:
                _verify_image(file,ext)
                seconds=0.
            elif ext in AUDIO:
                wav = Path(tmp)/'audio.wav'
                seconds = _to_wav(file,ext,wav)
                ext,file = '.wav',wav
            else:
                raise ValueError('Tipo de arquivo não suportado pelo Travessia.')
            path = _unique_path(file,name,ext)
            _commit(root,{path:file})
            return {'path':path,'duration':seconds}


def export(config: dict, root: Path, out: Path) -> None:
    """Grava apenas a sequência, suas mídias, máscaras e uma faixa WAV compatível."""
    with _invalid('Falha ao exportar o ZIP. Confira o espaço em disco.'):
        result = clean(config,root)
        _require(result['cenas'], 'Adicione ao menos uma cena antes de exportar o ZIP.')
        used = sorted({c['imagem'] for c in result['cenas']})
        index = {old:i for i,old in enumerate(used)}
        result['imagens'] = [result['imagens'][i] for i in used]
        result['centros'] = {str(index[int(k)]):v for k,v in result['centros'].items() if int(k) in index}
        sources = {p:media(root,p) for p in result['imagens']}
        for c in result['cenas']:
            c['imagem'] = index[c['imagem']]
            if p := c.get('mapa_local'):
                sources[p] = media(root,p)
            for item in [c, *c.get('objetos',[])]:
                if p := item.get('mascara'):
                    sources[p] = media(root,p)
        with TemporaryDirectory(prefix='travessia-pacote-') as tmp:
            if audio := result.get('audio'):
                wav = Path(tmp)/'audio.wav'
                _to_wav(media(root,audio),Path(audio).suffix.lower(),wav)
                result['audio'] = _unique_path(wav,audio,'.wav')
                sources[result['audio']] = wav
            payload = _json(result)
            _require(sum(f.stat().st_size for f in sources.values()) + len(payload) <= MAX_ZIP,
                     'Reduza o projeto para até 768 MiB antes de exportar o ZIP.')
            with _atomic(out) as target, zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED,
                                                          compresslevel=3, allowZip64=False) as archive:
                archive.writestr('project.json',payload)
                for rel,path in sources.items():
                    archive.write(path,rel)
