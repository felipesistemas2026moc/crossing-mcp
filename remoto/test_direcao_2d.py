"""Only numeric fixtures. No server, media files or messages."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import direcao_2d as d


class Exercise(unittest.TestCase):
    def case(self,**updates):
        return d.Ensaio(**(d.exemplo()['ensaio']|updates))

    def test_worked_example(self):
        exercise=self.case()
        plan=d.preparar(exercise)
        self.assertEqual(plan['quadros_planejados'],48)
        self.assertEqual(len(exercise.exposicoes),24)
        self.assertFalse(plan['correcoes'])
        self.assertEqual(plan['deixa_provisoria']['quadro'],20)
        self.assertAlmostEqual(plan['gatilho_provisorio']['segundo'],20/24)
        self.assertEqual(plan['celulas']['contato'],12)
        self.assertEqual(plan['impactos'],[12,14])
        self.assertEqual(plan['proteger'],[11,12,13,14])
        self.assertFalse(set(plan['exposicao_suficiente']) & set(plan['proteger']))
        self.assertTrue(all(exercise.exposicoes[q-1]>=2 for q in plan['exposicao_suficiente']))

    def test_bad_order_no_sound_cue(self):
        for values in (dict(guarda=22),dict(apoio=22),dict(contato=24),
                       dict(compressao=21),dict(saida=19),dict(guarda=16)):
            p=d.preparar(self.case(**values))
            self.assertTrue(p['correcoes'])
            self.assertNotIn('deixa_provisoria',p)
            self.assertNotIn('gatilho_provisorio',p)

    def test_missing_contact_point(self):
        p=d.preparar(self.case(exposicoes=None,ponto=None))
        self.assertNotIn('deixa_provisoria',p)
        self.assertNotIn('celulas',p)
        self.assertAlmostEqual(p['segundos']['contato'],20/24)

    def test_bounds(self):
        for values in (dict(guarda=True),dict(fps=48),dict(contato=0),dict(saida=49),
                       dict(exposicoes=[0,48]),dict(exposicoes=[600,600]),dict(extra=1),
                       dict(ponto=[float('nan'),0]),dict(ponto=[.2,1.2])):
            with self.assertRaises(ValueError):
                self.case(**values)

    def test_report_requires_same_clock(self):
        r=dict(amostras_s=[.33,.8333],fps=24,quadros_total=48,audio={})
        item=d.conferir(self.case(),r)
        self.assertNotIn('contato',item['sem_amostra_exata'])
        self.assertIn('guarda',item['sem_amostra_exata'])
        self.assertIsNone(item['ataque_proximo'])
        for invalid in (dict(fps=23.976),dict(quadros_total=49),dict(quadros_total=31)):
            with self.assertRaisesRegex(ValueError,'ENSAIO_VIDEO'):
                d.conferir(self.case(),r|invalid)

    def test_six_topics_and_existing_review(self):
        self.assertEqual(len(d.aula('guia')['licoes']),6)
        r=dict(movimento=dict(pares_distintos=20,pares_estimados=3),audio=dict(estado='sem faixa'),
               comparacao=dict(alertas=['Outro ritmo.']),parcial=True)
        tips=d.orientar_relatorio(r)['rever']
        self.assertEqual(len(tips),4)
        self.assertIn('Outro ritmo.',tips)


if __name__=='__main__':
    unittest.main()
