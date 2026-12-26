"""Preparação isolada do motor Wan no Linux. Apenas ao solicitar um clipe ou a preparação."""
from contextlib import contextmanager
from pathlib import Path
import hashlib, os, re, socket, subprocess, sys, tarfile, tempfile, time, urllib.request
import filme as f
import wan

RAIZ=(f.BASE.parent if f.BASE.name=='app' else f.BASE)/'acelerador'
VERSAO='0.50.0'
CODIGO='https://codeload.github.com/Comfy-Org/ComfyUI/tar.gz/refs/tags/v'+VERSAO
DIGEST='c191c43fdf60f40005f546c9a7c4e140a576fc6e655269049ab58264eaba80cb'
W22='Wan_2.2_ComfyUI_Repackaged/resolve/5df3a4a3ed0628002308022198249dbbbd045d09'
W21='Wan_2.1_ComfyUI_repackaged/resolve/ddc3310a3aea914622253a6ef0f14b114ef62f3d'
PESOS=[
 (W22,'diffusion_models',wan.PESOS['UNETLoader'][1],9999658848,'456f901338bd9eadbded3828b819109a9b68e8a525ca5cf8d0049a69fcfeca1e'),
 (W22,'vae',wan.PESOS['VAELoader'][1],1409400960,'e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156'),
 (W21,'text_encoders',wan.PESOS['CLIPLoader'][1],6735906897,'c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68')]
def diagnostico(hw):
    motivos=[]
    candidatos=[]
    if hw['sistema']!='Linux' or hw['arquitetura']!='x86_64' or sys.version_info[:2]!=(3,12):
        motivos.append('A preparação automática usa o Linux x86-64 com Python 3.12 do servidor.')
    for g in hw['gpus']:
        vram=g.get('vram_mib') or 0
        if vram<7800:continue
        if g['fabricante']=='NVIDIA':
            try:
                if int(g['driver'].split('.')[0])>=570 and 7.5<=float(g['arquitetura'])<=12.0:
                    candidatos.append((vram,'cu128',str(g['id'])))
            except (KeyError,ValueError):continue
        if g['fabricante']=='AMD' and os.access('/dev/kfd',os.R_OK|os.W_OK):
            for props in Path('/sys/class/kfd/kfd/topology/nodes').glob('*/properties'):
                m=re.search(r'^gfx_target_version\s+(\d+)',props.read_text(),re.M)
                if m and m[1] in ('110000','110001','120000','120001'):
                    candidatos.append((vram,'rocm7.2',''))
    if not candidatos:
        motivos.append('Sem GPU elegível. Verifique memória dedicada, driver NVIDIA ou dispositivo ROCm acessível.')
    _,backend,indice=max(candidatos,default=(0,None,''))
    if (hw['ram_mib'] or 0)<14000 or (hw['ram_livre_mib'] or 0)<8000:
        motivos.append('Margem de operação adotada para Wan de 14.000 MiB totais e 8.000 MiB livres de RAM.')
    faltam=sum(n for _,grupo,nome,n,_ in PESOS if not completo(RAIZ/'modelos'/grupo/nome,n))
    instalado=bool(backend and (RAIZ/(backend+'-'+VERSAO)/'ok').is_file())
    reserva=(faltam//1048576)+(4096 if instalado else 20480)
    if hw['disco_livre_mib']<reserva:motivos.append(f'Reserve {reserva} MiB no disco para instalar e executar o motor.')
    return dict(apto=not motivos,motivos=motivos,backend=backend,indice=indice,pacotes_instalados=instalado,
        pesos_pendentes_bytes=faltam,proximo_passo='A primeira geração prepara o ambiente privado e baixa os componentes ausentes. Use preparar_video_ia para antecipar.' if faltam or not instalado else 'O serviço privado inicia com o próximo pedido. Verifique com preparar_video_ia.',
        criterio='Perfil conservador para o Linux. A compatibilidade final depende do teste real do PyTorch e do ComfyUI.')

def completo(p,n):
    return p.is_file() and not p.is_symlink() and p.stat().st_size==n

def baixar(url,p,n,sha,cancel,notificar):
    p.parent.mkdir(parents=True,exist_ok=True)
    aux=p.with_suffix(p.suffix+'.part')
    if completo(p,n):
        with p.open('rb') as arq:
            if hashlib.file_digest(arq,'sha256').hexdigest()==sha:return
        raise ValueError('Integridade incorreta em '+p.name+'. Verifique o arquivo antes de substituí-lo.')
    if p.exists() or p.is_symlink() or aux.is_symlink():raise ValueError('Destino já ocupado ou redirecionado.')
    if aux.exists() and aux.stat().st_size>n:raise ValueError('Arquivo parcial inválido.')
    pos=aux.stat().st_size if aux.exists() else 0
    if pos<n:
        req=urllib.request.Request(url,headers={'User-Agent':'Travessia/0.1.0-beta.1','Range':f'bytes={pos}-'} if pos else {'User-Agent':'Travessia/0.1.0-beta.1'})
        with urllib.request.urlopen(req,timeout=80) as r:
            if not r.geturl().startswith('https://'):raise ValueError('Transporte inválido.')
            if r.status==200:pos=0
            elif r.status!=206 or not r.headers.get('Content-Range','').startswith(f'bytes {pos}-'):
                raise ValueError('O servidor não confirmou a posição de retomada.')
            with aux.open('ab' if pos else 'wb') as arq:
                while True:
                    if cancel():raise InterruptedError()
                    chunk=r.read(2**20)
                    if not chunk:break
                    if arq.tell()+len(chunk)>n:raise ValueError('Tamanho inesperado em '+p.name)
                    arq.write(chunk)
                    notificar(arq.tell()/n)
    with aux.open('rb') as arq:
        if aux.stat().st_size!=n or hashlib.file_digest(arq,'sha256').hexdigest()!=sha:
            aux.unlink()
            raise ValueError('Falha na verificação de '+p.name)
    aux.replace(p)

def parar(proc):
    if proc.poll() is None:
        proc.terminate()
        try:proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

def executar(cmd,cancel,env,limite=3600):
    with tempfile.TemporaryFile() as log:
        p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env=env)
        fim=time.monotonic()+limite
        try:
            while p.poll() is None:
                if cancel():raise InterruptedError()
                if time.monotonic()>fim:raise TimeoutError('Tempo excedido ao preparar o motor.')
                time.sleep(.4)
            if p.returncode:
                raise ValueError('Falha na etapa '+Path(cmd[0]).name+' '+str(cmd[3:5])[:40]+'. Verifique driver, acesso à internet, pacotes e espaço.')
        finally:parar(p)

