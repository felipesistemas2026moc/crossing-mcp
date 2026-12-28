"""Offline consistency checks. Actual Linux container tests are in DOCKER.md."""
from pathlib import Path
import json
import re
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from docker_lock import pins


class Docker(unittest.TestCase):
    def test_base_and_runtime(self):
        recipe=(HERE/'Dockerfile').read_text('utf8')
        self.assertRegex(recipe,r'(?m)^FROM python:3\.12\.\d+-slim-bookworm@sha256:[0-9a-f]{64}$')
        self.assertNotRegex(recipe,r'(?m)^(?:ADD|EXPOSE|VOLUME)\b')
        self.assertEqual(re.findall(r'(?m)^USER (.+)$',recipe),['10001:10001'])
        self.assertIn('--only-binary=:all: --require-hashes -r docker-linux-py312.txt',recipe)
        self.assertIn('pip --disable-pip-version-check check',recipe)
        user=recipe.split('USER 10001:10001')[-1]
        self.assertIn('RUN --network=none',user)
        self.assertIn('exemplos/benchmark.py --case cpu --check',user)
        self.assertEqual(json.loads(user.split('ENTRYPOINT ')[-1]),['python','-IB','ponte/servidor.py'])

    def test_limited_build_context(self):
        lines=(HERE/'Dockerfile.dockerignore').read_text('utf8').splitlines()
        rules=[x for x in lines if x and not x.startswith('#')]
        self.assertEqual(rules[0],'**')
        expected={'LICENSE','TERCEIROS.md','instalacao/docker-linux-py312.txt',
            'ponte/*.py','ponte/anime.json','ponte/orbita.json','ponte/trajetoria_base.json',
            'ponte/diretor-linux.json','desktop/*.py','fontes/*.ttf','fontes/OFL-*.txt',
            'exemplos/benchmark.py'}
        self.assertEqual({x[1:] for x in rules if x.startswith('!')},expected)
        copied={name for src in re.findall(r'(?m)^COPY (.+)$',(HERE/'Dockerfile').read_text('utf8'))
                for name in src.split()[:-1]}
        self.assertEqual(copied,expected)
        for glob in expected:
            self.assertTrue(any(HERE.parent.glob(glob)),glob)

    def test_linux_wheels(self):
        locked={}
        for line in (HERE/'docker-linux-py312.txt').read_text('utf8').splitlines():
            match=re.fullmatch(r'([a-z0-9-]+)==([\w.+-]+) --hash=sha256:[a-f0-9]{64}',line)
            self.assertIsNotNone(match,line)
            name,ver=match.groups()
            self.assertNotIn(name,locked)
            locked[name]=ver
        self.assertNotIn('pywin32',locked)
        self.assertIn('pydantic-core',locked)
        self.assertIn('httpx',locked)
        requirements=HERE.parent/'ponte'/'requirements.txt'
        for line in requirements.read_text('utf8').splitlines():
            if not line or line.startswith('#') or 'platform_system == "Windows"' in line:
                continue
            name,ver=line.split('==')
            self.assertEqual(locked.get(name),ver,name)

    def test_wheel_origin_and_hash(self):
        info=dict(url='https://files.pythonhosted.org/packages/example.whl',
                  archive_info=dict(hashes=dict(sha256='f'*64)))
        item=dict(metadata=dict(name='Example_test',version='1.2.3'),download_info=info)
        self.assertEqual(pins(dict(install=[item])),'example-test==1.2.3 --hash=sha256:'+'f'*64)
        for entries in ([],[item,item],[dict(item,is_yanked=True)]):
            with self.assertRaises(ValueError):
                pins(dict(install=entries))
        for url in ('file:///example.whl','https://example.org/pkg.whl','https://files.pythonhosted.org/p.zip'):
            with self.assertRaises(ValueError):
                pins(dict(install=[dict(item,download_info=dict(info,url=url))]))

    def test_stdio_client(self):
        instructions=(HERE/'DOCKER.md').read_text('utf8')
        server=json.loads(instructions.split('```json')[1].split('```')[0])['mcpServers']['crossing']
        self.assertEqual(server['command'],'docker')
        args=server['args']
        for flag in ('--rm','--init','-i','--read-only','--memory','--cpus','--pids-limit'):
            self.assertIn(flag,args)
        for flag in ('-t','--privileged','--user','--device','-p','--publish'):
            self.assertNotIn(flag,args)
        for flag,value in (('--network','none'),('--cap-drop','ALL'),('--security-opt','no-new-privileges=true'),
                           ('--mount','type=volume,src=crossing-media,dst=/data')):
            self.assertEqual(args[args.index(flag)+1],value)


if __name__=='__main__':
    unittest.main()
