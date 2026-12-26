"""Ponto de entrada sem mensagens de inicialização em stdout do MCP."""
import argparse,os,sys,runpy
from pathlib import Path

root=Path(__file__).resolve().parents[1]
def executar(modo):
    if os.name=='posix':os.umask(0o077)
    for var,pasta in [('MCP_HOME','Filmes'),('HOME','Studio'),('MODELS','modelos'),('DIRETOR','diretor')]:
        os.environ.setdefault('TRAVESSIA_'+var,str(root/pasta))
    for var in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[var]='1'
    script={'central':'desktop/studio.py','api-terminal':'ponte/api_local.py','mcp':'ponte/servidor.py'}[modo]
    path=root/script
    sys.path[:0]=[str(path.parent),str(root)]
    sys.argv=[str(path)]
    if modo=='api-terminal':sys.argv.append('--terminal')
    if modo=='central':
        os.environ.setdefault('TRAVESSIA_PORT','17639')
        print('Abra http://127.0.0.1:'+os.environ['TRAVESSIA_PORT']+'/central no navegador. Ctrl+C encerra.',file=sys.stderr)
    runpy.run_path(str(path),run_name='__main__')

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('modo',choices=['mcp','api-terminal','central'],nargs='?',default='mcp')
    executar(cli.parse_args().modo)
