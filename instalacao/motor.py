"""Seleção e extração do servidor de inferência. O instalador verifica o SHA-256 antes."""
from pathlib import Path
import json
import os
import platform
import re
import stat
import struct
import tarfile
import zipfile


def manifesto() -> dict:
    if platform.machine().lower() not in ('amd64', 'x86_64') or struct.calcsize('P') != 8:
        raise RuntimeError('O motor integrado exige arquitetura x64.')
    if platform.system() == 'Windows':
        return {'llama.zip': {
            'url': 'https://github.com/ggml-org/llama.cpp/releases/download/b13714/llama-b13714-bin-win-cpu-x64.zip',
            'bytes': 27791765,
            'sha256': 'c15cddbe3fe3675b503f4b30c09d729637157284ba3d86cdf58c5b275ed906fb',
        }}
    if platform.system() == 'Linux':
        caminho = Path(__file__).resolve().parents[1] / 'ponte' / 'diretor-linux.json'
        dados = json.loads(caminho.read_text(encoding='utf-8'))
        return {'llama.tar.gz': dados['llama.tar.gz']}
    raise RuntimeError('O motor integrado está disponível em Windows e Linux x64.')


_SO = re.compile(r'[A-Za-z0-9_+.-]+\.so(?:\.[0-9]+)*')
_LIMITE = 512 * 1024 * 1024


def _caminho(nome):
    # Caminhos de arquivo compactado são sempre POSIX, inclusive ao instalar no Windows.
    if not nome or len(nome) > 1024 or re.search(r'[:\\\x00-\x1f]', nome) or nome.startswith('/'):
        raise ValueError('Caminho inseguro no pacote do motor.')
    partes = tuple(p for p in nome.split('/') if p not in ('', '.'))
    if not partes or '..' in partes:
        raise ValueError('Caminho inseguro no pacote do motor.')
    return partes


def _selecionado(nome, windows):
    if not re.fullmatch(r'[A-Za-z0-9_+.-]{1,220}', nome) or nome.startswith('.') or nome.endswith('.'):
        return False
    if re.fullmatch(r'(?i)CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]', nome.split('.')[0]):
        return False
    if re.fullmatch(r'(?i)license(?:[-_][a-z0-9_+-]+)?(?:\.(?:txt|md))?', nome):
        return True
    if windows:
        return nome == 'llama-server.exe' or nome.lower().endswith('.dll')
    return nome == 'llama-server' or bool(_SO.fullmatch(nome))


def _copiar(entrada, saida, tamanho):
    if not 0 < tamanho <= _LIMITE:
        raise ValueError('Tamanho inválido no pacote do motor.')
    restante = tamanho
    while restante:
        bloco = entrada.read(min(1024 * 1024, restante))
        if not bloco:
            raise ValueError('Arquivo truncado no motor.')
        saida.write(bloco)
        restante -= len(bloco)
    if entrada.read(1):
        raise ValueError('O arquivo excede o tamanho previsto.')


def instalar(arquivo: Path, destino: Path) -> None:
    """Instala o pacote já autenticado num bin vazio, sem usar extract()/extractall()."""
    arquivo, destino = Path(arquivo), Path(destino).absolute()
    if destino.is_symlink() or destino.resolve() != destino:
        raise ValueError('O destino do motor não pode ser redirecionado.')
    destino.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not destino.is_dir() or any(destino.iterdir()):
        raise ValueError('Use uma pasta vazia para o motor.')
    windows = zipfile.is_zipfile(arquivo)
    executavel = 'llama-server.exe' if windows else 'llama-server'
    criados = []
    nomes = set()
    regulares = {}
    aliases = {}
    total = 0
    try:
        with (zipfile.ZipFile(arquivo) if windows else tarfile.open(arquivo, 'r|gz')) as pacote:
            membros = pacote.infolist() if windows else pacote
            for i, membro in enumerate(membros):
                if i >= 4096:
                    raise ValueError('Excesso de entradas no pacote do motor.')
                diretorio = membro.is_dir() if windows else membro.isdir()
                if diretorio:
                    continue
                # ZIPs produzidos por alguns utilitários Windows usam separador invertido.
                partes = _caminho(membro.filename.replace('\\', '/') if windows else membro.name)
                nome = partes[-1]
                if not _selecionado(nome, windows):
                    continue
                if nome.casefold() in nomes:
                    raise ValueError('Nome duplicado no pacote do motor.')
                nomes.add(nome.casefold())
                if windows:
                    modo = stat.S_IFMT(membro.external_attr >> 16)
                    if modo not in (0, stat.S_IFREG):
                        raise ValueError('Tipo de arquivo ZIP não permitido.')
                elif membro.issym() or membro.islnk():
                    alvo = _caminho(membro.linkname)
                    if not _SO.fullmatch(nome) or not _SO.fullmatch(alvo[-1]):
                        raise ValueError('Somente aliases internos de bibliotecas são aceitos.')
                    aliases[partes] = partes[:-1] + alvo if membro.issym() else alvo
                    continue
                elif not membro.isreg():
                    raise ValueError('Tipo de arquivo TAR não permitido.')
                tamanho = membro.file_size if windows else membro.size
                total += tamanho
                if total > _LIMITE:
                    raise ValueError('Motor descompactado acima de 512 MiB.')
                saida = destino / nome
                with (pacote.open(membro) if windows else pacote.extractfile(membro)) as entrada:
                    with saida.open('xb') as fp:
                        criados.append(saida)
                        _copiar(entrada, fp, tamanho)
                if os.name == 'posix':
                    saida.chmod(0o700 if nome == executavel else 0o600)
                regulares[partes] = saida
        if not (destino / executavel).is_file():
            raise ValueError('O pacote não possui o executável llama-server.')
        for alias, alvo in aliases.items():
            vistos = {alias}
            while alvo in aliases and alvo not in vistos:
                vistos.add(alvo)
                alvo = aliases[alvo]
            if alvo not in regulares:
                raise ValueError('Alias de biblioteca circular ou sem alvo interno.')
            # Um link físico não redireciona a leitura para fora da pasta e não duplica os dados.
            saida = destino / alias[-1]
            os.link(regulares[alvo], saida)
            criados.append(saida)
    except BaseException:
        for caminho in reversed(criados):
            caminho.unlink(missing_ok=True)
        raise
