"""Crossing Studio. Servidor do editor local restrito à interface de loopback."""
import contextlib
import datetime
import io
import json
import math
import mimetypes
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse as url
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import engine
import projects
import speech
from PIL import Image, ImageDraw, ImageFont

HERE=Path(__file__).resolve().parent
HOME=HERE.parent
WEB=HERE/'web'
_legacy=Path.home()/'Videos'/'Travessia Studio'
USER=Path(os.getenv('TRAVESSIA_HOME') or (_legacy if _legacy.is_dir() else Path.home()/'Videos'/'Crossing Studio')).resolve()
ROOT=USER/'Projeto'
OUT=USER/'Exportações'
LIMIT=4*1024*1024
LOCK=threading.RLock()
PREVIEW=threading.Semaphore(1)
JOBS={}

def state():
    with LOCK:
        stored=ROOT/'project.json'
        if stored.is_file():
            try: cfg=projects.clean(json.loads(stored.read_text('utf-8-sig')),ROOT)
            except Exception as err: raise ValueError('O projeto salvo precisa de revisão.') from err
        else: cfg=projects.demo(ROOT)
    models=speech.MODELS
    avail={k:(models/f).is_file() for k,f in (
        ('depth','depth-anything-v2-small.onnx'),('recorte','u2netp.onnx'),
        ('lama','lama_fp32.onnx'),('clip','clip.onnx'))}
    avail['whisper']=speech.has_whisper()
    return dict(config=cfg,voices=speech.voices(),models=avail,folder='Exportações' if os.getenv('TRAVESSIA_MCP_HOME') else str(OUT))

def video_size(cfg,w=None):
    s=cfg['saida']
    width=s['largura']; height=s['altura']
    if w:
        width=min(900,max(90,int(w)))
        height=round(width*s['altura']/s['largura'])
        if height>1600:
            width=round(1600*width/height);height=1600
    return width,height

def contact_sheet(cfg,dst,progress,cancel):
    dur=sum(s['duracao'] for s in cfg['cenas'])
    w,h=video_size(cfg,300)
    count=min(40,max(15,len(cfg['cenas'])))
    cols=5 if w<h else 3
    sheet=Image.new('RGB',(cols*(w+12)+12,math.ceil(count/cols)*(h+42)+12),'#11141b')
    draw=ImageDraw.Draw(sheet)
    face=ImageFont.truetype(str(HOME/'fontes/Inter-Regular.ttf'),14)
    if count==len(cfg['cenas']):
        samples=[];t=0
        for s in cfg['cenas']:
            samples.append(t+s['duracao']/2);t+=s['duracao']
    else: samples=[dur*(i+.5)/count for i in range(count)]
    for i,t in enumerate(samples):
        if cancel():raise InterruptedError()
        progress(i/count,f'Preparando amostra {i+1} de {count}')
        x=12+i%cols*(w+12);y=12+i//cols*(h+42)
        sheet.paste(engine.preview(cfg,ROOT,t,w,h),(x,y))
        draw.text((x,y+h+5),f'{i+1:02}    {int(t//60):02}:{t%60:05.2f}',font=face,fill='#ffdb93')
    sheet.save(dst,quality=93)

def update(job,**values):
    with LOCK:job['data'].update(values)

