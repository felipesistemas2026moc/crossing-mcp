"""Reproducible MCP benchmark on synthetic inputs, with no media in the report."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT=Path(__file__).resolve().parents[1]
CASES={
    'cpu':[dict(motor='espaco',acao='Supernova',segundos=2),
           dict(motor='espaco',acao='Black hole with accretion disk',segundos=2)],
    'gpu':[dict(motor='comfyui',acao='An origami boat on water at dusk',segundos=2,fluxo='wan-texto-5b'),
           dict(motor='comfyui',acao='Ripples spread out beside the boat',segundos=2,
                continuar=True,fluxo='wan-foto-5b')]
}


async def run(case,check,tmp,repeat=False):
    env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','LANG','SYSTEMROOT','WINDIR',
         'CROSSING_WAN_SIZE','TRAVESSIA_COMFY_PORT','CROSSING_COMFY_SOCKET','LD_LIBRARY_PATH')}
    env.update(TRAVESSIA_MCP_HOME=tmp+'/media',TRAVESSIA_HOME=tmp+'/studio',CROSSING_PERFIL='rapido',
               CROSSING_MODEL_ROOT=tmp+'/empty',PYTHONDONTWRITEBYTECODE='1',TMPDIR=tmp,TEMP=tmp,TMP=tmp)
    server=StdioServerParameters(command=sys.executable,args=['-IB',str(ROOT/'ponte/servidor.py')],cwd=tmp,env=env)
    report=dict(case=case,python=platform.python_version(),system=platform.system(),seed=42)
    async with stdio_client(server) as (r,w):
        async with ClientSession(r,w) as s:
            hello=await s.initialize()
            report['version']=hello.serverInfo.version
            names={t.name for t in (await s.list_tools()).tools}
            report['tools']=len(names)
            if not {'produzir_roteiro','tarefa','cancelar'}<=names:
                raise RuntimeError('missing_tools')

            async def call(name,**args):
                result=await s.call_tool(name,args)
                if result.isError:
                    # Keep local paths, machine names and diagnostic details out of public JSON.
                    raise RuntimeError('preflight_failed' if args.get('validar_apenas') else 'mcp_error')
                return result.structuredContent or json.loads(result.content[0].text)

            request=dict(roteiro=CASES[case],semente=42,reutilizar=repeat,qualidade='previa' if case=='cpu' else 'producao')
            start=time.perf_counter()
            plan=(await call('produzir_roteiro',**request,validar_apenas=True))['plano']
            report.update(validation_s=round(time.perf_counter()-start,3),delivery=plan['saida'],
                          native=[x['nativa'] for x in plan['tomadas']],status='validated')
            if check:
                return report
            async def render(**extra):
                task=(await call('produzir_roteiro',**request,**extra,validar_apenas=False,
                                 assinatura_esperada=plan['assinatura']))['tarefa']
                while True:
                    state=await call('tarefa',tarefa=task,esperar=2)
                    if state['estado']=='concluida':
                        return state['resultado']
                    if state['estado'] in ('erro','cancelada'):
                        raise RuntimeError('render_failed')
            start=time.perf_counter()
            result=await render()
            path=Path(env['TRAVESSIA_MCP_HOME'])/result['fonte']
            if not path.resolve().is_relative_to(Path(tmp).resolve()):
                raise RuntimeError('unexpected_output')
            review=result['video_final']
            with path.open('rb') as stream:
                digest=hashlib.file_digest(stream,'sha256').hexdigest()
            if (digest!=result['sha256'] or review['quadros']!=96 or review['fps']!=24
                    or len(result['planos'])!=2):
                raise RuntimeError('verification_failed')
            report.update(status='completed',elapsed_s=round(time.perf_counter()-start,2),
                          frames=review['quadros'],fps=review['fps'],freeze_s=review['pausa_s'],
                          near_duplicates_pct=review['repeticoes_quase_exatas_pct'],
                          review_shots=result['revisar'],bytes=path.stat().st_size,
                          checked_sha256=True,parallelism=result['paralelismo'])
            if repeat:
                for label,args,expected in [('warm',{},[True,True]),('redo_second',{'refazer':[2]},[True,False])]:
                    start=time.perf_counter()
                    other=await render(**args)
                    path=Path(env['TRAVESSIA_MCP_HOME'])/other['fonte']
                    if not path.resolve().is_relative_to(Path(tmp).resolve()):
                        raise RuntimeError('unexpected_output')
                    with path.open('rb') as stream:
                        same=hashlib.file_digest(stream,'sha256').hexdigest()==digest
                    hits=[s['reutilizada'] for s in other['planos']]
                    if not same or hits!=expected:
                        raise RuntimeError('verification_failed')
                    report[label]=dict(elapsed_s=round(time.perf_counter()-start,2),hits=hits,same_mp4=same)
    return report


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--case',choices=CASES,default='cpu')
    cli.add_argument('--check',action='store_true',help='Preflight only. No rendering.')
    cli.add_argument('--repeat',action='store_true',help='CPU only. Verify private cache and second-shot redo.')
    args=cli.parse_args()
    if args.repeat and (args.case!='cpu' or args.check):
        cli.error('--repeat requires a CPU render')
    try:
        with tempfile.TemporaryDirectory(prefix='crossing-benchmark-') as tmp:
            result=asyncio.run(run(args.case,args.check,tmp,args.repeat))
        print(json.dumps(result,sort_keys=True))
    except Exception as exc:
        while isinstance(exc,BaseExceptionGroup) and exc.exceptions:
            exc=exc.exceptions[0]
        error=str(exc) if type(exc)==RuntimeError else 'client_error'
        if error not in ('preflight_failed','mcp_error','render_failed','verification_failed',
                         'missing_tools','unexpected_output'):
            error='client_error'
        print(json.dumps(dict(case=args.case,status=error)))
        sys.exit(1)
