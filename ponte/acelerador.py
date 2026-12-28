"""Preparação isolada do motor Wan no Linux. Apenas ao solicitar um clipe ou a preparação."""
from contextlib import contextmanager
from pathlib import Path
import hashlib, json, os, re, shutil, socket, stat, subprocess, sys, tarfile, tempfile, time, urllib.request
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
SVD=[(None,'checkpoints','svd_xt.safetensors',None,
      'b2652c23d64a1da5f14d55011b9b6dce55f2e72e395719f1cd1f8a079b00a451')]
MIB=1024**2


def _protegido(p,arquivo=False):
    st=p.lstat()
    if (p.resolve(strict=True)!=p or
            getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024) or
            not (stat.S_ISREG(st.st_mode) if arquivo else stat.S_ISDIR(st.st_mode)) or
            os.name=='posix' and (st.st_uid not in (0,os.geteuid()) or st.st_mode&0o022)):
        raise ValueError('Diretório ou componente local sem proteção suficiente.')
    return st


def _locais(fluxo):
    """Somente as pastas e nomes dos pesos oficiais. Nunca varrer a biblioteca."""
    pesos={'wan-foto-5b':PESOS,'svd-xt':SVD}[fluxo]
    externo=os.environ.get('CROSSING_MODELOS_COMFY')
    origens=[RAIZ/'modelos']
    if externo:
        base=Path(externo)
        if (not base.is_absolute() or base.is_relative_to(f.HOME) or
                str(base).startswith(('//','\\\\'))):
            raise ValueError('Configure uma pasta local de modelos fora da biblioteca.')
        _protegido(base)
        origens.append(base)
    saida=[]
    for repo,grupo,nome,tamanho,sha in pesos:
        local=None
        for origem in origens:
            item=origem/grupo/nome
            if not item.exists() and not item.is_symlink():
                continue
            _protegido(origem)
            _protegido(item.parent)
            st=_protegido(item,True)
            # O arquivo SVD-XT tem digest fixo. A faixa é só triagem de
            # tamanho, antes do cálculo completo durante a preparação.
            if not (st.st_size==tamanho if tamanho else 9_500_000_000<=st.st_size<=9_600_000_000):
                raise ValueError('Tamanho inesperado em '+nome+'. Confira o peso local.')
            local=item
            break
        saida.append((local,repo,grupo,nome,tamanho,sha))
    return saida


def _conferir(peso,sha,cancel,notificar):
    total=_protegido(peso,True).st_size
    digest=hashlib.sha256()
    with peso.open('rb') as inp:
        while True:
            if cancel():
                raise InterruptedError()
            b=inp.read(8*MIB)
            if not b:
                break
            digest.update(b)
            notificar(inp.tell()/total)
    if digest.hexdigest()!=sha:
        raise ValueError('SHA-256 incorreto em '+peso.name+'. Nenhum modelo foi substituído.')


def _amd():
    if not os.access('/dev/kfd',os.R_OK|os.W_OK):
        return []
    encontrados=[]
    for props in Path('/sys/class/kfd/kfd/topology/nodes').glob('*/properties'):
        try:
            texto=props.read_text()
        except OSError:
            continue
        m=re.search(r'^gfx_target_version\s+(\d+)',texto,re.M)
        if m and m[1] in ('110000','110001','120000','120001'):
            encontrados.append(m[1])
    return encontrados


