"""Recria as seis fotos de demonstração do Studio em uma pasta nova."""
from pathlib import Path
import sys, json, argparse
raiz=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(raiz/'ponte'/'.deps'),str(raiz/'ponte'),str(raiz)]

def gerar(destino):
    import filme as f, montagem
    destino.mkdir(parents=True,exist_ok=False)
    fotos=destino/'assets'/'imagens'
    fotos.mkdir(parents=True)
    config=dict(nome='Travessia • Horizontes',imagens=[],cenas=[],saida=dict(largura=1280,altura=720,fps=24))
    for i,(n,fonte,mov) in enumerate([
            ('viagem','@voo','aproximar'),('oceano','@mundo','orbita'),
            ('aneis','@aneis','afastar'),('aurora','@mundo','lateral'),
            ('lume','@apresentador','lateral'),('gigante','@aneis','aproximar')]):
        plano=f.Filme(nome=n,cenas=[dict(fonte=fonte,duracao=6,semente=42+i,movimento=mov)],resolucao='hd',fade=0)
        path=fotos/f'{i+1:02d}-{n}.jpg'
        with montagem.Pista(plano,False) as pista:
            from PIL import Image
            Image.fromarray(pista.frame(1+.73*i)[0]).save(path,quality=94,subsampling=0)
        config['imagens'].append(path.relative_to(destino).as_posix())
        config['cenas'].append(dict(imagem=i,duracao=2.5,tipo='livre'))
    (destino/'config.json').write_text(json.dumps(config,indent=2,ensure_ascii=False)+'\n','utf8')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('destino',type=Path)
    gerar(cli.parse_args().destino)
