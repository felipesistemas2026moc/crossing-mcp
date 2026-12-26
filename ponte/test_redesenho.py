"""MP4 e PNG reais em pasta descartável. Transporte ComfyUI inteiramente simulado."""
from fractions import Fraction
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]

import cv2 as cv
import httpx
import numpy as np
import controle_visual
import filme as f
import midia
import redesenho as r
import wan


def ffmpeg(args,dados=None):
    return subprocess.check_output(midia.BASE+args,input=dados,timeout=20,creationflags=midia.FLAGS)


def criar(arq,fps='12',audio=True):
    """Seis imagens em duas tomadas. A dimensão 118 exige pad e recorte."""
    rng=np.random.default_rng(3)
    a=rng.integers(25,95,(82,118,3),dtype=np.uint8)
    cv.rectangle(a,(36,25),(67,53),(250,220,240),-1)
    b=255-a
    amostras=np.stack([np.roll(a if i<4 else b,2*i,axis=1) for i in range(6)])
    args=['-f','rawvideo','-pix_fmt','bgr24','-r',fps,'-s','118x82','-i','pipe:0']
    if audio:
        args+=['-f','lavfi','-i','anullsrc=sample_rate=48000:channel_layout=stereo',
               '-t',str(float(6/Fraction(fps))),'-c:a','aac']
    ffmpeg(args+['-c:v','libx264','-pix_fmt','yuv420p','-crf','14','-threads','1',str(arq)],
           amostras.tobytes())


def audio(arq):
    return ffmpeg([*midia.entrada(arq),'-map','0:a:0','-c:a','copy','-f','adts','pipe:1'])


def esquema():
    obj={}
    for no in r._grafo(r.PADRAO|{'texto':'teste'},r._modelo(),'a','b',0).values():
        req={}
        for chave,valor in no['inputs'].items():
            req[chave]=['STRING',{}]
            if chave=='ckpt_name':
                req[chave]=['COMBO',dict(options=[valor])]
            if chave=='control_net_name':
                req[chave]=[[valor],{}]
        obj[no['class_type']]={'input':{'required':req}}
    return obj