def process(job,body):
    action=body['action']; cfg=body['config']
    def progress(p,msg): update(job,progress=round(min(1,max(0,p)),4),message=str(msg))
    cancel=job['stop'].is_set
    result={'files':[]}
    slug=re.sub(r'[^a-zA-Z0-9À-ÿ_-]+','-',cfg['nome']).strip('-')[:58] or 'Crossing'
    base=slug+'-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+job['data']['id'][:6]
    try:
        with tempfile.TemporaryDirectory(prefix='travessia-tarefa-') as folder:
            def path(ext):
                name=base+ext
                result['files'].append(name)
                return Path(folder)/name
            if action=='render':
                # O motor valida antes de publicar o vídeo. Renderizar no volume de destino.
                result['files'].append(base+'.mp4')
                info=engine.render(cfg,ROOT,OUT/(base+'.mp4'),progress,cancel)
                result['report']=f"{info['largura']} × {info['altura']} • {info['fps']} fps • {info['quadros']} quadros • {info['duracao']:.2f} s. "+' '.join(info.get('avisos',[]))
            elif action=='cover':
                progress(.2,'Gerando a capa na resolução de saída')
                t=float(body.get('t',0))
                engine.preview(cfg,ROOT,t,*video_size(cfg)).save(path('-capa.jpg'),quality=96,subsampling=0)
            elif action=='sheet':
                contact_sheet(cfg,path('-quadros.jpg'),progress,cancel)
            elif action=='export':
                progress(.1,'Conferindo as mídias do projeto')
                projects.export(cfg,ROOT,path('.zip'))
                result['report']='Projeto portátil com imagens, áudio e edição. Abra o ZIP direto no Crossing Studio.'
                if sum(s['duracao'] for s in cfg['cenas'])>1800 or any(s['duracao']>180 for s in cfg['cenas']):
                    result['report']+=' No Android, use cenas de até 180 segundos e projetos de até 30 minutos.'
            elif action=='probe':
                progress(.15,'Comparando quadros das cenas')
                r=engine.probe(cfg,ROOT)
                result['report']='Variação média dos pixels entre as amostras de cada cena (escala de 0 a 255). ' + ' • '.join(
                    f"{i+1}. {c['tipo']} {c['diff1s']:.2f}" for i,c in enumerate(r['cenas']))
                path('-movimento.json').write_text(json.dumps(r,indent=2,ensure_ascii=False),'utf8')
            elif action=='tts':
                cfg,report=speech.narrate(cfg,ROOT,body,progress,cancel)
                result.update(config=projects.clean(cfg,ROOT),report=report)
                shutil.copyfile(projects.media(ROOT,cfg['audio']),path('-voz.wav'))
            elif action in ('transcribe','auto'):
                reports=[]
                offset=0
                if action=='transcribe' or body.get('transcribe'):
                    offset=.57 if action=='auto' else 1
                    cfg,report=speech.transcribe(cfg,ROOT,lambda p,s:progress(p*offset,s),cancel)
                    reports.append(report)
                    path('.srt').write_text(speech.srt(cfg['palavras']),'utf-8-sig')
                if action=='auto' and not cancel():
                    import automation
                    cfg,report=automation.arrange(cfg,ROOT,body,lambda p,s:progress(offset+p*(1-offset),s),cancel)
                    reports.append(report)
                result.update(config=projects.clean(cfg,ROOT),report=' '.join(reports))
            if action!='render':
                if cancel():raise InterruptedError()
                for name in result['files']:
                    src=Path(folder)/name
                    if not src.is_file() or not src.stat().st_size:raise ValueError('O resultado está vazio.')
                    dst=OUT/name
                    # Cópia exclusiva: nunca sobrescrever uma exportação anterior.
                    with src.open('rb') as inp,dst.open('xb') as out:
                        try:shutil.copyfileobj(inp,out,1024*1024)
                        except Exception:
                            out.close();dst.unlink(missing_ok=True);raise
        update(job,status='done',progress=1,message='Vídeo exportado e validado.' if action=='render' else 'Tarefa concluída.',**result)
    except Exception as e:
        if cancel() or isinstance(e,InterruptedError):
            update(job,status='cancelled',message='Tarefa cancelada.')
        else:
            traceback.print_exc()
            update(job,status='error',message=str(e)[:700] or type(e).__name__)

def start(body):
    if body.get('action') not in ('cover','sheet','probe','render','tts','transcribe','auto','export'):
        raise ValueError('Escolha uma tarefa disponível.')
    body['config']=projects.clean(body['config'],ROOT)
    with LOCK:
        if any(j['data']['status']=='running' for j in JOBS.values()): raise ValueError('Já há uma tarefa ativa. Aguarde sua conclusão.')
        while len(JOBS)>=12:JOBS.pop(next(iter(JOBS)))
        key=secrets.token_hex(16)
        job=JOBS[key]=dict(data=dict(id=key,status='running',progress=0,message='Preparando',files=[]),stop=threading.Event())
        threading.Thread(target=process,args=(job,body),daemon=False).start()
    return {'id':key}

