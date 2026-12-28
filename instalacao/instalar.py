"""Instalação por perfil em uma pasta gravável. Sem administrador ou daemon."""
import ctypes.util,platform
import argparse,hashlib,json,os,shutil,sys,subprocess,tempfile,urllib.request,urllib.error,venv
from pathlib import Path
aqui=Path(__file__).resolve().parent
root=aqui.parent
sys.path.insert(0,str(aqui))
import motor
PERFIS={'basico':(), 'voz':('voz',),'legendas':('legendas',),'visuais':('visuais',),'movimento':('movimento',),
        'roteiro':('roteiro',),'direcao':('direcao',),'visao':('visao',),
        'criador':('voz','legendas','roteiro'),
        'estilo':('estilo',),
        'completo':('voz','legendas','visuais','movimento','roteiro','direcao','visao','estilo')}

def arquivos(perfil):
    escolhidos=PERFIS[perfil]
    itens={}
    for nome,doc in json.loads((aqui/'modelos.json').read_bytes()).items():
        grupo='voz' if nome.startswith('pt_BR-') else 'legendas' if nome.startswith('ggml') else 'visuais'
        if grupo in escolhidos:itens['modelos/'+nome]=doc
    if 'estilo' in escolhidos:
        itens['modelos/estilo/mosaic-9.onnx']={
            'url':'https://media.githubusercontent.com/media/onnx/models/c5cae0f1942c8d7727372c7b1f6b485aa39e4421/validated/vision/style_transfer/fast_neural_style/model/mosaic-9.onnx',
            'bytes':6728029,'sha256':'fa646dedade881243f8d5a2ceb7de2b93675b21fc24f7482894ac4851a9a0a47'}
    if 'movimento' in escolhidos:
        for nome,doc in json.loads((aqui/'pose.json').read_bytes()).items():
            itens['modelos/dwpose/'+nome]=doc
    if {'roteiro','direcao','visao'}.intersection(escolhidos):
        for nome,doc in json.loads((root/'ponte/diretor-linux.json').read_bytes()).items():
            if nome.endswith('.gguf') and nome.split('.')[0].replace('mmproj','visao') in escolhidos:
                itens['diretor/'+nome]=doc
        for nome,doc in motor.manifesto().items():itens['motor/'+nome]=doc
        if platform.system()=='Linux' and not ctypes.util.find_library('gomp'):
            itens['motor/omp.deb']=json.loads((root/'ponte/diretor-linux.json').read_bytes())['omp.deb']
    return itens

def digest(path):
    with path.open('rb') as file:return hashlib.file_digest(file,'sha256').hexdigest()

def valido(path,doc):
    return path.is_file() and not path.is_symlink() and path.stat().st_size==doc['bytes'] and digest(path)==doc['sha256']