class Transporte(unittest.TestCase):
    def test_loopback_padrao(self):
        with patch.dict(os.environ,TRAVESSIA_COMFY_PORT='8188'):
            os.environ.pop('CROSSING_COMFY_SOCKET',None)
            with wan.cliente() as cliente:
                self.assertEqual(str(cliente.base_url),'http://127.0.0.1:8188')
                self.assertFalse(cliente.trust_env or cliente.follow_redirects)

    def test_socket_exclusivo(self):
        with tempfile.TemporaryDirectory(prefix='crossing-redraw-uds-') as tmp:
            arq=Path(tmp).resolve()/'motor.sock'
            arq.touch()
            with patch.dict(os.environ,TRAVESSIA_COMFY_PORT='invalida'),patch.object(httpx,'HTTPTransport') as transporte:
                for incorreto in ('','motor.sock',str(arq),str(arq.with_suffix('.ausente'))):
                    os.environ['CROSSING_COMFY_SOCKET']=incorreto
                    with self.assertRaisesRegex(ValueError,'socket Unix'):
                        wan.cliente()
                transporte.assert_not_called()
                os.environ['CROSSING_COMFY_SOCKET']=str(arq)
                transporte.return_value=httpx.MockTransport(lambda req:httpx.Response(200,json={'ok':True}))
                with patch.object(Path,'is_socket',return_value=True),wan.cliente() as cliente:
                    transporte.assert_called_once_with(uds=str(arq),trust_env=False)
                    self.assertFalse(cliente.trust_env or cliente.follow_redirects)
                    self.assertTrue(cliente.get('/object_info').json()['ok'])

    def test_tamanho_tempo_e_rotas(self):
        def simular(req):
            self.assertEqual(req.headers['accept-encoding'],'identity')
            self.assertLessEqual(req.extensions['timeout']['connect'],5)
            return self.resposta
        class Parcelas(httpx.SyncByteStream):
            def __iter__(self):
                yield b'123'
                yield b'456'
        with httpx.Client(transport=httpx.MockTransport(simular),base_url='http://127.0.0.1:8188') as http:
            for resp,codigo in [
                (httpx.Response(200,stream=Parcelas()),'resposta_grande'),
                (httpx.Response(200,headers={'Content-Length':'9999999'}),'resposta_grande'),
                (httpx.Response(200,headers={'Content-Encoding':'zstd'},stream=Parcelas()),'resposta_codificada'),
                (httpx.Response(200,content=b'\xff'),'json_comfy'),
                (httpx.Response(200,json=[]),'json_comfy'),
                (httpx.Response(307,headers={'location':'http://example.org/'}),'http_comfy')
            ]:
                self.resposta=resp
                with self.subTest(codigo=codigo),self.assertRaises(wan.FalhaComfy) as erro:
                    wan.resposta(http,'/system_stats',limite=5)
                self.assertEqual(erro.exception.falha['codigo'],codigo.upper())
            with self.assertRaises(wan.FalhaComfy) as erro:
                wan.resposta(http,'/prompt','POST',content=b'x'*(wan.MIB+1))
            self.assertEqual(erro.exception.falha['codigo'],'ENVIO_GRANDE')
            for url in ['http://example.org/','//example.org/','/history/../x','/object_info?chave=1']:
                with self.assertRaises(ValueError):
                    wan.resposta(http,url)
            self.resposta=httpx.Response(200,stream=Parcelas())
            with patch.object(wan.time,'monotonic',side_effect=[1.,2.,3.,8.]):
                with self.assertRaises(wan.FalhaComfy) as erro:
                    wan.resposta(http,'/view',tempo=5)
                self.assertEqual(erro.exception.falha['codigo'],'TEMPO_COMFY')

    def test_oom_sem_revelar_mensagem_do_servidor(self):
        for tipo,codigo in [('MemoryError','RAM_INSUFICIENTE'),('torch.cuda.OutOfMemoryError','VRAM_INSUFICIENTE')]:
            detalhe=dict(exception_type=tipo,exception_message='prompt privado',traceback=['/srv/segredo'])
            erro=wan.falha_execucao({'messages':[['execution_error',detalhe]]})
            self.assertEqual(erro.falha['codigo'],codigo)
            self.assertTrue(erro.falha['recuperavel'])
            self.assertNotIn('privado',json.dumps(erro.falha))
            self.assertNotIn('segredo',json.dumps(erro.falha))

    def test_memoria_individual_por_dispositivo(self):
        placas=[dict(type='cuda',vram_free=321*wan.MIB,vram_total=8192*wan.MIB,
                     torch_vram_free=100*wan.MIB,name='ignorar'),
                dict(type='cuda',vram_free=2048*wan.MIB,vram_total=4096*wan.MIB),
                dict(type='cpu',vram_free=8000*wan.MIB,vram_total=16000*wan.MIB),
                dict(type='mps',vram_free='inválido',vram_total=-5)]
        def simular(req):
            self.assertEqual(req.url.path,'/system_stats')
            return httpx.Response(200,json={'devices':placas,'system':{'argv':'ignorar'}})
        with httpx.Client(transport=httpx.MockTransport(simular),base_url='http://127.0.0.1') as http:
            rel=wan.gpu(http)
        self.assertTrue(rel['consultado'])
        self.assertEqual(rel['livre_mib'],321)
        self.assertEqual(rel['vram_mib'],8192)
        self.assertEqual(len(rel['dispositivos']),3)
        self.assertIsNone(rel['dispositivos'][-1]['livre_mib'])
        self.assertNotIn('ignorar',json.dumps(rel))


