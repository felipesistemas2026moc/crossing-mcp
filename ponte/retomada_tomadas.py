"""Reaproveita MP4s da mesma biblioteca. O chamador identifica o plano e suas dependências."""
from __future__ import annotations

from contextlib import contextmanager
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time
import uuid

import cache_cenas as privado
import filme as f
import midia


_PASTA = '.cache-tomadas'
_MIB = 1024**2
_VALIDADE_NS = 24 * 3600 * 10**9
_MAX_ITENS = 512
_CHAVE = re.compile('[0-9a-f]{64}')
_ARQUIVO = re.compile(r'[a-zA-Z0-9_-]{96}\.mp4')
_PARCIAL = re.compile(r'\.([0-9a-f]{32})\.part')


def chave(dados: dict) -> str:
    """UTF-8 canônico local. A ordem de uma sequência de tomadas é significativa."""
    if not isinstance(dados, dict):
        raise TypeError('Informe os dados da tomada.')
    texto = json.dumps(dados, ensure_ascii=False, sort_keys=True, allow_nan=False,
                       separators=(',', ':'))
    return hashlib.sha256(texto.encode('utf-8')).hexdigest()


def _limite():
    return max(0, min(256, int(os.getenv('TRAVESSIA_CACHE_MIB', '256')),
                      int(os.getenv('CROSSING_TOMADAS_MIB', '256')))) * _MIB


def _validar(condicao):
    if not condicao:
        raise ValueError('Tomada indisponível.')


def _local(path, pasta=False):
    _validar(path.is_absolute() and not str(path).startswith(('//', '\\\\')))
    st = path.lstat()
    _validar((stat.S_ISDIR(st.st_mode) if pasta else stat.S_ISREG(st.st_mode) and st.st_nlink == 1)
             and not getattr(st, 'st_file_attributes', 0) & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024)
             and path.resolve(strict=True) == path)
    return st


def _identidade(st):
    # No Windows o significado de st_ctime difere entre fstat e lstat.
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


@contextmanager
def _ler(path, st):
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(path, flags), 'rb', buffering=0) as arq:
        _validar(_identidade(os.fstat(arq.fileno())) == _identidade(st))
        yield arq
        _validar(_identidade(os.fstat(arq.fileno())) == _identidade(st)
                 and _identidade(_local(path)) == _identidade(st))


def _video(arq):
    """Confirma o contêiner e decodifica uma imagem sem permitir fontes externas."""
    inicio = arq.read(12)
    _validar(inicio[4:8] == b'ftyp' and inicio[8:] not in (b'qt  ', b'M4A '))
    arq.seek(0)
    cmd = midia.BASE + [
        '-protocol_whitelist', 'fd', '-f', 'mov', '-enable_drefs', '0',
        '-use_absolute_path', '0', '-threads', '1', '-max_pixels', str(8192*4320),
        '-max_alloc', '268435456', '-i', 'fd:', '-map', '0:V:0', '-an',
        '-frames:v', '1', '-threads', '1', '-s', '2x2', '-pix_fmt', 'rgb24',
        '-f', 'rawvideo', 'pipe:1']
    res = subprocess.run(cmd, stdin=arq, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         timeout=15, creationflags=midia.FLAGS)
    _validar(res.returncode == 0 and len(res.stdout) == 12)
    arq.seek(0)


def _copiar(entrada, saida, tamanho, id_tomada, instante):
    # A soma cobre os bytes e também a associação com o plano e a data.
    soma = hashlib.sha256(b'CrossingShot1\0' + bytes.fromhex(id_tomada) + instante.to_bytes(8, 'big'))
    restante = tamanho
    while restante:
        bloco = entrada.read(min(restante, _MIB))
        _validar(bloco)
        soma.update(bloco)
        saida.write(bloco)
        restante -= len(bloco)
    _validar(not entrada.read(1))
    saida.flush()
    os.fsync(saida.fileno())
    return soma.hexdigest()


def _nome(ident, instante, digest):
    # O nome compacto evita exceder MAX_PATH em bibliotecas aninhadas no Windows.
    bruto = bytes.fromhex(ident) + instante.to_bytes(8, 'big') + bytes.fromhex(digest)
    return base64.urlsafe_b64encode(bruto).decode('ascii') + '.mp4'