def codigo(cancel):
    raiz=RAIZ/('ComfyUI-'+VERSAO)
    if (raiz/'main.py').is_file():return raiz
    with tempfile.TemporaryDirectory(dir=RAIZ,prefix='.motor-') as d:
        arquivo=Path(d)/'comfy.tar.gz'
        baixar(CODIGO,arquivo,13270364,DIGEST,cancel,lambda p:None)
        with tarfile.open(arquivo) as t:t.extractall(d,filter='data')
        (Path(d)/raiz.name).rename(raiz)
    return raiz

@contextmanager
def motor(progress,cancel):
    if wan.diagnostico()['disponivel']:
        yield 'ComfyUI existente'
        return
    import capacidade
    perfil=diagnostico(capacidade.hardware())
    if not perfil['apto']:raise ValueError(' '.join(perfil['motivos']))
    backend=perfil['backend']
    RAIZ.mkdir(mode=0o700,exist_ok=True)
    root=RAIZ/(backend+'-'+VERSAO)
    py=str(root/'bin/python')
    env=dict(os.environ,PIP_CONFIG_FILE=os.devnull,PIP_NO_CACHE_DIR='1',PIP_DISABLE_PIP_VERSION_CHECK='1')
    if backend=='cu128':env['CUDA_VISIBLE_DEVICES']=perfil['indice']
    progress(.01,'Conferindo o ComfyUI oficial')
    codigo_dir=codigo(cancel)
    if not perfil['pacotes_instalados']:
        progress(.03,'Preparando PyTorch em ambiente isolado')
        executar([sys.executable,'-I','-B','-m','venv',str(root)],cancel,env)
        pip=[py,'-I','-B','-m','pip','--isolated','install','--only-binary=:all:','--disable-pip-version-check','--no-cache-dir']
        executar(pip+['torch==2.11.0','torchvision==0.26.0','--index-url','https://download.pytorch.org/whl/'+backend],cancel,env)
        progress(.12,'Instalando dependências do motor local')
        executar(pip+['-r',str(codigo_dir/'requirements.txt'),'torch==2.11.0','torchvision==0.26.0'],cancel,env)
        (root/'ok').touch()
    executar([py,'-I','-B','-c',"import torch; assert torch.cuda.is_available(); x=torch.ones(16,device='cuda'); assert x.sum().item()==16"],cancel,env,90)
    for i,(repo,grupo,nome,n,sha) in enumerate(PESOS):
        if cancel():raise InterruptedError()
        url='https://huggingface.co/Comfy-Org/'+repo+'/split_files/'+grupo+'/'+nome
        baixar(url,RAIZ/'modelos'/grupo/nome,n,sha,cancel,lambda p:progress(.18+.23*(i+p),'Verificando '+nome))
    with tempfile.TemporaryDirectory(prefix='travessia-wan-') as d:
        conf=Path(d)/'pesos.yaml'
        conf.write_text('travessia:\n  base_path: '+str(RAIZ/'modelos')+'\n'+''.join('  '+k+': '+k+'\n' for _,k,*_ in PESOS))
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            porta=str(s.getsockname()[1])
        old=os.environ.get('TRAVESSIA_COMFY_PORT')
        cmd=[py,'-E','-s','-B',str(codigo_dir/'main.py'),'--offline','--disable-all-custom-nodes',
             '--listen','127.0.0.1','--port',porta,'--extra-model-paths-config',str(conf),
             '--base-directory',d,'--disable-auto-launch','--lowvram']
        progress(.9,'Verificando pesos, nós e dispositivo ativo')
        p=subprocess.Popen(cmd,env=env,cwd=codigo_dir,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            os.environ['TRAVESSIA_COMFY_PORT']=porta
            limite=time.monotonic()+180
            while p.poll() is None and time.monotonic()<limite:
                if cancel():raise InterruptedError()
                if wan.diagnostico()['disponivel']:
                    yield backend
                    return
                time.sleep(1)
            raise ValueError('O ComfyUI privado não confirmou aceleração e pesos compatíveis.')
        finally:
            parar(p)
            if old is None:os.environ.pop('TRAVESSIA_COMFY_PORT',None)
            else:os.environ['TRAVESSIA_COMFY_PORT']=old

def processar(opts,progress,cancel):
    base=.02 if wan.diagnostico()['disponivel'] else .48
    with motor(lambda p,s:progress(p*(base if opts else 1),s),cancel) as backend:
        if not opts:return dict(backend=backend,diagnostico=wan.diagnostico())
        result=wan.gerar(opts,lambda p,s:progress(base+(1-base)*p,s),cancel)
        return dict(result,backend=backend)
