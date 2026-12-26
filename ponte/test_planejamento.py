"""Protocol regression. Fake capacity, no network calls, no inference."""
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import capacidade
import falhas
import filme
import tarefas


class Planejamento(unittest.TestCase):
    def setUp(self):
        self.hw=dict(ram_livre_mib=7000,gpus=[dict(fabricante='AMD',vram_mib=2048)],
                     disco_livre_mib=95000,temporario_livre_mib=92000)
        self.env=dict(hardware=self.hw,wan=dict(disponivel=False),
                      automatico=dict(apto=False,motivos=['GPU ausente']),
                      estilo_onnx=dict(disponivel=True),bloqueio=dict(blender=True),
                      whisper=True,vozes=[],voz_cliente=True,colaborador=False)

    def plano(self,pedido,**kwargs):
        return capacidade.avaliar(pedido,env=self.env,**kwargs)

    def test_estudio(self):
        r=self.plano('Uma luta em 3D com câmera fixa em um estúdio, sem áudio')
        self.assertEqual([e['tipo'] for e in r['etapas']],['atuacao_3d'])
        self.assertIn('filmar_3d',r['execucao']['ferramentas_sugeridas'])
        self.assertIn('studio',capacidade.tipos('Importar um projeto do Studio 14'))
        self.assertIn('studio',capacidade.tipos('meu-filme.zip'))

    def test_ordenar(self):
        r=self.plano('Redesenhar em estilo Mosaic na CPU depois de coreografar luta 3D, exportar_rig_3d para Blender',fps=60,resolucao='4k')
        self.assertEqual([e['tipo'] for e in r['etapas']],['atuacao_3d','rig_3d','estilo_onnx'])
        self.assertEqual(r['etapas'][-1]['parametros']['redesenhar_video']['motor'],'estilo_onnx')
        self.assertEqual(r['carga_estimada']['quadros'],600)
        self.assertGreater(r['carga_estimada']['checkpoint_rgb_mib'],14000)
        self.assertNotIn('studio',capacidade.tipos('Em estúdio'))
        self.assertEqual(self.plano('exportar_rig_3d para Blender')['etapas'][0]['tipo'],'rig_3d')
        self.env['bloqueio']['blender']=False
        self.assertEqual(self.plano('exportar_rig_3d para Blender')['estado'],'indisponivel')

    def test_nao_substituir(self):
        self.assertEqual(self.plano('Redesenhar vídeo com estilo Mosaic na CPU')['estado'],'condicional')
        self.env['estilo_onnx']['disponivel']=False
        r=self.plano('Redesenhar vídeo com estilo Mosaic na CPU')
        self.assertEqual(r['execucao']['etapas_bloqueadas'],['estilo_onnx'])
        self.assertFalse(r['execucao']['automatico'])
        self.assertNotIn('redesenhar_video',r['execucao']['ferramentas_sugeridas'])
        self.assertEqual(self.plano('Gerar vídeo por IA no Wan')['estado'],'indisponivel')

    def test_catalogo_privado(self):
        with patch.dict('os.environ',{'CROSSING_REMOTO':'1'}):
            r=self.plano('Importar projeto Studio 14')
            self.assertEqual(r['estado'],'indisponivel')
            self.assertNotIn('render_studio',r['execucao']['ferramentas_sugeridas'])
        self.assertNotIn('atuacao_3d',capacidade.tipos('luta 2D com sprites'))
        self.assertIn('atuacao_3d',capacidade.tipos('3D fight in a studio'))

    def test_worker_remoto(self):
        with patch.dict('os.environ',{'CROSSING_COMFY_SOCKET':'/tmp/test.sock'}):
            self.env['redesenho']=dict(disponivel=True,gpu=dict(disponivel=True,livre_mib=1024))
            r=self.plano('Redesenhar quadro a quadro com ComfyUI e ControlNet')
            self.assertEqual(r['execucao']['perfis'],['comfyui_socket'])
            self.assertIn('1024',str(r['etapas'][0]['condicoes']))

    def test_piloto(self):
        tarefa=dict(estado='concluida',tipo='filmagem3d',tempo_s=3.,resultado=dict(quadros=24,dimensoes=[640,360]))
        with patch.object(tarefas,'consultar',return_value=tarefa):
            r=self.plano('Luta 3D',fps=24,resolucao='rascunho',duracao=5,tarefa_piloto='a'*16)
            self.assertEqual(r['carga_estimada']['tempo_etapa']['estimativa_s'],15)
            with self.assertRaises(ValueError):self.plano('Luta 3D',resolucao='hd',tarefa_piloto='a'*16)
            tarefa.update(tipo='redesenho',resultado=dict(motor='estilo_onnx',tempo_segundos=4.,redesenhados=10,largura=640,altura=360))
            r=self.plano('Mosaic',fps=30,resolucao='rascunho',duracao=5,tarefa_piloto='a'*16)
            self.assertEqual(r['carga_estimada']['tempo_etapa']['estimativa_s'],60)
            tarefa['resultado']['retomados']=1
            with self.assertRaises(ValueError):self.plano('Mosaic',resolucao='rascunho',tarefa_piloto='a'*16)

    def test_falhas(self):
        for erro,codigo in [(MemoryError(),'RAM_INSUFICIENTE'),(ValueError('CUDA out of memory'),'VRAM_INSUFICIENTE'),
                            (TimeoutError(),'TEMPO_EXCEDIDO'),(OSError(28,'full'),'DISCO_INSUFICIENTE'),
                            (ValueError('Instale o perfil'),'DEPENDENCIA_AUSENTE')]:
            self.assertEqual(falhas.classificar(erro,'render')['codigo'],codigo)
        with tempfile.TemporaryDirectory() as d,patch.object(filme,'HOME',Path(d).resolve()),patch.object(tarefas,'_lancar'),patch.object(tarefas,'executar',side_effect=MemoryError()):
            chave=tarefas.iniciar('render',{})['tarefa']
            tarefas.worker(chave)
            r=tarefas.consultar(chave)
            self.assertEqual(r['estado'],'erro')
            self.assertEqual(r['falha']['codigo'],'RAM_INSUFICIENTE')
            self.assertIn('tempo_s',r)


if __name__=='__main__':unittest.main(verbosity=2)