class Handler(BaseHTTPRequestHandler):
    server_version='Crossing'
    sys_version=''
    def log_message(self,*args): pass
    def headers_for(self,kind,size,status=200,extra=None):
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(size))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'")
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers()
    def respond(self,data,status=200,kind='application/json; charset=utf-8'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.headers_for(kind,len(data),status)
        self.wfile.write(data)
    def file(self,p,download=False):
        if not p.is_file() or p.is_symlink():raise FileNotFoundError()
        kind={'.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.wav':'audio/wav','.html':'text/html; charset=utf-8'}.get(p.suffix.lower()) or mimetypes.guess_type(str(p))[0] or 'application/octet-stream'
        size=p.stat().st_size
        first=0;last=size-1;code=200
        headers={'Accept-Ranges':'bytes'}
        if download: headers['Content-Disposition']="attachment; filename*=UTF-8''"+url.quote(p.name)
        r=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
        if r:
            first=int(r[1]);last=min(last,int(r[2] or last))
            if first>last:return self.respond({'error':'Intervalo inválido.'},416)
            headers['Content-Range']=f'bytes {first}-{last}/{size}';code=206
        count=last-first+1
        with p.open('rb') as stream:
            stream.seek(first);self.headers_for(kind,count,code,headers)
            if self.command=='HEAD':return
            while count:
                b=stream.read(min(count,262144))
                if not b:break
                self.wfile.write(b);count-=len(b)
    def dispatch(self):
        host='127.0.0.1:'+str(self.server.server_port)
        origin=self.headers.get('Origin','')
        landing=self.command=='GET' and self.path in ('/','/central')
        if self.headers.get('Host')!=host or (not landing and ((origin and origin!='http://'+host)
            or self.headers.get('Sec-Fetch-Site','none') not in ('same-origin','none'))):
            return self.respond({'error':'Acesse pelo editor local.'},403)
        req=url.urlsplit(self.path)
        arg={k:v[0] for k,v in url.parse_qs(req.query).items()}
        route=req.path
        if os.getenv('TRAVESSIA_MCP_HOME') and route in ('/central','/central.js','/central.css','/central/arquivos','/central/midia'):
            import central
            return central.atender(self,route,arg)
        if self.command!='POST':
            if route in ['/','/app.js','/app.css','/brand.svg']:
                return self.file(WEB/('index.html' if route=='/' else route[1:]))
            if route in ['/fonts/Inter-Regular.ttf','/fonts/Anton-Regular.ttf']:
                return self.file(HOME/'fontes'/route.split('/')[-1])
            if route=='/asset':return self.file(projects.media(ROOT,arg['path']))
            if route=='/output':
                name=arg['name']
                if not re.fullmatch(r'[\wÀ-ÿ-]+\.(?:jpg|wav|json|mp4|srt|zip)',name):raise FileNotFoundError()
                return self.file(OUT/name,True)
            if route=='/api/state':return self.respond(state())
            if route=='/api/job':
                with LOCK: return self.respond(JOBS[arg['id']]['data'])
            raise FileNotFoundError()
        if self.headers.get('X-Travessia')!='1':return self.respond({'error':'Requisição inválida.'},403)
        length=int(self.headers.get('Content-Length','0'))
        if route=='/api/upload':
            if not 0<length<=780*1024**2:raise ValueError('Verifique o tamanho do arquivo.')
            with tempfile.TemporaryDirectory(prefix='travessia-import-') as td:
                src=Path(td)/'arquivo'
                with src.open('xb') as out:
                    while length:
                        block=self.rfile.read(min(length,1024**2))
                        if not block:raise ValueError('Envio interrompido.')
                        out.write(block);length-=len(block)
                with LOCK: obj=projects.upload(src,arg['name'],ROOT)
                return self.respond(obj)
        if length<0 or length>LIMIT:raise ValueError('Projeto muito grande.')
        body=json.loads(self.rfile.read(length) or b'{}')
        if not isinstance(body,dict):raise ValueError('Dados do projeto inválidos.')
        if route=='/api/new':return self.respond(dict(config=projects.new()))
        if route=='/api/demo':
            with LOCK:cfg=projects.demo(ROOT)
            return self.respond(dict(config=cfg))
        if route=='/api/save':
            with LOCK: projects.save(body['config'],ROOT)
            return self.respond(dict(ok=True))
        if route=='/api/preview':
            cfg=projects.clean(body['config'],ROOT)
            w,h=video_size(cfg,body.get('width',360))
            t=float(body.get('t',0))
            if not math.isfinite(t):raise ValueError('Instante inválido.')
            with PREVIEW:
                pic=engine.preview(cfg,ROOT,t,w,h)
                buf=io.BytesIO();pic.save(buf,'JPEG',quality=90)
            return self.respond(buf.getvalue(),200,'image/jpeg')
        if route=='/api/job':return self.respond(start(body))
        if route=='/api/cancel':
            with LOCK:JOBS[body['id']]['stop'].set()
            return self.respond(dict(ok=True))
        raise FileNotFoundError()
    def do_GET(self):
        try:self.dispatch()
        except (BrokenPipeError, ConnectionResetError,ConnectionAbortedError):pass
        except FileNotFoundError:self.respond({'error':'Arquivo indisponível.'},404)
        except (ValueError,KeyError,IndexError,TypeError) as e:self.respond({'error':str(e)[:500]},400)
        except Exception as e:
            traceback.print_exc()
            self.respond({'error':'A operação não foi concluída. Confira o registro local.'},500)
    do_POST=do_HEAD=do_GET

def create():
    ROOT.mkdir(exist_ok=True,parents=True);OUT.mkdir(exist_ok=True,parents=True)
    return ThreadingHTTPServer(('127.0.0.1',int(os.getenv('TRAVESSIA_PORT','0'))),Handler)

if __name__=='__main__':
    with create() as server:
        address='http://127.0.0.1:'+str(server.server_port)+'/'
        if '--launcher' in sys.argv:
            def shutdown():
                sys.stdin.readline()
                with LOCK:
                    for job in JOBS.values():job['stop'].set()
                server.shutdown()
            threading.Thread(target=shutdown,daemon=True).start()
        print(address,flush=True)
        server.serve_forever()
