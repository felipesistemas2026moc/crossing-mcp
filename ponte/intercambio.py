"""Entrada de arte e áudio. O cliente fornece só o conteúdo, nunca um caminho de destino."""
import base64
import binascii
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import wave

from PIL import Image, ImageOps
import imageio_ffmpeg

import filme as f


LIMITE = 16 * 1024**2
BASE64_MAX = 4*((LIMITE+2)//3)
NORMALIZADO_MAX = 64 * 1024**2
DURACAO_MAX = 1800
_VAGA = threading.BoundedSemaphore(1)


def _decodificar(texto):
    if not isinstance(texto,str) or not texto or len(texto)>BASE64_MAX:
        raise ValueError('Envie base64 simples de um arquivo não vazio de até 16 MiB.')
    try:
        dados = base64.b64decode(texto,validate=True)
    except (binascii.Error,ValueError) as exc:
        raise ValueError('Base64 inválido. Não inclua URL, prefixo data: ou quebras de linha.') from exc
    if not 0<len(dados)<=LIMITE:
        raise ValueError('O arquivo precisa ter de 1 byte a 16 MiB.')
    return dados


def _imagem(dados,pasta):
    opcoes = ('PNG','JPEG','WEBP')
    destino = pasta/'arte.png'
    try:
        with Image.open(io.BytesIO(dados),formats=opcoes) as img:
            if max(img.size)>8192 or img.width*img.height>20_000_000:
                raise ValueError('Imagem acima de 20 megapixels ou 8192 pixels por lado.')
            if getattr(img,'n_frames',1)!=1 or getattr(img,'is_animated',False):
                raise ValueError('Envie um quadro estático.')
            img.verify()
        with Image.open(io.BytesIO(dados),formats=opcoes) as img:
            img.load()
            ImageOps.exif_transpose(img,in_place=True)
            modo = 'RGBA' if img.has_transparency_data else 'RGB'
            limpa = img.convert(modo)
            limpa.info.clear()
            limpa.save(destino,format='PNG',compress_level=3)
            return destino,dict(largura=limpa.width,altura=limpa.height,transparencia=modo=='RGBA')
    except (Image.DecompressionBombError,OSError,SyntaxError,TypeError,EOFError,OverflowError) as exc:
        raise ValueError('Envie uma imagem estática PNG, JPEG ou WEBP válida.') from exc


def _wav(dados,pasta):
    destino = pasta/'voz.wav'
    try:
        with wave.open(io.BytesIO(dados),'rb') as src:
            n,taxa,canais,b = src.getnframes(),src.getframerate(),src.getnchannels(),src.getsampwidth()
            if not (src.getcomptype()=='NONE' and 1<=canais<=2 and 1<=b<=4
                    and 8000<=taxa<=192000 and 0<n<=taxa*DURACAO_MAX and n*b*canais<=LIMITE):
                raise ValueError('Use WAV PCM mono ou estéreo, de 8 a 192 kHz e até 30 minutos.')
            pcm = src.readframes(n)
            if len(pcm)!=n*b*canais:
                raise ValueError('WAV incompleto.')
        with wave.open(str(destino),'wb') as out:
            out.setparams((canais,b,taxa,n,'NONE','NONE'))
            out.writeframes(pcm)
        return destino,dict(duracao_s=round(n/taxa,5),canais=canais,taxa_hz=taxa)
    except (wave.Error,EOFError,OSError,OverflowError,RuntimeError) as exc:
        raise ValueError('Não foi possível validar o WAV PCM.') from exc


def _formato(dados):
    if dados[4:8]==b'ftyp':
        return 'mov'
    if dados.startswith(b'fLaC'):
        return 'flac'
    if dados.startswith(b'OggS'):
        return 'ogg'
    if dados.startswith(b'ID3'):
        return 'mp3'
    if len(dados)>2 and dados[0]==255 and dados[1]&224==224:
        return 'aac' if dados[1]&6==0 else 'mp3'
    raise ValueError('Envie WAV PCM, MP3, M4A, AAC ADTS, FLAC ou Ogg (Vorbis ou Opus).')


def _audio(dados,pasta):
    if dados[:4]==b'RIFF' and dados[8:12]==b'WAVE':
        return _wav(dados,pasta)
    formato = _formato(dados)
    entrada,destino = pasta/'entrada.bin',pasta/'audio.flac'
    entrada.write_bytes(dados)
    # O descritor regular permite seek em M4A com índice no fim. Só fd é aceito
    # na entrada, sem URLs, caminhos, listas de reprodução ou referências externas.
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-hide_banner','-loglevel','error',
           '-xerror','-max_alloc','67108864','-threads','1','-protocol_whitelist','fd',
           '-f',formato,'-vn','-sn','-dn']
    if formato=='mov':
        cmd += ['-enable_drefs','0','-use_absolute_path','0']
    cmd += ['-i','fd:','-map','0:a:0','-map_metadata','-1','-map_chapters','-1',
            '-vn','-sn','-dn','-ac','2','-ar','48000','-sample_fmt','s16','-threads','1',
            '-c:a','flac','-compression_level','2','-t',str(DURACAO_MAX+1),
            '-fs',str(NORMALIZADO_MAX+1),'-n',str(destino)]
    try:
        with entrada.open('rb') as src:
            subprocess.run(cmd,stdin=src,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           cwd=pasta,timeout=35,check=True)
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError('Falha ao decodificar áudio local. Confira o formato ou envie WAV PCM.') from exc
    with destino.open('rb') as out:
        cab = out.read(42)
    # STREAMINFO produzido pelo codificador local. O limite cobre inclusive
    # arquivos muito comprimidos que se expandem para horas de silêncio.
    n = int.from_bytes(cab[18:26],'big') & ((1<<36)-1)
    if len(cab)!=42 or cab[:4]!=b'fLaC' or cab[4]&127 or not 0<n<=48000*DURACAO_MAX:
        raise ValueError('Áudio vazio ou acima de 30 minutos.')
    return destino,dict(duracao_s=round(n/48000,5),canais=2,taxa_hz=48000)


def importar_midia(dados_base64:str,tipo:str) -> dict:
    """Registra uma imagem estática ou áudio de até 16 MiB e devolve o nome relativo em fonte."""
    if tipo not in ('imagem','audio'):
        raise ValueError('Use tipo imagem ou audio.')
    if not _VAGA.acquire(blocking=False):
        raise ValueError('Importação em andamento. Tente novamente ao concluir.')
    try:
        dados = _decodificar(dados_base64)
        with tempfile.TemporaryDirectory(prefix='Crossing-midia-') as tmp:
            ler = _imagem if tipo=='imagem' else _audio
            origem,meta = ler(dados,Path(tmp))
            tamanho = origem.stat().st_size
            if not 0<tamanho<=NORMALIZADO_MAX:
                raise ValueError('A mídia normalizada passa de 64 MiB. Envie um trecho menor.')
            destino = f.pasta('midia')/('entrada-'+f.uid()+origem.suffix)
            fd = os.open(destino,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,'O_BINARY',0),0o600)
            try:
                with os.fdopen(fd,'wb') as out, origem.open('rb') as src:
                    shutil.copyfileobj(src,out,length=1024*1024)
            except BaseException:
                destino.unlink(missing_ok=True)
                raise
            return dict(fonte='midia/'+destino.name,tipo=tipo,bytes=tamanho,bytes_recebidos=len(dados),**meta)
    finally:
        _VAGA.release()
