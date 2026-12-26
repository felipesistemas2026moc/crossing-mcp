"""Cliente local de importação. Execute em um terminal, com a sessão da API aberta."""
import argparse
import base64
import getpass
import http.client
import json
from pathlib import Path
import re
import sys
import warnings


def enviar(arquivo, tipo, porta, chave):
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}',chave):
        raise ValueError('Credencial temporária inválida.')
    if not arquivo.is_file():
        raise ValueError('Escolha um arquivo local.')
    with arquivo.open('rb') as src:
        dados = src.read(16*1024**2+1)
    if not 0<len(dados)<=16*1024**2:
        raise ValueError('Escolha um arquivo não vazio de até 16 MiB.')
    corpo = json.dumps(dict(tipo=tipo,dados_base64=base64.b64encode(dados).decode('ascii'))).encode()
    # Conexão direta, sem proxy nem redirecionamentos. A chave nunca entra na URL.
    cliente = http.client.HTTPConnection('127.0.0.1',porta,timeout=110)
    try:
        cliente.request('POST','/v1/tools/importar_midia',body=corpo,headers={
            'Authorization':'Bearer '+chave,'Content-Type':'application/json'})
        resposta = cliente.getresponse()
        if resposta.status!=200:
            raise ValueError(f'Importação recusada (HTTP {resposta.status}). Confira a chave, o formato e os limites.')
        doc = json.loads(resposta.read(4096))
        resultado = doc.get('resultado') if isinstance(doc,dict) else None
        fonte = resultado.get('fonte') if isinstance(resultado,dict) else None
        if not isinstance(fonte,str) or not re.fullmatch(r'midia/entrada-[0-9a-f]{16}\.(png|wav|flac|mp4|json)',fonte):
            raise ValueError('A API não devolveu um caminho válido.')
        return fonte
    finally:
        cliente.close()


def main():
    p = argparse.ArgumentParser(description='Importe uma imagem, áudio, vídeo ou poses pela API local do Crossing.')
    p.add_argument('tipo',choices=('imagem','audio','video','poses'))
    p.add_argument('arquivo',type=Path)
    p.add_argument('--porta',type=int,default=17640)
    op = p.parse_args()
    if not 1<=op.porta<=65535 or not sys.stdin.isatty():
        p.error('Use um terminal interativo e uma porta de 1 a 65535.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',getpass.GetPassWarning)
            chave = getpass.getpass('Chave temporária da API (sem Bearer): ')
        print(enviar(op.arquivo,op.tipo,op.porta,chave))
    except (OSError,http.client.HTTPException,EOFError,getpass.GetPassWarning):
        p.error('Confira se o arquivo pode ser lido e se a sessão da API local está aberta.')
    except ValueError as exc:
        p.error(str(exc))


if __name__=='__main__':
    main()
