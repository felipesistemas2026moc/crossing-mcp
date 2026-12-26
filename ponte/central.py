"""Abre o editor remoto por um túnel restrito ao loopback, enquanto a janela estiver aberta."""
import json
import queue
import subprocess
import sys
import threading
import urllib.request
import webbrowser

BASE='http://127.0.0.1:17639'
ADDRESS=BASE+'/central'
SSH=['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
     '-o','ExitOnForwardFailure=yes','-o','ConnectTimeout=10','-o','ServerAliveInterval=20',
     '-o','ServerAliveCountMax=3','-L','127.0.0.1:17639:127.0.0.1:17639',
     'travessia-host','sh','travessia/ponte/iniciar.sh','editor']


def abrir(testar=False):
    http=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with subprocess.Popen(SSH,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as sessao:
        try:
            pronto=queue.Queue()
            threading.Thread(target=lambda:pronto.put(sessao.stdout.readline()),daemon=True).start()
            endereco=pronto.get(timeout=25).decode('utf8').strip()
            if endereco!=BASE+'/':
                raise RuntimeError('Confira o SSH e se a Central já está aberta em outra janela.')
            with http.open(ADDRESS,timeout=8) as r:
                pagina=r.read()
                if not any(marca in pagina for marca in (b'Crossing',b'Travessia')):
                    raise RuntimeError('A Central não respondeu.')
            if testar:
                for rota in ('/central.js','/central.css','/','/app.js','/api/state','/central/arquivos'):
                    with http.open(BASE+rota,timeout=30) as r:
                        body=r.read()
                        if not body:raise RuntimeError(rota)
                        print(rota,r.status,len(body),flush=True)
                        if rota=='/api/state':
                            doc=json.loads(body)
                            print(doc['models'],doc['voices'])
                            assert len(doc['config']['cenas'])>=1
                        if rota=='/central/arquivos':
                            nome=next(a['nome'] for a in json.loads(body) if a['grupo']=='exportados')
                            url=BASE+'/central/midia?grupo=exportados&nome='+nome
                            req=urllib.request.Request(url,headers={'Range':'bytes=0-127'})
                            with http.open(req,timeout=10) as clip:
                                assert clip.status==206 and b'ftyp' in clip.read(128)
                            print('MP4 via SSH verificado')
                return
            print('Central do Crossing aberta em',ADDRESS,flush=True)
            webbrowser.open(ADDRESS)
            input('Mantenha esta janela aberta durante o uso. Pressione Enter para desconectar.')
        finally:
            sessao.stdin.close()
            try:sessao.wait(timeout=8)
            except subprocess.TimeoutExpired:
                sessao.terminate()
                sessao.wait()


if __name__=='__main__':
    try:
        abrir('--testar' in sys.argv)
    except (RuntimeError, OSError, queue.Empty) as e:
        print('Não foi possível abrir a Central. Confira a rede, o perfil SSH e a porta 17639.',e)
        sys.exit(1)
