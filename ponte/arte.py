"""Crítica de fotogramas reais com comparação antes/depois. Nunca transforma uma sugestão em código."""
import io,math
import numpy as np
import cv2
from PIL import Image,ImageDraw,ImageOps
import filme as f
from desktop import automation

def estatisticas(pic):
    rgb=np.asarray(pic.convert('RGB'))
    cinza=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    _,(x,y),rosto=automation.visual(pic)
    energia=cv2.Laplacian(cinza,cv2.CV_32F)
    detalhe=float(np.mean(np.abs(energia)))
    borda=max(abs(x-.5),abs(y-.5))
    sombras=float(np.mean(cinza<6))
    altas=float(np.mean(cinza>249))
    perda=max(0,sombras-.75)*.7+max(0,altas-.35)*.85
    penalidade=max(0,borda-(.29 if rosto else .39))*(1.5 if rosto else .65)
    indicio=round(float(min(detalhe/10,1)*.2+min(cinza.std()/48,1)*.25-perda-penalidade),5)
    p5,p50,p95=np.percentile(cinza,[5,50,95])
    return dict(contraste=round(float(cinza.std()),2),detalhe=round(detalhe,2),escuro=round(sombras,3),
                luminancia_p5=round(float(p5),2),luminancia_mediana=round(float(p50),2),luminancia_p95=round(float(p95),2),
                claro=round(altas,3),centro=[x,y],rosto=bool(rosto),indicio=indicio)

def foto_centro(c):
    with Image.open(c.arquivo(),formats=['JPEG','PNG','WEBP']) as im:
        if im.width*im.height>36000000:raise ValueError('Fonte maior que 36 megapixels.')
        im.thumbnail((440,440))
        return automation.visual(ImageOps.exif_transpose(im).convert('RGB'))[1]

def amostra(plano,i):
    import montagem
    with montagem.Pista(plano,True) as linha:
        inicio,cont,trans=plano.tempos()
        n=(cont[i]+trans[i-1]-trans[i])//2
        img=Image.fromarray(linha.frame((inicio[i]+n)/plano.fps)[0])
        img.thumbnail((400,400))
        return img