class Redesenho(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='crossing-redraw-test-')
        self.addCleanup(tmp.cleanup)
        self.raiz=Path(tmp.name).resolve()/'Animação local'
        self.visual=dict(erros=[],alertas=[],metricas={'amostras':6})
        self.analisados=[]
        for p in (patch.object(f,'HOME',self.raiz),patch.object(midia,'HOME',self.raiz),
                  patch.dict(sys.modules,controle_visual=SimpleNamespace(video=self.analisar)),
                  patch.object(wan,'cliente',self.cliente),patch.dict(os.environ,
                      {'CROSSING_REDRAW_CHECKPOINT':'v1-5-pruned-emaonly.safetensors'})):
            p.start()
            self.addCleanup(p.stop)
        self.origem=f.pasta('midia')/'quadro.mp4'
        self.op=dict(video='midia/quadro.mp4',texto='Pintura digital',negativo='ruído',
                     passos=20,semente=71,cortes=[2/12])
        self.nos=esquema()
        self.prompt=[]
        self.chamadas=[]
        self.entrada={}
        self.respostas={}
        self.falhar=0
        self.nome='ComfyUI_temp_abcxy_00001_.png'
        self.apagados=[]
        self.pedidos={}

    def analisar(self,path,cortes=()):
        self.analisados.append((path,list(cortes)))
        return self.visual

    def cliente(self):
        return httpx.Client(transport=httpx.MockTransport(self.atender),base_url='http://127.0.0.1:8188')

    def atender(self,req):
        rota=req.url.path
        self.chamadas.append(rota)
        self.assertEqual(req.url.host,'127.0.0.1')
        if rota=='/object_info':
            return httpx.Response(200,json=self.nos)
        if rota=='/system_stats':
            return httpx.Response(200,json={'devices':[dict(type='cuda',name='GPU',vram_total=8192*r.MIB,
                                                            vram_free=2130*r.MIB)]})
        if rota=='/upload/image':
            buf=req.read()
            self.assertIn(b'name="type"\r\n\r\ntemp',buf)
            self.assertNotIn(b'quadro.mp4',buf)
            nome=re.search(rb'filename="(crossing-[0-9a-f]{16,32}-[ab]\.png)"',buf)[1].decode()
            pos=buf.index(b'\x89PNG')
            fim=buf.index(b'IEND\xaeB\x60\x82')+8
            self.entrada[nome+' [temp]']=cv.imdecode(np.frombuffer(buf[pos:fim],dtype=np.uint8),cv.IMREAD_COLOR)
            return httpx.Response(200,json=dict(name=nome,type='temp',subfolder=''))
        if rota=='/prompt':
            pedido=json.loads(req.read())
            g=pedido['prompt']
            self.prompt.append(g)
            job=str(len(self.prompt))
            self.pedidos[job]=[0,job,g,{'client_id':pedido['client_id']}]
            a=self.entrada[g['2']['inputs']['image']]
            self.assertEqual(a.shape,(88,120,3))
            if '9' in g:
                bordas=self.entrada[g['9']['inputs']['image']]
                self.assertEqual(bordas.shape,a.shape)
                self.assertTrue(np.isin(bordas,(0,255)).all())
                self.assertGreater(np.count_nonzero(bordas),20)
            self.respostas[job]=r._png(cv.add(a,(15,16,5,0)))
            return httpx.Response(200,json={'prompt_id':job})
        if rota.startswith('/history/'):
            job=rota.split('/')[-1]
            if self.falhar==int(job):
                return httpx.Response(200,json={job:{'prompt':self.pedidos[job],'status':{'status_str':'error'}}})
            imagem=dict(type='temp',subfolder='',filename=self.nome)
            return httpx.Response(200,json={job:{'prompt':self.pedidos[job],'outputs':{'8':{'images':[imagem]}}}})
        if rota=='/view':
            self.assertEqual(req.url.params['filename'],self.nome)
            self.assertEqual(req.url.params['type'],'temp')
            return httpx.Response(200,content=self.respostas[str(len(self.prompt))])
        if rota=='/queue':
            self.apagados+=json.loads(req.read())['delete']
            return httpx.Response(200)
        self.fail('Rota inesperada: '+rota)

    def render(self,cancel=lambda:False,**params):
        return r.executar(self.op|params,lambda *args:None,cancel)

    def salvos(self):
        return sorted((self.raiz/'redesenhos').glob('*/*.frame'))

    def test_com_audio_contorno_cortes(self):
        criar(self.origem)
        original=self.origem.read_bytes()
        saida=self.render()
        self.assertEqual(saida['quadros'],6)
        self.assertEqual((saida['largura'],saida['altura']),(118,82))
        self.assertEqual(saida['retomados'],0)
        self.assertEqual(saida['gpu']['vram_mib'],8192)
        self.assertEqual(saida['checkpoint']['verificados'],6)
        self.assertEqual(len(saida['checkpoint']['sequencia_sha256']),64)
        self.assertEqual(saida['metodos']['manual'],1)
        self.assertEqual(saida['metodos']['corte'],1)
        self.assertGreater(saida['metodos']['fluxo'],0)
        self.assertEqual([g['6']['inputs']['seed'] for g in self.prompt],[71,71,73,73,75,75])
        self.assertEqual(self.prompt[0]['11']['inputs']['strength'],.75)
        self.assertEqual(self.prompt[0]['6']['inputs']['positive'],['11',0])
        self.assertEqual(self.prompt[0]['6']['inputs']['latent_image'],['3',0])
        self.assertEqual(self.origem.read_bytes(),original)
        self.assertEqual(audio(self.origem),audio(f.recurso(saida['fonte'])))
        self.assertFalse(self.salvos())

    def test_controle_visual_real(self):
        criar(self.origem)
        with patch.dict(sys.modules,controle_visual=controle_visual):
            saida=self.render()
        rel=saida['controle_visual']
        self.assertFalse(rel['erros'])
        self.assertTrue(rel['metricas'])
        self.assertEqual(rel['alertas'],saida['avisos'])

    def test_somente_erro_visual_bloqueia(self):
        criar(self.origem)
        self.visual['erros']=['Quadro corrompido']
        with self.assertRaises(r.FalhaVisual) as falha:
            self.render()
        self.assertEqual(falha.exception.falha['codigo'],'CONTROLE_VISUAL')
        self.assertEqual(self.analisados,[(self.origem,self.op['cortes'])])
        self.assertFalse(self.chamadas)
        self.visual.update(erros=[],alertas=['Revisar iluminação'])
        saida=self.render()
        self.assertIn('Revisar iluminação',saida['avisos'])
        self.assertEqual(saida['controle_visual'],self.visual)

    def test_falha_remota_e_retomada_verificavel(self):
        criar(self.origem)
        normal=self.atender
        def falha(req):
            if req.url.path=='/history/3':
                return httpx.Response(503,text='caminho sigiloso e imagem privada')
            return normal(req)
        self.atender=falha
        with self.assertRaises(wan.FalhaComfy) as erro:
            self.render()
        motivo=erro.exception.falha
        self.assertEqual((motivo['status_http'],motivo['etapa'],motivo['quadro']),(503,'history',3))
        self.assertTrue(motivo['recuperavel'])
        self.assertNotIn('sigiloso',json.dumps(motivo))
        self.assertNotIn('Pintura digital',json.dumps(motivo))
        self.assertEqual(motivo['checkpoint']['verificados'],2)
        with patch.object(wan,'cliente',side_effect=AssertionError('Inspeção requer rede')):
            rel=r.verificar_checkpoint(self.op)
            self.assertEqual(rel['estado'],'valido')
            self.assertEqual(rel['sequencia_sha256'],motivo['checkpoint']['sequencia_sha256'])
            marco=self.salvos()[0].parent/'estado'
            self.assertNotIn(b'Pintura',marco.read_bytes())
            marco.write_bytes(b'danificado')
            self.assertEqual(r.verificar_checkpoint(self.op)['estado'],'reconstruir')
        self.atender=normal
        self.assertEqual(self.render()['retomados'],2)
        self.assertFalse(marco.exists())

    def test_recusa_historico_de_outra_execucao(self):
        criar(self.origem)
        normal=self.atender
        def misturar(req):
            if req.url.path=='/history/2':
                self.pedidos['2'][3]['client_id']=self.pedidos['1'][3]['client_id']
            return normal(req)
        self.atender=misturar
        with self.assertRaises(wan.FalhaComfy) as erro:
            self.render()
        self.assertEqual(erro.exception.falha['codigo'],'TAREFA_DIVERGENTE')
        self.assertEqual(self.chamadas.count('/view'),1)
        self.assertEqual(len(self.salvos()),1)
        self.assertNotIn('/interrupt',self.chamadas)

    def test_reinicio_interrompido_nao_reativa_cauda(self):
        criar(self.origem)
        self.falhar=5
        with self.assertRaises(wan.FalhaComfy):
            self.render()
        self.assertEqual(len(self.salvos()),4)
        self.falhar=7
        with self.assertRaises(wan.FalhaComfy):
            self.render(retomar=False)
        self.assertEqual(r.verificar_checkpoint(self.op)['verificados'],1)
        self.assertEqual(self.render()['retomados'],1)

    def test_memoria_opcional_e_compatibilidade_legado(self):
        criar(self.origem)
        normal=self.atender
        def sem_stats(req):
            if req.url.path=='/system_stats':
                return httpx.Response(404)
            return normal(req)
        self.atender=sem_stats
        self.falhar=3
        with self.assertRaises(wan.FalhaComfy):
            self.render()
        (self.salvos()[0].parent/'estado').unlink()
        self.assertEqual(r.verificar_checkpoint(self.op)['estado'],'legado')
        rel=self.render()
        self.assertEqual(rel['retomados'],2)
        self.assertFalse(rel['gpu']['consultado'])
        self.assertIsNone(rel['gpu']['livre_mib'])

    def test_sem_contorno_cadencia_fracionaria(self):
        self.nos.pop('ControlNetLoader')
        self.assertFalse(r.diagnostico()['disponivel'])
        self.assertTrue(r.diagnostico(0)['disponivel'])
        criar(self.origem,'30000/1001',False)
        saida=self.render(contorno=0,cortes=[])
        self.assertNotIn('11',self.prompt[0])
        self.assertEqual(self.chamadas.count('/upload/image'),6)
        self.assertAlmostEqual(saida['fps'],30000/1001)
        self.assertFalse(saida['audio'])

    def test_retomada_temporal(self):
        criar(self.origem)
        self.falhar=4
        with self.assertRaisesRegex(ValueError,'falhou'):
            self.render()
        self.assertEqual(len(self.salvos()),3)
        salvo=self.entrada[self.prompt[-1]['2']['inputs']['image']].copy()
        self.assertFalse(list(f.pasta('exportados').iterdir()))
        self.falhar=0
        self.prompt.clear()
        self.respostas.clear()
        replica=[]
        original=self.atender
        def comparar(req):
            resp=original(req)
            if req.url.path=='/prompt':
                replica.append(self.entrada[self.prompt[-1]['2']['inputs']['image']].copy())
            return resp
        self.atender=comparar
        saida=self.render(horas=18.)
        self.assertEqual(saida['retomados'],3)
        self.assertEqual(saida['redesenhados'],3)
        self.assertEqual(self.prompt[0]['6']['inputs']['seed'],73)
        self.assertTrue(np.array_equal(salvo,replica[0]))
        self.assertFalse(self.salvos())

    def test_recalcula_depois_de_corrupcao(self):
        criar(self.origem)
        self.falhar=5
        with self.assertRaises(ValueError):
            self.render()
        frames=self.salvos()
        self.assertEqual(len(frames),4)
        frames[1].write_bytes(b'truncado')
        self.falhar=0
        saida=self.render()
        self.assertEqual(saida['retomados'],1)
        self.assertEqual(saida['redesenhados'],5)

    def test_sem_peso_nao_envia_midia(self):
        criar(self.origem)
        self.nos['ControlNetLoader']['input']['required']['control_net_name']=[['outro'],{}]
        with self.assertRaisesRegex(ValueError,'control_v11p'):
            self.render()
        self.assertEqual(self.chamadas,['/object_info'])
        self.assertFalse(self.salvos())

    def _mock_onnx(self,fixo=True):
        raiz=self.raiz/'models'
        arquivo=raiz/'estilo'/'mosaic-9.onnx'
        arquivo.parent.mkdir(parents=True)
        arquivo.write_bytes(b'teste')
        porta=SimpleNamespace(name='pixels',type='tensor(float)',
                              shape=[1,3,224,224] if fixo else [1,3,'h','w'])
        self.tensores=[]
        def rodar(saida,entrada):
            x=entrada['pixels']
            self.tensores.append(x)
            self.assertEqual(saida,['pixels'])
            self.assertEqual(x.dtype,np.float32)
            self.assertTrue(x.flags.c_contiguous)
            if fixo:
                self.assertEqual(x.shape,(1,3,224,224))
            y=x.copy()
            y[:,0]+=50
            return [y]
        def criar_sessao(dados,sess_options,providers):
            self.assertEqual(sess_options.log_severity_level,3)
            self.assertEqual(providers,['CPUExecutionProvider'])
            self.assertEqual(dados,b'teste')
            return SimpleNamespace(get_inputs=lambda:[porta],get_outputs=lambda:[porta],run=rodar)
        ort=SimpleNamespace(SessionOptions=SimpleNamespace,InferenceSession=criar_sessao)
        for p in (patch.dict(os.environ,TRAVESSIA_MODELS=str(raiz),CROSSING_STYLE_ONNX=arquivo.name),
                  patch.dict(sys.modules,onnxruntime=ort)):
            p.start()
            self.addCleanup(p.stop)
        return arquivo

    def test_estilo_onnx_cpu_retomada(self):
        self._mock_onnx()
        criar(self.origem)
        op=dict(motor='estilo_onnx',texto='',forca=.8)
        self.assertTrue(r.diagnostico_onnx()['disponivel'])
        self.tensores.clear()
        with patch.object(wan,'cliente',side_effect=AssertionError('Usou rede no modo CPU')):
            with self.assertRaises(InterruptedError):
                self.render(cancel=lambda:len(self.tensores)>=3,**op)
            saida=self.render(**op)
        self.assertEqual(saida['motor'],'estilo_onnx')
        self.assertIsNone(saida['controlnet'])
        self.assertIsNone(saida['semente'])
        self.assertEqual(saida['retomados'],3)
        self.assertEqual(saida['modelo'],'mosaic-9.onnx')
        self.assertEqual(saida['metodos']['manual'],1)
        self.assertEqual(len(self.tensores),6)
        self.assertEqual(audio(self.origem),audio(f.recurso(saida['fonte'])))
        self.assertFalse(self.salvos())

    def test_estilo_onnx_rgb_blocos_sem_emenda(self):
        self._mock_onnx()
        sessao=r._sessao_estilo(b'teste')
        ref=np.random.default_rng(41).integers(0,255,(358,476,3),dtype=np.uint8)
        out=r._estilizar(sessao,ref,ref,1.)
        self.assertGreater(len(self.tensores),1)
        self.assertTrue(np.array_equal(out,cv.add(ref,(0,0,50,0))))

    def test_estilo_onnx_dinamico_e_invalidos(self):
        arq=self._mock_onnx(fixo=False)
        sessao=r._sessao_estilo(b'teste')
        ref=np.zeros((106,130,3),dtype=np.uint8)
        out=r._estilizar(sessao,ref,ref,.5)
        self.assertEqual(self.tensores[-1].shape,(1,3,108,132))
        self.assertTrue(np.array_equal(out,cv.add(ref,(0,0,25,0))))
        sessao[0].run=lambda *args:[np.full((1,3,108,132),np.nan,dtype=np.float32)]
        with self.assertRaisesRegex(ValueError,'pixels'):
            r._estilizar(sessao,ref,ref,1.)
        with patch.dict(os.environ,CROSSING_STYLE_ONNX='../arquivo.onnx'):
            self.assertFalse(r.diagnostico_onnx()['disponivel'])
        arq.unlink()
        self.assertFalse(r.diagnostico_onnx()['disponivel'])
        self.assertEqual(self.chamadas,[])

    def test_mudanca_de_origem_bloqueia_publicacao(self):
        criar(self.origem)
        original=self.origem.read_bytes()
        def trocar(p,s):
            if p==.98:
                self.origem.write_bytes(original+b'alterado')
        with self.assertRaisesRegex(ValueError,'alterado'):
            r.executar(self.op,trocar,lambda:False)
        self.assertFalse(list(f.pasta('exportados').iterdir()))
        self.assertEqual(len(self.salvos()),6)
        self.origem.write_bytes(original)
        self.nos={}
        self.chamadas.clear()
        with patch.object(wan,'cliente',side_effect=AssertionError('Não há quadros pendentes')):
            saida=self.render()
        self.assertEqual(saida['retomados'],6)
        self.assertEqual(self.chamadas,[])

    def test_reiniciar_sem_reusar_resultados(self):
        criar(self.origem)
        self.falhar=3
        with self.assertRaises(ValueError):
            self.render(coerencia=0)
        self.assertEqual(len(self.salvos()),2)
        self.falhar=0
        saida=self.render(coerencia=0,retomar=False)
        self.assertEqual(saida['retomados'],0)
        self.assertEqual(saida['redesenhados'],6)
        self.assertEqual(saida['metodos']['independente'],3)
        self.assertEqual(saida['metodos']['corte'],1)
        self.assertFalse(self.salvos())

    def test_cancelar_na_fila_sem_interromper_outros(self):
        criar(self.origem)
        with self.assertRaises(InterruptedError):
            self.render(cancel=lambda:len(self.prompt)>=2)
        self.assertEqual(self.apagados,['2'])
        self.assertEqual(len(self.salvos()),1)
        self.assertNotIn('/interrupt',self.chamadas)
        self.assertFalse(list(f.pasta('exportados').iterdir()))
        saida=self.render()
        self.assertEqual(saida['retomados'],1)

    def test_protecao_midia_e_parametros(self):
        for params in ({'horas':0},{'forca':2},{'coerencia':-1},{'contorno':float('nan')},
                       {'semente':True},{'cfg':.5},{'passos':0},{'cortes':[-1]},
                       {'video':'../fora.mp4'},{'video':'https://example.com/x.mp4'},
                       {'grafo':{}},{'url':'http://localhost:8000'},{'texto':'file:///tmp/a'}):
            with self.subTest(params=params),self.assertRaises(ValueError):
                self.render(**params)
        self.assertFalse(self.chamadas)
        criar(self.origem)
        self.nome='../x.png'
        with self.assertRaisesRegex(ValueError,'nome inesperado'):
            self.render()
        self.assertNotIn('/view',self.chamadas)
        self.assertFalse(self.salvos())

    def test_prazo_e_chave(self):
        d=r._config(self.op)
        chave=r._chave(d,'modelo','origem')
        self.assertEqual(chave,r._chave(d|{'horas':24.,'retomar':False},'modelo','origem'))
        self.assertNotEqual(chave,r._chave(d|{'forca':.7},'modelo','origem'))
        self.assertNotEqual(chave,r._chave(d,'modelo','outra'))
        self.assertNotEqual(chave,r._chave(d,'outro','origem'))
        with patch.object(r.time,'monotonic',side_effect=[10.,50.]):
            with self.assertRaisesRegex(TimeoutError,'Prazo'):
                self.render(horas=.01)

    def test_reprojecao_e_corte(self):
        x=np.random.default_rng(6).integers(10,110,(90,160,3),dtype=np.uint8)
        atual=np.roll(x,4,axis=1)
        pintado=cv.add(x,(60,0,0,0))
        ref,ajuste,modo=r._preparar_quadro(x,atual,pintado,.9)
        self.assertEqual(modo,'fluxo')
        self.assertGreater(np.mean(ref[:,:,0].astype(float)-atual[:,:,0]),22)
        erro=cv.absdiff(ajuste[0],np.roll(pintado,4,axis=1))
        self.assertLess(erro[8:-8,12:-8].mean(),8)
        self.assertEqual(r._preparar_quadro(x,255-x,pintado,.9)[2],'corte')


if __name__=='__main__':
    unittest.main()
