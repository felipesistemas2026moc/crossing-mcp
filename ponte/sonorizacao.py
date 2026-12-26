"""Foley sintético não musical, determinístico. Ajuste sem cortar palavras."""
import math,re,tempfile,subprocess,wave
from pathlib import Path
import numpy as np
import filme as f,midia

def importar(nome):
    """Normaliza o formato da narração do cliente sem sintetizar nem substituir a voz."""
    with tempfile.TemporaryDirectory(prefix='travessia-fala-') as d:
        out=Path(d)/'audio.wav'
        cmd=midia.BASE+midia.entrada(f.recurso(nome,f.AUDIOS))+['-map','0:a:0','-vn','-ac','1','-ar','48000','-t','1801',str(out)]
        subprocess.run(cmd,capture_output=True,check=True,timeout=120,creationflags=midia.FLAGS)
        with wave.open(str(out)) as w:dur=w.getnframes()/48000
        if not .1<=dur<=1800:raise ValueError('A narração deve ter de 0,1 a 1.800 segundos.')
        return dict(arquivo=midia.publicar(out,f.pasta('gerados')/('fala-'+f.uid()+'.wav')),
                    voz=None,origem=nome,interpretacao='fornecida',duracao=dur)

def legendar(nome,voz):
    from desktop import projects,speech
    itens=projects._srt(f.recurso(nome,('.srt',)))
    if not itens:raise ValueError('O SRT não contém palavras.')
    fator=voz.get('velocidade',1)
    for item in itens:
        for k in ('inicio','fim'):item[k]=round(item[k]/fator,3)
        if item['fim']>voz['duracao']+.05:raise ValueError('A legenda ultrapassa a duração da narração.')
    with tempfile.TemporaryDirectory(prefix='travessia-srt-') as d:
        arquivo=Path(d)/'legenda.srt'
        arquivo.write_text(speech.srt(itens),'utf-8-sig')
        novo=midia.publicar(arquivo,f.pasta('gerados')/('legenda-'+f.uid()+'.srt'))
    return dict(legendas=novo,bruto=nome,alinhado=True,metodo='Tempos fornecidos pelo cliente',palavras=len(itens),
                texto=' '.join(item['texto'] for item in itens)[:6000])

def escolher(fonte,texto,transicao):
    for padrao,nome in [(r'borbulh|bolhas?|gás|gaseif|refresc|espuma|lata','efervescencia'),
                        (r'água|chuva|rio\b|mar\b|ondas','agua'),
                        (r'vento|montanha|mata|floresta|folha','brisa'),
                        (r'clique|toque|botão|câmera|passo','clique')]:
        if re.search(padrao,texto,re.I):return nome
    if fonte=='@apresentador':return 'asas'
    if fonte in ('@mundo','@aneis','@voo'):return 'passagem'
    return 'clique' if transicao=='corte' else 'brisa'

def efeito(nome,segundos,semente):
    rng=np.random.default_rng(semente)
    taxa=48000
    t=np.arange(round(taxa*min(segundos,6)))/taxa
    ruido=rng.standard_normal(len(t))
    def filtrar(n):
        return np.convolve(ruido,np.ones(n)/math.sqrt(n),'same')
    x=t/max(t[-1],.01)
    if nome=='efervescencia':
        y=(ruido-filtrar(6)/math.sqrt(6))*.13*np.exp(-t*.82)
        for i in rng.integers(0,len(t),round(len(t)/540)):
            d=t[:min(1440,len(t)-i)]
            y[i:i+len(d)]+=.68*np.sin(2*math.pi*d*(rng.uniform(850,4200)+21000*d))*np.exp(-155*d)
        y*=np.minimum(1,t*48)
    elif nome=='clique':
        y=filtrar(7)*(np.exp(-145*abs(t-.023))+.5*np.exp(-110*abs(t-.098)))
    elif nome=='asas':
        y=filtrar(11)*np.maximum(0,np.sin(42*t))**2*np.exp(-3*t)
    elif nome=='passagem':
        y=(filtrar(92)+.16*filtrar(15))*np.exp(-((x-.32)*5)**2)
    else:
        y=(filtrar(46)+(.35 if nome=='agua' else .08)*ruido)*(.62+.3*np.sin(t*4))*np.sin(math.pi*x)
    y*=np.minimum(1,t*90)*np.minimum(1,(t[-1]-t)*30)
    return (y*(24500/max(.001,np.abs(y).max()))).astype('<i2')

def aplicar(cenas,guia):
    with tempfile.TemporaryDirectory(prefix='travessia-foley-') as tmp:
        for i,(c,item) in enumerate(zip(cenas,guia)):
            if c.get('som_efeito'):continue
            tipo=escolher(c['fonte'],item['trecho'],c['transicao'])
            dados=efeito(tipo,min(c['duracao'],1.55 if tipo=='passagem' else 6),c['semente']+i)
            path=Path(tmp)/'som.wav'
            with wave.open(str(path),'wb') as w:
                w.setparams((1,2,48000,0,'NONE','NONE'))
                w.writeframes(dados.tobytes())
            c.update(som_efeito=midia.publicar(path,f.pasta('gerados')/('som-'+f.uid()+'.wav')),
                     volume_efeito=.19 if tipo in ('clique','efervescencia','asas') else .13)
            item.update(efeito_sonoro=tipo)

def ajustar(voz,alvo):
    # Intervalo falado reservado entre as margens de 10 e 15 quadros.
    frames=round(alvo*24)-25
    tempo=frames/24
    arquivo=f.recurso(voz['arquivo'],('.wav',))
    with wave.open(str(arquivo)) as w:duracao=w.getnframes()/w.getframerate()
    fator=duracao/tempo
    if fator>1.23:raise ValueError(f'Fala longa para {alvo:g} s. Encurte o texto ou use ao menos {math.ceil(duracao/1.23+25/24)} s.')
    fator=max(.90,fator)
    with tempfile.TemporaryDirectory(prefix='travessia-tempo-') as tmp:
        saida=Path(tmp)/'ajuste.wav'
        amostras=frames*2000
        # O filtro recebe folga de silêncio no fim para a janela de análise do atempo.
        filtro=f'apad=pad_dur=0.12,atempo={fator:.8f},apad=whole_len={amostras},atrim=end_sample={amostras}'
        subprocess.run(midia.BASE+midia.entrada(arquivo)+['-af',filtro,'-ac','1','-ar','48000',str(saida)],
                       check=True,timeout=120,creationflags=midia.FLAGS,capture_output=True)
        with wave.open(str(saida)) as w:
            if w.getnframes()!=amostras:raise ValueError('Erro no ajuste de duração da voz.')
        for parte in voz.get('relatorio_interpretacao',{}).get('trechos',[]):
            for k in ('inicio','fim'):
                if k in parte:parte[k]=round(parte[k]/fator,4)
        voz.update(original=voz['arquivo'],duracao=tempo,velocidade=round(fator,5),silencio_final_s=round(max(0,tempo-duracao/fator),3),
                   arquivo=midia.publicar(saida,f.pasta('gerados')/('voz-'+f.uid()+'.wav')))
    return voz
