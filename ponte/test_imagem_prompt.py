"""Private fixtures. No real image generation or downloads in unit tests."""
import asyncio,json,sys,tempfile,unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
from PIL import Image
import filme as f
import imagem_prompt as g
import tarefas

class Teste(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='crossing-image-')
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        (self.root/'one').mkdir()
        (self.root/'two').mkdir()
        self.enterContext(patch.object(f,'HOME',self.root/'one'))
        self.enterContext(patch.object(g,'_base',return_value=self.root))
        for name in ('sd-cli','sd-cli.exe','dream8.safetensors','taesd.safetensors'):
            file=self.root/name
            file.write_bytes(b'fixture')
            file.chmod(0o700)
        self.op=g._pedido('Deep forest','anime','horizontal','previa',42)

    def test_input(self):
        for text in ('  ','<lora:etc>','https://example.org', '../outside','a'*651):
            with self.assertRaises(ValueError):g._pedido(text,'anime','horizontal','previa',0)
        self.assertEqual(g._tela(self.op),(448,256,4))
        self.assertEqual(g._tela(dict(self.op,formato='vertical',qualidade='final')),(448,768,8))
        self.assertNotEqual(g._chave(self.op),g._chave(dict(self.op,semente=14)))
        (self.root/'dream8.safetensors').unlink()
        with self.assertRaisesRegex(ValueError,'IMAGEM_MOTOR'):g._reusar(self.op)

    def start(self,kind,op):
        doc=dict(tipo=kind,tarefa=f.uid(),estado='fila')
        tarefas.gravar(f.registro(doc['tarefa'],'tarefas'),doc)
        return doc

    def test_fila(self):
        with patch.object(tarefas,'iniciar',side_effect=self.start) as start:
            with ThreadPoolExecutor(4) as pool:
                jobs=list(pool.map(g._reusar,[self.op]*4))
            self.assertEqual(sum(not reuse for _,reuse in jobs),1)
            start.assert_called_once()
            job=jobs[0][0]
            tarefas.gravar(f.registro(job['tarefa'],'tarefas'),dict(job,estado='erro'))
            self.assertFalse(g._reusar(self.op)[1])
            with patch.object(f,'HOME',self.root/'two'):
                self.assertFalse(g._reusar(self.op)[1])

    def test_reuso(self):
        def fixture(cli,model,folder,op,*args):
            file=folder/'exemplo.png'
            image=Image.new('RGB',(448,256))
            image.paste('red',(0,0,99,244))
            image.save(file)
            return file
        with patch.object(tarefas,'iniciar',side_effect=self.start) as start,patch.object(g,'_processar',side_effect=fixture):
            job,_=g._reusar(self.op)
            result=g.executar(self.op,lambda *_:None,lambda:False)
            tarefas.gravar(f.registro(job['tarefa'],'tarefas'),dict(job,estado='concluida',resultado=result))
            response=asyncio.run(g.gerar_imagem('Deep    forest'))
            self.assertTrue(json.loads(response[0].text)['reutilizada'])
            self.assertEqual(response[1].mimeType,'image/png')
            self.assertEqual(len(asyncio.run(g.gerar_imagem('Deep forest',mostrar=False))),1)
            start.assert_called_once()
            f.recurso(result['fonte']).write_bytes(b'alterado')
            self.assertFalse(g._reusar(self.op)[1])

if __name__=='__main__':unittest.main()
