"""Start Crossing stdio over a private ComfyUI Unix socket forwarded by OpenSSH."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


def command(host,port,path):
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,120}',host) or not 1024<=port<=65535:
        raise ValueError('Use a trusted SSH config alias and a high port.')
    return ['ssh','-NT','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
            '-o','ExitOnForwardFailure=yes','-o','ForwardAgent=no','-o','ConnectTimeout=12',
            '-o','ServerAliveInterval=15','-o','ServerAliveCountMax=2','-o','ControlMaster=no',
            '-o','ControlPath=none','-L',f'{path}:127.0.0.1:{port}',host]


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('alias',help='Dedicated, verified host alias from your SSH config')
    cli.add_argument('--port',default=8188,type=int)
    args=cli.parse_args()
    if not sys.platform.startswith('linux'):
        cli.error('Run on the Linux MCP host.')
    root=Path(__file__).resolve().parents[1]
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='crossing-gpu-',dir='/tmp') as tmp:
        path=Path(tmp)/'comfy.sock'
        cmd=command(args.alias,args.port,path)
        with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL) as tunnel:
            try:
                for _ in range(150):
                    if tunnel.poll() is not None:
                        raise SystemExit('SSH failed. Check the known host key and authentication.')
                    if path.is_socket():
                        break
                    time.sleep(.1)
                else:
                    raise SystemExit('Timed out opening ComfyUI socket.')
                env=dict(os.environ,CROSSING_COMFY_SOCKET=str(path),CROSSING_ATIVAR_LOCAL='0')
                server=[sys.executable,'-IB',str(root/'ponte/servidor.py')]
                return subprocess.call(server,env=env)
            finally:
                if tunnel.poll() is None:
                    tunnel.terminate()
                    try:
                        tunnel.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        tunnel.kill()


if __name__=='__main__':
    sys.exit(main())
