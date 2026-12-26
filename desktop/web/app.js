
(function(){
'use strict';
/* Os caminhos, nomes de arquivos e legendas importados são apenas dados.
   Os endereços de mídia e saída sempre apontam para o serviço local. */
const $ = sel => document.querySelector(sel);
const $$ = sel => [...document.querySelectorAll(sel)];
const esc = text => String(text ?? '').replace(/[&<>"']/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
const enc = encodeURIComponent;
const asset = path => '/asset?path=' + enc(path);
const filename = path => String(path || '').split(/[\\/]/).pop();
const stem = path => filename(path).replace(/\.[^.]+$/,'').replace(/^(\d{1,2}[-_]|[a-f0-9]{8,}[-_])/i,'').replace(/[_-]+/g,' ');
const clone = obj => JSON.parse(JSON.stringify(obj));
const limit = (v,min,max) => Math.min(max,Math.max(min,v));
const pad = n => String(n).padStart(2,'0');
const secs = n => (+n).toLocaleString('pt-BR',{maximumFractionDigits:2})+' s';
const clock = (s,detail=false) => {
  const n=Math.max(0,Math.floor(s*100+1e-6));
  return (n>=360000?pad(Math.floor(n/360000))+':':'')+pad(Math.floor(n/6000)%60)+':'+pad(Math.floor(n/100)%60)+(detail?'.'+pad(n%100):'');
};
const glyphs={
  previous:'M5 5v14M19 5 8 12l11 7z',next:'M19 5v14M5 5l11 7-11 7z',
  play:'M6 4l14 8-14 8z',pause:'M6 5h4v14H6zM14 5h4v14h-4z',
  left:'M19 12H5m6-6-6 6 6 6',right:'M5 12h14m-6-6 6 6-6 6',
  undo:'M9 4 3 10l6 6m-6-6h11a6 6 0 0 1 6 6v3',redo:'M15 4l6 6-6 6m6-6H10a6 6 0 0 0-6 6v3',
  plus:'M12 5v14M5 12h14',minus:'M5 12h14',x:'M6 6l12 12M18 6 6 18',check:'M4 12l5 5L20 6',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  save:'M4 3h13l4 4v14H3V3zM8 3v6h8V3M7 21v-8h10v8',
  folder:'M3 6a2 2 0 0 1 2-2h4l3 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 10h18',
  export:'M12 3v12M7 8l5-5 5 5M4 13v6a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6',
  download:'M12 3v12M7 10l5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  screen:'M3 4h18v13H3zM12 17v4M7 21h10M10 8l4 2.5-4 2.5z',
  settings:'M3 6h3m4 0h11M3 12h11m4 0h3M3 18h6m4 0h8M6 4h4v4H6zM14 10h4v4h-4zM9 16h4v4H9z',
  image:'M3 4h18v16H3zM3 17l5-5 3 3 5-6 5 6M8 7a1 1 0 1 0 0 2 1 1 0 1 0 0-2',
  magic:'m4 17 12-12 3 3L7 20zM12 9l3 3M5 3v6M2 6h6M18 14v6M15 17h6',
  sound:'M3 10v4M7 6v12M12 3v18M17 7v10M21 10v4',
  volume:'M3 9h4l5-5v16l-5-5H3zM16 8a6 6 0 0 1 0 8M19 5a10 10 0 0 1 0 14',
  muted:'M3 9h4l5-5v16l-5-5H3zM16 9l6 6M22 9l-6 6',
  layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  safe:'M3 4h18v16H3zM8 8h8v8H8z',expand:'M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6',
  shrink:'M10 4v6H4m10-6v6h6m0 4h-6v6m-4 0v-6H4',
  fit:'M3 4v16M21 4v16M9 8l-4 4 4 4M15 8l4 4-4 4M5 12h14',
  photo:'M3 7h5l2-3h4l2 3h5v13H3zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 1 0 0-7',
  camera:'M3 6h12v12H3zM15 10l6-4v12l-6-4',
  copy:'M8 8h13v13H8zM4 16H3V3h13v1',
  trash:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7',
  help:'M12 22a10 10 0 1 0 0-20 10 10 0 1 0 0 20M9 9a3 3 0 1 1 5 2.2c-1.6 1.1-2 1.3-2 2.8M12 17h.01',
  alert:'M12 3 2 21h20zM12 9v5m0 3v.2',
  file:'M5 3h9l5 5v13H5zM14 3v5h5M9 13h6M9 17h6',
  voice:'M9 5a3 3 0 1 1 6 0v6a3 3 0 1 1-6 0zM5 10v1a7 7 0 0 0 14 0v-1M12 18v4M8 22h8',
  film:'M3 4h18v16H3zM7 4v16M17 4v16M3 9h4m10 0h4M3 15h4m10 0h4',
  reset:'M3 4v6h6M3 10a9 9 0 1 1 2 8',
  brush:'M8 14 18 3a2.12 2.12 0 0 1 3 3L11 16M8 13c-5 0-2 5-6 7 5 1 9 0 9-4z',
  eraser:'m3 12 10-10 9 9-10 10H9l-6-6zM8 7l9 9M12 21h10',
  caption:'M2 5h20v14H2zM10 10a2.7 2.7 0 1 0 0 4M18 10a2.7 2.7 0 1 0 0 4',
};
const icon = key=>`<svg class="i" aria-hidden="true" viewBox="0 0 24 24"><path d="${glyphs[key]||glyphs.file}"/></svg>`;
for(const button of $$('[data-i]')){
  button.insertAdjacentHTML('afterbegin',icon(button.dataset.i));
  if(button.title && !button.textContent.trim())button.setAttribute('aria-label',button.title);
}
const button = (act,i,label,cls='secondary',extra='')=>`<button data-do="${act}" class="${cls}" ${extra}>${i?icon(i):''}${esc(label)}</button>`;
const ibtn = (act,i,title,extra='')=>button(act,i,'','smallIcon',`title="${esc(title)}" aria-label="${esc(title)}" ${extra}`);
const opts = (choices,val)=>Object.entries(choices).map(([v,t])=>`<option value="${esc(v)}" ${String(v)===String(val)?'selected':''}>${esc(t)}</option>`).join('');
const select = (path,title,choices,value,attrs='')=>`<label>${esc(title)}<select data-key="${path}" ${attrs}>${opts(choices,value)}</select></label>`;
const check = (path,label,val,disabled=false,cls='toggle')=>`<label class="${cls}"><input data-key="${path}" type="checkbox" ${val?'checked':''} ${disabled?'disabled':''}>${esc(label)}</label>`;
const field = (path,label,value,attrs='')=>`<label>${esc(label)}<input data-key="${path}" value="${esc(value)}" ${attrs}></label>`;
const area = (path,label,value,attrs='')=>`<label>${esc(label)}<textarea data-key="${path}" rows="2" maxlength="500" ${attrs}>${esc(value)}</textarea></label>`;
const num = (path,label,value,min,max,step='any')=>field(path,label,value,`type="number" required min="${Number(min)}" max="${Number(max)}" step="${step}"`);
const range = (path,label,value,min=0,max=2,step=.01,unit='%')=>`<label><span class="row">${esc(label)}<span class="spacer"></span><output class="readout">${readout(value,unit)}</output></span><input type="range" data-key="${path}" min="${min}" max="${max}" step="${step}" value="${Number(value)}" data-unit="${unit}"></label>`;
const readout = (v,unit)=>(unit==='%'?Math.round(v*100):Number(v).toLocaleString('pt-BR',{maximumFractionDigits:2}))+unit;
const effects={disco:'Disco de acreção',galaxia:'Galáxia',estrela:'Estrela',telescopio:'Foco em camadas',paisagem:'Paisagem',retrato:'Retrato',agua:'Água',nuvens:'Nuvens',livre:'Movimento livre',estatica:'Estática'};
const transitions={match_zoom:'Mergulho',dark_travel:'Viagem escura',glow_travel:'Viagem luminosa',dissolve:'Dissolver',corte:'Corte direto'};
const quality={rapida:'Rápida',alta:'Alta',maxima:'Máxima'};
const outputSizes={
 '540x960':'Vertical · 540 × 960','720x1280':'Vertical · 720 × 1280','1080x1920':'Vertical · 1080 × 1920','2160x3840':'Vertical · 2160 × 3840',
 '1280x720':'Horizontal · 1280 × 720','1920x1080':'Horizontal · 1920 × 1080','3840x2160':'Horizontal · 3840 × 2160','1080x1080':'Quadrado · 1080 × 1080'
};
const fpsOptions={24:'24 fps',25:'25 fps',30:'30 fps',50:'50 fps',60:'60 fps'};
const jobNames={render:'Exportar vídeo',cover:'Gerar capa',sheet:'Gerar folha de prévia',probe:'Medir movimento',export:'Empacotar projeto',auto:'Montagem assistida',transcribe:'Transcrever áudio',tts:'Criar narração'};
const freshCam=()=>[.5,.5,.5,.5,1,.83,0,0];
const newScene=image=>({imagem:image,legenda:'',legenda2:'',tipo:'livre',duracao:5,camera:freshCam(),intensidade:1,curva:'suave',foco:[.35,.75]});
const newTransition=()=>({tipo:'dissolve',duracao:.65});

let cfg,env={},held=false,revision=0,saved='',history=[],future=[],group='',job=null;
let selected=0,pos=0,starts=[],length=0,panel='scene',tab='media',side=0,pivot=0,layer=0;
let playing=false,playStart=0,playTick=0,lastFrame=-1,lastRequest=0;
let activeStill='',previewGeneration=0,previewing=false,queuedStill=null,timer=0,rawKey='';
let audioUrl='',audioLength=0,samples=null,waveKey='',drag=null,noticeTimer=0;
let script='',voice='',rate=0,auto={timing:true,reorder:false,effects:true,transcribe:false},wordOffset=0;
const audio=$('#soundtrack'),stage=$('#stage'),modal=$('#modal'),playButton=$('#play');
const scene=()=>cfg?.cenas[selected];
const total=()=>cfg.cenas.length;
const small=()=>matchMedia('(max-width:680px)').matches;
const activeScene=()=>Math.max(0,starts.findLastIndex(t=>t<=pos));
const snapshot=()=>({cfg:clone(cfg),selected,pos});
const isBusy=()=>!!job||held;
const current=()=>JSON.stringify(cfg);
const dirty=()=>saved!==current();
const canAct=()=>{if(isBusy()){notice('Aguarde a tarefa atual terminar.',true);return false;}return !!cfg;};
function notice(msg,error=false){
  const n=$('#toast');clearTimeout(noticeTimer);
  if(modal.open&&error){const b=$('#modalBody');let alert=b.querySelector('[role="alert"]');if(!alert){alert=document.createElement('div');alert.className='info error';alert.role='alert';b.prepend(alert);}alert.textContent=msg;b.scrollTop=0;return;}
  n.innerHTML=icon(error?'alert':'check')+'<span>'+esc(msg)+'</span>';n.className=error?'error':'';n.hidden=false;
  noticeTimer=setTimeout(()=>n.hidden=true,error?6500:3200);
}
const reportError = e=>{if(e?.name!=='AbortError')notice(String(e?.message||e||'Ocorreu um erro ao concluir a tarefa.'),true);};
async function api(route,body,file,signal){
 const r=await fetch('/api/'+route,{method:body!==undefined||file?'POST':'GET',headers:{'X-Travessia':'1',...(body!==undefined?{'Content-Type':'application/json'}:{})},body:file??(body!==undefined?JSON.stringify(body):undefined),cache:'no-store',signal});
 if(!r.ok){let reason;try{reason=(await r.json()).error;}catch{}throw new Error(reason||`A operação falhou (HTTP ${r.status}).`);}
 if(route==='preview')return r.blob();
 return r.json();
}
function block(on){
 held=on;
 for(const element of $$('main,header,.sequence,.compact')) element.inert=on;
 document.body.style.cursor=on?'progress':'';
}
function dialog(title,content,actions=''){
 pause();
 modal.classList.remove('painting');
 $('#modalTitle').textContent=title;$('#modalBody').innerHTML=content;
 $('#modalActions').innerHTML=actions||button('close','','Fechar');$('#toast').hidden=true;
 if(!modal.open)modal.showModal();
 $('#modalBody').scrollTop=0;
}
const close=()=>modal.close();
function status(state,label){$('#status').dataset.state=state;$('#status').textContent=label;}
function refreshStatus(){
 const changed=dirty();
 status(changed?'dirty':'saved',changed?'Alterações pendentes':'Salvo neste computador');
 document.title=`${changed?'• ':''}${cfg.nome||'Sem título'} · Travessia Studio`;
 $('[data-do="undo"]').disabled=history.length===0;
 $('[data-do="redo"]').disabled=future.length===0;
}
function normalize(){
 cfg.imagens??=[];cfg.cenas??=[];cfg.transicoes??=[];cfg.centros??={};cfg.palavras??=[];
 cfg.nome=String(cfg.nome||'Sem título');
 cfg.saida={largura:1080,altura:1920,fps:30,qualidade:'alta',threads:2,...cfg.saida};
 cfg.estilo={marca:'',aviso:'',titulo:'',subtitulo:'',cor:'#FFC977',legendas:true,estrelas:false,grao:true,luz:true,volume:1,normalizar:true,karaoke:false,...cfg.estilo};
 cfg.cenas=cfg.cenas.map(c=>({...newScene(c.imagem),...c}));
 for(const c of cfg.cenas){
   if(!Array.isArray(c.camera)||c.camera.length!==8)c.camera=freshCam();
   if(!Array.isArray(c.foco)||c.foco.length!==2)c.foco=[.35,.75];
 }
 cfg.transicoes=cfg.cenas.slice(1).map((c,i)=>{
    const tr={...newTransition(),...cfg.transicoes[i]};tr.duracao=Math.min(tr.duracao,Number((.9*cfg.cenas[i].duracao).toFixed(5)));return tr;
 });
 selected=limit(selected,0,Math.max(0,total()-1));
}
function resetProject(config,stored){
 pause();cfg=clone(config);pos=0;selected=0;side=0;pivot=0;normalize();history=[];future=[];group='';revision++;
 saved=stored?current():'';wordOffset=0;script='';tab='media';panel='scene';$('#zoom').value='1';
 $('#title').value=cfg.nome;showSection('viewer');showAll();
}
function remember(token=''){
 if(token&&token===group)return;
 history.push(snapshot());if(history.length>50)history.shift();
 future=[];group=token;
}
function restore(back){
 if(!canAct())return;
 const from=back?history:future,to=back?future:history;if(!from.length)return;
 pause();to.push(snapshot());({cfg,selected,pos}=from.pop());group='';revision++;pivot=0;
 $('#title').value=cfg.nome;showAll();
}
function computeTimes(){
 length=0;starts=cfg.cenas.map(c=>{const t=length;length+=Number(c.duracao);return t;});pos=limit(pos,0,length);
}
function revise(fn,center=true){
 if(!canAct())return;
 pause();remember();fn();normalize();revision++;computeTimes();if(center)pos=starts[selected]||0;
 pivot=0;layer=0;showAll();
}
function showSection(which){
 if(which==='viewer'&&!small())which=tab==='media'&&panel!=='scene'?'inspector':'library';
 $('main').dataset.view=which;
 for(const b of $$('[data-section]'))b.classList.toggle('active',b.dataset.section===which);
}
function highlightTabs(){
 for(const b of $$('[data-library],[data-panel]')){
  const active=b.dataset.library?b.dataset.library===tab:b.dataset.panel===panel;
  b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active));
 }
}
function showAll(){
 computeTimes();refreshStatus();refreshMedia();renderLibrary();renderInspector();highlightTabs();layout();queuePreview(0);
}
function markRanges(root){
 for(const x of root.querySelectorAll('input[type=range]'))markRange(x);
}
function markRange(x){
 const val=(+x.value-+x.min)/Math.max(.000001,+x.max-+x.min);
 x.style.setProperty('--pct',`${limit(val,0,1)*100}%`);
 if(x.dataset.unit!==undefined)x.parentElement.querySelector('output').textContent=readout(x.value,x.dataset.unit);
}
function numberMap(entries){return Object.fromEntries(entries.map(([id,value])=>[String(id),value]));}
function imageChoices(){return numberMap(cfg.imagens.map((p,i)=>[i,`${pad(i+1)} · ${stem(p)}`]));}

function renderLibrary(keep=false){
 const pane=$('#libraryPane'),top=keep?pane.scrollTop:0;
 if(tab==='media'){
  pane.innerHTML=`<div class="group">
  ${button('addImages','plus','Importar imagens','picker wide')}
  <div class="row"><h3>Imagens do projeto</h3><span class="spacer"></span><span class="chip">${cfg.imagens.length}</span></div>
  ${cfg.imagens.length?`<div class="mediaGrid">${cfg.imagens.map((p,i)=>`<article class="mediaCard">
    <button draggable="true" class="mediaThumb ${scene()?.imagem===i?'current':''}" data-do="use" data-index="${i}" title="${esc('Usar '+filename(p)+' na cena selecionada')}">
      <img src="${esc(asset(p))}" loading="lazy" alt="${esc(stem(p))}">
      <span class="mediaNumber">${pad(i+1)}</span>
    </button>
    ${button('append','plus','','append',`data-index="${i}" aria-label="Adicionar ${esc(stem(p))} ao fim" title="Adicionar à sequência"`)}
    <div class="ell mediaName" title="${esc(filename(p))}">${esc(stem(p))}</div>
  </article>`).join('')}</div>
  <p class="hint">Clique na imagem para trocar a mídia da cena atual. Use + para criar uma cena no fim ou arraste a miniatura até a sequência.</p>`:
  `<div class="slate">${icon('image')}<h3>Biblioteca vazia</h3><p>Importe arquivos JPG, PNG ou WebP para criar uma cena por imagem.</p></div>`}
  </div>
  <div class="group">
    <div class="row"><strong>Narração</strong><span class="spacer"></span>${ibtn('sound','settings','Ajustes de áudio')}</div>
    ${cfg.audio?`<div class="cardLine">${icon('sound')}<div><div class="ell">${esc(filename(cfg.audio))}</div><small class="audioDuration">${audioLength?clock(audioLength,true):'Lendo duração…'}</small></div>${ibtn('sound','right','Abrir áudio')}</div>`:
    button('audioUpload','sound','Importar áudio','secondary wide sm')}
  </div>`;
 }else if(tab==='sound'){
  pane.innerHTML=`<div class="group">
    <h3>Faixa de áudio</h3>
    ${cfg.audio?`<div class="cardLine">${icon('sound')}<div><div class="ell" title="${esc(filename(cfg.audio))}">${esc(filename(cfg.audio))}</div>
    <small class="audioDuration">${audioLength?clock(audioLength,true):'Lendo duração…'}</small></div>
    ${ibtn('removeAudio','trash','Remover áudio')}</div>
    <label class="row"><span class="srOnly">Posição na faixa de áudio</span><input type="range" min="0" max="${audioLength||1}" step="0.01" id="audioScrub" value="${audio.currentTime||0}" ${audioLength?'':'disabled'}><span class="counter" id="audioNow">${clock(audio.currentTime||0)}</span></label>
    <div class="row">${button('listen',audio.paused?'play':'pause',audio.paused?'Ouvir':'Pausar','secondary sm wide')}${button('audioUpload','reset','Trocar','secondary sm wide')}</div>
    ${range('estilo.volume','Volume na exportação',cfg.estilo.volume)}
    ${check('estilo.normalizar','Normalizar volume',cfg.estilo.normalizar)}
    ${button('align','fit','Ajustar cenas à faixa','secondary sm wide',audioLength&&total()?'':'disabled')}
    <div class="hint" id="durationHint"></div>`:button('audioUpload','sound','Importar áudio','picker wide')}
  </div>
  <div class="group">
    <div class="row"><h3>Criar narração</h3><span class="spacer"></span><span class="chip">Voz local</span></div>
    <label>Texto da narração<textarea id="script" rows="4" placeholder="Escreva o que será narrado…" maxlength="15000">${esc(script)}</textarea></label>
    <label>Voz local<select id="voice">${opts({'':'Automática',...Object.fromEntries((env.voices||[]).map(v=>[v,v]))},voice)}</select></label>
    ${range('ui.rate','Velocidade da fala',rate,-5,5,1,'')}
    ${button('tts','voice','Gerar voz','secondary wide')}
    <p class="hint">O áudio criado substitui a faixa atual. Você pode desfazer a troca.</p>
  </div>
  <div class="group">
    <h3>Legendas sincronizadas</h3>
    ${button('transcribe','caption','Transcrever áudio','secondary wide sm',env.models?.whisper&&cfg.audio?'':'disabled')}
    ${!env.models?.whisper?'<p class="hint">Para transcrever no PC, instale o módulo Whisper do pacote de IA. Também é possível importar um SRT.</p>':''}
    ${button('srt','file','Importar .srt','secondary wide sm')}
    ${cfg.palavras.length?button('words','caption','Editar tempos e palavras','secondary wide sm'):''}
  </div>`;
  durationHint();
 }else{
  const m=env.models||{};
  const models={depth:'Profundidade',recorte:'Recorte de objetos',lama:'Reconstrução do fundo',clip:'Relação imagem e texto',whisper:'Transcrição da voz'};
  pane.innerHTML=`<div class="group">
    <div class="row">${icon('magic')}<h3>Montagem assistida</h3></div>
    <p class="note">Escolha o que o Travessia pode alterar. Revise a montagem na sequência ou desfaça tudo com Ctrl+Z.</p>
    ${check('auto.effects','Escolher efeitos',auto.effects)}
    ${check('auto.reorder','Reordenar imagens',auto.reorder)}
    ${check('auto.timing','Ajustar durações',auto.timing)}
    ${check('auto.transcribe','Transcrever e sincronizar',m.whisper&&cfg.audio&&auto.transcribe,!m.whisper||!cfg.audio)}
    ${button('auto','magic','Montar sequência','primary wide',total()?'':'disabled')}
    <p class="hint">${m.clip?'O módulo CLIP está disponível para comparar imagens e textos.':'Sem CLIP, a montagem usa regras locais. Nomes de arquivos descritivos e legendas ajudam na seleção.'}</p>
  </div>
  <div class="group">
    <h3>Recursos locais</h3>
    <div class="modelList">${Object.entries(models).map(([k,n])=>`<div class="row">${esc(n)}<span class="spacer"></span><span class="chip ${m[k]?'good':''}">${m[k]?'Instalado':'Opcional'}</span></div>`).join('')}</div>
    <p class="hint">Depois de instalar modelos opcionais, reabra o editor. As imagens e o áudio são processados neste computador.</p>
  </div>
  <div class="group">
    <h3>Revisão</h3>
    ${button('sheet','grid','Gerar folha de prévia','secondary wide',total()?'':'disabled')}
    ${button('probe','film','Medir movimento','secondary wide',total()?'':'disabled')}
  </div>`;
 }
 markRanges(pane);pane.scrollTop=top;
}
function durationHint(){
 for(const x of $$('.audioDuration'))x.textContent=audioLength?clock(audioLength,true):'Duração indisponível';
 const slider=$('#audioScrub');if(slider){slider.max=String(audioLength||1);slider.disabled=!audioLength;}
 const b=$('[data-do=align]');if(b)b.disabled=!audioLength||!total();
 const h=$('#durationHint');if(!h)return;
 const diff=length-audioLength;
 h.textContent=!audioLength?'A prévia depende dos formatos aceitos pelo navegador.':Math.abs(diff)<.1?'As durações do áudio e da sequência coincidem.':`A sequência é ${secs(Math.abs(diff))} mais ${diff>0?'longa':'curta'} que a faixa de áudio.`;
}
function outputControls(){
 const out=cfg.saida,res=`${out.largura}x${out.altura}`;
 const sizes=Object.hasOwn(outputSizes,res)?outputSizes:{[res]:`${out.largura} × ${out.altura}`, ...outputSizes};
 return `${select('size','Formato e resolução',sizes,res)}
 <div class="cols">
  ${select('saida.fps','Quadros por segundo',{...fpsOptions,[out.fps]:`${out.fps} fps`},out.fps)}
  ${select('saida.qualidade','Qualidade',quality,out.qualidade)}
 </div>`;
}
function projectPanel(){
 const st=cfg.estilo;
 return `<div class="group">
   <div class="row"><h3>Vídeo</h3><span class="spacer"></span><span class="chip">MP4</span></div>
   ${outputControls()}
   ${num('saida.threads','Limite de tarefas paralelas',cfg.saida.threads,1,Math.max(5,cfg.saida.threads),1)}
   <p class="hint">O motor limita o paralelismo conforme a resolução e os núcleos disponíveis.</p>
   ${check('saida.interpolacao','Interpolação de movimento',cfg.saida.interpolacao!==false)}
   <p class="hint">A interpolação entra em ação na qualidade máxima a 60 fps.</p>
 </div>
 <div class="group">
   <h3>Identidade visual</h3>
   ${field('estilo.titulo','Título de abertura',st.titulo,'maxlength="150"')}
   ${field('estilo.subtitulo','Subtítulo',st.subtitulo,'maxlength="150"')}
   ${field('estilo.marca','Marca',st.marca,'maxlength="150"')}
   ${field('estilo.aviso','Aviso',st.aviso,'maxlength="150"')}
   ${field('estilo.cor','Cor de destaque',st.cor,'type="color"')}
 </div>
 <div class="group">
    <h3>Acabamento</h3>
    ${check('estilo.legendas','Legendas',st.legendas)}
    ${check('estilo.karaoke','Destaque por palavra',st.karaoke, !cfg.palavras.length)}
    ${cfg.palavras.length?button('words','caption',`Editar palavras (${cfg.palavras.length})`,'secondary sm wide'):button('sound','caption','Sincronizar com o áudio','secondary sm wide')}
    ${check('estilo.luz','Iluminação',st.luz)}
    ${check('estilo.vinheta','Escurecer bordas',st.vinheta??st.luz)}
    ${check('estilo.estrelas','Campo de estrelas',st.estrelas)}
    ${check('estilo.grao','Grão de filme',st.grao)}
 </div>
 <div class="group">
    ${button('sheet','grid','Gerar folha de prévia','secondary sm wide',total()?'':'disabled')}
    ${button('probe','film','Medir movimento','secondary sm wide',total()?'':'disabled')}
    ${button('help','help','Ajuda e atalhos','secondary sm wide')}
 </div>`;
}
function layerList(c){
 if(c.mascara)return [{...c.objetos?.[0],mascara:c.mascara}];
 return (c.objetos||[]).filter(o=>o.mascara).map(o=>({...o}));
}
function setLayers(c,list){
 delete c.mascara;delete c.objetos;
 if(list.length===1&&Object.keys(list[0]).length===1)c.mascara=list[0].mascara;
 else if(list.length)c.objetos=list;
}
function layerPanel(c){
 const list=layerList(c);
 layer=limit(layer,0,Math.max(0,list.length-1));
 const obj=list[layer];
 return `<div class="group">
   <div class="row"><h3>Recorte de objetos</h3><span class="spacer"></span><span class="chip">${list.length} / 6</span></div>
   <p class="hint">Use uma máscara PNG por objeto. A área branca destaca o objeto e a preta preserva o fundo. Mantenha as proporções da imagem.</p>
   ${obj?`<div class="cardLine">
    <img src="${esc(asset(obj.mascara))}" alt="Máscara">
    ${select('ui.layer','Objeto ativo',numberMap(list.map((item,i)=>[i,`${i+1} · ${filename(item.mascara)}`])),layer)}
    ${ibtn('unmask','trash','Retirar objeto')}</div>
    ${range('obj.velocidade','Velocidade relativa',obj.velocidade??1+layer*.22,0,3,.01,'×')}
    ${range('obj.dx','Deslocamento horizontal',obj.dx??0,-.5,.5,.01)}
    ${range('obj.dy','Deslocamento vertical',obj.dy??0,-.5,.5,.01)}`:''}
   <div class="row">
    ${button('paint','brush','Pintar recorte','secondary sm wide',list.length<6?'':'disabled')}
    ${button('mask','layers','Usar PNG','secondary sm wide',list.length<6?'':'disabled')}
   </div>
   ${check('c.camadas','Separar planos',c.camadas??(!!list.length||['livre','retrato','telescopio','paisagem'].includes(c.tipo)),c.tipo==='estatica')}
   ${check('c.obturador','Desfoque de movimento',c.obturador!==false)}
   <p class="hint">Em cenas estáticas não há deslocamento. Para ver o desfoque, use qualidade alta ou máxima.</p>
 </div>`;
}
function scenePanel(c){
 const tr=cfg.transicoes[selected];
 return `<div class="group">
   <div class="row"><h3>Cena ${pad(selected+1)}</h3><span class="chip" id="sceneTime">${clock(starts[selected],true)}</span><span class="spacer"></span>${ibtn('duplicate','copy','Duplicar cena')}${ibtn('delete','trash','Excluir cena')}</div>
   <div class="cardLine"><img src="${esc(asset(cfg.imagens[c.imagem]))}" alt="">${select('c.imagem','Imagem',imageChoices(),c.imagem)}</div>
   <div class="cols">
     ${num('c.duracao','Duração (s)',c.duracao,.25,3600)}
     ${select('c.tipo','Animação',effects,c.tipo)}
   </div>
   ${range('c.intensidade','Intensidade',c.intensidade)}
   ${check('c.anel','Anel de luz em expansão',!!c.anel)}
 </div>
 <div class="group">
   <div class="row"><h3>Legenda</h3><span class="spacer"></span>${ibtn('captions','caption','Configurar legendas')}</div>
   ${cfg.estilo.legendas?'':'<p class="info alert">Legendas desativadas em Geral.</p>'}
   ${cfg.estilo.karaoke&&cfg.palavras.length?`<p class="info">O destaque por palavra está ativo. Ajuste os tempos em Áudio.</p>`:''}
   ${area('c.legenda','Texto principal',c.legenda,'placeholder="Texto sobre a cena…"')}
   ${area('c.legenda2','Segunda metade (opcional)',c.legenda2,'placeholder="Manter o texto principal"')}
 </div>
 <details><summary>Título da cena</summary>
   <div class="stack">
   ${field('c.titulo','Título',c.titulo,'maxlength="150" placeholder="Título opcional"')}
   ${field('c.subtitulo','Subtítulo',c.subtitulo,'maxlength="150" placeholder="Subtítulo opcional"')}
   <p class="hint">Na primeira cena, cada campo vazio herda o texto de abertura definido em Geral.</p>
   </div>
 </details>
 ${tr?`<div class="group">
    <h3>Transição para a cena ${pad(selected+2)}</h3>
    <div class="cols">${select('tr.tipo','Efeito',transitions,tr.tipo)}
    ${tr.tipo==='corte'?'<p class="hint">Troca imediata entre cenas.</p>':num('tr.duracao','Duração (s)',tr.duracao,.05,Number((.9*c.duracao).toFixed(5)))}</div>
 </div>`:''}
 ${layerPanel(c)}`;
}
function centers(){
 const points=scene().centros?.length?scene().centros:cfg.centros[scene().imagem];
 return points?.length?points:[[.5,.5]];
}
function setCenters(points){
 if(scene().centros?.length)scene().centros=points;
 else cfg.centros[scene().imagem]=points;
}
function cameraPanel(c){
 const coords=centers(),rotate=['disco','galaxia'].includes(c.tipo);
 pivot=limit(pivot,0,coords.length-1);
 return `<div class="group">
   <div class="row"><h3>Movimento da câmera</h3><span class="spacer"></span>${ibtn('defaultCam','reset','Restaurar câmera')}</div>
   <div class="split"><button data-do="startCam" class="${side?'':'active'}">Início</button><button data-do="endCam" class="${side?'active':''}">Fim</button></div>
   <div class="pointMap" id="cropMap" title="Escolher centro da câmera">
    <img src="${esc(asset(cfg.imagens[c.imagem]))}" alt="Enquadramento"><div class="viewbox"></div>
   </div>
   <p class="hint">Clique na imagem para posicionar a câmera. Confira o recorte final no monitor.</p>
   ${range(`cam.${side}`,'Horizontal',c.camera[side],0,1,.001)}
   ${range(`cam.${side+2}`,'Vertical',c.camera[side+2],0,1,.001)}
   ${range(`cam.${side+4}`,'Área enquadrada',c.camera[side+4],.25,1,.01)}
   ${range(`cam.${side+6}`,'Inclinação',c.camera[side+6],-15,15,.1,'°')}
   ${range(`focus.${side}`,'Plano de foco',c.foco[side],0,1,.01)}
   ${select('c.curva','Ritmo',{suave:'Suave',linear:'Linear',cinema:'Cinematográfico'},c.curva)}
 </div>
 ${rotate?`<div class="group">
   <div class="row"><h3>Centro de rotação</h3><span class="spacer"></span>
   ${c.tipo==='galaxia'?ibtn('addPivot','plus','Adicionar outro centro')+ibtn('removePivot','minus','Remover centro',coords.length===1?'disabled':''):''}</div>
   ${c.tipo==='galaxia'?select('ui.pivot','Centro ativo',numberMap(coords.map((v,i)=>[i,`Centro ${i+1}`])),pivot):''}
   <div class="pointMap" id="pivotMap" title="Posicionar centro de rotação">
    <img src="${esc(asset(cfg.imagens[c.imagem]))}" alt="Centro da rotação">
    ${coords.map((p,i)=>`<span style="left:${100*Number(p[0])}%;top:${100*Number(p[1])}%" class="pin ${i===pivot?'chosen':''}">${i+1}</span>`).join('')}
   </div>
   <div class="cols">${num('point.0','X de 0 a 1',coords[pivot][0],0,1)}${num('point.1','Y de 0 a 1',coords[pivot][1],0,1)}</div>
   <p class="hint">Clique para mover o centro. ${c.centros?.length?'Esta cena tem centros próprios.':'Todas as cenas que usam esta imagem compartilham os centros.'}</p>
 </div>`:''}`;
}
function renderInspector(keep=false){
 const pane=$('#inspectorPane'),top=keep?pane.scrollTop:0,c=scene();
 pane.innerHTML=panel==='project'?projectPanel():!c?`<div class="slate">${icon('layers')}<h3>Nenhuma cena</h3><p>Escolha uma imagem para começar a editar.</p>${button('addImages','image','Escolher imagens')}</div>`:panel==='camera'?cameraPanel(c):scenePanel(c);
 if($('#cropMap img')){$('#cropMap img').onload=updateCrop;updateCrop();}
 markRanges(pane);pane.scrollTop=top;
}
function cameraBox(c,u,iw,ih){
 const cam=c.camera,aspect=cfg.saida.largura/cfg.saida.altura;
 const at=i=>cam[i]+(cam[i+1]-cam[i])*u;
 const z=Math.exp((1-u)*Math.log(cam[4])+u*Math.log(cam[5]));
 const angle=at(6),co=Math.abs(Math.cos(angle*Math.PI/180)),si=Math.abs(Math.sin(angle*Math.PI/180));
 const height=Math.min(iw/(co*aspect+si),ih/(si*aspect+co))*z,width=height*aspect;
 const dx=Math.min(iw,width*co+height*si)/2,dy=Math.min(ih,width*si+height*co)/2;
 return {cx:limit(at(0)*iw,dx,iw-dx),cy:limit(at(2)*ih,dy,ih-dy),width,height,angle};
}
function updateCrop(){
 const img=$('#cropMap img'),c=scene();
 if(!img?.naturalWidth||!c)return;
 const w=img.naturalWidth,h=img.naturalHeight,{cx,cy,width,height,angle}=cameraBox(c,side,w,h);
 Object.assign($('.viewbox').style,{left:(cx-width/2)/w*100+'%',top:(cy-height/2)/h*100+'%',width:width/w*100+'%',height:height/h*100+'%',transform:'rotate('+angle+'deg)'});
}

// A única requisição de quadro em voo protege a CPU. Na reprodução, o relógio
// continua com o áudio e quadros vencidos são pulados em vez de enfileirados.
const frame=$('#frame'),still=$('#still'),draft=$('#draft'),stageLabel=$('#stageStatus');
let lastReady=0,previewMessage='',canvasImage=null;
function feedback(text){stageLabel.textContent=text;stageLabel.hidden=!text;}
function sizeFrame(){
 if(!cfg)return;
 const ratio=cfg.saida.largura/cfg.saida.altura;
 const width=Math.min(stage.clientWidth-18,(stage.clientHeight-4)*ratio);
 if(width>0){frame.style.width=Math.floor(width)+'px';frame.style.height=Math.floor(width/ratio)+'px';}
}
function drawDraft(){
 if(!scene())return;
 const c=cfg.cenas[activeScene()],key=cfg.imagens[c.imagem];
 if(rawKey!==key||!canvasImage){
   rawKey=key;canvasImage=new Image();
   canvasImage.onload=()=>{if(rawKey===key&&(!draft.hidden||still.hidden))drawDraft();};
   canvasImage.src=asset(key);
 }
 draft.hidden=false;still.hidden=true;
 const im=canvasImage,w=cfg.saida.largura,h=cfg.saida.altura;
 const scale=Math.min(640/Math.max(w,h),1);
 draft.width=Math.max(1,Math.round(w*scale));draft.height=Math.max(1,Math.round(h*scale));
 const ctx=draft.getContext('2d');
 if(!im.naturalWidth)return;
 const l=limit((pos-starts[activeScene()])/c.duracao,0,1);
 const u=c.tipo==='estatica'?0:c.curva==='linear'?l:c.curva==='cinema'?l*l*l*(10+l*(6*l-15)):l*l*(3-2*l);
 const {cx,cy,width,height,angle}=cameraBox(c,u,im.naturalWidth,im.naturalHeight);
 ctx.translate(draft.width/2,draft.height/2);
 ctx.scale(draft.width/width,draft.height/height);
 ctx.rotate(-angle*Math.PI/180);
 ctx.drawImage(im,-cx,-cy);
}
function queuePreview(delay=125){
 clearTimeout(timer);const id=++previewGeneration;queuedStill=null;
 frame.hidden=!total();$('#stageEmpty').hidden=!!total();
 if(!total()){feedback('');return;}
 if(!playing){
   drawDraft();feedback('Calculando efeitos…');
   timer=setTimeout(()=>{if(previewGeneration===id)askFrame();},delay);
 }
}
function askFrame(){
 if(!cfg||!total())return;
 queuedStill={id:previewGeneration,t:pos,revision,index:activeScene(),play:playing};
 if(!previewing)nextFrame();
}
async function nextFrame(){
 if(!queuedStill)return;
 const req=queuedStill;queuedStill=null;previewing=true;
 const isCurrent=()=>req.id===previewGeneration&&req.revision===revision&&req.play===playing;
 let url='';
 try{
   const width=req.play?270:limit(Math.round(frame.clientWidth*devicePixelRatio/2)*2,360,900);
   const cameraOnly=!req.play&&panel==='camera'&&req.index===selected&&!!cfg.transicoes[selected];
   const config=cameraOnly?{...cfg,transicoes:cfg.transicoes.map((tr,i)=>i===selected?{tipo:'corte',duracao:0}:tr)}:cfg;
   const blob=await api('preview',{config,t:req.t,width});
   if(!isCurrent())return;
   const image=new Image();url=URL.createObjectURL(blob);image.src=url;await image.decode();
   if(!isCurrent()||req.play&&req.index!==activeScene())return;
   still.src=url;still.hidden=false;draft.hidden=true;
   if(activeStill)URL.revokeObjectURL(activeStill);
   activeStill=url;url='';lastReady=performance.now();previewMessage='';
   feedback(playing?'Prévia rápida':cameraOnly?'Câmera · sem transição':'');
 }catch(e){
   if(isCurrent()){previewMessage=e.message;drawDraft();feedback('Sem efeitos · '+e.message);}
 }finally{
   if(url)URL.revokeObjectURL(url);
   previewing=false;
   if(queuedStill)nextFrame();
 }
}
function refreshMedia(){
 const key=cfg.audio||'';
 audio.volume=limit(cfg.estilo.volume,0,1);
 if(key===audioUrl)return;
 audioUrl=key;audio.pause();audioLength=0;samples=null;waveKey='';
 if(key){audio.src=asset(key);audio.load();readWave(key);}
 else{audio.removeAttribute('src');audio.load();}
}
audio.addEventListener('loadedmetadata',()=>{
 if(!Number.isFinite(audio.duration))return;
 audioLength=audio.duration;durationHint();drawWave();renderTransport();
});
audio.addEventListener('error',()=>{
 if(!audioUrl)return;durationHint();
 notice('O navegador não conseguiu reproduzir a faixa. Confira o formato e o arquivo de áudio.',true);
});
let audioContext;
async function readWave(key){
 try{
   const response=await fetch(asset(key),{cache:'force-cache'});
   if(!response.ok||+response.headers.get('Content-Length')>28*1024*1024||audioUrl!==key){response.body?.cancel();return;}
   const bytes=await response.arrayBuffer();if(audioUrl!==key||bytes.byteLength>28*1024*1024)return;
   audioContext??=new OfflineAudioContext(1,1,16000);
   const pcm=await audioContext.decodeAudioData(bytes);
   if(audioUrl!==key)return;
   const values=pcm.getChannelData(0),n=Math.min(12000,values.length),peaks=new Float32Array(n);
   for(let j=0;j<n;j++){
    let high=0;const end=Math.floor((j+1)*values.length/n);
    for(let k=Math.floor(j*values.length/n);k<end;k++)high=Math.max(high,Math.abs(values[k]));
    peaks[j]=high;
   }
   samples=peaks;audioLength=pcm.duration;waveKey=key;durationHint();drawWave();
 }catch{ /* Alguns formatos reproduzíveis pelo FFmpeg não têm decodificador no navegador. */ }
}
function drawWave(){
 const canvas=$('#waveform'),btn=$('#wave');
 btn.classList.toggle('empty',!cfg.audio);
 $('#wave span').innerHTML=icon(cfg.audio?'sound':'plus')+(cfg.audio?esc(filename(cfg.audio)):'Adicionar áudio');
 canvas.width=Math.min(8192,Math.max(1,btn.clientWidth));canvas.height=Math.max(1,btn.clientHeight);
 if(!cfg.audio||!samples||waveKey!==cfg.audio||!audioLength||!length)return;
 const ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
 ctx.fillStyle='#53cbb4';
 for(let x=0;x<w;x+=3){
    const t=timeAt(x/w);
    if(t>=audioLength)break;
    let peak=0;
    const a=Math.floor(t/audioLength*samples.length);
    const b=Math.min(samples.length,Math.max(a+1,Math.floor(timeAt((x+3)/w)/audioLength*samples.length)));
    for(let k=a;k<b;k++)peak=Math.max(peak,samples[k]);
    const size=Math.max(1,Math.pow(peak,.78)*(h-5));ctx.fillRect(x,(h-size)/2,1.7,size);
 }
}
let offsets=[],trackWidth=1;
const scroller=$('.trackScroll');
function fractionAt(time){
 if(!length)return 0;
 const i=Math.max(0,starts.findLastIndex(s=>s<=time)),c=cfg.cenas[i];
 return (offsets[i]+limit((time-starts[i])/c.duracao,0,1)*(offsets[i+1]-offsets[i]))/trackWidth;
}
function timeAt(fraction){
 if(!length)return 0;
 const x=limit(fraction,0,1)*trackWidth,i=limit(offsets.findLastIndex(t=>t<=x),0,total()-1);
 return starts[i]+(x-offsets[i])/(offsets[i+1]-offsets[i])*cfg.cenas[i].duracao;
}
function tracks(){
 const count=total(),zoom=+$('#zoom').value,available=Math.max(1,scroller.clientWidth-1);
 trackWidth=Math.round(Math.max(available,count*82)*zoom);
 const unit=length?(trackWidth-count*82)/length:0;
 offsets=[0];let html='',ruler='';
 for(const [i,c] of cfg.cenas.entries()){
   const width=82+c.duracao*unit,start=offsets[i];
   offsets.push(start+width);
   const name=effects[c.tipo]||c.tipo;
   const attr=esc(`${pad(i+1)} · ${name} · ${secs(c.duracao)}`);
   html+=`<button class="clip ${i===selected?'selected':''}" data-do="clip" data-index="${i}" style="width:${width}px" aria-label="${attr}" aria-pressed="${i===selected}" title="${attr}" draggable="true">
    <strong>${pad(i+1)}</strong><span class="dur">${esc(secs(c.duracao))}</span><span class="kind ell">${esc(name)}</span></button>`;
   const ticks=Math.max(1,Math.floor(width/85));
   for(let j=0;j<ticks;j++){
     ruler+=`<span style="left:${start+width*j/ticks}px">${clock(starts[i]+c.duracao*j/ticks,c.duracao<3)}</span>`;
     for(let d=1;d<5;d++)ruler+=`<i style="left:${start+width*(j+d/5)/ticks}px"></i>`;
   }
 }
 $('#tracks').style.width=`${trackWidth}px`;
 $('#clips').innerHTML=html||button('addImages','plus','Criar primeira cena','wide picker');
 for(const [i,clip] of $$('.clip').entries()){
   clip.style.setProperty('--photo',`url("${asset(cfg.imagens[cfg.cenas[i].imagem])}")`);
 }
 $('#ruler').innerHTML=ruler;
 $('#count').textContent=(count===1?'1 cena':`${count} cenas`)+` · ${clock(length,true)}`;
 $('#cursor').hidden=!count;$('#scrub').max=String(length||1);
 markRange($('#zoom'));drawWave();renderTransport();
}
function layout(){
 if(!cfg)return;
 const out=cfg.saida;
 $('#format').textContent=`${out.largura} × ${out.altura} · ${out.fps} fps`;
 tracks();sizeFrame();
}
function renderTransport(follow=false){
 $('#now').textContent=clock(pos,true);$('#total').textContent=' / '+clock(length);
 $('#scrub').value=String(pos);$('#scrub').setAttribute('aria-valuetext',clock(pos,true));markRange($('#scrub'));
 const x=fractionAt(pos)*trackWidth;
 $('#cursor').style.left=limit(x,1,Math.max(1,trackWidth-2))+'px';
 if(follow&&(x>scroller.scrollLeft+scroller.clientWidth-8||x<scroller.scrollLeft+2))scroller.scrollLeft=Math.max(0,x-scroller.clientWidth*.25);
 for(const act of ['prev','next','left','right','play','duplicate','delete','cover']){
  const b=$(`.controls [data-do="${act}"], .sequence [data-do="${act}"], .viewer .bar [data-do="${act}"]`);
  if(b)b.disabled=!total()||act==='left'&&selected===0||act==='right'&&selected===total()-1;
 }
 $('#mute').disabled=!cfg.audio;
 const listen=$('[data-do=listen]');if(listen)listen.innerHTML=icon(audio.paused?'play':'pause')+(audio.paused?'Ouvir':'Pausar');
}
function highlightScene(){
 for(const b of $$('.clip')){
   const chosen=Number(b.dataset.index)===selected;
   b.classList.toggle('selected',chosen);b.setAttribute('aria-pressed',String(chosen));
 }
 for(const b of $$('.mediaThumb'))b.classList.toggle('current',Number(b.dataset.index)===scene()?.imagem);
}
function seek(time,follow=true){
 pause(false);const old=selected;
 pos=limit(time,0,length);selected=activeScene();group='';
 if(old!==selected){pivot=0;layer=0;side=0;highlightScene();renderInspector(true);}
 renderTransport(follow);queuePreview(45);
}
function chooseScene(index){
 if(!total())return;
 const i=limit(index,0,total()-1);
 seek(starts[i]);if(panel==='project'){panel='scene';renderInspector();highlightTabs();}
}
function pause(render=true){
 const wasPlaying=playing;
 playing=false;audio.pause();cancelAnimationFrame(playTick);
 playButton.innerHTML=icon('play');playButton.title='Reproduzir (Espaço)';playButton.setAttribute('aria-label',playButton.title);
 if(cfg)renderTransport();
 if(wasPlaying&&render)queuePreview(0);
}
function play(){
 if(!total())return;
 if(playing){pause();return;}
 if(pos>=length-.001)seek(0);
 clearTimeout(timer);previewGeneration++;queuedStill=null;playing=true;
 if(cfg.audio&&(!audioLength||pos<audioLength)){
  try{audio.currentTime=pos;audio.play().catch(()=>{if(playing)notice('Prévia sem áudio. Confira a faixa importada.',true);});}catch{}
 }
 playStart=performance.now()-pos*1000;lastRequest=-1000;lastReady=0;lastFrame=-1;
 playButton.innerHTML=icon('pause');playButton.title='Pausar (Espaço)';playButton.setAttribute('aria-label',playButton.title);
 playTick=requestAnimationFrame(advance);
}
function advance(now){
 if(!playing)return;
 pos=limit((now-playStart)/1000,0,length);
 if(!audio.paused&&audio.readyState>=2&&Math.abs(pos-audio.currentTime)>.095){
    pos=limit(audio.currentTime,0,length);playStart=now-pos*1000;
 }
 if(pos>=length){pause();return;}
 const idx=activeScene();
 if(idx!==selected){selected=idx;pivot=0;side=0;layer=0;lastReady=-1000;lastFrame=-1000;highlightScene();renderInspector(true);}
 if(now-lastRequest>72){askFrame();lastRequest=now;}
 if(now-lastReady>620&&now-lastFrame>60){drawDraft();feedback(previewMessage||'Montagem · sem efeitos');lastFrame=now;}
 renderTransport(true);playTick=requestAnimationFrame(advance);
}

// Projeto e arquivos
function menuItem(act,key,title,line){
 return `<button class="menuItem" data-do="${act}">${icon(key)}<div><strong>${esc(title)}</strong><p>${esc(line)}</p></div></button>`;
}
function menu(){
 dialog('Projeto',
   menuItem('new','plus','Novo projeto','Começar com uma sequência vazia.')+
   menuItem('open','folder','Abrir projeto ZIP','Importar um pacote do Travessia no Windows ou Android.')+
   menuItem('save','save','Salvar neste computador','Manter as alterações para a próxima abertura.')+
   menuItem('exportZip','download','Exportar projeto ZIP','Levar cenas, imagens e áudio para outro dispositivo.')+
   menuItem('demo','film','Abrir demonstração','Recarregar a montagem original de astronomia.')+
   menuItem('help','help','Ajuda e atalhos','Entender os controles e os recursos locais.'));
}
function help(){
 dialog('Travessia Studio',`
  <div class="group"><h3>Edite na sequência</h3>
    <p>Importe imagens para montar cenas. Arraste as cenas para reordenar ou use as setas sobre a sequência. Clique na régua para escolher o instante e arraste o controle abaixo do monitor para conferir os quadros.</p>
    <p>O monitor prioriza o tempo da narração. Durante a reprodução, efeitos complexos podem aparecer com menos quadros ou dar lugar ao recorte da imagem. Pause para calcular a prévia do instante escolhido.</p>
  </div>
  <div class="group"><h3>Som e legendas</h3>
    <p>Importe áudio ou gere voz local em Áudio. Para legendar por palavra, importe um SRT ou use a transcrição com o módulo Whisper. Desative o destaque em Geral para voltar aos textos das cenas.</p>
  </div>
  <div class="group"><h3>Objetos em camadas</h3>
    <p>Em Cena, escolha Pintar recorte e preencha o objeto inteiro. Use uma máscara por objeto, até seis por cena. Selecione o objeto e ajuste velocidade e deslocamento para controlar o movimento de cada plano.</p>
    <p>Em Câmera, alterne entre Início e Fim. Pause para conferir o enquadramento sem a transição. Volte à aba Cena para ver a passagem ao próximo trecho.</p>
  </div>
  <div class="group"><h3>Use o assistente</h3>
    <p>Escolha as etapas, monte a sequência e confira a ordem das imagens e as legendas. As escolhas automáticas podem ser revistas cena a cena. O painel Assistente mostra quais modelos opcionais estão instalados.</p>
  </div>
  <div class="group"><h3>Continue no Android ou no computador</h3>
    <p>Salvar mantém o projeto de trabalho local. Use Projeto → Exportar projeto ZIP para guardar uma versão ou transferi-la com todas as mídias. No outro aparelho, escolha a opção de abrir ZIP. Confira o resultado, pois os efeitos podem variar entre os dispositivos.</p>
    <p>Os arquivos gerados ficam no computador. Para salvar uma cópia em outro local, use o botão de download após a conclusão.</p>
    <div class="info">${esc(env.folder)}</div>
  </div>
  <div class="group"><h3>Atalhos</h3>
  ${[['Espaço','Reproduzir ou pausar'],['←  →','Voltar ou avançar um quadro'],['Shift + ←  →','Cena anterior ou seguinte'],['F','Ampliar monitor'],['M','Silenciar prévia'],['Ctrl + D','Duplicar cena'],['Delete','Remover cena'],['Ctrl + Z / Y','Desfazer ou refazer'],['Ctrl + S','Salvar projeto'],['Ctrl + O','Abrir ZIP']].map(([k,v])=>`<div class="row"><span>${v}</span><span class="spacer"></span><kbd>${k}</kbd></div>`).join('')}
  </div>`);
}
function exportDialog(){
 if(!total())throw new Error('Adicione uma cena para exportar.');
 dialog('Exportar vídeo',`
   <div class="group">
    <div class="row"><strong class="ell">${esc(cfg.nome)}</strong><span class="spacer"></span><span class="chip">${clock(length,true)}</span></div>
    ${outputControls()}
    <div class="info" id="outputInfo"></div>
    <p class="hint">A exportação é processada neste computador. Mantenha o Travessia aberto até o fim.</p>
   </div>`,
  button('close','','Voltar','flat')+button('render','export','Iniciar exportação','primary'));
 updateSummary();
}
function updateSummary(){
 const summary=$('#outputInfo'),s=cfg.saida;if(!summary)return;
 summary.textContent=`MP4 · H.264${cfg.audio?' + AAC':' · sem áudio'} · ${Math.round(length*s.fps).toLocaleString('pt-BR')} quadros`+
 ((s.largura*s.altura>2100000||s.fps>30)?'\nA resolução ou a taxa de quadros selecionada exige mais tempo de processamento.':'');
}
function replaceProject(action){
 if(!canAct())return;
 if(!dirty())return switchProject(action);
 dialog('Salvar as alterações antes de continuar?',`<p>Use Salvar para guardar o projeto de trabalho. Para manter uma versão separada antes de editar outro projeto, exporte o ZIP.</p>`,
 button('close','','Voltar','flat')+button('switch','','Descartar','secondary',`data-value="${action}"`)+button('saveFirst','','Salvar','primary',`data-value="${action}"`));
}
async function switchProject(action){
 close();pause();
 if(action==='open'){$('#projectFile').click();return;}
 block(true);status('loading','Carregando projeto…');
 try{
   const result=await api(action,{});
   resetProject(result.config,false);
   notice(action==='new'?'Novo projeto criado.':'Demonstração carregada.');
 }finally{block(false);refreshStatus();}
}
async function save(){
 if(!canAct())return;
 close();pause();
 if(!cfg.nome.trim())throw new Error('Dê um nome ao projeto antes de salvar.');
 block(true);status('loading','Salvando…');
 try{
   await api('save',{config:cfg});saved=current();notice('Projeto salvo neste computador.');
 }finally{block(false);refreshStatus();}
}
async function importFiles(files,kind){
 if(!files.length||!canAct())return;
 const zip=files.find(f=>/\.zip$/i.test(f.name));
 if(zip&&kind!=='project'){
  if(files.length>1)throw new Error('Abra o ZIP separadamente das mídias.');
  if(dirty())throw new Error('Salve as alterações antes de arrastar outro projeto para cá.');
 }
 if(kind==='mask'&&!scene())throw new Error('Escolha uma cena para aplicar uma máscara.');
 if(kind==='mask'&&layerList(scene()).length>=6)throw new Error('Use até seis máscaras por cena.');
 const images=files.filter(f=>/\.(?:jpe?g|webp|png)$/i.test(f.name));
 if(kind!=='mask'&&kind!=='project'&&(images.length+cfg.imagens.length>250||images.length+total()>250))throw new Error('O projeto aceita até 250 imagens e 250 cenas.');
 if(files.filter(f=>/\.(?:wav|mp3|aac|flac|ogg|m4a)$/i.test(f.name)).length>1)throw new Error('Importe uma faixa de áudio por vez.');
 const queue=files.map(f=>{
   const role=kind==='mask'?'mask':/\.zip$/i.test(f.name)?'project':/\.srt$/i.test(f.name)?'srt':images.includes(f)?'image':/\.(?:wav|mp3|aac|flac|ogg|m4a)$/i.test(f.name)?'audio':'';
   if(!role||kind==='mask'&&!/\.png$/i.test(f.name)||kind!=='drop'&&kind!==role)throw new Error(`Formato incompatível para ${f.name}.`);
   return {role,f};
 });
 pause();close();block(true);
 const additions=[];
 try{
   for(const {role,f} of queue){
    status('loading',`Importando ${additions.length+1} de ${queue.length}…`);
    const result=await api('upload?name='+enc(f.name),undefined,f);
    additions.push({role,result});
   }
 }finally{block(false);refreshStatus();}
 if(zip){resetProject(additions[0].result.config,false);notice('Projeto importado. Salve para mantê-lo neste computador.');return;}
 revise(()=>{
   for(const {role,result} of additions){
     if(role==='image'){
       let idx=cfg.imagens.indexOf(result.path);
       if(idx<0)idx=cfg.imagens.push(result.path)-1;
       cfg.cenas.push(newScene(idx));selected=total()-1;tab='media';panel='scene';
     }
     if(role==='audio'){cfg.audio=result.path;cfg.estilo.karaoke=false;tab='sound';}
     if(role==='mask'){
       setLayers(scene(),[...layerList(scene()),{mascara:result.path}]);
       scene().camadas=true;panel='scene';
     }
   }
   const srt=additions.find(a=>a.role==='srt');
   if(srt){cfg.palavras=srt.result.palavras;cfg.estilo.legendas=true;cfg.estilo.karaoke=true;tab='sound';}
 },!!images.length&&kind!=='mask');
 if(kind==='mask'){
   layer=layerList(scene()).length-1;renderInspector(true);
   $('#inspectorPane').scrollTo({top:$('#inspectorPane').scrollHeight,behavior:'smooth'});
 }
 if(kind==='image'||kind==='drop'&&images.length)showSection('viewer');
 renderTransport(true);notice(files.length===1?'Arquivo importado.':`${files.length} arquivos importados.`);
}
function taskOptions(action){
 if(!total()&&['render','cover','sheet','probe','auto'].includes(action))throw new Error('Inclua pelo menos uma cena.');
 if(action==='cover')return {t:pos};
 if(action==='tts'){
   if(!script.trim())throw new Error('Escreva o texto da narração.');
   return {text:script.trim(),voice,rate};
 }
 if(action==='transcribe'&&!cfg.audio)throw new Error('Importe ou gere o áudio para transcrever.');
 if(action==='auto'){
   const flags={...auto,transcribe:!!(auto.transcribe&&cfg.audio&&env.models?.whisper)};
   if(!Object.values(flags).some(Boolean))throw new Error('Escolha ao menos uma etapa da montagem.');
   return flags;
 }
 return {};
}
async function startJob(action){
 if(!canAct())return;
 const body={action,config:cfg,...taskOptions(action)};
 close();pause();block(true);
 const j=job={action,id:'',cancel:false};$('#job').hidden=false;
 $('#jobName').textContent=jobNames[action];$('#percent').textContent='';$('#progress').removeAttribute('value');
 $('#jobText').textContent='Preparando arquivos…';$('[data-do=cancel]').disabled=false;
 try{
   j.id=(await api('job',body)).id;
   if(j.cancel)await api('cancel',{id:j.id});
   let retries=0;
   while(job===j){
    let status;
    try{status=await api('job?id='+enc(j.id));retries=0;}
    catch(e){
      if(retries++>=4)throw e;
      $('#jobText').textContent='Restabelecendo conexão com o editor…';
      await new Promise(resolve=>setTimeout(resolve,900));continue;
    }
    const p=limit(Number(status.progress)||0,0,1);
    $('#percent').textContent=Math.round(p*100)+'%';$('#progress').value=p;
    $('#jobText').textContent=j.cancel?'Cancelando…':status.message||'Processando…';
    if(status.status==='error')throw new Error(status.message||'A tarefa falhou.');
    if(status.status==='cancelled'){notice('Tarefa cancelada.');return;}
    if(status.status==='done'){
      if(status.config){
        remember();cfg=clone(status.config);normalize();revision++;$('#title').value=cfg.nome;
        if(action==='auto'){pos=0;selected=0;}if(action==='tts'||action==='transcribe')tab='sound';
        showAll();
      }
      const files=status.files||[];
      const report=typeof status.report==='string'?status.report:status.report?JSON.stringify(status.report,null,2):'';
      if(files.length||report){
        dialog(jobNames[action],`
          <p>${esc(status.message||'Tarefa concluída.')}</p>
          ${files.map(f=>`<a class="link secondary wide" href="/output?name=${esc(enc(f))}" download>${icon('download')}<span class="ell">${esc(filename(f))}</span></a>`).join('')}
          ${report?`<div class="info">${esc(report)}</div>`:''}
          ${files.length?`<p class="hint">Pasta local</p><div class="info">${esc(env.folder)}</div>`:''}`);
      }else notice(status.message||'Tarefa concluída.');
      return;
    }
    await new Promise(resolve=>setTimeout(resolve,500));
   }
 }catch(e){
   dialog('Não foi possível concluir',`<p class="info error">${esc(e.message)}</p><p>Seu projeto continua aberto. Confira as configurações e tente novamente.</p>`);
 }finally{job=null;$('#job').hidden=true;block(false);}
}
async function cancelJob(){
 if(!job)return;
 const j=job;j.cancel=true;$('[data-do=cancel]').disabled=true;$('#jobText').textContent='Cancelando…';
 if(j.id!==''&&j.id!=null){
  try{await api('cancel',{id:j.id});}
  catch(e){if(job===j){j.cancel=false;$('[data-do=cancel]').disabled=false;throw e;}}
 }
}
let draftWords=[];
function wordEditor(open=false){
 if(open){
   draftWords=clone(cfg.palavras);wordOffset=Math.max(0,draftWords.findLastIndex(w=>w.inicio<=pos));wordOffset-=wordOffset%50;
 }
 wordOffset=limit(wordOffset,0,Math.max(0,Math.floor((draftWords.length-1)/50)*50));
 const words=draftWords.slice(wordOffset,wordOffset+50);
 dialog('Legendas por palavra',`
   <p class="hint">Os tempos são em segundos, a partir do início do vídeo. Ajuste os trechos e clique em Aplicar para atualizar a sequência.</p>
   <div class="row">${ibtn('prevWords','left','Anteriores',!wordOffset?'disabled':'')}<span class="counter">${words.length?wordOffset+1:0} – ${wordOffset+words.length} de ${draftWords.length}</span>${ibtn('nextWords','right','Próximas',wordOffset+50>=draftWords.length?'disabled':'')}<div class="spacer"></div>${button('addWord','plus','Adicionar','secondary sm')}</div>
   <div class="wordRow hint"><span>Palavra</span><span>Início</span><span>Fim</span></div>
   <div class="wordList">${words.map((w,i)=>`<div class="wordRow">
     <input aria-label="Palavra ${i+1}" data-word="${wordOffset+i}" data-prop="texto" maxlength="160" value="${esc(w.texto)}">
     <input aria-label="Início ${i+1}" type="number" min="0" step="any" data-word="${wordOffset+i}" data-prop="inicio" value="${Number(w.inicio)}">
     <input aria-label="Fim ${i+1}" type="number" min="0" step="any" data-word="${wordOffset+i}" data-prop="fim" value="${Number(w.fim)}">
     ${ibtn('delWord','x','Retirar palavra',`data-index="${wordOffset+i}"`)}
   </div>`).join('')}</div>`,
   button('close','','Voltar','flat')+button('saveWords','check','Aplicar','primary'));
}

function setMedia(c,index){
 if(c.imagem===index)return;
 c.imagem=index;delete c.mascara;delete c.objetos;delete c.centros;delete c.mapa_local;
}
function insert(index,target=total()){
 if(total()>=250)throw new Error('O limite é de 250 cenas.');
 revise(()=>{
   cfg.cenas.splice(target,0,newScene(index));
   if(target<total()-1)cfg.transicoes.splice(target,0,newTransition());
   selected=target;panel='scene';
 });
 renderTransport(true);
}
function reorder(from,to){
 if(from<0||from>=total()||to<0||to>=total()||from===to)return;
 revise(()=>{
   const list=cfg.cenas.map((c,i)=>({c,tr:cfg.transicoes[i]}));
   list.splice(to,0,list.splice(from,1)[0]);
   cfg.cenas=list.map(item=>item.c);cfg.transicoes=list.slice(0,-1).map(item=>item.tr||newTransition());selected=to;
 });
 renderTransport(true);
}
function showLibrary(name){
 tab=name;highlightTabs();renderLibrary();showSection('library');
}
function showPanel(name){
 const cameraChanged=(panel==='camera')!==(name==='camera');
 panel=name;highlightTabs();renderInspector();showSection('inspector');sizeFrame();
 if(cameraChanged&&!playing)queuePreview(0);
}
function playAudio(){
 if(!cfg.audio)return;
 if(!audio.paused){pause();return;}
 if(playing)pause(false);
 if(audio.ended)audio.currentTime=0;return audio.play();
}
function adjustAudio(){
 if(!audioLength||!total())return;
 const scale=audioLength/length;
 if(cfg.cenas.some(c=>c.duracao*scale<.25||c.duracao*scale>3600))throw new Error('A duração da faixa não permite manter cada cena entre 0,25 e 3.600 segundos.');
 revise(()=>{for(const c of cfg.cenas)c.duracao=Math.round(c.duracao*scale*10000)/10000;});
 notice('Durações ajustadas proporcionalmente à faixa.');
}
function toggleMute(){
 audio.muted=!audio.muted;const b=$('#mute');b.innerHTML=icon(audio.muted?'muted':'volume');
 b.title=audio.muted?'Ativar áudio (M)':'Silenciar prévia (M)';b.setAttribute('aria-label',b.title);
}
function toggleExpand(){
 const state=$('#viewer').classList.toggle('big'),b=$('[data-do=expand]');
 b.setAttribute('aria-pressed',String(state));b.innerHTML=icon(state?'shrink':'expand');
 if(!state)showSection('viewer');sizeFrame();if(!playing)queuePreview(0);
}
function setZoom(n){$('#zoom').value=String(n);tracks();renderTransport(true);}
// As pinceladas são armazenadas como vetores. Apenas a máscara em escala de
// cinza é enviada ao projeto, mantendo a imagem original sem modificações.
let painter=null;
function openPainter(){
 if(!scene()||layerList(scene()).length>=6)return;
 const src=asset(cfg.imagens[scene().imagem]);
 dialog('Pintar recorte',`
  <p>Marque toda a área do objeto que deve se mover. Use a borracha para corrigir as bordas.</p>
  <div class="row wrap">
   <div class="split"><button data-do="draw" class="active">${icon('brush')}Pincel</button>
   ${button('erase','eraser','Borracha','')}</div>
   <label class="row brushControl">Tamanho<input id="brushSize" type="range" min="0.25" max="25" step=".25" value="5"><span class="readout" id="brushValue">5%</span></label>
   <div class="spacer"></div>
   ${ibtn('undoStroke','undo','Desfazer pincelada','disabled')}
   ${ibtn('clearPaint','trash','Limpar máscara','disabled')}
  </div>
  <div class="paintBackdrop">
    <div class="paintLayer"><img src="${esc(src)}" alt="Imagem completa"><canvas aria-label="Máscara do objeto"></canvas><i hidden></i></div>
  </div>`,
  button('close','','Cancelar','flat')+button('applyPaint','check','Adicionar objeto','primary','disabled'));
 modal.classList.add('painting');
 const image=$('.paintLayer img'),canvas=$('.paintLayer canvas'),ring=$('.paintLayer i');
 const p=painter={canvas,ctx:canvas.getContext('2d'),image,strokes:[],size:5,erase:false,active:null,ready:false};
 markRange($('#brushSize'));
 const ready=()=>{
   if(painter!==p||!image.naturalWidth)return;
   const factor=Math.min(1,1920/Math.max(image.naturalWidth,image.naturalHeight));
   canvas.width=Math.max(1,Math.round(image.naturalWidth*factor));
   canvas.height=Math.max(1,Math.round(image.naturalHeight*factor));
   p.ready=true;
 };
 image.onload=ready;if(image.complete)ready();image.onerror=()=>notice('Não foi possível abrir a imagem.',true);
 const minSize=()=>Math.min(canvas.width,canvas.height);
 const point=e=>{
   const r=canvas.getBoundingClientRect(),x=(e.clientX-r.left)/r.width,y=(e.clientY-r.top)/r.height;
   const d=p.size/100*Math.min(r.width,r.height);
   Object.assign(ring.style,{left:x*100+'%',top:y*100+'%',width:d+'px',height:d+'px'});
   ring.hidden=false;
   return [x*canvas.width,y*canvas.height];
 };
 canvas.addEventListener('pointerdown',e=>{
   if(!p.ready||p.active||e.button!==0)return;
   e.preventDefault();canvas.setPointerCapture(e.pointerId);
   p.active={id:e.pointerId,points:[point(e)],size:minSize()*p.size/100,erase:p.erase};
   p.strokes.push(p.active);trace(p,p.active,0);paintControls();
 });
 canvas.addEventListener('pointermove',e=>{
   const q=point(e);if(p.active?.id!==e.pointerId)return;
   p.active.points.push(q);trace(p,p.active,p.active.points.length-1);
 });
 canvas.addEventListener('pointerleave',()=>ring.hidden=true);
 canvas.addEventListener('lostpointercapture',()=>{p.active=null;ring.hidden=true;});
}
function trace(p,stroke,index){
 const c=p.ctx,points=stroke.points,a=points[Math.max(0,index-1)],b=points[index];
 c.globalCompositeOperation=stroke.erase?'destination-out':'source-over';
 c.lineWidth=stroke.size;c.lineCap='round';c.lineJoin='round';c.strokeStyle='#fee08e';
 c.beginPath();c.moveTo(a[0],a[1]);c.lineTo(b[0]+.001,b[1]);c.stroke();
}
function paintControls(){
 const p=painter;if(!p)return;
 $('[data-do=draw]').classList.toggle('active',!p.erase);
 $('[data-do=erase]').classList.toggle('active',p.erase);
 for(const op of ['undoStroke','clearPaint','applyPaint'])$(`[data-do=${op}]`).disabled=!p.strokes.length;
}
function replay(clear){
 const p=painter;if(!p)return;
 p.active=null;if(clear)p.strokes=[];else p.strokes.pop();
 p.ctx.clearRect(0,0,p.canvas.width,p.canvas.height);
 for(const stroke of p.strokes)for(let i=0;i<stroke.points.length;i++)trace(p,stroke,i);
 paintControls();
}
async function applyPaint(){
 const p=painter;if(!p||!p.ready||!p.strokes.length)return;
 const result=document.createElement('canvas');
 result.width=p.canvas.width;result.height=p.canvas.height;
 const c=result.getContext('2d');
 c.drawImage(p.canvas,0,0);c.globalCompositeOperation='source-in';c.fillStyle='white';c.fillRect(0,0,result.width,result.height);
 c.globalCompositeOperation='destination-over';c.fillStyle='black';c.fillRect(0,0,result.width,result.height);
 const pixels=c.getImageData(0,0,result.width,result.height).data;
 let sum=0;for(let i=0;i<pixels.length;i+=4)sum+=pixels[i];
 if(!sum||sum===result.width*result.height*255)throw new Error('Separe um objeto e preserve parte do fundo.');
 const png=await new Promise(resolve=>result.toBlob(resolve,'image/png'));
 if(!png)throw new Error('Não foi possível salvar a máscara.');
 if(!modal.open||painter!==p)return;
 const file=new File([png],`recorte-${selected+1}-${Date.now()}.png`,{type:'image/png'});
 await importFiles([file],'mask');
}
modal.addEventListener('close',()=>{
 painter=null;
 if(!modal.open){modal.classList.remove('painting');$('#modalBody').replaceChildren();$('#modalActions').replaceChildren();}
});
async function action(key,b){
 if(key==='cancel')return cancelJob();
 if(key==='reload'){window.location.reload();return;}
 if(key==='close'){close();return;}
 if(!canAct())return;
 const idx=Number(b?.dataset?.index||0),value=b?.dataset?.value;
 if(Object.hasOwn(jobNames,key)&&key!=='export')return startJob(key);
 switch(key){
  case 'file':menu();break;
  case 'help':help();break;
  case 'new':case 'open':case 'demo':return replaceProject(key);
  case 'switch':return switchProject(value);
  case 'saveFirst':await save();return switchProject(value);
  case 'save':return save();
  case 'exportZip':return startJob('export');
  case 'export':exportDialog();break;
  case 'undo':restore(true);break;
  case 'redo':restore(false);break;
  case 'addImages':$('#imageFiles').click();break;
  case 'audioUpload':$('#audioFiles').click();break;
  case 'mask':$('#maskFile').click();break;
  case 'paint':openPainter();break;
  case 'draw':case 'erase':if(painter){painter.erase=key==='erase';paintControls();}break;
  case 'undoStroke':case 'clearPaint':replay(key==='clearPaint');break;
  case 'applyPaint':return applyPaint();
  case 'srt':$('#srtFile').click();break;
  case 'sound':showLibrary('sound');break;
  case 'listen':return playAudio();
  case 'align':adjustAudio();break;
  case 'removeAudio':revise(()=>{cfg.audio='';cfg.estilo.karaoke=false;},false);break;
  case 'unmask':revise(()=>{const list=layerList(scene());list.splice(layer,1);setLayers(scene(),list);},false);break;
  case 'captions':case 'settings':showPanel('project');break;
  case 'words':wordEditor(true);break;
  case 'prevWords':wordOffset-=50;wordEditor();break;
  case 'nextWords':wordOffset+=50;wordEditor();break;
  case 'addWord':{
    const end=Number(draftWords.at(-1)?.fim)||0;
    wordOffset=Math.floor(draftWords.length/50)*50;
    draftWords.push({texto:'',inicio:end,fim:Math.round((end+.4)*1000)/1000});wordEditor();
    $(`[data-word="${draftWords.length-1}"]`).focus();break;
  }
  case 'delWord':draftWords.splice(idx,1);wordEditor();break;
  case 'saveWords':{
    const bad=draftWords.findIndex(w=>!String(w.texto).trim()||!Number.isFinite(w.inicio)||!Number.isFinite(w.fim)||w.inicio<0||w.fim<=w.inicio);
    if(bad!==-1){wordOffset=bad-bad%50;wordEditor();$(`[data-word="${bad}"]`).focus();throw new Error(`Revise o texto e os tempos da palavra ${bad+1}.`);}
    close();revise(()=>{cfg.palavras=clone(draftWords).sort((a,b)=>a.inicio-b.inicio);cfg.estilo.legendas=true;cfg.estilo.karaoke=!!draftWords.length;},false);break;
  }
  case 'use':
    if(!scene())insert(idx);
    else if(scene().imagem!==idx)revise(()=>setMedia(scene(),idx),false);
    if(small())showSection('viewer');break;
  case 'append':insert(idx);break;
  case 'clip':chooseScene(idx);if(small())showSection('inspector');break;
  case 'duplicate':
    if(!scene())return;if(total()>=250)throw new Error('O limite é de 250 cenas.');
    revise(()=>{cfg.cenas.splice(selected+1,0,clone(scene()));cfg.transicoes.splice(selected,0,newTransition());selected++;});
    renderTransport(true);break;
  case 'delete':
    if(!scene())return;
    revise(()=>{cfg.cenas.splice(selected,1);if(cfg.transicoes.length)cfg.transicoes.splice(Math.min(selected,cfg.transicoes.length-1),1);});
    renderTransport(true);notice('Cena retirada. Use Ctrl+Z para desfazer.');break;
  case 'left':reorder(selected,selected-1);break;
  case 'right':reorder(selected,selected+1);break;
  case 'startCam':case 'endCam':
    side=key==='startCam'?0:1;seek(starts[selected]+(side?scene().duracao-.001:0));renderInspector(true);break;
  case 'defaultCam':revise(()=>{scene().camera=freshCam();scene().foco=[.35,.75];scene().curva='suave';},false);break;
  case 'addPivot':{
    if(centers().length>=8)throw new Error('Use até oito centros por imagem.');
    const n=centers().length;
    revise(()=>setCenters([...centers(),[.5,.5]]),false);pivot=n;renderInspector(true);break;
  }
  case 'removePivot':{
    if(centers().length>1)revise(()=>centers().splice(pivot,1),false);break;
  }
  case 'prev':chooseScene(selected-1);break;
  case 'next':chooseScene(selected+1);break;
  case 'play':play();break;
  case 'mute':toggleMute();break;
  case 'expand':toggleExpand();break;
  case 'safety':$('#guide').hidden=!$('#guide').hidden;$('[data-do=safety]').setAttribute('aria-pressed',String(!$('#guide').hidden));break;
  case 'less':setZoom(+$('#zoom').value-.2);break;
  case 'more':setZoom(+$('#zoom').value+.2);break;
  case 'fit':setZoom(1);break;
 }
}
function run(key,b){action(key,b).catch(reportError);}
function changeValue(el){
 if(!cfg||isBusy())return;
 const path=el.dataset.key;
 if(el.type==='range')markRange(el);
 if(el.id==='title'){
   remember('nome');cfg.nome=el.value;refreshStatus();return;
 }
 if(el.id==='script'){script=el.value;return;}
 if(el.id==='brushSize'){if(painter)painter.size=Number(el.value);$('#brushValue').textContent=el.value+'%';return;}
 if(el.id==='voice'){voice=el.value;return;}
 if(el.id==='audioScrub'){if(playing)pause();audio.currentTime=Number(el.value);return;}
 if(el.id==='scrub'){seek(Number(el.value));return;}
 if(el.id==='zoom'){setZoom(Number(el.value));return;}
 if(el.dataset.word!==undefined){
   const target=draftWords[+el.dataset.word];
   target[el.dataset.prop]=el.type==='number'?el.valueAsNumber:el.value;return;
 }
 if(!path||!el.checkValidity())return;
 const [category,key]=path.split('.');
 const value=el.type==='checkbox'?el.checked:el.type==='number'||el.type==='range'||['c.imagem','saida.fps','ui.pivot'].includes(path)?Number(el.value):el.value;
 if(category==='auto'){auto[key]=value;return;}
 if(path==='ui.rate'){rate=value;return;}
 if(path==='ui.pivot'){pivot=value;renderInspector(true);return;}
 if(path==='ui.layer'){layer=Number(value);renderInspector(true);return;}
 pause(false);remember(path);revision++;
 if(path==='size'){[cfg.saida.largura,cfg.saida.altura]=value.split('x').map(Number);}
 if(category==='estilo'||category==='saida')cfg[category][key]=value;
 if(category==='c'){
   if(key==='imagem'){setMedia(scene(),value);pivot=0;}
   else if((key==='titulo'||key==='subtitulo')&&!value)delete scene()[key];
   else scene()[key]=value;
 }
 if(category==='tr')cfg.transicoes[selected][key]=value;
 if(category==='cam'||category==='focus'){
   if(category==='cam'){scene().camera[key]=value;updateCrop();}
   else scene().foco[key]=value;
   pos=starts[selected]+(side?scene().duracao-.001:0);renderTransport(true);
 }
 if(category==='obj'){
   const list=layerList(scene());list[layer][key]=value;setLayers(scene(),list);
 }
 if(category==='point'){
   const points=centers();points[pivot][key]=value;setCenters(points);
   const pin=$('.pin.chosen');if(pin)pin.style[key==='0'?'left':'top']=100*value+'%';
 }
 if(path==='estilo.volume')audio.volume=limit(value,0,1);
 if(path==='c.duracao'){
    const tr=cfg.transicoes[selected];
    if(tr)tr.duracao=Math.min(tr.duracao,Number((.9*value).toFixed(5)));
    computeTimes();pos=limit(pos,starts[selected],Math.max(starts[selected],starts[selected]+value-.001));durationHint();
 }
 if(path==='tr.tipo'&&value!=='corte'&&!cfg.transicoes[selected].duracao)cfg.transicoes[selected].duracao=Math.min(Number((.9*scene().duracao).toFixed(5)),.65);
 if(['c.duracao','c.imagem','c.tipo','size','saida.fps'].includes(path))layout();
 if(['c.imagem','c.tipo','tr.tipo','estilo.legendas','estilo.karaoke','estilo.luz'].includes(path)||modal.open&&panel==='project')renderInspector(true);
 if(path==='c.imagem')highlightScene();
 if(modal.open)updateSummary();
 refreshStatus();queuePreview();
}
function mapClick(event,map){
 const box=map.getBoundingClientRect(),nx=Math.round(limit((event.clientX-box.left)/box.width,0,1)*1000)/1000,ny=Math.round(limit((event.clientY-box.top)/box.height,0,1)*1000)/1000;
 pause(false);remember();revision++;
 if(map.id==='cropMap'){
   scene().camera[side]=nx;scene().camera[side+2]=ny;
   pos=starts[selected]+(side?scene().duracao-.001:0);renderTransport(true);
 }
 else{const p=centers();p[pivot]=[nx,ny];setCenters(p);}
 refreshStatus();renderInspector(true);queuePreview(0);
}
document.addEventListener('input',e=>{try{changeValue(e.target);}catch(err){reportError(err);}});
document.addEventListener('change',e=>{
 const el=e.target;
 if(el.type==='file'){
   const files=[...el.files];el.value='';
   importFiles(files,({imageFiles:'image',audioFiles:'audio',projectFile:'project',maskFile:'mask',srtFile:'srt'})[el.id]).catch(reportError);
 }
 if(el.id==='title'&&!el.value.trim()){el.value=cfg.nome='Sem título';refreshStatus();}
 if(el.dataset.key==='c.duracao'||el.type==='number'&&!el.checkValidity()&&el.dataset.key)renderInspector(true);
 group='';
});
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(b?.disabled)return;
 if(b?.dataset.do){run(b.dataset.do,b);return;}
 if(!cfg||isBusy())return;
 if(b?.dataset.library){showLibrary(b.dataset.library);return;}
 if(b?.dataset.panel){showPanel(b.dataset.panel);return;}
 if(b?.dataset.section){
  const next=b.dataset.section;showSection(next);
  if(next==='viewer'){sizeFrame();queuePreview(0);}
  return;
 }
 if(e.target.closest('#ruler')){
   const box=$('#ruler').getBoundingClientRect();seek(timeAt((e.clientX-box.left)/box.width),false);return;
 }
 const map=e.target.closest('.pointMap');if(map)mapClick(e,map);
});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&$('#viewer').classList.contains('big')&&!modal.open){toggleExpand();return;}
 if(!cfg||modal.open||isBusy()||e.target.closest('input,textarea,select,[contenteditable]'))return;
 const k=e.key.toLowerCase();
 let act;
 if(e.ctrlKey||e.metaKey)act=({s:'save',z:e.shiftKey?'redo':'undo',y:'redo',d:'duplicate',o:'open'})[k];
 else if(!e.altKey){
    if(k===' '&&e.target.closest('button')&&e.target.matches(':focus-visible'))return;
    act=({' ':'play',m:'mute',f:'expand','?':'help',delete:'delete'})[k];
    if(k==='arrowleft'||k==='arrowright'){
       const forward=k==='arrowright';e.preventDefault();
       if(e.shiftKey)run(forward?'next':'prev');
       else seek(pos+(forward?1:-1)/cfg.saida.fps);
       return;
    }
 }
 if(act){e.preventDefault();run(act);}
});
for(const event of ['play','pause','ended'])audio.addEventListener(event,()=>{if(cfg)renderTransport();});
audio.addEventListener('timeupdate',()=>{
 const slider=$('#audioScrub');if(!slider||!audioLength)return;
 slider.value=String(audio.currentTime);markRange(slider);$('#audioNow').textContent=clock(audio.currentTime);
});
window.addEventListener('beforeunload',e=>{if(cfg&&(job||held||dirty())){e.preventDefault();e.returnValue='';}});
const rectObserver=new ResizeObserver(()=>{sizeFrame();if(cfg)tracks();});
rectObserver.observe(stage);rectObserver.observe(scroller);
function clearDrop(){
 drag=null;document.body.classList.remove('dragging');
 for(const el of $$('.target'))el.classList.remove('target');
}
document.addEventListener('dragstart',e=>{
 const item=e.target.closest('[draggable=true]');
 if(!item||!cfg||isBusy()){e.preventDefault();return;}
 drag={media:item.classList.contains('mediaThumb'),index:Number(item.dataset.index)};
 e.dataTransfer.setData('text/plain',String(drag.index));e.dataTransfer.effectAllowed=drag.media?'copy':'move';
});
document.addEventListener('dragover',e=>{
 e.preventDefault();if(modal.open||!cfg||isBusy())return;
 const target=e.target.closest('.clip');
 if(drag){
   e.dataTransfer.dropEffect=drag.media?'copy':'move';
   for(const item of $$('.target'))if(item!==target)item.classList.remove('target');
   target?.classList.add('target');
   const b=scroller.getBoundingClientRect();
   if(e.clientY>=b.top&&e.clientY<=b.bottom){
     if(e.clientX>b.right-25)scroller.scrollLeft+=14;
     else if(e.clientX<b.left+25)scroller.scrollLeft-=14;
   }
 }else if(e.dataTransfer.types.includes('Files'))document.body.classList.add('dragging');
});
document.addEventListener('dragleave',e=>{if(!e.relatedTarget)document.body.classList.remove('dragging');});
document.addEventListener('dragend',clearDrop);
document.addEventListener('drop',e=>{
 e.preventDefault();const source=drag;clearDrop();
 if(modal.open||!cfg||isBusy())return;
 if(e.dataTransfer.files.length){importFiles([...e.dataTransfer.files],'drop').catch(reportError);return;}
 if(!source)return;
 try{
   const target=e.target.closest('.clip');
   if(target){
     const i=Number(target.dataset.index);
     if(source.media)insert(source.index,i);else reorder(source.index,i);
   }else if(e.target.closest('.sequence')){
      if(source.media)insert(source.index);else reorder(source.index,total()-1);
   }else if(source.media&&e.target.closest('.viewer'))run('use',{dataset:{index:source.index}});
 }catch(error){reportError(error);}
});
async function init(){
 block(true);
 try{
   env=await api('state');resetProject(env.config,true);
 }catch(e){
   status('error','Falha ao abrir');
   dialog('Não foi possível abrir o projeto',`<p>${esc(e.message)}</p><p>Confira se o serviço do Travessia está ativo neste computador.</p>`,button('reload','reset','Tentar novamente','primary'));
 }finally{block(false);}
}
init();
})();
