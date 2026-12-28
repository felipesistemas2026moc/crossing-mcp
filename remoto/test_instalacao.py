"""Exercise the exact public installation manifest in a clean directory."""
import ast
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest


class Instalacao(unittest.TestCase):
    def test_manifesto_remoto(self):
        src=Path(__file__).resolve().parent
        root=src.parent
        cmd,=[s for s in (src/'README.md').read_text('utf-8-sig').splitlines()
              if s.startswith('sudo install ') and 'remoto/servico.py' in s]
        files=[root/p for p in shlex.split(cmd) if p.endswith('.py')]
        names={p.stem for p in files}
        modules={p.stem for p in src.glob('*.py')}
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'remoto'
            dest.mkdir()
            for path in files:
                shutil.copyfile(path,dest/path.name)
                tree=ast.parse(path.read_text('utf-8-sig'))
                for node in ast.walk(tree):
                    imports=([node.module] if isinstance(node,ast.ImportFrom) else
                             [i.name for i in node.names] if isinstance(node,ast.Import) else [])
                    for name in imports:
                        if name in modules:
                            self.assertIn(name,names,path.name)
            paths=[str(dest),str(root/'ponte'/'.deps'),str(root/'ponte'),str(root)]
            subprocess.run([sys.executable,'-IB','-c',
                            f'import sys;sys.path[:0]={paths!r};import servico,prova_cpu'],
                           cwd=tmp,env=dict(os.environ,TRAVESSIA_HOME=tmp,TRAVESSIA_MCP_HOME=tmp),
                           check=True,timeout=60)


if __name__=='__main__':
    unittest.main()
