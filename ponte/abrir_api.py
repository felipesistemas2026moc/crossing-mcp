"""Cliente SSH sem dependências externas. A credencial dura apenas uma sessão."""
from contextlib import contextmanager
import json
import os
import queue
import secrets
import subprocess
import sys
import threading
import urllib.error
import urllib.request

BASE = 'http://127.0.0.1:17640'
SSH = ['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
       '-o','ExitOnForwardFailure=yes','-o','ConnectTimeout=10',
       '-o','ServerAliveInterval=20','-o','ServerAliveCountMax=3',
       '-L','127.0.0.1:17640:127.0.0.1:17640',
       'travessia-host','sh','travessia/ponte/iniciar.sh','api']


class SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def conferir(base,token):
    http = urllib.request.build_opener(urllib.request.ProxyHandler({}), SemRedirecionamento())
    try:
        with http.open(base+'/v1/tools',timeout=10):
            raise RuntimeError('A API aceitou acesso sem credencial.')
    except urllib.error.HTTPError as exc:
        exc.close()
        if exc.code != 401:
            raise RuntimeError('Não foi possível verificar a autenticação.') from None

    def pedir(caminho,dados=None):
        req = urllib.request.Request(base+caminho, data=dados,
                headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
        with http.open(req,timeout=20) as r:
            return json.load(r)

    tools = pedir('/v1/tools')['tools']
    nomes = {item['function']['name'] for item in tools}
    rotas = pedir('/openapi.json')['paths']
    if 'recentes' not in nomes or not all('/v1/tools/'+n in rotas for n in nomes):
        raise RuntimeError('Catálogo incompleto.')
    if 'projetos' not in pedir('/v1/tools/recentes',b'{}')['resultado']:
        raise RuntimeError('Não foi possível consultar a biblioteca.')
    return len(nomes)


@contextmanager
def sessao(comando,base):
    token = secrets.token_urlsafe(32)
    with subprocess.Popen(comando,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            proc.stdin.write(token.encode('ascii')+b'\n')
            proc.stdin.flush()
            fila = queue.Queue()
            threading.Thread(target=lambda:fila.put(proc.stdout.readline(100)),daemon=True).start()
            if fila.get(timeout=60).strip() != b'TRAVESSIA-API-PRONTA' or proc.poll() is not None:
                raise RuntimeError('Falha ao iniciar a sessão remota.')
            total = conferir(base,token)
            yield token,total,proc
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)


def abrir(testar=False):
    if not testar and not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RuntimeError('Use um terminal interativo para exibir a credencial.')
    with sessao(SSH,BASE) as (token,total,proc):
        if testar:
            print(f'Travessia OK. {total} ferramentas, OpenAPI, autenticação e leitura da biblioteca verificados.')
            return
        print(f'\nTravessia   /   {total} ferramentas disponíveis\n')
        print('Endereço   ',BASE)
        print('Catálogo   ',BASE+'/v1/tools')
        print('OpenAPI    ',BASE+'/openapi.json')
        print('\nCopie a credencial somente no campo reservado do seu cliente local.')
        print('Evite colar esta chave no chat, em registros ou em arquivos.')
        print('\nAuthorization: Bearer '+token+'\n',flush=True)
        print('Mantenha esta janela aberta. Pressione Enter para desconectar.',flush=True)
        while proc.poll() is None:
            if os.name == 'nt':
                import msvcrt
                import time
                if msvcrt.kbhit() and msvcrt.getwch() in ('\r','\n'):
                    break
                time.sleep(.2)
            else:
                import select
                if select.select([sys.stdin],[],[],.5)[0]:
                    sys.stdin.readline()
                    break
        else:
            raise RuntimeError('A conexão foi interrompida.')
    if os.name == 'nt' and sys.stdout.isatty():
        # Apaga a exibição atual da janela criada pelo atalho.
        print('\033[2J\033[H',end='',flush=True)
    print('Sessão encerrada. A credencial expirou.')


if __name__ == '__main__':
    if sys.argv[1:] not in ([],['--testar']):
        raise SystemExit('Use abrir_api.py ou abrir_api.py --testar.')
    try:
        abrir('--testar' in sys.argv)
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception:
        print('Não foi possível abrir a API. Confira o terminal, o SSH travessia-host e a porta 17640.')
        raise SystemExit(1)
