"""Biblioteca de teste isolada. Nenhuma imagem do acervo privado."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]
import numpy as np
import curador_auto as ca
import filme as f
import repertorio as r
import test_repertorio as fix


class Curador(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-curador-')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        h = patch.object(f, 'HOME', self.home)
        h.start()
        self.addCleanup(h.stop)

    def estudo(self, **kwargs):
        return fix.Repertorio.estudo(self, **kwargs)

    def pose(self, ator=False):
        caminho = fix.png('azul.png', '#0099ff')
        fig = f.recurso(caminho).read_bytes()
        ident = f.uid()
        d = dict(categoria='ator' if ator else 'referencia',
                 estado='aprovado' if ator else 'referencia', grade=[1,1],
                 imagem=caminho, nome='Azul • guarda', fundo='alfa',
                 etiquetas=['Azul'], sha256=ca._sha(fig))
        (f.pasta('direcao')/'selecao.json').write_text(json.dumps({caminho:d}))
        if ator:
            fonte = f'gerados/atlas-{ident}.png'
            (f.pasta('gerados') / Path(fonte).name).write_bytes(fig)
            item = dict(d, original_sha256=d['sha256'], fonte=fonte, atlas=ident)
            (f.pasta('atlas')/(ident+'.json')).write_text(json.dumps(item))
        return caminho

    def test_recortes_exigem_ordem_aprovada(self):
        from collections import Counter
        path=self.pose(True)
        meta=next(f.pasta('atlas').glob('*.json'))
        data=json.loads(meta.read_bytes())
        name='Azul • salto'
        data.update(grade_origem=[2,1],selecionar=[2],nome=name,margem=2)
        meta.write_text(json.dumps(data))
        fichas=ca.curadoria.index()
        fichas[path].update(grade=[2,1],margem=2,sequencias=[dict(nome=name,selecionar=[2])])
        (f.pasta('direcao')/'selecao.json').write_text(json.dumps(fichas))
        self.assertEqual(ca._agrupar(Counter())['Azul']['atlas'][0]['selecionar'],[2])
        data.update(selecionar=[1])
        meta.write_text(json.dumps(data))
        self.assertFalse(ca._agrupar(Counter()))

    def test_validacao_sem_efeitos_e_sem_caminho(self):
        self.assertEqual(ca.atualizar_acervo()['elegiveis'], 0)
        self.assertEqual(list(self.home.iterdir()), [])
        for limite in [0, 257, 1.2, True]:
            with self.assertRaises(ValueError):
                ca.atualizar_acervo(limite=limite)
        with self.assertRaises(ValueError):
            ca.atualizar_acervo('false')
        with self.assertRaises(TypeError):
            ca.atualizar_acervo(home='outra')

    def test_dupla_reutilizavel_e_deduplicada(self):
        self.estudo(pessoas=2)
        self.estudo(pessoas=2)
        antes = set(self.home.rglob('*'))
        previa = ca.atualizar_acervo()
        self.assertEqual(previa['resumo']['duplas'], 2)
        self.assertEqual(previa['gravados'], 0)
        self.assertEqual(antes, set(self.home.rglob('*')))
        a = ca.atualizar_acervo(False, 1)
        self.assertEqual((a['gravados'], a['excedentes']), (1, 1))
        d = r._ler(a['registros'][0])
        self.assertEqual(d['atores'], 2)
        self.assertIn('aproximacao', d['qualidade'])
        self.assertIn('apoio-provavel', d['etiquetas'])
        self.assertEqual(ca.atualizar_acervo(False)['gravados'], 1)
        self.assertEqual(ca.atualizar_acervo(False)['gravados'], 0)
        self.assertEqual(len(r.consultar_repertorio()['itens']), 2)

    def test_recusa_alertas_estaticos_e_referencias(self):
        self.estudo(estatico=True, deslocar=True)
        self.estudo(uso='referencia_visual')
        for extra in [dict(avisos=['Troca de identidade']), dict(janela=[0,0,.5,.5])]:
            p = f.pasta('estudos')/(self.estudo()+'.json')
            p.write_text(json.dumps(dict(json.loads(p.read_bytes()), **extra)))
        a = ca.atualizar_acervo(False)
        self.assertEqual(a['gravados'], 0)
        self.assertEqual(a['impedimentos']['sem_articulacao'], 2)
        self.assertEqual(a['impedimentos']['close_ou_alerta'], 4)
        self.assertEqual(a['impedimentos']['referencia_visual'], 2)

    def test_recusa_alerta_editorial_sobreposto(self):
        est = self.estudo()
        p = f.pasta('estudos')/(est+'.json')
        m = json.loads(p.read_bytes())
        for i, parte in enumerate(m['trechos']):
            parte.update(inicio=i/2, fim=(i+1)/2)
        m.update(video='midia/teste.mp4', inicio=0, avisos=[])
        p.write_text(json.dumps(m))
        ficha = dict(estudo=est, alerta='Incerteza de ator', inicio=1, fim=20)
        fonte = dict(video=m['video'], trechos=[dict(estudos=[ficha])], fps=24)
        idx = dict(versao=1, fontes=[fonte], apelidos={est:'teste'})
        (f.pasta('direcao')/'fontes-v1.json').write_text(json.dumps(idx))
        self.assertEqual(ca.atualizar_acervo(False)['gravados'], 0)
        self.assertEqual(m, json.loads(p.read_bytes()))

    def test_busca_por_estudo_e_trecho_sem_alterar_indice(self):
        est = self.estudo()
        p = f.pasta('estudos')/(est+'.json')
        m = json.loads(p.read_bytes())
        m.update(camera='', direcao='', efeitos='', origem='', pontos=18,
                 video='midia/clip.mp4', inicio=0, avisos=[])
        p.write_text(json.dumps(m))
        (f.pasta('midia')/'clip.mp4').write_bytes(b'teste')
        trecho = dict(codigo='clip', estudos=[dict(estudo=est, codigo='A')],
                      janela=[0,24], atividade=1)
        fonte = dict(id='a', video=m['video'], trechos=[trecho], fps=24, bytes=5)
        idx = dict(versao=1, fontes=[fonte], apelidos={est:'teste'})
        arquivo = f.pasta('direcao')/'fontes-v1.json'
        arquivo.write_text(json.dumps(idx))
        antes = arquivo.read_bytes()
        ids = ca.atualizar_acervo(False)['registros']
        for ficha in [ca.oficina.consultar_movimentos()['estudos'][0],
                      ca.oficina.consultar_movimentos(modo='trechos')['itens'][0]['estudos'][0]]:
            self.assertEqual(ficha['registro'], ids[0])
            self.assertEqual([d['registro'] for d in ficha['registros']], ids)
        self.assertEqual(antes, arquivo.read_bytes())
        self.assertEqual(ca.vincular_registros(self.home/'outra', idx), {})
        m['acao'] = 'campo alterado'
        p.write_text(json.dumps(m))
        self.assertNotIn('registro', ca.oficina.consultar_movimentos()['estudos'][0])

    def test_referencia_jamais_vira_rig(self):
        caminho = self.pose()
        a = ca.atualizar_acervo(False)
        vista = r._ler(a['registros'][0])['vistas'][0]
        self.assertEqual(vista['uso'], 'referencia')
        self.assertEqual(vista['juntas'], [])
        self.assertEqual(ca.atualizar_acervo(False)['gravados'], 0)
        f.recurso(caminho).write_bytes(b'alterado')
        self.assertEqual(ca.atualizar_acervo()['impedimentos']['imagem_invalida'], 1)

    @patch.object(ca.captura, 'diagnostico', return_value={'disponivel':False})
    def test_sem_pesos_nao_inventa_juntas(self, _):
        self.pose(ator=True)
        a = ca.atualizar_acervo(False)
        self.assertEqual(a['gravados'], 0)
        self.assertEqual(a['impedimentos']['dwpose_indisponivel'], 1)

    @patch.object(ca.captura, 'diagnostico', return_value={'disponivel':True})
    @patch.object(ca.captura, '_DWPose')
    def test_aplica_movimento_apos_validacao_do_png(self, modelo, _):
        self.pose(ator=True)
        self.estudo()
        juntas = np.column_stack((fix.JUNTAS, np.ones(18)))
        modelo.return_value.corpo.return_value = juntas
        antes = set(self.home.rglob('*'))
        self.assertEqual(ca.atualizar_acervo()['resumo']['articuladas'], 1)
        self.assertEqual(antes, set(self.home.rglob('*')))
        a = ca.atualizar_acervo(False)
        self.assertEqual(a['gravados'], 3)
        mov, _, ident = a['registros']
        vista = r._ler(ident)['vistas'][0]
        self.assertEqual(vista['uso'], 'articular')
        self.assertEqual(len(vista['juntas']), 18)
        plano = dict(movimento=mov, papeis=[dict(ator=1,vista='base')],
                     fundo=fix.png('fundo.png', '#008811'))
        r.montar_acao_anime([ident], [plano], validar_apenas=True)
        self.assertEqual(ca.atualizar_acervo(False)['gravados'], 0)


if __name__ == '__main__':
    unittest.main()
