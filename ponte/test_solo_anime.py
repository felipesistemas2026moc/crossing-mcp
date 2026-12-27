"""Synthetic terrain fixtures. No customer images or video needed."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np
from roteiro2d import Plano, VidaAnime
import planos2d as p
from solo_anime import Solo, limpar_sombras


class Terreno(unittest.TestCase):
    def setUp(self):
        self.bg = np.full((160,160,3),(36,77,42),'uint8')
        self.bg[36:135,77:97] = [169,215,243]
        self.bg[130:] = [169,113,73]
        self.actor = np.zeros((96,96,4),'uint8')
        self.actor[10:80,30:60] = [225,96,88,255]
        self.actor[70:90,35:47] = [32,28,25,255]
        self.actor[84:90,35:64] = [32,28,25,255]
        self.plan = dict(tipo='anime', duracao=1, fundo='midia/valley.webp', camadas=[
            dict(nome='Hero',imagem='midia/hero.png',poses=[
                dict(segundo=t,altura=.6,centro=(x,.90),pivo=(.5,.9375),chao=.90,
                     sombra=.35,ancoras={'apoio':(.48,.9375)},acao='passada')
                for t,x in [(0,.33),(.5,.72)]])])

    def scene(self, terreno, w=320, h=180, cache=None):
        with patch.object(p.pranchas,'carregar',return_value=self.bg), \
             patch.object(p,'carregar_faixa',return_value=self.actor.copy()):
            node = Plano(**self.plan, ambiente_anime=dict(terreno=terreno,luz=.1))
            return p.Palco(node,w,h,cache=cache)

    def test_crop_cache(self):
        from producao_dirigida import Camadas
        cache = Camadas()
        free = self.scene('livre',cache=cache)
        dry = self.scene('terra',cache=cache)
        self.assertTrue(np.array_equal(dry.bg[-4,4],self.bg[-4,4]))
        self.assertFalse(np.array_equal(free.bg[-4,4],dry.bg[-4,4]))
        self.assertIsNot(free.bg,dry.bg)
        self.assertIsNone(free.solo)
        self.assertFalse(dry.solo.agua)
        with self.assertRaisesRegex(ValueError,'AMBIENTE_FUNDO'):
            Plano(**dict(self.plan,fundo=None),ambiente_anime=dict(terreno='agua'))

    def test_sequential_and_parallel(self):
        for w,h in [(320,180),(180,320),(200,200)]:
            stage = self.scene('cachoeira',w,h)
            initial = stage.bg.copy()
            self.assertTrue(stage.solo.passos)
            before = stage.quadro(.16)
            after = stage.quadro(.52)
            self.assertGreater(cv.absdiff(before[-h//10:],after[-h//10:]).mean(),1)
            self.assertTrue(np.array_equal(before,stage.quadro(.16)))
            self.assertTrue(np.array_equal(initial,stage.bg))
            self.assertTrue(np.isfinite(before).all())
            self.assertEqual(before.shape,(h,w,3))
            self.assertEqual(before.dtype,np.uint8)

    def test_waterfall_moves_not_sky(self):
        surface = Solo(self.bg,VidaAnime(terreno='cachoeira'))
        self.assertIsNotNone(surface.cascata)
        a,b = self.bg.copy(),self.bg.copy()
        surface.animar(a,0.)
        surface.animar(b,.24)
        self.assertGreater(cv.absdiff(a,b)[95:114,80:95].mean(),2.)
        self.assertTrue(np.array_equal(a[:25],b[:25]))
        self.assertTrue(np.array_equal(a[:,0][:105],b[:,0][:105]))
        self.assertTrue(np.array_equal(self.bg[:25],b[:25]))

    def test_light_tracks_wind_and_cut_time(self):
        bg=self.bg.copy()
        rng=np.random.default_rng(4)
        bg[42:99,15:56,1]=rng.integers(66,153,(57,41),dtype='uint8')
        def at(phase,local,wind):
            a=bg.copy()
            s=Solo(bg,VidaAnime(terreno='cachoeira',vento=wind,fase=phase))
            s.animar(a,local)
            return a
        a=at(.5,.25,.78)
        np.testing.assert_array_equal(a,at(.75,0,.78))
        b=at(.5,.25,0)
        self.assertGreater(cv.absdiff(a,b)[50:95,20:50].mean(),2)
        np.testing.assert_array_equal(a[:25],b[:25])
        np.testing.assert_array_equal(a[:,72:],b[:,72:])

    def test_shadow_at_sole_and_reflection(self):
        dry = Solo(self.bg,VidaAnime(terreno='terra'))
        wet = Solo(self.bg,VidaAnime(terreno='agua'))
        # The sole is far from the center because of a lunge.
        cel = self.actor.copy()
        st = SimpleNamespace(centro=(130,144),chao=.90,alfa=1.,sombra=.4,local=.33)
        ground = np.full_like(self.bg,180)
        a,b = ground.copy(),ground.copy()
        dry.projetar(a,st,cel,5,54)
        wet.projetar(b,st,cel,5,54)
        self.assertLess(a[143,55,0],a[143,130,0])
        self.assertTrue(np.array_equal(a[150:],ground[150:]))
        self.assertFalse(np.array_equal(b[150:],ground[150:]))
        st.alfa=0
        wet.projetar(ground,st,cel,5,54)
        self.assertTrue(np.all(ground==180))

    def test_gray_costume_and_baked_cast_shadow(self):
        src = np.zeros((180,360,4),'uint8')
        src[151:158,12:120] = [159,156,152,255]
        src[143:164,187:335] = [38,42,45,255]
        src[151:158,205:325] = [159,156,152,255]
        src[55:150,130:171] = [159,156,152,255]
        expected = src.copy()
        expected[151:158,12:120] = 0
        limpar_sombras(src,(2,1))
        np.testing.assert_array_equal(src,expected)

    def test_broad_hand_shadow(self):
        image = np.zeros((256,256,4),'uint8')
        cv.ellipse(image,(138,226),(93,15),0,0,360,(164,159,156,255),-1)
        image[70:239,58:79] = [238,176,129,255]
        hand = image[:,58:79].copy()
        limpar_sombras(image,(1,1))
        np.testing.assert_array_equal(image[:,58:79],hand)
        self.assertFalse(image[226,154].any())

    def test_split_across_a_face(self):
        sheet = np.zeros((200,400,4),'uint8')
        sheet[10:180,10:160] = [214,31,42,255]
        sheet[10:180,192:350] = [0,0,247,255]
        sheet[67:72,350:399] = [0,38,247,255]
        intact = sheet[:,:160].copy()
        limpar_sombras(sheet,(2,1))
        np.testing.assert_array_equal(intact,sheet[:,:160])
        self.assertFalse(sheet[:,160:200].any())
        self.assertTrue(sheet[:,398:,2].any())
        self.assertTrue(sheet[:,200:202,2].any())
        once = sheet.copy()
        limpar_sombras(sheet,(2,1))
        np.testing.assert_array_equal(sheet,once)

    def test_dust_stays_at_takeoff(self):
        stage = self.scene('terra')
        x,y = stage.solo.passos[0][1:3]
        before = stage.bg.copy()
        stage.solo.animar(before,.12)
        self.assertFalse(np.array_equal(before[y-12:y+6,x-22:x+10],stage.bg[y-12:y+6,x-22:x+10]))
        self.assertTrue(np.array_equal(before[:,160:],stage.bg[:,160:]))


if __name__=='__main__':
    unittest.main()
