"""Nova mixagem de um MP4 da biblioteca, preservando seus pacotes de vídeo."""
from __future__ import annotations

from hashlib import sha256
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import filme as f
import midia


HZ = 48000
SEGUNDOS = 1800
MAX_QUADROS = SEGUNDOS * 120
MIB = 1024 ** 2
ID = re.compile(r'[0-9a-f]{16}')


def _numero(valor, nome, teto):
    if (type(valor) not in (int, float) or not 0 <= valor <= teto
            or not math.isfinite(valor)):
        raise ValueError(f'{nome} deve estar entre 0 e {teto}.')
    return float(valor)


def _arquivo(nome, tipos):
    if not isinstance(nome, str) or not 0 < len(nome) <= 220:
        raise ValueError('Informe um nome de arquivo válido da biblioteca.')
    return f.recurso(nome, tipos)


def _video(nome):
    """Só reutiliza a exportação da mesma revisão, sem seguir versões vizinhas."""
    if not isinstance(nome, str) or not ID.fullmatch(nome):
        return _arquivo(nome, ('.mp4',))
    registro = f.registro(nome)
    if not registro.is_file() or not 0 < registro.stat().st_size <= MIB:
        raise ValueError('Projeto não encontrado.')
    # O MP4 é autossuficiente mesmo quando um dos ativos da montagem saiu
    # da biblioteca. Consultar o histórico não exige reabrir todas as cenas.
    mais_recente = None
    instante = -1
    for arquivo in f.pasta('tarefas').glob('*.json'):
        if not ID.fullmatch(arquivo.stem) or arquivo.resolve() != arquivo:
            continue
        try:
            info = arquivo.stat()
            if (not arquivo.is_file() or info.st_size > 4*MIB
                    or info.st_mtime_ns <= instante):
                continue
            doc = json.loads(arquivo.read_bytes())
            if not isinstance(doc, dict) or doc.get('estado') != 'concluida':
                continue
            resultado = doc.get('resultado')
            if not isinstance(resultado, dict):
                continue
            if resultado.get('projeto', doc.get('projeto')) != nome:
                continue
            fonte = resultado.get('fonte')
            if not isinstance(fonte, str) or not fonte.startswith('exportados/'):
                continue
            mais_recente = _arquivo(fonte, ('.mp4',))
            instante = info.st_mtime_ns
        except (OSError, ValueError, RecursionError):
            continue
    if mais_recente is None:
        raise ValueError('Exporte esta versão do projeto uma vez ou informe o MP4 da biblioteca.')
    return mais_recente


def _ffmpeg(args, prazo, mensagem, capturar=False):
    try:
        proc = subprocess.run(midia.BASE + args, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE if capturar else subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, creationflags=midia.FLAGS,
                              timeout=prazo)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError('Tempo de processamento do áudio esgotado.') from exc
    if proc.returncode:
        raise ValueError(mensagem)
    return proc.stdout


def _medir(arquivo, audio=False):
    """Obtém o fim real do fluxo pela maior soma de PTS e duração.

    O relógio do contêiner pode incluir música mais longa que o vídeo. O
    muxer framecrc registra pacotes sem decodificá-los e não imprime tags
    livres do usuário. Os limites de pacotes e bytes também valem para a
    inspeção do MP4 final. A primeira capa embutida não é um fluxo visual.
    """
    tipo = 'a:0' if audio else 'V:0'
    limite = MAX_QUADROS if not audio else SEGUNDOS*60
    erro = 'Não foi possível medir o áudio AAC.' if audio else 'MP4 inválido ou sem vídeo.'
    args = midia.entrada(arquivo) + [
        '-map', '0:'+tipo, '-c', 'copy', '-frames', str(limite+1),
        '-fs', str(64*MIB), '-f', 'framecrc', 'pipe:1']
    prazo = 45 + arquivo.stat().st_size // (12*MIB)
    dados = _ffmpeg(args, prazo, erro, True)
    base = re.search(rb'^#tb 0:\s*(\d+)/(\d+)', dados, re.M)
    if not base or not int(base[1]) or not int(base[2]) or len(dados) >= 64*MIB:
        raise ValueError(erro)
    if not audio:
        tamanho = re.search(rb'^#dimensions 0:\s*(\d+)x(\d+)', dados, re.M)
        if not tamanho or not 0 < int(tamanho[1])*int(tamanho[2]) <= 8192*4320:
            raise ValueError('Resolução de vídeo inválida ou acima do limite.')
    fim = quantidade = 0
    assinatura = sha256()
    for linha in dados.splitlines():
        if linha.startswith(b'#'):
            continue
        partes = linha.split(b',', 6)
        if len(partes) < 6:
            raise ValueError(erro)
        pts, duracao = int(partes[2]), int(partes[3])
        if duracao <= 0:
            raise ValueError('Fluxo sem durações de pacote válidas.')
        fim = max(fim, pts+duracao)
        quantidade += 1
        assinatura.update(partes[4].strip()+b','+partes[5].strip()+b'\n')
    segundos = fim * int(base[1]) / int(base[2])
    if not 0 < segundos <= SEGUNDOS + (.05 if audio else 0) or quantidade > limite:
        raise ValueError('O vídeo precisa ter duração válida e até 30 minutos.')
    return round(segundos*HZ), quantidade, assinatura.digest()