def diagnostico(hw,fluxo='wan-foto-5b'):
    if fluxo not in ('wan-foto-5b','svd-xt'):
        raise ValueError('Fluxo sem motor privado.')
    motivos=[]
    candidatos=[]
    observacoes=[]
    if hw['sistema']!='Linux' or hw['arquitetura']!='x86_64' or sys.version_info[:2]!=(3,12):
        motivos.append('A preparação automática usa o Linux x86-64 com Python 3.12 do servidor.')
    for g in hw['gpus']:
        vram=g.get('vram_mib') or 0
        if vram<7800:continue
        livre=g.get('livre_mib')
        margem=vram if livre is None else max(0,min(vram,livre))
        if g['fabricante']=='NVIDIA':
            try:
                versao=int(g['driver'].split('.')[0])
                cap=float(g['arquitetura'])
                indice=str(int(g['id']))
                if versao>=570 and 7.5<=cap<=12.0:
                    candidatos.append((margem,vram,'cu128',indice))
                elif versao>=580 and 12.0<cap<100:
                    # Tentativa com a distribuição CUDA 13. O teste de execução
                    # local decide se a nova arquitetura é realmente utilizável.
                    candidatos.append((margem,vram,'cu130',indice))
            except (KeyError,ValueError,TypeError,AttributeError):continue
        if g['fabricante']=='AMD' and _amd():
            if sum(1 for x in hw['gpus'] if x['fabricante']=='AMD')==1:
                candidatos.append((margem,vram,'rocm7.2',''))
            else:
                observacoes.append('Várias placas AMD. Selecione o dispositivo no ComfyUI existente.')
    if not candidatos:
        motivos.append('Sem GPU elegível. Verifique memória dedicada, driver NVIDIA ou dispositivo ROCm acessível.')
    margem,vram,backend,indice=max(candidatos,default=(0,0,None,''))
    if backend and margem<4096:
        motivos.append('Libere ao menos 4096 MiB de VRAM antes de preparar o motor privado.')
    if backend=='cu130':
        observacoes.append('Arquitetura recente. O teste local de PyTorch precisa confirmar suporte.')
    if (hw['ram_mib'] or 0)<14000 or (hw['ram_livre_mib'] or 0)<8000:
        motivos.append('Margem de operação adotada de 14.000 MiB totais e 8.000 MiB livres de RAM.')
    try:
        locais=_locais(fluxo)
    except (OSError,ValueError,RuntimeError):
        locais=[]
        motivos.append('Confira os nomes, tamanho, proprietário e permissões dos pesos locais.')
    faltam=sum(n or 0 for p,_,_,_,n,_ in locais if p is None)
    ausentes=[nome for p,_,_,nome,_,_ in locais if p is None]
    if fluxo=='svd-xt' and ausentes:
        motivos.append('Disponibilize o checkpoint oficial svd_xt.safetensors em checkpoints/.')
    instalado=bool(backend and (RAIZ/(backend+'-'+VERSAO)/'ok').is_file() and
                   (RAIZ/(backend+'-'+VERSAO)/'bin/python').is_file() and
                   (RAIZ/('ComfyUI-'+VERSAO)/'main.py').is_file())
    reserva=((faltam+MIB-1)//MIB)+(4096 if instalado else 20480)
    local=RAIZ
    while not local.exists() and local.parent!=local:
        local=local.parent
    livre=min(hw['disco_livre_mib'],shutil.disk_usage(local).free//MIB)
    if livre<reserva:motivos.append(f'Reserve {reserva} MiB no disco para instalar e executar o motor.')
    if hw.get('temporario_livre_mib',4096)<1024:
        motivos.append('Libere pelo menos 1024 MiB no diretório temporário.')
    return dict(apto=not motivos,motivos=motivos,backend=backend,indice=indice,pacotes_instalados=instalado,
        vram_mib=vram,livre_mib=margem if backend=='cu128' or backend=='cu130' else None,
        observacoes=observacoes,pesos_ausentes=ausentes,pesos_locais=[nome for p,_,_,nome,_,_ in locais if p],
        pesos_pendentes_bytes=faltam,proximo_passo='A primeira geração prepara o ambiente privado e baixa os componentes ausentes. Use preparar_video_ia para antecipar.' if faltam or not instalado else 'O serviço privado inicia com o próximo pedido. Verifique com preparar_video_ia.',
        criterio='Perfil conservador para o Linux. A compatibilidade final depende do teste real do PyTorch e do ComfyUI.')


def preparacao_local(hw=None):
    """Planejamento sem rede para o início opcional com pesos já presentes."""
    if hw is None:
        import capacidade
        hw=capacidade.hardware()
    modo=os.environ.get('CROSSING_ATIVAR_LOCAL','')
    rel={}
    for fluxo in ('svd-xt','wan-foto-5b'):
        d=diagnostico(hw,fluxo)
        if modo not in ('1','pacotes'):
            d['motivos'].append('Ativação privada de fluxos guiados desabilitada pelo operador.')
        elif modo=='1' and not d['pacotes_instalados']:
            d['motivos'].append('Motor privado ainda não instalado. Este modo não baixa pacotes.')
        if d['pesos_ausentes'] and fluxo=='wan-foto-5b':
            d['motivos'].append('A geração guiada privada requer os pesos Wan locais.')
        d['apto']=not d['motivos']
        d['proximo_passo']=('Ativar o fluxo guiado com os pesos locais.' if d['apto'] else d['motivos'][0])
        d['modo']='pacotes' if modo=='pacotes' else 'local' if modo=='1' else 'desligado'
        d['instala_dependencias']=bool(d['apto'] and not d['pacotes_instalados'])
        d['baixa_pesos']=False
        rel[fluxo]=d
    return rel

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
        req=urllib.request.Request(url,headers={'User-Agent':'Crossing/0.3.0-beta.23','Range':f'bytes={pos}-'} if pos else {'User-Agent':'Crossing/0.3.0-beta.23'})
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

def codigo(cancel,instalar=True):
    raiz=RAIZ/('ComfyUI-'+VERSAO)
    if (raiz/'main.py').is_file():
        _protegido(raiz)
        _protegido(raiz/'main.py',True)
        return raiz
    if not instalar:
        raise ValueError('ComfyUI privado ausente. Instalação desabilitada.')
    with tempfile.TemporaryDirectory(dir=RAIZ,prefix='.motor-') as d:
        arquivo=Path(d)/'comfy.tar.gz'
        baixar(CODIGO,arquivo,13270364,DIGEST,cancel,lambda p:None)
        with tarfile.open(arquivo) as t:t.extractall(d,filter='data')
        codigo_extraido=Path(d)/raiz.name
        codigo_extraido.chmod(0o700)
        (codigo_extraido/'main.py').chmod(0o600)
        codigo_extraido.rename(raiz)
    return raiz

@contextmanager
def motor(progress,cancel,*,guiado=None,minimo=0):
    if guiado is None and wan.diagnostico()['disponivel']:
        yield 'ComfyUI existente'
        return
    import capacidade
    fluxo=guiado or 'wan-foto-5b'
    perfil=preparacao_local()[fluxo] if guiado else diagnostico(capacidade.hardware())
    if not perfil['apto']:raise ValueError(' '.join(perfil['motivos']))
    if perfil['vram_mib']<minimo:
        raise ValueError('Memória de vídeo insuficiente para o fluxo solicitado.')
    instalar=not guiado or perfil['modo']=='pacotes'
    backend=perfil['backend']
    RAIZ.mkdir(mode=0o700,exist_ok=True)
    _protegido(RAIZ)
    root=RAIZ/(backend+'-'+VERSAO)
    if root.exists() or root.is_symlink():_protegido(root)
    py=str(root/'bin/python')
    env=dict(os.environ,PIP_CONFIG_FILE=os.devnull,PIP_NO_CACHE_DIR='1',PIP_DISABLE_PIP_VERSION_CHECK='1',
             HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
    if backend.startswith('cu'):env['CUDA_VISIBLE_DEVICES']=perfil['indice']
    selecionados=_locais(fluxo)
    pastas={}
    pendentes=[]
    for i,(local,repo,grupo,nome,n,sha) in enumerate(selecionados):
        if cancel():raise InterruptedError()
        def avisar(p):
            progress(.01+.22*(i+p)/len(selecionados),'Verificando '+nome)
        if local:
            _conferir(local,sha,cancel,avisar)
        elif not guiado and repo:
            local=RAIZ/'modelos'/grupo/nome
            pendentes.append((repo,grupo,nome,local,n,sha))
        else:
            raise ValueError('Peso indisponível localmente: '+nome)
        pastas[grupo]=str(local.parent)
    progress(.24,'Conferindo o ComfyUI oficial')
    codigo_dir=codigo(cancel,instalar)
    if not perfil['pacotes_instalados']:
        if not instalar:
            raise ValueError('Motor privado incompleto e instalação desativada.')
        progress(.26,'Preparando PyTorch em ambiente isolado')
        executar([sys.executable,'-I','-B','-m','venv',str(root)],cancel,env)
        pip=[py,'-I','-B','-m','pip','--isolated','install','--only-binary=:all:','--disable-pip-version-check','--no-cache-dir']
        torch=['torch==2.11.0','torchvision==0.26.0','torchaudio==2.11.0']
        executar(pip+torch+['--index-url','https://download.pytorch.org/whl/'+backend],cancel,env)
        progress(.32,'Instalando dependências do motor local')
        executar(pip+['-r',str(codigo_dir/'requirements.txt')]+torch,cancel,env)
        executar([py,'-I','-B','-m','pip','--isolated','check'],cancel,env,120)
        (root/'ok').touch()
    progress(.38,'Testando computação em meia precisão no dispositivo selecionado')
    executar([py,'-I','-B','-c',"import torch; assert torch.cuda.is_available(); "
              "x=torch.ones(128,128,device='cuda',dtype=torch.float16); "
              "assert (x@x).mean().item()==128; torch.cuda.synchronize()"],cancel,env,90)
    for i,(repo,grupo,nome,local,n,sha) in enumerate(pendentes):
        if cancel():raise InterruptedError()
        for pasta in (RAIZ/'modelos',local.parent):
            pasta.mkdir(mode=0o700,exist_ok=True)
            _protegido(pasta)
        url='https://huggingface.co/Comfy-Org/'+repo+'/split_files/'+grupo+'/'+nome
        baixar(url,local,n,sha,cancel,lambda p:progress(.40+.49*(i+p)/len(pendentes),'Verificando '+nome))
    with tempfile.TemporaryDirectory(prefix='travessia-wan-') as d:
        conf=Path(d)/'pesos.yaml'
        conf.write_text(json.dumps({'travessia':pastas},ensure_ascii=False),encoding='utf8')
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
                if wan.diagnostico(fluxo)['disponivel']:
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
