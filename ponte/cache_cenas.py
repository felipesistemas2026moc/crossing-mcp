"""Cache local de cenas RGB antes dos rótulos, transições, fades e mixagem.

Cada arquivo é uma sequência sem perdas de diferenças modulares entre quadros.
Uma marca no fim confirma o fechamento da cena. Nada é desserializado como
código, e cada quadro tem tamanho, posição e integridade verificados na leitura.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import time
import zlib

import cv2 as cv
import numpy as np
import PIL

from desktop import engine_assets as assets
import cinema
import filme
import midia


MIB = 1024**2
VALIDADE = 7*86400
MAX_CENAS = 512
RAIZ = Path(__file__).resolve().parent
ARQUIVO = re.compile(r'cena-([a-f0-9]{64})\.tvc')
INICIO = struct.Struct('>8s32sI')
QUADRO = struct.Struct('>I32s')
TIPO = b'TVC17D01'
FIM = b'TVC17FIM'
COMPOSICAO = {'fonte', 'som', 'transicao', 'fusao', 'titulo', 'detalhe', 'legenda', 'posicao',
              'som_efeito', 'instante_efeito', 'volume_efeito'}


def _limite():
    try:
        return min(4096, max(0, int(os.environ.get('TRAVESSIA_CACHE_MIB', 1024))))
    except ValueError:
        return 1024


def _usuario(path=None):
    if os.name != 'nt':
        return str(os.geteuid() if path is None else path.lstat().st_uid)
    # O SID distingue usuários homônimos em máquinas ou domínios diferentes.
    import win32api
    import win32security as sec
    if path is None:
        token = sec.OpenProcessToken(win32api.GetCurrentProcess(), 8)  # TOKEN_QUERY
        try:
            sid = sec.GetTokenInformation(token, sec.TokenUser)[0]
        finally:
            token.Close()
    else:
        sid = sec.GetFileSecurity(str(path), sec.OWNER_SECURITY_INFORMATION).GetSecurityDescriptorOwner()
    return sec.ConvertSidToStringSid(sid)


def _verificar(path, dono, pasta=False):
    st = path.lstat()
    tipo = stat.S_ISDIR(st.st_mode) if pasta else stat.S_ISREG(st.st_mode) and st.st_nlink == 1
    if (not tipo or getattr(st, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 1024)
            or (os.name != 'nt' and st.st_mode & 0o077) or path.resolve() != path
            or _usuario(path) != dono):
        raise ValueError('Entrada de cache não pertence ao usuário ou foi redirecionada.')
    return st


def _atributos_windows():
    """Dono explícito nos objetos novos. Uma conta elevada pode ter um grupo como dono padrão."""
    import win32security as sec
    sid = _usuario()
    attr = sec.SECURITY_ATTRIBUTES()
    attr.bInheritHandle = False
    attr.SECURITY_DESCRIPTOR = sec.ConvertStringSecurityDescriptorToSecurityDescriptor(
        'O:'+sid+'D:P(A;OICI;FA;;;'+sid+')(A;OICI;FA;;;SY)', sec.SDDL_REVISION_1)
    return attr


def _criar_pasta(path):
    if os.name != 'nt':
        path.mkdir(mode=0o700, exist_ok=True)
        return
    import win32file
    try:
        win32file.CreateDirectory(str(path), _atributos_windows())
    except win32file.error as e:
        if e.winerror != 183:raise


def _exclusivo(path):
    if os.name == 'nt':
        import msvcrt, win32file
        try:
            h=win32file.CreateFile(str(path),win32file.GENERIC_WRITE,0,_atributos_windows(),
                                   win32file.CREATE_NEW,win32file.FILE_ATTRIBUTE_NORMAL,None)
        except win32file.error as e:
            if e.winerror in (80,183):raise FileExistsError(path) from e
            raise
        raw=h.Detach()
        try:fd=msvcrt.open_osfhandle(raw,os.O_WRONLY|os.O_BINARY)
        except BaseException:
            win32file.CloseHandle(raw)
            raise
        return os.fdopen(fd,'wb')
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    return os.fdopen(os.open(path, flags, 0o600), 'wb')


def _travar(p, dono):
    try:
        with _exclusivo(p) as f:
            f.write(b'C')
    except FileExistsError:
        pass
    _verificar(p, dono)
    f = p.open('r+b', buffering=0)
    try:
        if f.read(2) != b'C':
            raise ValueError('Arquivo de controle inesperado.')
        f.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except BaseException:
        f.close()
        raise


def _soma(chave, n, bloco):
    h = hashlib.sha256(chave + struct.pack('>I', n))
    h.update(bloco)
    return h.digest()


def _identidade(p):
    s = p.stat()
    return s.st_dev, s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_size


@dataclass
class _Fluxo:
    chave: bytes
    arquivo: object
    gravando: bool
    proximo: int = 0
    anterior: object = None
    base: int = 0


class Cache:
    """Uma montagem por vez por usuário. Se ocupado, o motor segue normalmente."""
    def __init__(self, pista, reutilizar, cancel):
        self.pista = pista
        self.cancel = cancel
        self.relatorio = dict(solicitado=bool(reutilizar), ativo=False, motivo='Desativado',
            limite_mib=_limite(), acertos=0, quadros_reutilizados=0, quadros_calculados=0,
            gravadas=0, removidas=0, falhas=0, bytes_em_disco=0, bytes_lidos=0, bytes_gravados=0)
        self.limite = self.relatorio['limite_mib']*MIB
        self.trava = None
        self.registros = {}
        self.fluxos = {}
        self.hashes = {}

    def __enter__(self):
        if not self.relatorio['solicitado'] or not self.limite:
            return self
        try:
            self.dono = _usuario()
            conta = hashlib.sha256(self.dono.encode()).hexdigest()[:20]
            self.raiz = filme.HOME/('.cache-cenas-'+conta)
            if filme.HOME.resolve() != filme.HOME or self.raiz.parent != filme.HOME:
                raise ValueError('Área redirecionada.')
            _criar_pasta(self.raiz)
            _verificar(self.raiz, self.dono, pasta=True)
            self.trava = _travar(self.raiz/'controle', self.dono)
            self._inventariar()
            self._espaco(0)
            # Reservar espaço para a saída e sua cópia enquanto o FFmpeg trabalha.
            p = self.pista
            self.reserva = max(256*MIB, 64*MIB + p.frames*p.w*p.h//16)
            self.disponivel = max(0, shutil.disk_usage(self.raiz).free-self.reserva)
            motivo = 'Disponível' if self.disponivel > INICIO.size else 'Somente leitura por espaço livre baixo'
            self.relatorio.update(ativo=True, motivo=motivo)
        except Exception:
            self.relatorio.update(motivo='Cache indisponível ou ocupado', falhas=1)
            self._liberar()
        return self

    def _liberar(self):
        if self.trava is not None:
            try:
                self.trava.close()
            except OSError:
                self.relatorio['falhas'] += 1
            self.trava = None

    def __exit__(self, *args):
        try:
            for i in list(self.fluxos):
                self._encerrar(i)
            self.relatorio['bytes_em_disco'] = self._total()
        finally:
            self._liberar()

    def _total(self):
        return sum(info[0] for info in self.registros.values())

    def _path(self, chave):
        return self.raiz / ('cena-'+chave.hex()+'.tvc')

    def _conferir(self, chave):
        p = self._path(chave)
        st = _verificar(p, self.dono)
        with p.open('rb') as f:
            tag, digest, count = INICIO.unpack(f.read(INICIO.size))
            if tag != TIPO or digest != chave or not 1 <= count <= 10800:
                raise ValueError('Arquivo alheio ao cache.')
            f.seek(-len(FIM), os.SEEK_END)
            completo = f.read(len(FIM)) == FIM
        return st, completo

    def _inventariar(self):
        agora = time.time()
        for path in self.raiz.iterdir():
            m = ARQUIVO.fullmatch(path.name)
            if not m:
                continue
            chave = bytes.fromhex(m[1])
            try:
                st, completo = self._conferir(chave)
            except (OSError, ValueError, struct.error):
                continue
            self.registros[chave] = (st.st_size, st.st_mtime)
            if not completo or agora-st.st_mtime > VALIDADE:
                self._remover(chave)

    def _remover(self, chave):
        if chave not in self.registros or any(f.chave == chave for f in self.fluxos.values()):
            return
        try:
            self._conferir(chave)
            self._path(chave).unlink()
            del self.registros[chave]
            self.relatorio['removidas'] += 1
        except Exception:
            self.relatorio['falhas'] += 1

    def _espaco(self, tamanho, nova=False):
        def cabe():
            return self._total()+tamanho <= self.limite and len(self.registros)+nova <= MAX_CENAS
        if not cabe():
            for chave in sorted(self.registros, key=lambda k: self.registros[k][1]):
                self._remover(chave)
                if cabe():
                    break
        return cabe()

    def _hash(self, p):
        p = Path(p)
        identidade = _identidade(p)
        k = (p, identidade)
        if k not in self.hashes:
            h = hashlib.sha256()
            with p.open('rb') as fp:
                while parte := fp.read(1024*1024):
                    if self.cancel():
                        raise InterruptedError('Exportação cancelada.')
                    h.update(parte)
            if identidade != _identidade(p):
                raise ValueError('Arquivo alterado durante a análise.')
            self.hashes[k] = h.hexdigest()
        return self.hashes[k]

    def _modelos(self, cena, digest):
        def modelo(*nomes):
            sig = assets.model(*nomes)
            return self._hash(sig[0]) if sig else None
        mapa = None
        if digest in assets.DEMO_IDS:
            arq = assets.DEMO/'depth'/f'{assets.DEMO_IDS.index(digest)}.png'
            if arq.is_file():
                mapa = self._hash(arq)
        info = {'mapa': mapa} if mapa else {'depth': modelo('depth-anything-v2-small.onnx')}
        foto = cinema.foto(cena)
        if foto['camadas'] and foto['tipo'] != 'estatica':
            info.update(u2=modelo('u2netp.onnx'), lama=modelo('lama_fp32.onnx', 'lama.onnx'))
        try:
            info['runtime'] = metadata.version('onnxruntime')
        except metadata.PackageNotFoundError:
            info['runtime'] = None
        return info

    def _chave(self, i):
        p = self.pista
        c = p.filme.cenas[i]
        path = c.arquivo()
        ref = p.filme.referencia_cor
        assinatura = dict(cena=c.model_dump(mode='json', exclude=COMPOSICAO),
                          saida=(p.w, p.h, p.fps, p.n[i], p.quality),
                          look=p.filme.look, referencia=self._hash(filme.recurso(ref)) if ref else None,
                          libs=(np.__version__, cv.__version__, PIL.__version__),
                          fonte=self._hash(path) if path else c.fonte)
        desktop = RAIZ.parent/'desktop'
        modulos = [RAIZ/'montagem.py', RAIZ/'cinema.py', desktop/'engine_fx.py']
        if c.fonte == '@acao':
            modulos.extend(RAIZ/n for n in ('acao.py','cinetica.py','telhado.py','corpo_acao.py','personagem.py'))
        elif c.fonte == '@vale':
            modulos.append(RAIZ/'paisagem.py')
        elif path is None:
            modulos.append(RAIZ/'cosmos.py')
        elif i in p.info:
            modulos.append(RAIZ/'midia.py')
            if getattr(c, 'estabilizar', False):
                modulos.append(RAIZ/'movimento.py')
            assinatura['ffmpeg'] = self._hash(shutil.which(midia.EXE) or midia.EXE)
        else:
            modulos += [desktop/'engine.py', desktop/'engine_assets.py']
            assinatura['modelos'] = self._modelos(c, assinatura['fonte'])
        assinatura['motor'] = [self._hash(path) for path in modulos]
        payload = json.dumps(assinatura, sort_keys=True, separators=(',', ':'), allow_nan=False)
        return hashlib.sha256(TIPO+payload.encode()).digest()

    def _iniciar(self, i):
        # A boca depende da voz e do SRT no instante absoluto do filme.
        # A animação do apresentador fica fora do cache persistente.
        if self.pista.filme.cenas[i].fonte in ('@plano','@apresentador','@anime','@duelo','@mocap','@gesto','@desenho','@tracos'):
            return
        chave = self._chave(i)
        path = self._path(chave)
        if any(f.chave == chave and f.gravando for f in self.fluxos.values()):
            return
        if chave in self.registros:
            st, completo = self._conferir(chave)
            if not completo or st.st_size > self.limite:
                return
            arq = path.open('rb')
            self.fluxos[i] = _Fluxo(chave, arq, False)
            if arq.read(INICIO.size) != INICIO.pack(TIPO, chave, self.pista.n[i]):
                raise ValueError('Cabeçalho inválido.')
        elif self.disponivel > INICIO.size and self._espaco(INICIO.size, True):
            arq = _exclusivo(path)
            self.fluxos[i] = _Fluxo(chave, arq, True)
            arq.write(INICIO.pack(TIPO, chave, self.pista.n[i]))
            self.registros[chave] = (INICIO.size, time.time())

    def _encerrar(self, i, completo=False, defeito=False):
        fluxo = self.fluxos.pop(i, None)
        if not fluxo:
            return
        try:
            fluxo.arquivo.close()
            if completo:
                chave = fluxo.chave
                p = self._path(chave)
                _verificar(p, self.dono)
                if not fluxo.gravando:
                    os.utime(p, None)
                self.registros[chave] = (p.stat().st_size, time.time())
                campo = 'gravadas' if fluxo.gravando else 'acertos'
                self.relatorio[campo] += 1
        except Exception:
            self.relatorio['falhas'] += 1
            completo = False
        if not completo and (fluxo.gravando or defeito):
            self._remover(fluxo.chave)

    def ler(self, i, n):
        try:
            if not n and self.relatorio['ativo']:
                self._iniciar(i)
            fluxo = self.fluxos.get(i)
            if fluxo and not fluxo.gravando:
                p = self.pista
                arq = fluxo.arquivo
                limite = p.w*p.h*3
                tamanho, soma = QUADRO.unpack(arq.read(QUADRO.size))
                if fluxo.proximo != n or not 0 < tamanho <= limite+32768:
                    raise ValueError('Quadro fora de sequência.')
                bloco = arq.read(tamanho)
                if len(bloco) != tamanho or _soma(fluxo.chave, n, bloco) != soma:
                    raise ValueError('Quadro danificado.')
                z = zlib.decompressobj()
                dados = z.decompress(bloco, limite+1)
                if len(dados) != limite or not z.eof or z.unused_data:
                    raise ValueError('Tamanho de quadro inválido.')
                rgb = np.frombuffer(dados, np.uint8).reshape(p.h, p.w, 3)
                if fluxo.anterior is not None:
                    rgb = np.add(rgb, fluxo.anterior)
                fluxo.anterior = rgb
                fluxo.proximo += 1
                if fluxo.proximo == p.n[i]:
                    if arq.read(len(FIM)+1) != FIM:
                        raise ValueError('Cena incompleta.')
                    self._encerrar(i, completo=True)
                self.relatorio['quadros_reutilizados'] += 1
                self.relatorio['bytes_lidos'] += tamanho
                return rgb
        except InterruptedError:
            raise
        except Exception:
            self.relatorio['falhas'] += 1
            self._encerrar(i, defeito=True)
        self.relatorio['quadros_calculados'] += 1
        return None

    def gravar(self, i, n, pixels):
        fluxo = self.fluxos.get(i)
        if not fluxo or not fluxo.gravando:
            return
        try:
            if fluxo.proximo != n:
                self._encerrar(i)
                return
            delta = pixels if fluxo.anterior is None else np.subtract(pixels, fluxo.anterior)
            bloco = zlib.compress(np.ascontiguousarray(delta), 1)
            tamanho = len(bloco)+QUADRO.size+len(FIM)
            if not n or n % 16 == 0:
                self.disponivel = max(0, shutil.disk_usage(self.raiz).free-self.reserva)
            # Não expulsar todas as cenas menores por uma única tomada gigante.
            margem = min(self.limite, self.disponivel)
            atual = fluxo.arquivo.tell()+tamanho
            if not n:
                fluxo.base = atual
            previsto = fluxo.base + (atual-fluxo.base)*(self.pista.n[i]-1)/max(n, 1)
            if (tamanho > margem or fluxo.arquivo.tell()+tamanho > self.limite
                    or (n >= 2 and previsto > self.limite*1.15)
                    or not self._espaco(tamanho)):
                self.relatorio['motivo'] = 'Limite de espaço atingido'
                self._encerrar(i)
                return
            arq = fluxo.arquivo
            arq.write(QUADRO.pack(len(bloco), _soma(fluxo.chave, n, bloco)))
            arq.write(bloco)
            self.disponivel -= tamanho
            fluxo.anterior = pixels
            fluxo.proximo += 1
            self.relatorio['bytes_gravados'] += len(bloco)
            self.registros[fluxo.chave] = (arq.tell(), time.time())
            if fluxo.proximo == self.pista.n[i]:
                # Não publicar a cena se a origem ou um modelo mudou durante a tomada.
                if self._chave(i) != fluxo.chave:
                    self._encerrar(i)
                    return
                arq.write(FIM)
                self._encerrar(i, completo=True)
        except InterruptedError:
            raise
        except Exception:
            self.relatorio['falhas'] += 1
            self._encerrar(i, defeito=True)
