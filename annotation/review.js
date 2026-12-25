'use strict';
const $ = id => document.getElementById(id);
const canvas = $('canvas'), ctx = canvas.getContext('2d');
const fields = ['expected','split','apartment','series','source','edge','balcony','note'];
let rows=[], queue=[], fixed={}, row, image, edits=[], start, drag, point, zoom=1, dirty=false, busy=false;
const copy = v => structuredClone(v);
const tips = {
  boundary:'Двигайте вершины мышью. Щелчок по стороне вставляет точку. После очистки ставьте вершины по порядку. Замыкание автоматическое.',
  delete:'Щёлкните рядом с вершиной, отрезком стены или прямоугольником помехи для удаления.',
  walls:'Два щелчка задают начало и конец отрезка по штриху стены. Esc отменяет первую точку.',
  negative:'Два щелчка задают углы области с подписями или другими помехами. Не захватывайте стены.'
};
function message(text,error=false){
  $('message').textContent=text;
  $('message').classList.toggle('error',error);
}
function options(){
  const f=$('filter').value;
  if(f==='lab')return queue.map(id=>rows.find(r=>r.id===id));
  if(f==='extra')return rows.filter(r=>r.split!=='train'&&!queue.includes(r.id));
  return rows.filter(r=>!f || r.split===f || (f==='pending'&&!r.approved) || (f==='done'&&r.approved));
}
function list(){
  const done=rows.filter(r=>r.approved&&r.split!=='train').length;
  $('count').title=done+' из 30 пар ЛР2';
  $('progress').max=30;
  $('progress').value=done;
  const items=options();
  $('list').replaceChildren(...items.map(r=>{
    const b=document.createElement('button');
    b.textContent=r.id;
    b.title=r.id+' · '+(r.split==='reserve'?'Резерв':r.split)+' · '+(r.approved?'Проверено':r.version?'Есть правки':'Черновик');
    const mark=document.createElement('span');mark.className='file-mark';
    mark.classList.toggle('edited',r.version>0&&!r.approved);mark.classList.toggle('accepted',r.approved);b.prepend(mark);b.classList.toggle('active',r.id===row?.id);
    b.onclick=()=>load(r);return b;
  }));
  if(!items.length)$('list').textContent='Нет планов';
  const i=items.findIndex(v=>v.id===row?.id);
  $('list').querySelector('.active')?.scrollIntoView({block:'nearest'});
  $('prev').disabled=i<=0;$('next').disabled=i>=items.length-1;
}
function ready(){
  $('balconyLabel').hidden=row.expected==='retake';
  $('approve').disabled=busy || !image || !$('checked').checked || !$('groups').checked || row.split==='reserve' || (row.expected!=='retake'&&!row.balcony);
  $('draft').disabled=busy || !dirty;
  $('undo').disabled=!edits.length;
  $('state').classList.toggle('edited',dirty||row.version>0&&!row.approved);
  $('state').title=dirty?'Есть правки':row.approved?'Проверено':'Черновик';
  $('state').classList.toggle('accepted',row.approved&&!dirty);
}
function changed(){
  dirty=true;
  $('checked').checked=$('groups').checked=false;
  message(row.approved?'При сохранении черновика подтверждение будет снято.':'');
  ready();
}
function load(r){
  if(!r||busy||(dirty&&!confirm('Перейти без сохранения правок?')))return false;
  row=copy(r);zoom=1;edits=[];dirty=false;start=drag=point=null;image=null;
  if(row.split==='reserve'&&['lab','extra'].includes($('filter').value))row.split='blind';
  $('metadata').open=false;
  for(const name of ['walls','negative'])document.querySelector('[data-mode='+name+']').hidden=row.split!=='train';
  $('title').textContent=row.id;$('size').textContent=row.size.join(' × ')+' px';
  for(const name of fields)$(name).value=row[name];
  $('split').disabled=!!fixed[row.id];$('split').querySelector('[value=train]').disabled=!fixed[row.id];
  $('checked').checked=$('groups').checked=false;
  $('checkLabel').textContent=row.split==='train'?'Стены и помехи проверены':'Разметка проверена';
  $('show').checked=true;setMode('boundary');
  message('');
  list();ready();$('list').querySelector('.active')?.scrollIntoView({block:'nearest'});
  canvas.width=1;canvas.height=1;
  const photo=new Image();
  photo.onload=()=>{if(row.id===r.id){image=photo;fit();ready()}};
  photo.onerror=()=>message('Не удалось открыть оригинал',true);
  photo.src='/photo/'+r.id;
  return true;
}
function fit(){
  if(!image)return;
  const box=$('viewport'),[w,h]=row.size;
  const scale=Math.min((box.clientWidth-24)/w,(box.clientHeight-24)/h)*zoom;
  canvas.width=Math.max(1,Math.round(w*scale));canvas.height=Math.max(1,Math.round(h*scale));
  $('fit').title='Вписать в окно · '+Math.round(100*zoom)+'%'; draw();
}
function draw(){
  if(!image)return;
  const w=canvas.width,h=canvas.height,s=w/row.size[0],t=h/row.size[1];
  ctx.drawImage(image,0,0,w,h);
  $('points').textContent=row.boundary.length+' вершин · '+row.walls.length+' стен';
  if(!$('show').checked)return;
  function line(points,color,closed=false){
    ctx.beginPath();
    for(const [x,y] of points)ctx.lineTo(x*s,y*t);
    if(closed){ctx.closePath();ctx.fillStyle=color+'16';ctx.fill()}
    ctx.strokeStyle='#ffffffb0';ctx.lineWidth=4;ctx.stroke();
    ctx.strokeStyle=color;ctx.lineWidth=2;ctx.stroke();
  }
  function dot([x,y],color){
    ctx.beginPath();ctx.arc(x*s,y*t,4.2,0,Math.PI*2);
    ctx.fillStyle=color;ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=1.5;ctx.stroke();
  }
  function rect([x,y,u,v],c){line([[x,y],[u,y],[u,v],[x,v]],c,true)}
  ctx.setLineDash([5,4]);for(const box of row.unknown)rect(box,'#ae8000');ctx.setLineDash([]);
  if(row.split==='train'){
    for(const box of row.negative)rect(box,'#be2374');
    for(const wall of row.walls)line(wall,'#e9610c');
  }
  line(row.boundary,'#0060fa',true);
  for(const vertex of row.boundary)dot(vertex,'#0060fa');
  if(start){dot(start,'#e9610c');if(point)line([start,point],'#e9610c')}
}
function pos(e){
  const b=canvas.getBoundingClientRect();
  return row.size.map((v,k)=>Math.min(v-1,Math.max(0,Math.round(v*(k?e.clientY-b.top:e.clientX-b.left)/(k?b.height:b.width)))));
}
function distance([x,y],[a,b],[u,v]=[a,b]){
  const X=u-a,Y=v-b, q=Math.max(0,Math.min(1,((x-a)*X+(y-b)*Y)/(X*X+Y*Y||1)));
  return Math.hypot(x-a-X*q,y-b-Y*q)*canvas.width/row.size[0];
}
function before(){
  edits.push(copy({boundary:row.boundary,walls:row.walls,negative:row.negative,expected:row.expected}));
  if(edits.length>80)edits.shift();changed();
}
canvas.onpointerdown=e=>{
  if(!image||busy||!$('show').checked||e.button!==0)return;
  const p=pos(e),tool=$('tool').value,poly=row.boundary;
  const idx=poly.findIndex(v=>distance(p,v)<10);
  if(tool==='delete'){
    const wall=row.walls.findIndex(w=>distance(p,...w)<9);
    const box=row.negative.findIndex(([a,b,c,d])=>a<=p[0]&&p[0]<=c&&b<=p[1]&&p[1]<=d);
    if(idx>=0){before();poly.splice(idx,1)}
    else if(row.split==='train'&&wall>=0){before();row.walls.splice(wall,1)}
    else if(row.split==='train'&&box>=0){before();row.negative.splice(box,1)}
  }else if(tool==='boundary'){
    if(row.expected==='retake'){message('Сначала выберите UC1 или UC2.',true);return}
    before();
    if(idx>=0){drag=idx;canvas.setPointerCapture(e.pointerId)}
    else{
      const k=poly.length>2?poly.findIndex((v,i)=>distance(p,v,poly[(i+1)%poly.length])<8):-1;
      if(k<0)poly.push(p);else poly.splice(k+1,0,p);
    }
  }else if(!start){start=p;point=null}
  else{
    before();
    if(tool==='walls')row.walls.push([start,p]);
    else row.negative.push([Math.min(start[0],p[0]),Math.min(start[1],p[1]),Math.max(start[0],p[0]),Math.max(start[1],p[1])]);
    start=null;
  }
  draw();
};
canvas.onpointermove=e=>{if(drag!=null){row.boundary[drag]=pos(e);draw()}else if(start){point=pos(e);draw()}};
canvas.onpointerup=canvas.onpointercancel=()=>{drag=null};
$('undo').onclick=()=>{
  if(edits.length){Object.assign(row,edits.pop());$('expected').value=row.expected;start=null;changed();draw()}
};
$('clear').onclick=()=>{
  const tool=$('tool').value;
  if(tool==='delete'){message('Выберите слой для очистки.',true);return}
  if(row[tool].length&&confirm('Очистить выбранный слой? Правку можно отменить.')){before();row[tool]=[];start=null;draw()}
};
function setMode(mode){
  start=null;$('tool').value=mode;$('tip').textContent=tips[mode];canvas.title=tips[mode];
  for(const b of document.querySelectorAll('[data-mode]'))b.setAttribute('aria-pressed',String(b.dataset.mode===mode));
  draw();
}
for(const b of document.querySelectorAll('[data-mode]'))b.onclick=()=>setMode(b.dataset.mode);
$('help').onclick=()=>$('guide').showModal();
$('dismiss').onclick=()=>$('guide').close();
$('compare').onclick=()=>{
  function preview(r,figure=document.createElement('figure')){
    const img=new Image(), caption=document.createElement('figcaption');
    img.alt=r.id;img.loading='lazy';img.src='/photo/'+r.id;
    caption.textContent=r.id+(r.split==='train'?' · обучение':'');
    figure.replaceChildren(img,caption);
    return figure;
  }
  preview(row,$('current'));
  const rest=rows.filter(r=>r.id!==row.id);
  rest.sort((a,b)=>Number(b.split==='train')-Number(a.split==='train'));
  $('others').replaceChildren(...rest.map(r=>preview(r)));
  $('gallery').showModal();$('others').scrollTop=0;
};
$('closeGallery').onclick=()=>$('gallery').close();
$('gallery').onclose=()=>{$('current').replaceChildren();$('others').replaceChildren()};
$('show').onchange=draw;
document.addEventListener('keydown',e=>{
  if($('guide').open || $('gallery').open || e.target.matches('input,textarea,select') || busy)return;
  if(e.key==='Escape'){start=null;draw()}
  if(e.key==='ArrowRight')$('next').click();
  if(e.key==='ArrowLeft')$('prev').click();
  if((e.metaKey||e.ctrlKey)&&e.code==='KeyZ'){e.preventDefault();$('undo').click()}
});
$('plus').onclick=()=>{zoom=Math.min(5,zoom+.5);fit()};
$('minus').onclick=()=>{zoom=Math.max(1,zoom-.5);fit()};
$('fit').onclick=()=>{zoom=1;fit()};
new ResizeObserver(fit).observe($('viewport'));
$('prev').onclick=()=>{const v=options();load(v[v.findIndex(r=>r.id===row.id)-1])};
$('next').onclick=()=>{const v=options();load(v[v.findIndex(r=>r.id===row.id)+1])};
$('filter').onchange=()=>{list();const v=options();if(v.length&&!dirty)load(v.find(r=>r.id===row.id)||v[0])};
for(const name of fields)$(name).oninput=()=>{
  if(name==='expected'){
    if($('expected').value==='retake'&&row.boundary.length){
      if(!confirm('Для пересъёмки нужен пустой контур. Убрать его?')){$('expected').value=row.expected;return}
      before();row.boundary=[];draw();
    }else before();
  }
  row[name]=$(name).value;changed();
};
$('checked').onchange=$('groups').onchange=ready;
async function save(action){
  if(busy)return;
  let next;
  busy=true;ready();
  document.querySelector('main').inert=true;
  try{
    const response=await fetch('/save',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({...row,action,checked:$('checked').checked,groups:$('groups').checked})});
    const result=await response.json();
    if(!response.ok)throw Error(result.error);
    rows[rows.findIndex(r=>r.id===row.id)]=result;row=copy(result);dirty=false;edits=[];
    $('checked').checked=$('groups').checked=false;list();
    message(result.approved?'Проверка записана.':'Черновик сохранён на Mac.');
    if(result.approved&&['lab','extra'].includes($('filter').value)){
      const v=options(),i=v.findIndex(r=>r.id===row.id);
      next=v.slice(i+1).concat(v.slice(0,i)).find(r=>!r.approved);
      if(rows.filter(r=>r.approved&&r.split!=='train').length>=30){
        next=null;message('30 пар набрано. Проверьте состав выборки.');
      }
    }
  }catch(e){message(e.message,true)}
  finally{busy=false;document.querySelector('main').inert=false;ready();if(next)load(next)}
}
$('approve').onclick=()=>save('approve');$('draft').onclick=()=>save('draft');
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=''}};
fetch('/rows').then(v=>v.json()).then(data=>{
  rows=data.rows;fixed=data.fixed;queue=data.queue;load(options().find(r=>!r.approved)||options()[0]||rows[0]);
}).catch(e=>message('Ошибка загрузки. '+e.message,true));
