"""Synthetic reports only. No project, model, audio or video files."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from comparar_tomadas import comparar


def shot():
    return dict(fps=24, inicio_s=0., fim_s=2., parcial=False, quadros=48, quadros_total=48,
                exposicoes=dict(um=0,dois=24,tres_ou_mais=0), possiveis_cortes=2,
                cortes_s=[.5,1.25], audio=dict(estado='medido',sha256_pcm='a'*64),
                movimento=dict(pares_distintos=23,pares_estimados=21,base_px=[320,180],
                               centro_relativo_p90_px=4.,camera_p90_px=.4,deriva_borda_p75_px=.5))


class Comparison(unittest.TestCase):
    def test_clock_and_motion(self):
        current = shot()
        current['exposicoes'].update(um=16,dois=16)
        current['movimento'].update(pares_distintos=31,pares_estimados=29,
                                   centro_relativo_p90_px=2.3,camera_p90_px=1.9,deriva_borda_p75_px=2.)
        report = comparar(current,shot())
        self.assertEqual(report['anterior']['exposicoes_s'],12)
        self.assertEqual(report['atual']['cobertura_fluxo'],1)
        self.assertEqual(report['delta']['exposicoes_s'],4)
        self.assertEqual(report['delta']['movimento']['centro_relativo_p90_px'],-1.7)
        self.assertIn('câmera',' '.join(report['alertas']))
        self.assertIn('cenário',' '.join(report['alertas']))
        json.dumps(report,allow_nan=False)

    def test_partial_even_when_same_window(self):
        part = dict(shot(),parcial=True,quadros_total=132)
        for a,b in ((part,shot()),(shot(),part),(part,part)):
            result = comparar(a,b)
            self.assertFalse(result['comparavel'])
            self.assertIsNone(result['delta'])
            self.assertIsNone(result['audio_pcm_igual'])
            self.assertIsNone(result['cortes_diferentes'])

    def test_reused_pcm_with_different_cuts(self):
        result = comparar(dict(shot(),cortes_s=[.6,1.25]),shot())
        self.assertTrue(result['audio_pcm_igual'])
        self.assertTrue(result['cortes_diferentes'])
        self.assertIn('intencional',' '.join(result['alertas']))
        self.assertTrue(result['comparavel'])
        self.assertNotIn('a'*64,json.dumps(result))
        self.assertFalse(comparar(dict(shot(),cortes_s=[.51,1.25]),shot())['cortes_diferentes'])
        self.assertIsNone(comparar(dict(shot(),cortes_s=[.5]),shot())['cortes_diferentes'])

    def test_missing_audio(self):
        for audio in ({}, {'estado':'silêncio','sha256_pcm':'a'*64}, {'sha256_pcm':'abc'}):
            self.assertIsNone(comparar(dict(shot(),audio=audio),shot())['audio_pcm_igual'])
        self.assertFalse(comparar(dict(shot(),audio={'sha256_pcm':'b'*64}),shot())['audio_pcm_igual'])

    def test_shifted_action_without_cuts(self):
        result=comparar(dict(shot(),mudancas_fortes_s=[.7,1.65]),dict(shot(),mudancas_fortes_s=[.67,1.1]))
        self.assertTrue(result['audio_pcm_igual'])
        self.assertFalse(result['cortes_diferentes'])
        self.assertIn('sincronização',' '.join(result['alertas']))

    def test_low_flow_and_still(self):
        poor = shot()
        poor['movimento']['pares_estimados']=2
        result = comparar(poor, shot())
        self.assertIn('baixa cobertura',' '.join(result['alertas']))
        self.assertTrue(all(value is None for value in result['delta']['movimento'].values()))
        still = dict(shot(),exposicoes=dict(um=0,dois=0,tres_ou_mais=1),possiveis_cortes=0,cortes_s=[],
                     movimento=dict(base_px=[320,180],pares_distintos=0,pares_estimados=0))
        self.assertIsNone(comparar(still,shot())['atual']['cobertura_fluxo'])

    def test_mismatch_and_invalid(self):
        current=shot()
        current['movimento']['base_px']=[180,320]
        self.assertIsNone(comparar(current,shot())['delta']['movimento']['camera_p90_px'])
        for bad in ({},dict(shot(),fim_s=0),dict(shot(),fps=float('nan'))):
            with self.assertRaises(ValueError):
                comparar(shot(),bad)


if __name__=='__main__':
    unittest.main()
