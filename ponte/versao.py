"""Versão pública do pacote MCP e de sua API."""
import re
from pathlib import Path

VERSAO='0.3.0-beta.22'


def estado():
    try:
        texto=Path(__file__).read_text(encoding='utf-8-sig')
        atual=re.search(r"""(?m)^VERSAO\s*=\s*['"]([^'"]+)['"]""",texto)[1]
    except (OSError,UnicodeError,TypeError):
        atual=None
    return dict(sessao=VERSAO,instalada=atual,reconectar=atual!=VERSAO)


def conferir():
    if estado()['reconectar']:
        raise ValueError('SESSAO_DESATUALIZADA: reinicie o servidor MCP, reconecte o cliente e atualize tools/list.')
