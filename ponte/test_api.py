"""Integração real em loopback, sem SSH e sem usar a biblioteca pessoal."""
from pathlib import Path
import base64
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import abrir_api


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import imageio_ffmpeg
        tmp = tempfile.TemporaryDirectory(prefix='Travessia-API-local-')
        cls.addClassCleanup(tmp.cleanup)
        cls.home = Path(tmp.name).resolve()
        pasta = cls.home/'exportados'
        pasta.mkdir()
        cls.arquivo = pasta/'teste.mp4'
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-f','lavfi','-i',
                        'color=black:s=64x64:r=10:d=0.3','-c:v','libx264',str(cls.arquivo)],
                       check=True,cwd=tmp.name,timeout=12)
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            cls.porta = s.getsockname()[1]
        cls.base = f'http://127.0.0.1:{cls.porta}'
        codigo = """
import os,sys
sys.path.insert(0,sys.argv[1])
os.chdir(sys.argv[2])
for k in ('TRAVESSIA_MCP_HOME','TRAVESSIA_HOME','TEMP','TMP','TMPDIR'):
    os.environ[k] = sys.argv[2]
import api_local
raise SystemExit(api_local.executar(int(sys.argv[3])))
"""
        cls.cmd = [sys.executable,'-I','-B','-c',codigo,str(HERE),tmp.name,str(cls.porta)]
        cls.sessao = abrir_api.sessao(cls.cmd,cls.base)
        cls.token,cls.total,cls.proc = cls.sessao.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.sessao.__exit__(None,None,None)
        if cls.proc.returncode != 0:
            raise RuntimeError('O servidor não encerrou após EOF.')
        with socket.socket() as s:
            s.settimeout(1)
            if s.connect_ex(('127.0.0.1',cls.porta)) == 0:
                raise RuntimeError('A porta não foi liberada.')

    def pedir(self,path='/v1/tools',dados=None,headers=None,auth=True,metodo=None,chunked=False):
        h = {'Authorization':'Bearer '+self.token} if auth else {}
        if dados is not None:
            h['Content-Type']='application/json'
            if isinstance(dados,dict):
                dados = json.dumps(dados).encode()
        h.update(headers or {})
        con = http.client.HTTPConnection('127.0.0.1',self.porta,timeout=25)
        try:
            con.request(metodo or ('GET' if dados is None else 'POST'),path,
                        body=dados,headers=h,encode_chunked=chunked)
            r = con.getresponse()
            body = r.read()
            self.assertTrue(self.token.encode() not in body)
            self.assertIsNone(r.getheader('Access-Control-Allow-Origin'))
            if r.getheader('Content-Type','').startswith('application/json') and body:
                body = json.loads(body)
            return r.status,body
        finally:
            con.close()

    def chamar(self,nome,**args):
        status,r = self.pedir('/v1/tools/'+nome,args)
        self.assertEqual(status,200,r)
        return r['resultado']

    def test_credencial(self):
        for path in ('/v1/tools','/openapi.json','/v1/videos/exportados/teste.mp4'):
            self.assertEqual(self.pedir(path,auth=False)[0],401)
        self.assertEqual(self.pedir('/v1/tools/exemplo',{},auth=False)[0],401)
        self.assertEqual(self.pedir(headers={'Authorization':'Bearer incorreta'})[0],401)
        self.assertEqual(self.pedir('/v1/tools?token=nao',auth=False)[0],401)
        self.assertEqual(self.pedir(headers={'Host':'site.externo'})[0],403)
        self.assertEqual(self.pedir(headers={'Origin':'null'})[0],403)
        self.assertEqual(self.pedir(headers={'Origin':'https://outro.invalid'})[0],403)
        self.assertEqual(self.pedir(headers={'Origin':self.base})[0],200)
        self.assertEqual(self.pedir(metodo='OPTIONS')[0],405)

    def test_sem_terminal(self):
        cmd = [sys.executable,'-I','-B',str(HERE/'api_local.py')]
        env = dict(os.environ,TRAVESSIA_HOME=str(self.home),TRAVESSIA_MCP_HOME=str(self.home))
        for extra in ([],['--terminal']):
            r = subprocess.run(cmd+extra,input=b'\n',capture_output=True,
                               env=env,cwd=self.home,timeout=30)
            self.assertEqual(r.returncode,2)
            self.assertEqual(r.stdout,b'')
            self.assertTrue(b'Bearer' not in r.stderr)

    @unittest.skipUnless(os.name == 'posix','Requer TTY POSIX')
    def test_terminal_linux(self):
        import pty
        import re
        import select
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            port = s.getsockname()[1]
        cmd = list(self.cmd)
        cmd[-1] = str(port)
        cmd[4] = cmd[4].replace('executar(int(sys.argv[3]))','executar(int(sys.argv[3]),terminal=True)')
        master,slave = pty.openpty()
        try:
            with subprocess.Popen(cmd,stdin=slave,stdout=slave,stderr=subprocess.PIPE) as proc:
                try:
                    self.assertTrue(select.select([master],[],[],30)[0])
                    buf = os.read(master,4096)
                    match = re.search(rb'Bearer ([a-zA-Z0-9_-]{43})',buf)
                    self.assertTrue(match is not None)
                    token = match[1].decode('ascii')
                    self.assertTrue(token != self.token)
                    self.assertEqual(abrir_api.conferir(f'http://127.0.0.1:{port}',token),self.total)
                    os.write(master,b'\n')
                    self.assertEqual(proc.wait(timeout=10),0)
                    self.assertTrue(match[1] not in proc.stderr.read())
                finally:
                    if proc.poll() is None:
                        proc.terminate()
        finally:
            os.close(master)
            os.close(slave)

    def test_listagem(self):
        chat = self.pedir()[1]['tools']
        self.assertEqual(len(chat),self.total)
        esperado = {f['function']['name'] for f in chat}
        for formato in ('responses','anthropic','gemini'):
            tools = self.pedir('/v1/tools?formato='+formato)[1]['tools']
            if formato == 'gemini':
                tools=tools[0]['functionDeclarations']
            self.assertEqual({f['name'] for f in tools},esperado)
        spec = self.pedir('/openapi.json')[1]
        self.assertEqual(spec['security'],[{'bearer':[]}])
        self.assertEqual(esperado,{v['post']['operationId'] for v in spec['paths'].values() if 'post' in v})
        filme = spec['paths']['/v1/tools/criar_filme']['post']['requestBody']
        self.assertIn('duracao',json.dumps(filme))
        self.assertNotIn('#/$defs/',json.dumps(filme))
        self.assertEqual(self.pedir('/v1/tools?formato=outro')[0],400)

    def test_entradas(self):
        p = '/v1/tools/recentes'
        self.assertEqual(self.pedir('/v1/tools/inexistente',{})[0],404)
        self.assertEqual(self.pedir(p,{'inesperado':42})[0],422)
        self.assertEqual(self.pedir(p,b'[]')[0],422)
        self.assertEqual(self.pedir(p,b'{}',{'Content-Type':'text/plain'})[0],415)
        for corpo in (b'{',b'{"x":NaN}',b'{"a":1,"a":2}',b'{"x":1e999}',b'\xff'):
            self.assertEqual(self.pedir(p,corpo)[0],400)
        self.assertEqual(self.pedir(p,b' '*524289)[0],413)
        self.assertEqual(self.pedir(p,iter([b' '*8192]*65),chunked=True)[0],413)
        self.assertEqual(self.pedir('/v1/tools/abrir_filme',{'projeto':'invalido'})[0],422)

    def test_ferramentas(self):
        plano = self.chamar('exemplo')
        antigo = plano['projeto']
        self.assertEqual(len(self.chamar('abrir_filme',projeto=antigo)['filme']['cenas']),4)
        novo = self.chamar('editar',projeto=antigo,acao='alterar',alteracoes={'titulo':'Luz'})
        self.assertNotEqual(novo['projeto'],antigo)
        self.assertIn(antigo,self.chamar('recentes')['projetos'])
        previa = self.chamar('previa',projeto=antigo,segundo=0)[0]
        self.assertEqual(previa['type'],'image')
        self.assertEqual(base64.b64decode(previa['data'])[:2],b'\xff\xd8')

    def test_materiais_de_acao(self):
        base='/v1/artefatos/'
        r=self.chamar('poses_duelo',fps=4)
        path=base+r['fonte']
        self.assertEqual(self.pedir(path,auth=False)[0],401)
        status,dados=self.pedir(path)
        self.assertEqual(status,200)
        self.assertEqual(len(json.loads(dados)['quadros']),36)
        self.assertEqual(self.pedir(path,headers={'Range':'bytes=0-5'}),(206,dados[:6]))
        for ext,header in (('.zip',b'PK\x03\x04'),('.blend',b'BLENDER')):
            nome='gerados/bloqueio-'+'a'*16+ext
            (self.home/nome).write_bytes(b'errado')
            self.assertEqual(self.pedir(base+nome)[0],404)
            (self.home/nome).write_bytes(header)
            self.assertEqual(self.pedir(base+nome),(200,header))
        for p in ('gerados/secreto.json','midia/captura-'+16*'b'+'.json','gerados/../teste.json'):
            self.assertEqual(self.pedir(base+p)[0],404)

    def test_midia(self):
        p = '/v1/videos/exportados/teste.mp4'
        clip = self.arquivo.read_bytes()
        self.assertEqual(self.pedir(p),(200,clip))
        self.assertEqual(self.pedir(p,metodo='HEAD'),(200,b''))
        self.assertEqual(self.pedir(p,headers={'Range':'bytes=0-39'}),(206,clip[:40]))
        self.assertEqual(self.pedir(p,headers={'Range':'bytes=1-2,4-6'})[0],416)
        fora = self.home/'fora.mp4'
        fora.write_bytes(clip)
        (self.arquivo.parent/'falso.mp4').write_bytes(b'apenas texto')
        for nome in ('fora.mp4','exportados/../fora.mp4','exportados/%2e%2e%2ffora.mp4',
                     'projetos/a.mp4','exportados/falso.mp4','exportados/arquivo.txt'):
            self.assertEqual(self.pedir('/v1/videos/'+nome)[0],404)
        try:
            os.link(fora,self.arquivo.parent/'vinculo.mp4')
        except OSError:
            return
        self.assertEqual(self.pedir('/v1/videos/exportados/vinculo.mp4')[0],404)


if __name__ == '__main__':
    unittest.main(verbosity=2)