def prancha(imagens,base=False):
    w,h=(210,330) if imagens[0].width<imagens[0].height else (320,198)
    col=1 if len(imagens)==1 else (3 if len(imagens)>4 else 2)
    grade=Image.new('RGB',(w*col,h*math.ceil(len(imagens)/col)),'#151719')
    for j,im in enumerate(imagens):
        mini=ImageOps.contain(im,(w-6,h-21))
        x=j%col*w
        y=j//col*h
        grade.paste(mini,(x+(w-mini.width)//2,y+18+(h-18-mini.height)//2))
        ImageDraw.Draw(grade).text((x+5,y+1),str(j if base else j+1),fill='white')
    out=io.BytesIO()
    grade.save(out,'JPEG',quality=90)
    return out.getvalue()

def leitura(http,imagens,notas,referencia=None):
    import inteligencia as ia
    acoes=['manter','reenquadrar','suavizar','afastar_titulo','rever_continuidade']
    campos={'cena_'+str(i+1):{'type':'string','enum':acoes} for i in range(len(imagens))}
    campos.update(avaliacao={'type':'string','maxLength':185},continuidade={'type':'string','maxLength':170})
    prompt=('Observe os quadros numerados, em ordem de leitura. '+('O quadro 0 é a referência. Compare os objetos e a aparência do personagem com ela. ' if referencia else '')+
            'Mantenha planos adequados. Identifique cortes do assunto, cores excessivas ou mudanças de aparência, luz, objetos ou cenário. '
            'Avalie composição e continuidade em uma frase breve cada. Descreva só detalhes visíveis. Intenção do diretor: '+notas[:950])
    grade=prancha(([referencia] if referencia else [])+imagens,referencia is not None)
    try:dados=ia.inferir(http,'visao',prompt,campos,grade,420)
    except ValueError:
        dados=ia.inferir(http,'visao','Observe os quadros e selecione a ação por cena. Use manter em caso de dúvida. Descreva o assunto e a continuidade em cinco palavras cada.',campos,grade,420)
    for k in ('avaliacao','continuidade'):
        v=dados[k].strip()
        if len(v)>=campos[k]['maxLength']-3 and v[-1] not in '.!?':
            fim=max(v.rfind(c) for c in '.!?')
            dados[k]=v[:fim+1] if fim>25 else v.rsplit(' ',1)[0].rstrip(' ,')+'…'
    return dados

def variantes(c,medida,acao):
    possiveis=[]
    path=c.arquivo()
    if path and not c.acabamento and (medida['contraste']<23 or medida['claro']>.12 or medida['escuro']>.36):
        possiveis.append(dict(acabamento=True))
    if path and path.suffix.lower() in f.FOTOS:
        x,y=foto_centro(c)
        if acao=='reenquadrar' or min(c.camera[4:6])<.66 or medida['contraste']<16 or max(abs(x-.5),abs(y-.5))>.17:
            possiveis.append(dict(movimento='afastar',camera=(x,y,x,y,.9,1.,0.,0.),deslocamento=(0.,0.),foco=None))
    elif path and c.ajuste=='preencher' and acao=='reenquadrar':
        possiveis.append(dict(ajuste='conter'))
    if c.luz!='natural' and (acao=='suavizar' or medida['claro']>.22 or medida['escuro']>.8):
        possiveis.append(dict(luz='natural',tom='original'))
    if (c.titulo or c.detalhe) and (acao=='afastar_titulo' or medida['rosto']):
        pos='direita' if medida['centro'][0]<.5 else 'esquerda'
        if pos!=c.posicao:possiveis.append(dict(posicao=pos))
    return possiveis

def vetores(imgs,cancel):
    """Descritores semânticos normalizados. A similaridade não identifica pessoas."""
    import numpy as np
    graph,tok=automation.MODELS/'clip.onnx',automation.MODELS/'tokenizer.json'
    if not graph.is_file() or not tok.is_file():return None
    with automation.LOCK:
        modelo,tokenizador,run=automation.load_clip((str(graph),str(tok),graph.stat().st_mtime_ns,tok.stat().st_mtime_ns))
        ins={x.name:x.type for x in modelo.get_inputs()}
        token=tokenizador.encode('a scene')
        dtype=np.int32 if 'int32' in ins['input_ids'] else np.int64
        dados={'input_ids':np.array([token.ids],dtype)}
        if 'attention_mask' in ins:dados['attention_mask']=np.array([token.attention_mask],dtype)
        if 'token_type_ids' in ins:dados['token_type_ids']=np.zeros_like(dados['input_ids'])
        out=[]
        for j in range(0,len(imgs),3):
            if cancel():raise InterruptedError()
            dados['pixel_values']=np.stack([automation.vision_input(im) for im in imgs[j:j+3]])
            mat=modelo.run(['image_embeds'],dados,run)[0]
            out.extend(mat/np.maximum(1e-7,np.linalg.norm(mat,axis=-1,keepdims=True)))
        return np.stack(out)

def analisar(plano,progress,cancel,corrigir=False,visual=True,notas='',referencia=None,selecao=None):
    from contextlib import ExitStack
    import inteligencia as ia,capacidade
    indices=sorted(set(i-1 for i in selecao)) if selecao else list(range(len(plano.cenas)))
    if not indices or indices[0]<0 or indices[-1]>=len(plano.cenas):raise ValueError('Cena fora do projeto.')
    novo=plano.model_copy(deep=True)
    rel=dict(cenas=[],pareceres=[],alteracoes=[],avisos=[],metodo='Composição e comparação por amostras',visual=False)
    imgs=[]
    for j,i in enumerate(indices):
        if cancel():raise InterruptedError()
        progress(.25*j/len(indices),f'Analisando composição da cena {i+1}')
        imgs.append(amostra(plano,i))
    if referencia:
        with Image.open(f.recurso(referencia,f.FOTOS),formats=['PNG','WEBP','JPEG']) as img:
            if img.width*img.height>36000000:raise ValueError('Imagem de referência muito grande.')
            img.thumbnail((400,400))
            imgs.append(ImageOps.exif_transpose(img).convert('RGB'))
    try:vec=vetores(imgs,cancel)
    except InterruptedError:raise
    except Exception as ex:
        rel['avisos'].append('Comparação semântica indisponível. '+type(ex).__name__)
        vec=None
    ancora=imgs.pop() if referencia else None
    if vec is not None:rel['metodo']+=' e CLIP'
    acoes={}
    if visual:
        try:
            ia.escolher('local:visao',True,capacidade.hardware())
            with ia.processo('visao',cancel) as (http,_,__):
                lote=5 if ancora else 6
                for j in range(0,len(imgs),lote):
                    if cancel():raise InterruptedError()
                    progress(.3+.42*j/len(imgs),'Comparando cenas com o modelo visual local')
                    parte=indices[j:j+lote]
                    dados=leitura(http,imgs[j:j+lote],notas,ancora)
                    rel['pareceres'].append(dict(cenas=[k+1 for k in parte],avaliacao=dados['avaliacao'][:700],continuidade=dados['continuidade'][:700]))
                    for h,i in enumerate(parte):acoes[i]=dados['cena_'+str(h+1)]
                    rel['visual']=True
        except ValueError as e:rel['avisos'].append('Parecer visual incompleto. '+str(e))
    for j,i in enumerate(indices):
        if cancel():raise InterruptedError()
        progress(.73+.26*j/len(indices),'Verificando correções em quadros de prévia')
        c=plano.cenas[i]
        m=estatisticas(imgs[j])
        item=dict(cena=i+1,antes=m,sugestao=acoes.get(i,'sem_parecer'),testadas=0)
        if vec is not None:
            if j:
                item['similaridade_anterior']=round(float(vec[j]@vec[j-1]),4)
                if item['similaridade_anterior']>.98:rel['avisos'].append(f'Cenas {indices[j-1]+1} e {i+1} muito parecidas. Confira repetição.')
            if referencia:item['similaridade_referencia']=round(float(vec[j]@vec[-1]),4)
        if m['contraste']<8:rel['avisos'].append(f'Cena {i+1} com contraste muito baixo.')
        if item['sugestao']=='rever_continuidade':rel['avisos'].append(f'Confira a continuidade da cena {i+1}.')
        if corrigir:
            melhor=m['indicio']
            for mudanca in variantes(c,m,item['sugestao']):
                teste=novo.model_copy(deep=True)
                teste.cenas[i]=f.Cena.model_validate({**c.model_dump(),**mudanca})
                outra=amostra(teste,i)
                metrica=estatisticas(outra)
                item['testadas']+=1
                if m['rosto'] and not metrica['rosto']:continue
                if metrica['indicio']>melhor+.018:
                    # Só aceitar uma imagem que continue semelhante à original quando a composição já era legível.
                    if vec is not None and m['contraste']>18:
                        try:novo_vec=vetores([outra],cancel)
                        except InterruptedError:raise
                        except Exception:continue
                        if novo_vec is None or float(novo_vec[0]@vec[j])<.76:continue
                    novo.cenas[i]=teste.cenas[i]
                    item.update(depois=metrica,ajuste=mudanca)
                    melhor=metrica['indicio']
            if 'ajuste' in item:rel['alteracoes'].append(i+1)
        rel['cenas'].append(item)
    rel['criterio']='O índice compara detalhe, contraste, extremos de exposição e assunto perto da borda. As sugestões do modelo são hipóteses. A semelhança de cena não certifica identidade.'
    return novo,rel
