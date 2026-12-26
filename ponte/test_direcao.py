"""Integração sem rede. Não solicita downloads nem toca nos projetos reais."""
from pathlib import Path
import asyncio, hashlib, os, sys, tempfile, unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import servidor as s
import acelerador as a
import capacidade as c
import direcao as d
import filme as f
import midia, montagem, tarefas, revisao

class Direcao(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='travessia-direcao-')
        self.addCleanup(tmp.cleanup)
        self.raiz=Path(tmp.name).resolve()
        for mod in (f,midia,montagem,tarefas):
            self.enterContext(patch.object(mod,'HOME',self.raiz))
        self.enterContext(patch.object(a,'RAIZ',self.raiz/'gpu'))
        self.hw=dict(sistema='Linux',arquitetura='x86_64',ram_mib=32000,ram_livre_mib=20000,gpus=[],
                     disco_livre_mib=90000,temporario_livre_mib=80000)
        self.env=dict(hardware=self.hw,wan=dict(disponivel=False),automatico=a.diagnostico(self.hw),
                      whisper=True,vozes=['Helena'],colaborador=False,camadas=True)
    def test_mcp(self):
        nomes={t.name for t in asyncio.run(s.mcp.list_tools())}
        self.assertTrue({'avaliar_trabalho','planejar','estilos','sincronizar','preparar_video_ia','revisar'}<=nomes)
        with patch.object(c,'ambiente',return_value=self.env):
            self.assertEqual(s.avaliar_trabalho('Gere um vídeo realista do zero com voz e legendas')['estado'],'indisponivel')
            with self.assertRaises(ValueError):s.gerar_clipe_ia('Lua')
            with self.assertRaises(ValueError):s.preparar_video_ia()
        self.assertFalse(a.RAIZ.exists())
    def test_tipos(self):
        for nome in c.GUIA:
            self.assertTrue(c.avaliar(tipo=nome,env=self.env)['etapas'][0]['recomendacao'])
        self.assertEqual(c.avaliar('narrar',env=self.env)['estado'],'viavel')
        self.env['vozes']=[]
        self.assertEqual(c.avaliar('narrar',env=self.env)['estado'],'indisponivel')
        self.assertTrue(c.avaliar(arquivos=['../mal.mp4'],env=self.env)['arquivos_invalidos'])
    def test_gpu(self):
        self.hw['gpus']=[dict(fabricante='NVIDIA',id=0,vram_mib=16384,driver='580.11',arquitetura='8.6')]
        # Simule também o volume de instalação. O host do teste pode ter outro disco.
        from types import SimpleNamespace
        disco=SimpleNamespace(free=90000*a.MIB)
        with patch.object(a.sys,'version_info',(3,12)),patch.object(a.shutil,'disk_usage',return_value=disco):
            self.env['automatico']=a.diagnostico(self.hw)
            self.assertTrue(self.env['automatico']['apto'])
            self.assertEqual(c.avaliar(tipo='video_ia',env=self.env)['estado'],'condicional')
            disco.free=6000*a.MIB
            self.assertFalse(a.diagnostico(self.hw)['apto'])
            disco.free=90000*a.MIB
            self.hw['disco_livre_mib']=12000
            self.assertFalse(a.diagnostico(self.hw)['apto'])
        self.env['wan']['disponivel']=True
        self.hw['disco_livre_mib']=90000
        self.assertEqual(c.avaliar(tipo='video_ia',env=self.env,resolucao='hd',duracao=5)['estado'],'viavel')
    def test_integridade(self):
        dest=self.raiz/'pesos'
        dest.write_bytes(b'abcd')
        with self.assertRaises(ValueError):
            a.baixar('invalido',dest,4,hashlib.sha256(b'efgh').hexdigest(),lambda:False,None)
        self.assertEqual(dest.read_bytes(),b'abcd')
    def test_memoria(self):
        with patch.object(midia,'vozes',return_value=['pt_BR-helena-medium']):
            est=s.salvar_estilo(d.Estilo(nome='Órbita',voz='Helena',cor='#FFEEDD',look='cinema',semente=315))['estilo']
        self.assertEqual(s.estilos(est)['perfil']['voz'],'Helena')
        r=s.planejar('A luz',['@aneis','@voo','@mundo'],8,'A Terra. O céu está claro. Uma estrela.',estilo=est)
        p=f.abrir(r['projeto'])[0]
        self.assertEqual(p.resumo()['quadros'],8*24)
        self.assertEqual(p.cor,'#FFEEDD')
        self.assertTrue(all(cena.semente==315 for cena in p.cenas))
        self.assertEqual(s.revisar(r['projeto'],True)['projeto'],r['projeto'])
        self.assertEqual(c.avaliar(projeto=r['projeto'],env=self.env)['duracao'],8)
        with self.assertRaises(ValueError):s.estilos('../invalido')
    def test_render(self):
        r=s.planejar('Voo',['@voo','@mundo'],.8,resolucao='rascunho')
        resultado=tarefas.executar('render',dict(projeto=r['projeto'],distribuir=False),lambda *x:None,lambda:False)
        self.assertFalse(resultado['controle']['depois']['erros'])
        self.assertGreaterEqual(resultado['controle']['depois']['amostras'],3)
        self.assertIn('video',s.revisar(r['projeto'],video=resultado['fonte'])['revisao'])
    def test_recuperacao(self):
        r=s.planejar('Prova',['@mundo'],.5,resolucao='rascunho')
        with patch.object(revisao,'inspecionar',side_effect=[dict(erros=['erro de leitura']),dict(erros=[],avisos=[])]) as prova:
            resultado=tarefas.executar('render',dict(projeto=r['projeto']),lambda *x:None,lambda:False)
        self.assertEqual(prova.call_count,2)
        self.assertEqual(len(list(f.pasta('exportados').glob('*.mp4'))),1)
        self.assertEqual(resultado['controle']['tentativas'],2)

if __name__=='__main__':unittest.main(verbosity=2)