def _validar_audio(arquivo, nome, repetir):
    # Testar um trecho decodificável evita confiar na extensão ou em tags.
    dados = _ffmpeg(midia.entrada(arquivo) + [
        '-map', '0:a:0', '-t', '0.1', '-ar', str(HZ), '-ac', '1',
        '-f', 's16le', '-fs', '32768', 'pipe:1'], 20,
        f'Não foi possível ler o áudio de {nome}.', True)
    if not dados or repetir and len(dados) < 2*HZ*.04:
        raise ValueError(f'Áudio vazio ou curto demais para {nome}.')


def _grafo(video, camadas, n, atraso, ducking):
    args = ['-filter_complex_threads', '1', *midia.entrada(video)]
    filtros = []
    indice = 0
    segundos = n/HZ
    for nome, (caminho, ganho) in camadas.items():
        repetir = nome in ('trilha', 'ambiente')
        _validar_audio(caminho, nome, repetir)
        if nome == 'original':
            entrada = 0
        else:
            indice += 1
            entrada = indice
            if repetir:
                args += ['-stream_loop', '-1']
            args += ['-t', f'{segundos+.1:.9f}', *midia.entrada(caminho)]
        deslocamento = atraso if nome == 'voz' else 0
        cadeia = (f'[{entrada}:a:0]aresample={HZ},'
                  'aformat=sample_fmts=fltp:channel_layouts=stereo,'
                  f'atrim=end_sample={n-deslocamento},asetpts=N/SR/TB,volume={ganho:.9f}')
        if deslocamento:
            cadeia += f',adelay={deslocamento}S:all=1'
        filtros.append(cadeia+f',apad=whole_len={n},atrim=end_sample={n}[{nome}]')

    def combinar(fontes):
        sinais = ''.join(f'[{nome}]' for nome in fontes)
        if len(fontes) == 1:
            return sinais + 'anull'
        return sinais + f'amix=inputs={len(fontes)}:duration=longest:normalize=0'

    fundo = [k for k in camadas if k in ('trilha', 'ambiente')]
    aplicar = bool(ducking and fundo and 'voz' in camadas)
    sinais = list(camadas)
    if aplicar:
        # A chave contém o atraso inicial e o silêncio após a última frase.
        # Os efeitos e o som do MP4 têm faders próprios, fora do compressor.
        filtros.extend([combinar(fundo)+'[fundo]',
                        '[voz]asplit=2[locucao][chave]',
                        '[fundo][chave]sidechaincompress=threshold=0.022:ratio=5:'
                        'attack=12:release=340:knee=4:detection=rms[reduzido]'])
        sinais = ['reduzido','locucao'] + [k for k in ('efeitos','original') if k in camadas]
    filtros.append(combinar(sinais) + ',alimiter=limit=0.90:level=0:latency=1,'
                   f'apad=whole_len={n},atrim=end_sample={n},asetpts=N/SR/TB[mix]')
    args += ['-filter_complex', ';'.join(filtros), '-map', '0:V:0', '-map', '[mix]',
             '-map_chapters', '-1', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
             '-ar', str(HZ), '-ac', '2', '-movflags', '+faststart']
    return args, aplicar


def _medir_lufs(args,prazo):
    # FFmpeg writes the measurements after the last decoded sample.
    cmd=midia.BASE+['-loglevel','info','-nostats']+args+['-map_metadata','-1','-f','null','-']
    try:
        proc=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                            timeout=prazo,creationflags=midia.FLAGS)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError('Prazo para medir o volume esgotado.') from exc
    texto=proc.stderr[-4096:].decode('utf8','replace')
    blocos=re.findall(r'\{\s*"input_i"[^{}]{1,1700}\}',texto)
    if proc.returncode or not blocos:raise ValueError('Não foi possível medir a sonoridade da mixagem.')
    doc=json.loads(blocos[-1])
    def valor(k):
        x=float(doc[k])
        return x if math.isfinite(x) else None
    return dict(lufs=valor('input_i'),pico_dbtp=valor('input_tp'),faixa_lu=valor('input_lra'))


