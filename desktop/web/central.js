'use strict';
const el=id=>document.getElementById(id);
let atual='',enviando=false;
function url(item,download=false){
  return '/central/midia?'+new URLSearchParams({grupo:item.grupo,nome:item.nome,baixar:download?'1':'0'});
}
function selecionar(item){
  if(!item)return;
  atual=item.nome;
  el('vazio').hidden=true;
  el('video').hidden=el('selecionado').hidden=false;
  el('video').src=url(item);
  el('nome').textContent=item.nome;
  el('baixar').href=url(item,true);
  document.querySelectorAll('#filmes button').forEach(b=>b.classList.toggle('ativo',b.title===atual));
}
async function listar(){
  try{
    const resp=await fetch('/central/arquivos',{cache:'no-store'});
    if(!resp.ok) throw Error('A conexão com o servidor foi interrompida.');
    const itens=await resp.json();
    const filmes=itens.filter(i=>i.grupo==='exportados'&&i.nome.endsWith('.mp4'));
    el('materiais').replaceChildren();
    el('filmes').replaceChildren();
    for(const item of itens){
      const filme=filmes.includes(item);
      const linha=document.createElement(filme?'button':'a');
      linha.title=item.nome;
      linha.textContent=filme?'▷  '+item.nome:item.grupo+'/'+item.nome;
      const mb=document.createElement('span');
      mb.textContent=(item.tamanho/1048576).toLocaleString('pt-BR',{maximumFractionDigits:1})+' MB';
      linha.append(mb);
      linha.className='linha'+(atual===item.nome?' ativo':'');
      if(filme)linha.onclick=()=>selecionar(item);
      else linha.href=url(item,true);
      el(filme?'filmes':'materiais').append(linha);
    }
    if(!atual)selecionar(filmes[0]);
  }catch(e){el('status').textContent=e.message;}
}
async function enviar(files){
  if(enviando||!files.length)return;
  enviando=true;
  const nomes=[];
  try{
    for(const arq of files){
      el('status').textContent='Enviando '+arq.name+'…';
      const r=await fetch('/central/midia?nome='+encodeURIComponent(arq.name),
        {method:'POST',headers:{'X-Travessia':'1'},body:arq});
      const doc=await r.json();
      if(!r.ok)throw Error(doc.error);
      nomes.push(doc.fonte);
    }
    el('status').textContent='Disponível no Travessia · '+nomes.join(', ');
  }catch(e){el('status').textContent=e.message;}
  finally{enviando=false;el('arquivos').value='';await listar();}
}
el('atualizar').onclick=listar;
el('arquivos').onchange=e=>enviar(e.target.files);
el('soltar').ondragover=e=>{e.preventDefault();el('soltar').classList.add('sobre');};
el('soltar').ondragleave=()=>el('soltar').classList.remove('sobre');
el('soltar').ondrop=e=>{e.preventDefault();el('soltar').classList.remove('sobre');enviar(e.dataTransfer.files);};
listar();
