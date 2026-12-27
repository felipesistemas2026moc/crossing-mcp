"""MP4 real, diretórios temporários e contextos de biblioteca independentes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]

import filme as f
import midia
import retomada_tomadas as r


class Retomada(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-tomadas-')
        cls.addClassCleanup(tmp.cleanup)
        cls.raiz = Path(tmp.name).resolve()
        cls.origem = cls.raiz/'vídeo.mp4'
        subprocess.run(midia.BASE + ['-f','lavfi','-i','testsrc2=s=96x54:d=0.4:r=12',
                       '-c:v','libx264','-pix_fmt','yuv420p',str(cls.origem)],
                       check=True,timeout=15,creationflags=midia.FLAGS)
        cls.video = cls.origem.read_bytes()

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.pasta = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=self.raiz)))
        self.home = self.pasta/'Biblioteca'
        self.home.mkdir()
        self.cache = self.home/r._PASTA
        self.destino = self.pasta/'cópia.mp4'
        self.id_ = r.chave({'semente':15,'fala':'olá'})
        stack.enter_context(patch.object(f,'HOME',self.home))
        stack.enter_context(patch.dict(os.environ,TRAVESSIA_CACHE_MIB='1',CROSSING_TOMADAS_MIB='1'))

    def test_json(self):
        self.assertEqual(self.id_,hashlib.sha256('{"fala":"olá","semente":15}'.encode()).hexdigest())
        self.assertEqual(self.id_,r.chave({'fala':'olá','semente':15}))
        self.assertNotEqual(self.id_,r.chave({'fala':'olá','semente':16}))
        self.assertRaises(ValueError,r.chave,{'x':float('nan')})
        self.assertRaises(TypeError,r.chave,['x'])

    def test_isolamento_e_privacidade(self):
        self.assertTrue(r.guardar(self.id_,self.origem))
        entrada, = self.cache.glob('*.mp4')
        dono = r.privado._usuario()
        r.privado._verificar(self.cache,dono,pasta=True)
        r.privado._verificar(entrada,dono)
        self.assertNotIn(entrada.name,str(f.inventario()))
        self.assertRaises(ValueError,f.recurso,entrada.relative_to(self.home).as_posix())
        self.assertTrue(r.recuperar(self.id_,self.destino))
        r.privado._verificar(self.destino,dono)
        self.assertFalse(self.destino.samefile(entrada))
        self.assertFalse(entrada.samefile(self.origem))
        self.assertEqual(self.destino.read_bytes(),self.video)
        self.destino.write_bytes(b'meu arquivo')
        self.assertFalse(r.recuperar(self.id_,self.destino))
        self.assertEqual(self.destino.read_bytes(),b'meu arquivo')
        self.assertEqual(entrada.read_bytes(),self.video)
        self.assertFalse(any(self.pasta.rglob('*.part')))

    def test_home_por_contexto(self):
        # Mesmo contrato os.PathLike da biblioteca remota com contexto obrigatório.
        from contextvars import ContextVar
        atual = ContextVar('home')
        class Biblioteca(os.PathLike):
            def __fspath__(self):
                return str(atual.get())
        with patch.object(f,'HOME',Biblioteca()):
            self.assertFalse(r.guardar(self.id_,self.origem))
            token = atual.set(self.home)
            self.assertTrue(r.guardar(self.id_,self.origem))
            with tempfile.TemporaryDirectory(dir=self.pasta) as tmp:
                efemero = Path(tmp)
                outro = atual.set(efemero)
                self.assertFalse(r.recuperar(self.id_,self.destino))
                self.assertTrue(r.guardar(self.id_,self.origem))
                self.assertTrue((efemero/r._PASTA).is_dir())
                atual.reset(outro)
            self.assertFalse(efemero.exists())
            self.assertTrue(r.recuperar(self.id_,self.destino))
            atual.reset(token)
            self.assertFalse(r.guardar(self.id_,self.origem))

    def test_alteracao_e_troca(self):
        self.assertTrue(r.guardar(self.id_,self.origem))
        arq, = self.cache.glob('*.mp4')
        dados = bytearray(self.video)
        dados[-1] ^= 1
        arq.write_bytes(dados)
        self.assertFalse(r.recuperar(self.id_,self.destino))
        self.assertFalse(self.destino.exists())
        self.assertTrue(r.guardar(self.id_,self.origem))
        arq, = self.cache.glob('*.mp4')
        novo = r.chave({'semente':98})
        bruto = r.base64.urlsafe_b64decode(arq.stem)
        arq.rename(arq.with_name(r._nome(novo,int.from_bytes(bruto[32:40],'big'),bruto[40:].hex())))
        self.assertFalse(r.recuperar(novo,self.destino))
        self.assertFalse(any(self.pasta.rglob('*.part')))

    def test_expiracao_e_tamanho(self):
        tamanho = len(self.video)
        antigo = r.chave({'t':10})
        with patch.object(r,'_limite',return_value=tamanho):
            self.assertTrue(r.guardar(antigo,self.origem))
            self.assertTrue(r.guardar(self.id_,self.origem))
            self.assertEqual(len(list(self.cache.glob('*.mp4'))),1)
            self.assertFalse(r.recuperar(antigo,self.destino))
        with patch.object(r,'_limite',return_value=tamanho-1):
            self.assertFalse(r.guardar(self.id_,self.origem))
        self.assertTrue(r.guardar(self.id_,self.origem))
        with patch.object(r.time,'time_ns',return_value=r.time.time_ns()+r._VALIDADE_NS):
            self.assertFalse(r.recuperar(self.id_,self.destino))
        self.assertFalse(any(self.cache.glob('*.mp4')))

    def test_indisponivel_desativado(self):
        for var in ('TRAVESSIA_CACHE_MIB','CROSSING_TOMADAS_MIB'):
            with patch.dict(os.environ,{var:'0'}):
                self.assertFalse(r.guardar(self.id_,self.origem))
                self.assertFalse(r.recuperar(self.id_,self.destino))
        self.assertFalse(self.cache.exists())
        with patch.object(r.privado,'_criar_pasta',side_effect=PermissionError):
            self.assertFalse(r.guardar(self.id_,self.origem))
        self.assertFalse(self.cache.exists())

    def test_concorrencia(self):
        self.assertTrue(r.guardar(self.id_,self.origem))
        with r.privado._travar(self.cache/'controle',r.privado._usuario()):
            self.assertFalse(r.guardar(self.id_,self.origem))
            self.assertFalse(r.recuperar(self.id_,self.destino))
        with ThreadPoolExecutor(max_workers=5) as pool:
            resultados = list(pool.map(lambda _:r.recuperar(self.id_,self.destino),range(8)))
        self.assertEqual(sum(resultados),1)
        self.assertEqual(self.destino.read_bytes(),self.video)

    def test_entrada_invalida(self):
        for ident in ('../outro','á'*64,'b'*65,'F'*64):
            self.assertFalse(r.guardar(ident,self.origem))
            self.assertFalse(r.recuperar(ident,self.destino))
        self.assertFalse(self.cache.exists())
        invalido = self.pasta/'exemplo.mp4'
        invalido.write_bytes(b'\0\0\0\x20ftypisom'+bytes(64))
        self.assertFalse(r.guardar(self.id_,invalido))
        txt = self.pasta/'saida.txt'
        txt.write_bytes(self.video)
        self.assertFalse(r.guardar(self.id_,txt))
        self.assertTrue(r.guardar(self.id_,self.origem))
        self.assertFalse(r.recuperar(self.id_,self.pasta/'outro.avi'))
        self.assertFalse(r.recuperar(self.id_,self.pasta/'inexistente'/'x.mp4'))

    def test_links_e_destino_criado_em_paralelo(self):
        self.assertTrue(r.guardar(self.id_,self.origem))
        arq, = self.cache.glob('*.mp4')
        link = self.pasta/'alias.mp4'
        os.link(arq,link)
        self.assertFalse(r.recuperar(self.id_,self.destino))
        link.unlink()
        real = r._copiar
        def concorrente(*args):
            self.destino.write_bytes(b'manter')
            return real(*args)
        with patch.object(r,'_copiar',side_effect=concorrente):
            self.assertFalse(r.recuperar(self.id_,self.destino))
        self.assertEqual(self.destino.read_bytes(),b'manter')
        self.assertFalse(any(self.pasta.rglob('*.part')))

    def test_falha_durante_publicacao(self):
        with patch.object(r.os,'replace',side_effect=OSError):
            self.assertFalse(r.guardar(self.id_,self.origem))
        self.assertFalse(any(self.cache.glob('*.mp4')))
        self.assertFalse(any(self.cache.glob('*.part')))
        self.assertEqual(self.origem.read_bytes(),self.video)
        self.assertTrue(r.guardar(self.id_,self.origem))
        with patch.object(r.os,'replace',side_effect=OSError):
            self.assertFalse(r.guardar(self.id_,self.origem))
        self.assertTrue(r.recuperar(self.id_,self.destino))
        self.assertEqual(self.destino.read_bytes(),self.video)

    def test_proprietario_e_limpeza_seletiva(self):
        self.assertTrue(r.guardar(self.id_,self.origem))
        with patch.object(r.privado,'_usuario',side_effect=lambda path=None:'outro' if path else 'atual'):
            self.assertFalse(r.recuperar(self.id_,self.destino))
            self.assertFalse(r.guardar(self.id_,self.origem))
        parcial = self.cache/('.'+'a'*32+'.part')
        alheio = self.cache/'anotacoes.part'
        with r.privado._exclusivo(parcial) as fp:
            fp.write(b'incompleto')
        alheio.write_bytes(b'preservar')
        self.assertTrue(r.recuperar(self.id_,self.destino))
        self.assertFalse(parcial.exists())
        self.assertEqual(alheio.read_bytes(),b'preservar')


if __name__=='__main__':
    unittest.main()
