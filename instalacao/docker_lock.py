"""Print a reviewable Linux amd64 wheel lock, without installing any packages."""
import json
import platform
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit


def pins(report):
    packages={}
    for row in report['install']:
        info=row['download_info']
        url=urlsplit(info['url'])
        digest=info['archive_info']['hashes']['sha256']
        name=re.sub('[-_.]+','-',row['metadata']['name']).lower()
        version=row['metadata']['version']
        if (url.scheme!='https' or url.netloc!='files.pythonhosted.org'
                or not url.path.endswith('.whl') or row.get('is_yanked')
                or not re.fullmatch('[a-z0-9][a-z0-9-]*',name) or name in packages
                or not re.fullmatch('[0-9][a-zA-Z0-9.+-]*',version)
                or not re.fullmatch('[a-f0-9]{64}',digest)):
            raise ValueError('Unexpected wheel in the resolution report.')
        packages[name]=f'{name}=={version} --hash=sha256:{digest}'
    if not packages:
        raise ValueError('Empty wheel report.')
    return '\n'.join(packages[name] for name in sorted(packages))


if __name__=='__main__':
    if (sys.platform!='linux' or platform.machine()!='x86_64'
            or sys.version_info[:2]!=(3,12) or sys.implementation.name!='cpython'):
        sys.exit('Run this utility in the pinned Linux amd64 Python image.')
    requirements=Path(__file__).resolve().parents[1]/'ponte'/'requirements.txt'
    output=subprocess.check_output([
        sys.executable,'-IB','-m','pip','--isolated','--disable-pip-version-check',
        'install','--quiet','--timeout','120','--no-cache-dir','--only-binary=:all:',
        '--dry-run','--ignore-installed','--report','-','-r',str(requirements)])
    print(pins(json.loads(output)))
