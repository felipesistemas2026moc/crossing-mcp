"""Testes em pasta temporária, ASGI em memória e mídia sintética. Sem serviço de rede."""
import asyncio
import base64
import io
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import wave

from PIL import Image
import imageio_ffmpeg

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent/'instalacao')]
import enviar_midia
import filme as f
import intercambio as m


def b64(dados):
    return base64.b64encode(dados).decode('ascii')


def foto(formato='PNG', animada=False):
    original = Image.new('RGBA',(100,60),(19,23,47,129))
    op = {}
    if animada:
        op.update(save_all=True,append_images=[Image.new('RGBA',original.size,'red')])
    if formato=='JPEG':
        original = original.convert('RGB')
    mem = io.BytesIO()
    original.save(mem,format=formato,**op)
    return mem.getvalue()


def voz(n):
    arq = io.BytesIO()
    with wave.open(arq,'wb') as wav:
        wav.setparams((1,2,48000,0,'NONE','NONE'))
        wav.writeframes(bytes(n-44))
    return arq.getvalue()


class TestEntrada(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='Crossing-teste-midia-')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        destino = patch.object(f,'HOME',self.home)
        destino.start()
        self.addCleanup(destino.stop)

    def test_imagens(self):
        for fmt in ('PNG','JPEG','WEBP'):
            dados = foto(fmt)
            r = m.importar_midia(b64(dados),'imagem')
            self.assertEqual(r['bytes_recebidos'],len(dados))
            with Image.open(f.recurso(r['fonte'])) as img:
                self.assertEqual(img.size,(100,60))
                self.assertEqual(img.format,'PNG')
                if fmt!='JPEG':
                    self.assertEqual(img.getpixel((50,30))[3],129)
        self.assertEqual(len(list(f.pasta('midia').iterdir())),3)

    def test_invalidos(self):
        for dado,tipo in ((foto(animada=True),'imagem'),(foto('WEBP',True),'imagem'),
                          (foto()[:45],'imagem'),(foto(),'audio'),(voz(1044)[:-8],'audio'),
                          (b'#EXTM3U\nhttps://example.invalid','audio'),(b'','audio'),
                          (b'RIFFxxxxWAVE','audio'),(b'ID3garbage','audio'),(foto(),'video')):
            with self.assertRaises(ValueError):
                m.importar_midia(b64(dado),tipo)
        for texto in ('abc','data:image/png;base64,xxx','é','AA==\n'):
            with self.assertRaises(ValueError):
                m.importar_midia(texto,'imagem')
        self.assertEqual(list(f.pasta('midia').iterdir()),[])

    def test_limite_real(self):
        dados = voz(m.LIMITE)
        r = m.importar_midia(b64(dados),'audio')
        self.assertEqual(r['bytes'],m.LIMITE)
        self.assertEqual(f.recurso(r['fonte'],f.AUDIOS).stat().st_size,m.LIMITE)
        # O tamanho em base64 é igual para 16 MiB e para 16 MiB + 1.
        with self.assertRaisesRegex(ValueError,'16 MiB'):
            m.importar_midia(b64(dados+b'x'),'audio')
        self.assertEqual(len(list(f.pasta('midia').iterdir())),1)

    def test_formatos_ffmpeg(self):
        for formato in ('mp3','m4a','flac','ogg','opus','aac'):
            with self.subTest(formato=formato):
                origem = self.home/('amostra.'+formato)
                subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-loglevel','error',
                                '-f','lavfi','-i','sine=frequency=390:duration=0.3',str(origem)],
                               check=True,cwd=self.home,timeout=10)
                r = m.importar_midia(b64(origem.read_bytes()),'audio')
                self.assertAlmostEqual(r['duracao_s'],.3,delta=.07)
                self.assertTrue(f.recurso(r['fonte'],f.AUDIOS).read_bytes().startswith(b'fLaC'))

    def test_sem_sobrescrever(self):
        with patch.object(f,'uid',return_value='0'*16):
            r = m.importar_midia(b64(foto()),'imagem')
            antigo = f.recurso(r['fonte']).read_bytes()
            with self.assertRaises(FileExistsError):
                m.importar_midia(b64(foto('JPEG')),'imagem')
            self.assertEqual(f.recurso(r['fonte']).read_bytes(),antigo)

    def test_cliente_offline(self):
        caminho = self.home/'teste.png'
        caminho.write_bytes(foto())
        chave = secrets.token_urlsafe(32)
        with patch.object(enviar_midia.http.client,'HTTPConnection') as con:
            resposta = con.return_value.getresponse.return_value
            resposta.status = 200
            resposta.read.return_value = b'{"resultado":{"fonte":"midia/entrada-0000000000000001.png"}}'
            fonte = enviar_midia.enviar(caminho,'imagem',17640,chave)
            self.assertEqual(fonte,'midia/entrada-0000000000000001.png')
            con.assert_called_once_with('127.0.0.1',17640,timeout=110)
            pedido = con.return_value.request.call_args
            self.assertEqual(pedido.args,('POST','/v1/tools/importar_midia'))
            self.assertEqual(json.loads(pedido.kwargs['body'])['dados_base64'],b64(foto()))
            self.assertEqual(pedido.kwargs['headers']['Authorization'],'Bearer '+chave)
            self.assertTrue(con.return_value.close.called)

    def test_api_assincrona(self):
        import api_local as api
        chave = secrets.token_urlsafe(32)
        serv = api.API(chave)
        class MCP:
            async def list_tools(self):
                return [types.SimpleNamespace(name=n,inputSchema={'properties':{'tipo':{},'dados_base64':{}}})
                        for n in ('importar_midia','outra')]
            async def call_tool(self,nome,args):
                return m.importar_midia(**args)
        async def chamar(nome,dados,tamanho=True,auth=True):
            headers = [(b'host',b'127.0.0.1:17640'),(b'content-type',b'application/json')]
            if auth:
                headers.append((b'authorization',b'Bearer '+chave.encode()))
            if tamanho:
                headers.append((b'content-length',str(len(dados)).encode()))
            partes = iter(dados[i:i+65536] for i in range(0,len(dados),65536))
            async def receber():
                bloco = next(partes,b'')
                return {'type':'http.request','body':bloco,'more_body':bool(bloco)}
            scope = dict(type='http',headers=headers,path='/v1/tools/'+nome,query_string=b'',method='POST')
            resposta = await serv.atender(api.Request(scope,receber))
            return resposta.status_code
        with patch.object(api,'mcp',MCP()):
            dados = json.dumps(dict(dados_base64=b64(voz(600044)),tipo='audio')).encode()
            self.assertEqual(asyncio.run(chamar('importar_midia',dados,auth=False)),401)
            for tamanho in (True,False):
                self.assertEqual(asyncio.run(chamar('outra',dados,tamanho)),413)
                self.assertEqual(asyncio.run(chamar('importar_midia',dados,tamanho)),200)
                with patch.object(api,'LIMITE_MIDIA',550000):
                    self.assertEqual(asyncio.run(chamar('importar_midia',dados,tamanho)),413)


if __name__=='__main__':
    unittest.main(verbosity=2)