def _nivelar(args,alvo,prazo):
    if type(alvo) not in (float,int) or not -30<=alvo<=-12:
        raise ValueError('Escolha alvo_lufs entre -30 e -12.')
    pos=args.index('-filter_complex')+1
    grafo=args[pos].removesuffix('[mix]')
    medida=_medir_lufs(args[:pos]+[grafo+',aformat=sample_rates=48000:channel_layouts=stereo,aresample=192000,loudnorm=print_format=json[teste]','-map','[teste]'],prazo)
    avisos=[]
    ganho=0.
    if medida['lufs'] is None or medida['pico_dbtp'] is None or medida['lufs']<=-65:
        avisos.append('Sinal curto, silencioso ou muito baixo. Ganho original mantido.')
    else:
        # A static gain preserves the voice-to-background ratio and avoids pumping.
        ganho=round(min(alvo-medida['lufs'],-1.5-medida['pico_dbtp'],18.),3)
        if ganho<alvo-medida['lufs']-.2:
            avisos.append('Ganho limitado por pico ou ruído. Revise os níveis das faixas.')
    args[pos]=grafo+f',volume={ganho}dB[mix]'
    return dict(alvo_lufs=alvo,ganho_db=ganho,antes=medida,avisos=avisos)


def mixar(video: str, trilha: str | None = None, ambiente: str | None = None,
          efeitos: str | None = None, voz: str | None = None, volume_trilha: float = .35,
          volume_ambiente: float = .2, volume_efeitos: float = .8, volume_voz: float = 1.,
          volume_original: float = 0., inicio_voz: float = 0., ducking: bool = True, alvo_lufs: float | None = None) -> dict:
    """Cria outro MP4 usando a imagem do original ou da última exportação do projeto.

    Trilha e ambiente repetem. Efeitos são uma pista já sincronizada. A voz
    entra em inicio_voz segundos. Volume zero remove a respectiva camada.
    """
    if not isinstance(ducking, bool):
        raise ValueError('ducking deve ser verdadeiro ou falso.')
    atraso = round(_numero(inicio_voz, 'inicio_voz', SEGUNDOS)*HZ)
    if atraso and voz is None:
        raise ValueError('Informe a voz para indicar o início da fala.')
    origem = _video(video)
    camadas = {}
    for nome, arq, volume in [('trilha', trilha, volume_trilha),
                              ('ambiente', ambiente, volume_ambiente),
                              ('efeitos', efeitos, volume_efeitos),
                              ('voz', voz, volume_voz)]:
        ganho = _numero(volume, 'volume_'+nome, 2)
        if arq is not None:
            caminho = _arquivo(arq, f.AUDIOS)
            if ganho:
                camadas[nome] = (caminho, ganho)
    original = _numero(volume_original, 'volume_original', 2)
    if original:
        camadas['original'] = (origem, original)
    if not camadas:
        raise ValueError('Informe uma faixa com volume positivo ou aumente volume_original.')
    n, quadros, assinatura = _medir(origem)
    if atraso >= n:
        raise ValueError('Início da voz fora do vídeo.')
    args, aplicado = _grafo(origem, camadas, n, atraso, ducking)
    prazo=max(90,2*n/HZ)
    nivel=_nivelar(args,alvo_lufs,prazo) if alvo_lufs is not None else None
    destino = f.pasta('exportados')/('mix-'+f.uid()+'.mp4')
    limite = min(65536*MIB, origem.stat().st_size+16*MIB+n)
    with tempfile.TemporaryDirectory(prefix='crossing-mix-') as pasta:
        tmp = Path(pasta)
        if min(shutil.disk_usage(d).free for d in (tmp, destino.parent)) < limite+24*MIB:
            raise OSError('Espaço insuficiente para concluir a mixagem.')
        saida = tmp/'mix.mp4'
        _ffmpeg(args + ['-fs', str(limite), str(saida)], max(90, 2*n/HZ),
                'Não foi possível misturar as faixas no MP4.')
        if not 0 < saida.stat().st_size < limite:
            raise ValueError('A mistura excedeu o limite de tamanho.')
        if _medir(saida) != (n, quadros, assinatura):
            raise ValueError('Os pacotes de vídeo mudaram. O original foi preservado.')
        if abs(_medir(saida, audio=True)[0]-n) > 1024:
            raise ValueError('A nova faixa não acompanha a duração do vídeo.')
        _validar_audio(saida, 'saída', False)
        if nivel is not None:
            nivel['depois']=_medir_lufs(midia.entrada(saida)+['-map','0:a:0','-af','loudnorm=print_format=json'],prazo)
            pico=nivel['depois']['pico_dbtp']
            if pico is not None and pico> -1:nivel['avisos'].append('Pico final acima de -1 dBTP. Reduza os volumes.')
        fonte = midia.publicar(saida, destino)
    return dict(fonte=fonte, original=origem.relative_to(f.HOME).as_posix(),
                duracao=round(n/HZ, 6), quadros=quadros, video_copiado=True,
                sonoridade=nivel, ducking=aplicado, faixas=list(camadas), inicio_voz=atraso/HZ)