class Seguro(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not newurl.startswith('https://'):raise ValueError('Redirecionamento sem TLS.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def obter(arq,doc):
    if not doc['url'].startswith('https://'):raise ValueError('Origem inválida.')
    req=urllib.request.Request(doc['url'],headers={'User-Agent':'CrossingMCP/0.3.0-beta.25'})
    with urllib.request.build_opener(Seguro).open(req,timeout=90) as src,arq.open('xb') as dst:
        while data:=src.read(1024*512):
            if dst.tell()+len(data)>doc['bytes']:raise ValueError('O servidor enviou mais bytes que o previsto.')
            dst.write(data)
    if not valido(arq,doc):raise ValueError('Tamanho ou SHA-256 divergente. Arquivo rejeitado.')

def pronto(binario,doc):
    recibo=binario/'instalado.json'
    if not recibo.is_file() or recibo.is_symlink():return False
    try:
        atual=json.loads(recibo.read_bytes())
        exe='llama-server.exe' if os.name=='nt' else 'llama-server'
        return (atual['origem']==doc['sha256'] and exe in atual['arquivos'] and
            all(Path(k).name==k and (binario/k).is_file() and not (binario/k).is_symlink()
                and digest(binario/k)==v for k,v in atual['arquivos'].items()))
    except (OSError,ValueError,KeyError,TypeError):return False

def pacote(chave,doc,args):
    if chave=='motor/omp.deb':return
    eh_motor=chave.startswith('motor/')
    dest=root/('diretor/bin' if eh_motor else chave)
    if dest.resolve()!=dest or dest.is_symlink():raise ValueError('Destino redirecionado.')
    if (pronto if eh_motor else valido)(dest,doc):return
    if args.verificar or args.offline:raise ValueError('Ausente ou incompleto — '+chave)
    if dest.exists() and not args.reparar:raise ValueError('Arquivo diferente encontrado. Confira antes de usar --reparar em '+chave)
    dest.parent.mkdir(exist_ok=True,parents=True)
    if shutil.disk_usage(dest.parent).free<doc['bytes']+200*1024**2:raise OSError('Espaço insuficiente.')
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.instalando-') as tmp:
        arquivo=Path(tmp)/Path(chave).name
        print('Obtendo',chave,flush=True)
        obter(arquivo,doc)
        if not eh_motor:
            os.replace(arquivo,dest)
            return
        pasta=Path(tmp)/'bin'
        pasta.mkdir()
        motor.instalar(arquivo,pasta)
        if platform.system()=='Linux' and not ctypes.util.find_library('gomp'):
            if not shutil.which('dpkg-deb'):raise ValueError('Instale libgomp1 no Linux e tente novamente.')
            deb=Path(tmp)/'omp.deb'
            obter(deb,arquivos(args.perfil)['motor/omp.deb'])
            extracao=Path(tmp)/'lib'
            subprocess.run(['dpkg-deb','--extract',str(deb),str(extracao)],check=True,timeout=45)
            lib=next((p for p in extracao.rglob('libgomp.so.1.*') if p.is_file() and p.resolve()==p),None)
            licenca=next((p for p in extracao.rglob('copyright') if p.is_file() and p.resolve()==p),None)
            licenca=licenca or Path('/usr/share/doc/gcc-14-base/copyright')
            if not lib or not licenca.is_file():raise ValueError('Instale libgomp1 pelo sistema e repita o comando.')
            shutil.copyfile(lib,pasta/'libgomp.so.1')
            shutil.copyfile(licenca,pasta/'LICENSE.gomp')
        exe=pasta/('llama-server.exe' if os.name=='nt' else 'llama-server')
        resumo={p.name:digest(p) for p in pasta.iterdir() if p.is_file()}
        (pasta/'instalado.json').write_text(json.dumps(dict(origem=doc['sha256'],arquivos=resumo)),'utf8')
        if not pronto(pasta,doc):raise ValueError('Motor corrompido.')
        teste=subprocess.run([str(exe),'--version'],cwd=pasta,capture_output=True,timeout=30,
                             env=dict(os.environ,LD_LIBRARY_PATH=str(pasta)))
        if teste.returncode:raise ValueError('O motor não iniciou. Confira as bibliotecas nativas. '+teste.stderr.decode('utf8','replace')[:240])
        anterior=Path(tmp)/'anterior'
        if dest.exists():
            if not (dest/'instalado.json').is_file():raise ValueError('Pasta de motor não gerenciada. Preserve a instalação existente.')
            permitidos=set(json.loads((dest/'instalado.json').read_bytes())['arquivos'])|{'instalado.json'}
            if any(p.name not in permitidos or not p.is_file() or p.is_symlink() for p in dest.iterdir()):
                raise ValueError('Há arquivos de outra instalação na pasta do motor.')
            dest.rename(anterior)
        try:pasta.rename(dest)
        except BaseException:
            if anterior.exists():anterior.rename(dest)
            raise

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--perfil',choices=PERFIS,default='basico')
    grupo=cli.add_mutually_exclusive_group()
    for flag in ('verificar','planejar','reparar'):grupo.add_argument('--'+flag,action='store_true')
    cli.add_argument('--offline',action='store_true')
    args=cli.parse_args()
    itens=arquivos(args.perfil)
    print('Perfil',args.perfil,'·',round(sum(v['bytes'] for v in itens.values())/2**20,1),'MiB adicionais aos pacotes Python.')
    if args.planejar:
        for nome,d in itens.items():print(nome,d['bytes'],d['url'],d['sha256'])
        return
    if sys.version_info[:2] not in ((3,11),(3,12),(3,13)) or sys.maxsize<2**32:raise ValueError('Use Python 3.12 x64.')
    pasta=root/'.venv'
    if pasta.resolve()!=pasta:raise ValueError('Ambiente virtual redirecionado.')
    py=pasta/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if not py.is_file():
        if args.offline or args.verificar:raise ValueError('Ambiente ainda não instalado.')
        if pasta.exists() and any(pasta.iterdir()):raise ValueError('Já existe uma pasta .venv não reconhecida.')
        venv.EnvBuilder(with_pip=True,symlinks=os.name!='nt').create(pasta)
    if not (pasta/'pyvenv.cfg').is_file():raise ValueError('Ambiente inválido.')
    def rodar(*args):subprocess.run([str(py),'-I','-B',*args],check=True,cwd=root)
    if not args.verificar and not args.offline:
        rodar('-m','pip','--disable-pip-version-check','install','--no-cache-dir','--only-binary=:all:',
              '-r',str(root/'ponte/requirements.txt'))
    rodar('-m','pip','--disable-pip-version-check','check')
    rodar('-c',"import sys;sys.path[:0]=['ponte','.'];import servidor,api_local,cv2,onnxruntime,tokenizers,piper_tts,pywhispercpp;print('Crossing MCP',servidor.VERSAO)")
    for chave,doc in itens.items():pacote(chave,doc,args)
    print('Pronto. Comando MCP\n"'+str(py)+'" -I -B "'+str(aqui/'executar.py')+'" mcp')

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:sys.exit('Instalação interrompida. '+str(e))