def _inventario(raiz, dono, limite):
    agora = time.time_ns()
    itens = []
    for path in raiz.iterdir():
        if _PARCIAL.fullmatch(path.name):
            # O único escritor possui a trava. Uma parcial anterior foi interrompida.
            privado._verificar(path, dono)
            path.unlink()
            continue
        nome = _ARQUIVO.fullmatch(path.name)
        if not nome:
            continue
        st = privado._verificar(path, dono)
        bruto = base64.urlsafe_b64decode(path.stem)
        ident, criado, digest = bruto[:32].hex(), int.from_bytes(bruto[32:40], 'big'), bruto[40:].hex()
        if (not 0 < st.st_size <= limite or not 0 <= agora-criado < _VALIDADE_NS
                or agora-st.st_mtime_ns >= _VALIDADE_NS):
            path.unlink()
        else:
            itens.append((criado, path, ident, digest, st))
    itens.sort()
    total = sum(item[4].st_size for item in itens)
    while total > limite or len(itens) > _MAX_ITENS:
        _, path, _, _, st = itens.pop(0)
        path.unlink()
        total -= st.st_size
    return itens


@contextmanager
def _area(ident, path, escrita):
    _validar(isinstance(ident, str) and _CHAVE.fullmatch(ident))
    limite = _limite()
    _validar(limite and path.suffix.lower() == '.mp4' and ':' not in path.name
             and path.is_absolute() and _PASTA not in path.parts)
    _local(path.parent, pasta=True)
    # f.HOME pode ser uma Biblioteca baseada em ContextVar. Nunca armazenar
    # a raiz em variável de módulo ou usar o diretório de outro usuário.
    home = Path(os.fspath(f.HOME))
    _local(home, pasta=True)
    raiz = home / _PASTA
    dono = privado._usuario()
    if escrita:
        privado._criar_pasta(raiz)
    privado._verificar(raiz, dono, pasta=True)
    with privado._travar(raiz/'controle', dono):
        yield raiz, dono, limite, _inventario(raiz, dono, limite)


@contextmanager
def _temporario(pasta):
    path = pasta / ('.' + uuid.uuid4().hex + '.part')
    arq = privado._exclusivo(path)
    try:
        yield path, arq
    finally:
        arq.close()
        path.unlink(missing_ok=True)


def guardar(chave: str, origem: Path) -> bool:
    """Grava uma cópia privada completa. Um cache ocupado ou indisponível é opcional."""
    try:
        origem = Path(origem)
        with _area(chave, origem, True) as (raiz, dono, limite, itens):
            st = _local(origem)
            _validar(0 < st.st_size <= limite)
            with _temporario(raiz) as (tmp, saida):
                with _ler(origem, st) as entrada:
                    _video(entrada)
                    agora = time.time_ns()
                    with saida:
                        digest = _copiar(entrada, saida, st.st_size, chave, agora)
                privado._verificar(tmp, dono)
                nome = raiz / _nome(chave, agora, digest)
                # Enquanto a trava está mantida não há leitores de uma versão parcial.
                total = st.st_size + sum(item[4].st_size for item in itens)
                quantidade = len(itens) + 1
                os.replace(tmp, nome)
                for _, path, ident, _, antigo in sorted(itens, key=lambda item: item[2] != chave):
                    if ident != chave and total <= limite and quantidade <= _MAX_ITENS:
                        break
                    if path != nome:
                        path.unlink()
                    total -= antigo.st_size
                    quantidade -= 1
                return True
    except Exception:
        return False


def recuperar(chave: str, destino: Path) -> bool:
    """Publica uma cópia independente, verificada e sem substituir arquivo existente."""
    try:
        destino = Path(destino)
        with _area(chave, destino, False) as (_, dono, _, itens):
            _validar(not os.path.lexists(destino))
            for instante, path, ident, digest, st in reversed(itens):
                if ident != chave:
                    continue
                with _temporario(destino.parent) as (tmp, saida):
                    with _ler(path, st) as entrada, saida:
                        calculado = _copiar(entrada, saida, st.st_size, chave, instante)
                    if calculado != digest:
                        path.unlink()
                        return False
                    privado._verificar(tmp, dono)
                    if os.name == 'nt':
                        os.rename(tmp, destino)  # No Windows falha se já existe.
                    else:
                        os.link(tmp, destino, follow_symlinks=False)
                    return True
    except Exception:
        return False
    return False
