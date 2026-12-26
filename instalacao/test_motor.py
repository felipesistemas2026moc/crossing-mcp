"""Exercita os instaladores com pacotes sintéticos. Não baixa nem executa binários."""
from pathlib import Path
import io
import os
import stat
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import motor


class TestMotor(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(prefix='Travessia-test-motor-')
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name).resolve()
        self.destino = self.raiz / 'pasta com acento á' / 'bin'
        self.destino.mkdir(parents=True)

    def pacote(self, membros):
        arquivo = self.raiz / 'llama.tar.gz'
        with tarfile.open(arquivo, 'w:gz') as tar:
            for nome, tipo, dado in membros:
                item = tarfile.TarInfo(nome)
                item.type = tipo
                if tipo == tarfile.REGTYPE:
                    item.size = len(dado)
                    tar.addfile(item, io.BytesIO(dado))
                else:
                    item.linkname = dado
                    tar.addfile(item)
        return arquivo

    def test_manifesto_por_plataforma(self):
        for sistema, nome, tamanho in [('Windows','llama.zip',27791765),('Linux','llama.tar.gz',24831554)]:
            with self.subTest(sistema=sistema), patch.object(motor.platform,'system',return_value=sistema), \
                    patch.object(motor.platform,'machine',return_value='AMD64'):
                arquivos = motor.manifesto()
                self.assertEqual(list(arquivos),[nome])
                self.assertEqual(arquivos[nome]['bytes'],tamanho)
                self.assertRegex(arquivos[nome]['sha256'],r'^[a-f0-9]{64}$')
                self.assertTrue(arquivos[nome]['url'].startswith('https://github.com/ggml-org/llama.cpp/'))
        with patch.object(motor.platform,'machine',return_value='arm64'), self.assertRaises(RuntimeError):
            motor.manifesto()

    def test_zip(self):
        arquivo = self.raiz/'llama.zip'
        with zipfile.ZipFile(arquivo,'w') as z:
            for item in ('llama-server.exe','LICENSE','llama-cli.exe','teste.bat','LICENSE.exe'):
                z.writestr('bin/'+item,b'teste')
            z.writestr('bin\\ggml-cpu-x64.dll',b'teste')
        motor.instalar(arquivo,self.destino)
        self.assertEqual({p.name for p in self.destino.iterdir()},{'llama-server.exe','ggml-cpu-x64.dll','LICENSE'})
        with self.assertRaises(ValueError):
            motor.instalar(arquivo,self.destino)
        self.assertEqual((self.destino/'LICENSE').read_bytes(),b'teste')

    def test_tar_com_aliases(self):
        arquivo = self.pacote([
            ('./llama/llama-server',tarfile.REGTYPE,b'servidor'),
            ('llama/libggml.so',tarfile.SYMTYPE,'libggml.so.0'),
            ('llama/libggml.so.0',tarfile.SYMTYPE,'./libggml.so.0.1.0'),
            ('llama/libggml.so.0.1.0',tarfile.REGTYPE,b'lib'),
            ('llama/libggml-alt.so',tarfile.LNKTYPE,'llama/libggml.so.0.1.0'),
            ('llama/LICENSE.txt',tarfile.REGTYPE,b'l'),
            ('llama/llama-cli',tarfile.REGTYPE,b'ignorar')])
        motor.instalar(arquivo,self.destino)
        for nome in ('libggml.so','libggml.so.0','libggml.so.0.1.0','libggml-alt.so'):
            p = self.destino/nome
            self.assertFalse(p.is_symlink())
            self.assertEqual(p.read_bytes(),b'lib')
        self.assertFalse((self.destino/'llama-cli').exists())
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE((self.destino/'llama-server').stat().st_mode),0o700)

    def test_tar_recusa_redirecionamentos(self):
        for invalido in [
            ('a/lib.so',tarfile.SYMTYPE,'../../outra.so'),
            ('a/lib.so',tarfile.SYMTYPE,'/tmp/outra.so'),
            ('a/lib.so',tarfile.SYMTYPE,'lib.so'),
            ('a/lib.so',tarfile.LNKTYPE,'inexistente.so'),
            ('a/lib.so',tarfile.FIFOTYPE,''),
            ('outro/llama-server',tarfile.REGTYPE,b'x'),
        ]:
            with self.subTest(item=invalido):
                arquivo = self.pacote([('llama-server',tarfile.REGTYPE,b'x'),invalido])
                with self.assertRaises(ValueError):
                    motor.instalar(arquivo,self.destino)
                self.assertEqual(list(self.destino.iterdir()),[])

    def test_zip_recusa_caminhos_e_links(self):
        arquivo = self.raiz/'teste.zip'
        for nome in ('../invalido.dll','/outro.dll','C:/origem.dll','..\\fora.dll','base.dll'):
            with self.subTest(nome=nome), zipfile.ZipFile(arquivo,'w') as z:
                z.writestr('llama-server.exe',b'x')
                item = zipfile.ZipInfo(nome)
                if nome == 'base.dll':
                    item.external_attr = (stat.S_IFLNK | 0o777) << 16
                z.writestr(item,b'x')
            with self.assertRaises(ValueError):
                motor.instalar(arquivo,self.destino)
            self.assertEqual(list(self.destino.iterdir()),[])
        self.assertFalse((self.destino.parent/'invalido.dll').exists())

    def test_recusa_sem_servidor_ou_limite(self):
        arquivo = self.pacote([('lib.so',tarfile.REGTYPE,b'x')])
        with self.assertRaises(ValueError):
            motor.instalar(arquivo,self.destino)
        arquivo = self.pacote([('llama-server',tarfile.REGTYPE,b'excesso')])
        with patch.object(motor,'_LIMITE',3), self.assertRaises(ValueError):
            motor.instalar(arquivo,self.destino)
        self.assertEqual(list(self.destino.iterdir()),[])


if __name__ == '__main__':
    unittest.main(verbosity=2)
