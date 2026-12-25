'use strict';
const $ = id => document.getElementById(id);
const canvas = $('canvas'), ctx = canvas.getContext('2d');
const eye=$('eye');
const fields = ['expected','split','apartment','series','source','edge','note'];
let rows=[], queue=[], fixed={}, row, image, edits=[], start, drag, point, zoom=1, dirty=false, busy=false;
let original=false, holding=false, eyePress=null, filterValue=$('filter').value;
let viewWidth=0, viewHeight=0, drawing=false, pendingMove=null;
let zoneEditing=false;
const visible={boundary:true,unknown:true};
const copy = v => structuredClone(v);
const tips = {
  boundary:'Тяни синюю точку или нажми на линию, чтобы добавить точку. После очистки ставь точки по порядку и нажми первую для завершения.',
  unknown:'Тяни жёлтый угол, чтобы изменить наклон, или середину, чтобы сдвинуть зону. Esc возвращает к контуру.',
  delete:'Нажми на вершину, отрезок стены или прямоугольник помехи для удаления.',
  walls:'Два щелчка задают начало и конец отрезка по штриху стены. Esc отменяет первую точку.',
  negative:'Двумя щелчками укажи углы области с подписями или другими помехами. Не захватывай стены.'
};
function canClear(){
  const mode=$('tool').value;
  return image&&!original&&!holding&&['boundary','walls','negative'].includes(mode)
    &&(mode!=='boundary'||visible.boundary)&&row[mode].length>0;
}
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
  $('total').textContent=done+' из 30';
  $('progress').max=30;
  $('progress').value=done;
  const items=options();
  $('list').replaceChildren(...items.map(r=>{
    const b=document.createElement('button');
    b.textContent=r.id;
    b.title=r.id+' · '+(r.split==='reserve'?'Резерв':r.split)+' · '+(r.approved?'Проверено':r.version?'Есть правки':'Черновик');
    const thumb=new Image();
    thumb.alt='';thumb.loading='lazy';thumb.src='/photo/'+r.id;
    b.prepend(thumb);
    if(r.id===row?.id)b.setAttribute('aria-current','true');
    const mark=document.createElement('span');mark.className='file-mark';
    mark.classList.toggle('edited',r.version>0&&!r.approved);mark.classList.toggle('accepted',r.approved);b.append(mark);b.classList.toggle('active',r.id===row?.id);
    b.onclick=()=>load(r);return b;
  }));
  if(!items.length)$('list').textContent='Нет планов';
  const i=items.findIndex(v=>v.id===row?.id);
  $('list').querySelector('.active')?.scrollIntoView({block:'nearest',inline:'nearest'});
  $('prev').disabled=i<=0;$('next').disabled=i>=items.length-1;
}
function ready(){
  if(!row)return;
  const retake=row.expected==='retake', train=row.split==='train';
  const accepted=row.approved&&!dirty;
  const shapeReady=retake ? !row.boundary.length : row.boundary.length>=3;
  const outline=accepted||($('checked').checked&&shapeReady);
  const balcony=retake||!!row.balcony;
  const groups=accepted||$('groups').checked;
  $('outlineTitle').textContent=retake?'Качество снимка':train?'Стены и помехи':'Граница квартиры';
  $('checkLabel').textContent=retake?'Нужна пересъёмка':train?'Стены и помехи проверены':'Синий контур верный';
  $('checked').disabled=accepted||!shapeReady||!image;
  $('groups').disabled=accepted||!image;
  $('balconyLabel').hidden=retake;
  $('compareNumber').textContent=retake?'2':'3';
  for(const button of document.querySelectorAll('[data-balcony]')){
    button.setAttribute('aria-pressed',String(row.balcony===button.dataset.balcony));
  }
  const steps=[['outlineStep',outline],['balconyLabel',balcony],['duplicatesStep',groups]];
  let pending=true;
  for(const [id,done] of steps){
    $(id).classList.toggle('done',done);
    $(id).classList.toggle('active',pending&&!done);
    if(!done)pending=false;
  }
  $('context').textContent=row.note.trim()||row.edge.trim()||'Сверь план с оригиналом.';
  $('draft').disabled=busy||!dirty||!image;
  eye.disabled=busy||!image;
  $('undo').disabled=!edits.length||original||holding;
  $('clear').disabled=!canClear();
  const need=!image?'Загружаю снимок…':
    !row.edge.trim()?'Укажи особенность в данных плана.':
    row.split==='reserve'?'Выбери dev или blind в данных плана.':
    !shapeReady?'Обведи всю квартиру по внешним стенам.':
    !outline?(retake?'Проверь, нужна ли пересъёмка.':train?'Сверь стены и помехи.':'Проверь общий контур, без обводки комнат.'):
    !balcony?'Укажи, где балкон, или выбери «Нет».':
    !groups?'Сравни планы и проверь повторы.':'';
  $('approve').disabled=busy||accepted||!!need;
  $('approve').title=accepted?'Проверка уже записана':need||'Записать личное решение';
  $('state').className=dirty?'edited':accepted?'accepted':'';
  $('state').textContent=dirty?'Есть правки':accepted?'Проверен':row.version?'Сохранён':'Черновик';
  message(busy?'Сохраняю…':accepted?'Проверка записана на Mac.':
    row.approved&&dirty?'Сохранение черновика снимет подтверждение.':
    need||'Проверки отмечены. Можно подтвердить.');
}
function changed(what='shape'){
  if(!dirty&&row.approved)$('checked').checked=$('groups').checked=false;
  dirty=true;
  if(what==='shape'||what==='expected')$('checked').checked=false;
  if(['apartment','series','source','split'].includes(what))$('groups').checked=false;
  ready();
}
function setView(showOriginal){
  original=showOriginal;
  const plain=original||holding;
  // Keep a wrapped legend from resizing or shifting the photo during comparison.
  const bar=$('legend');
  if(plain&&!bar.style.height)bar.style.height=bar.getBoundingClientRect().height+'px';
  if(!plain)bar.style.height='';
  canvas.style.cursor='';
  eye.classList.toggle('plain',plain);
  eye.setAttribute('aria-label',plain?'Показать разметку':'Скрыть разметку');
  canvas.classList.toggle('viewing',plain);
  for(const b of document.querySelectorAll('[data-mode]'))b.disabled=plain||(b.dataset.mode==='unknown'&&!zoneEditing);
  $('undo').disabled=plain||!edits.length;
  $('clear').disabled=!canClear();
  draw();
}
function legend(){
  const plain=original||holding;
  const zones=$('tool').value==='unknown';
  $('lineKey').hidden=plain||row.expected==='retake';
  $('zoneKey').hidden=plain||!row.unknown.length;
  $('wallKey').hidden=$('noiseKey').hidden=plain||row.split!=='train';
  $('viewHint').textContent=plain?(holding?'Отпусти пробел, чтобы вернуть разметку':'Оригинал · разметка скрыта'):
    row.expected==='retake'?'При пересъёмке контур не нужен':drawing&&!zones&&visible.boundary?'Ставь точки по порядку. Нажми первую, чтобы завершить.':'';
}
function layerControls(){
  for(const b of document.querySelectorAll('[data-eye]')){
    const key=b.dataset.eye;
    b.setAttribute('aria-pressed',String(visible[key]));
    b.title=(visible[key]?'Скрыть ':'Показать ')+(key==='unknown'?'спорные зоны':'контур');
  }
  const mode=$('tool').value;
  for(const b of document.querySelectorAll('[data-mode]')){
    b.setAttribute('aria-pressed',String(b.dataset.mode===mode&&visible[mode]!==false));
  }
  $('balconyHint').textContent=mode==='unknown'&&visible.unknown?tips.unknown:
    row.unknown.length&&zoneEditing&&visible.unknown?'Нажми на жёлтый пунктир, чтобы поправить зону.':'Выбор не сдвигает синюю линию.';
  $('clear').disabled=!canClear();
}
function load(r){
  if(!r||busy||(dirty&&!confirm('Перейти без сохранения правок?')))return false;
  row=copy(r);row.unknown??=[];zoom=1;edits=[];dirty=false;start=drag=point=null;image=null;
  visible.boundary=visible.unknown=true;
  if(row.split==='reserve'&&['lab','extra'].includes($('filter').value))row.split='blind';
  $('metadata').open=$('extras').open=false;
  $('extras').parentElement.scrollTop=0;
  drawing=row.boundary.length<3;
  pendingMove=eyePress=null;holding=false;
  for(const name of ['walls','negative'])document.querySelector('[data-mode='+name+']').hidden=row.split!=='train';
  $('title').textContent=row.id;$('size').textContent=row.size.join(' × ')+' px';
  for(const name of fields)$(name).value=row[name];
  $('split').disabled=!!fixed[row.id];$('split').querySelector('[value=train]').disabled=!fixed[row.id];
  $('checked').checked=$('groups').checked=row.approved;
  setMode('boundary');setView(false);legend();
  message('');
  list();ready();$('list').querySelector('.active')?.scrollIntoView({block:'nearest',inline:'nearest'});
  canvas.width=1;canvas.height=1;canvas.style.width='1px';canvas.style.height='1px';
  const photo=new Image();
  const requested=row;
  photo.onload=()=>{if(row===requested){image=photo;fit();ready()}};
  photo.onerror=()=>{if(row===requested)message('Не удалось открыть оригинал',true)};
  photo.src='/photo/'+r.id;
  return true;
}
function fit(){
  if(!image)return;
  const box=$('viewport'),[w,h]=row.size;
  const scale=Math.min((box.clientWidth-24)/w,(box.clientHeight-24)/h)*zoom;
  viewWidth=Math.max(1,Math.round(w*scale));viewHeight=Math.max(1,Math.round(h*scale));
  const ratio=Math.min(window.devicePixelRatio||1,2,Math.sqrt(12000000/(viewWidth*viewHeight)));
  canvas.width=Math.round(viewWidth*ratio);canvas.height=Math.round(viewHeight*ratio);
  canvas.style.width=viewWidth+'px';canvas.style.height=viewHeight+'px';
  ctx.setTransform(canvas.width/viewWidth,0,0,canvas.height/viewHeight,0,0);
  $('minus').disabled=zoom<=1;$('plus').disabled=zoom>=5;
  $('fit').title='Вписать в окно · '+Math.round(100*zoom)+'%'; draw();
}
function draw(){
  if(!image)return;
  const w=viewWidth,h=viewHeight,s=w/row.size[0],t=h/row.size[1];
  ctx.drawImage(image,0,0,w,h);
  legend();
  if(original||holding)return;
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
  const zones=$('tool').value==='unknown';
  if(visible.unknown){
    ctx.setLineDash([5,4]);
    for(const box of row.unknown)line(corners(box),'#ae8000',true);
    ctx.setLineDash([]);
  }
  if(row.split==='train'){
    for(const box of row.negative)rect(box,'#be2374');
    for(const wall of row.walls)line(wall,'#e9610c');
  }
  if(visible.boundary){
    line(row.boundary,'#0060fa',true);
    if(!zones)for(const vertex of row.boundary)dot(vertex,'#0060fa');
  }
  if(zones&&visible.unknown)for(const box of row.unknown)for(const corner of corners(box))dot(corner,'#ae8000');
  if(start){dot(start,'#e9610c');if(point)line([start,point],'#e9610c')}
}
function pos(e){
  const b=canvas.getBoundingClientRect();
  return row.size.map((v,k)=>Math.min(v-1,Math.max(0,Math.round(v*(k?e.clientY-b.top:e.clientX-b.left)/(k?b.height:b.width)))));
}
function distance([x,y],[a,b],[u,v]=[a,b]){
  const X=u-a,Y=v-b, q=Math.max(0,Math.min(1,((x-a)*X+(y-b)*Y)/(X*X+Y*Y||1)));
  return Math.hypot(x-a-X*q,y-b-Y*q)*viewWidth/row.size[0];
}
// Keep unedited rectangles in their original form. Only a drag creates a quadrilateral.
function corners(box){
  if(Array.isArray(box[0]))return box;
  const [x,y,u,v]=box;
  return [[x,y],[u,y],[u,v],[x,v]];
}
function side([x,y],[u,v],[a,b]){
  return (u-x)*(b-y)-(v-y)*(a-x);
}
function zoneAt(p){
  if(!visible.unknown||!zoneEditing)return null;
  for(const [index,box] of row.unknown.entries()){
    const points=corners(box);
    const corner=points.findIndex(v=>distance(p,v)<10);
    if(corner>=0||points.some((v,i)=>distance(p,v,points[(i+1)%4])<6)||
       points.every((v,i)=>side(v,points[(i+1)%4],p)>=0)){
      return {index,corner,points,origin:p};
    }
  }
  return null;
}
function movedZone({points,corner,origin},p){
  const delta=p.map((value,k)=>{
    const coords=(corner<0?points:[points[corner]]).map(v=>v[k]);
    return Math.max(-Math.min(...coords),Math.min(value-origin[k],row.size[k]-1-Math.max(...coords)));
  });
  const result=points.map((v,i)=>corner<0||i===corner?v.map((c,k)=>c+delta[k]):v);
  return result.every((v,i)=>side(v,result[(i+1)%4],result[(i+2)%4])>0)?result:null;
}
function before(what='shape'){
  edits.push(copy({boundary:row.boundary,unknown:row.unknown,walls:row.walls,negative:row.negative,expected:row.expected,drawing,what}));
  if(edits.length>80)edits.shift();changed(what);
}
canvas.onpointerdown=e=>{
  if(!image||busy||original||holding||drag!=null||e.button!==0||!e.isPrimary)return;
  const p=pos(e),tool=$('tool').value,poly=row.boundary;
  const idx=visible.boundary?poly.findIndex(v=>distance(p,v)<10):-1;
  const nearLine=visible.boundary&&poly.some((v,i)=>distance(p,v,poly[(i+1)%poly.length])<8);
  if(tool==='unknown'||(tool==='boundary'&&!drawing&&idx<0&&!nearLine)){
    const hit=zoneAt(p);
    if(hit){
      setMode('unknown');drag=hit;pendingMove=p;canvas.setPointerCapture(e.pointerId);
      return;
    }
    if(tool==='unknown'){message('Тяни жёлтый угол. Чтобы вернуться к контуру, нажми Esc.');return}
  }
  if(tool==='delete'){
    const wall=row.walls.findIndex(w=>distance(p,...w)<9);
    const box=row.negative.findIndex(([a,b,c,d])=>a<=p[0]&&p[0]<=c&&b<=p[1]&&p[1]<=d);
    if(idx>=0){before();poly.splice(idx,1);drawing=poly.length<3}
    else if(row.split==='train'&&wall>=0){before();row.walls.splice(wall,1)}
    else if(row.split==='train'&&box>=0){before();row.negative.splice(box,1)}
  }else if(tool==='boundary'){
    if(!visible.boundary){message('Нажми «Контур квартиры», чтобы вернуть синюю линию.');return}
    if(row.expected==='retake'){message('Сначала выберите UC1 или UC2.',true);return}
    if(drawing&&idx===0&&poly.length>=3){drawing=false;draw();ready();return}
    if(idx>=0){drag=idx;pendingMove=p;canvas.setPointerCapture(e.pointerId)}
    else if(drawing){before();poly.push(p)}
    else{
      const k=poly.findIndex((v,i)=>distance(p,v,poly[(i+1)%poly.length])<8);
      if(k<0){message('Тяни синюю точку или нажми на линию, чтобы добавить точку.');return}
      before();poly.splice(k+1,0,p);
    }
  }else if(!start){start=p;point=null}
  else{
    before();
    if(tool==='walls')row.walls.push([start,p]);
    else row.negative.push([Math.min(start[0],p[0]),Math.min(start[1],p[1]),Math.max(start[0],p[0]),Math.max(start[1],p[1])]);
    start=null;
  }
  draw();if(dirty)ready();
};
canvas.onpointermove=e=>{
  if(!e.isPrimary||!image||busy||original||holding)return;
  if(drag!=null){
    const p=pos(e);
    if(pendingMove&&distance(p,pendingMove)<2)return;
    if(typeof drag==='object'){
      const zone=movedZone(drag,p);
      if(!zone)return;
      if(pendingMove){
        if(zone.every(([x,y],i)=>x===drag.points[i][0]&&y===drag.points[i][1]))return;
        before('unknown');pendingMove=null;
      }
      row.unknown[drag.index]=zone;
    }else{
      if(pendingMove){before();pendingMove=null}
      row.boundary[drag]=p;
    }
    draw();
  }else if(start){point=pos(e);draw()}
  else{
    const tool=$('tool').value,p=pos(e);
    const onBlue=tool==='boundary'&&visible.boundary&&row.boundary.some(v=>distance(p,v)<10);
    const hit=tool==='unknown'||(tool==='boundary'&&!drawing&&!onBlue)?zoneAt(p):null;
    canvas.style.cursor=onBlue||hit?.corner>=0?'grab':hit?'move':tool==='unknown'?'default':'';
  }
};
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=()=>{drag=pendingMove=null};
$('undo').onclick=()=>{
  if(edits.length&&drag==null){
    const {drawing:wasDrawing,what,...snapshot}=edits.pop();
    drawing=wasDrawing;Object.assign(row,snapshot);$('expected').value=row.expected;
    start=null;changed(what);draw();
  }
};
$('clear').onclick=()=>{
  const tool=$('tool').value;
  if(!canClear())return;
  if(row[tool].length&&confirm('Очистить выбранный слой? Правку можно отменить.')){before();row[tool]=[];if(tool==='boundary')drawing=true;start=null;draw();ready()}
};
function setMode(mode){
  if(mode==='unknown'&&!zoneEditing)return;
  if(Object.hasOwn(visible,mode))visible[mode]=true;
  canvas.style.cursor='';
  start=null;$('tool').value=mode;$('tip').textContent=tips[mode];
  layerControls();draw();
}
for(const b of document.querySelectorAll('[data-mode]'))b.onclick=()=>setMode(b.dataset.mode);
for(const b of document.querySelectorAll('[data-eye]'))b.onclick=()=>{
  const layer=b.dataset.eye;
  visible[layer]=!visible[layer];
  if(visible[$('tool').value]===false){
    if(visible.boundary)setMode('boundary');
    else if(visible.unknown&&row.unknown.length)setMode('unknown');
  }
  layerControls();draw();
};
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
  $('others').replaceChildren(...rest.map(r=>{
    const button=document.createElement('button');
    const figure=preview(r);
    button.append(...figure.childNodes);
    button.title='Сравнить с '+r.id;
    button.onclick=()=>{
      preview(r,$('candidate'));
      $('candidate').hidden=$('backGallery').hidden=false;
      $('others').hidden=true;
      $('current').parentElement.classList.add('paired');
      $('galleryTip').textContent='Сравни расположение комнат, входа и окон.';
      $('backGallery').focus();
    };
    return button;
  }));
  galleryGrid();
  $('gallery').showModal();$('others').scrollTop=0;
};
function galleryGrid(){
  $('current').parentElement.classList.remove('paired');
  $('candidate').hidden=$('backGallery').hidden=true;
  $('others').hidden=false;
  $('galleryTip').textContent='Ищи ту же квартиру, в том числе зеркальную. Нажми на снимок, чтобы увеличить.';
}
$('backGallery').onclick=$('candidate').onclick=galleryGrid;
$('closeGallery').onclick=()=>$('gallery').close();
$('gallery').onclose=()=>{$('current').replaceChildren();$('others').replaceChildren()};
// Show the other view immediately. A tap keeps it, a hold only previews it.
eye.onpointerdown=e=>{
  if(eye.disabled||!e.isPrimary||e.button!==0||eyePress||holding||drag!=null)return;
  eye.setPointerCapture(e.pointerId);
  eyePress={id:e.pointerId,at:e.timeStamp,previous:original};
  setView(!original);
};
function cancelEye(){
  if(!eyePress)return;
  const {previous}=eyePress;
  eyePress=null;setView(previous);
}
eye.onpointerup=e=>{
  if(e.pointerId!==eyePress?.id)return;
  const b=eye.getBoundingClientRect();
  const inside=e.clientX>=b.left&&e.clientX<=b.right&&e.clientY>=b.top&&e.clientY<=b.bottom;
  if(!inside||e.timeStamp-eyePress.at>=280)cancelEye();
  else eyePress=null;
};
eye.onpointercancel=eye.onlostpointercapture=e=>{if(e.pointerId===eyePress?.id)cancelEye()};
eye.oncontextmenu=e=>e.preventDefault();
eye.onclick=e=>{
  // Mouse and touch already switched on pointerdown. Preserve keyboard and assistive clicks.
  if(e.detail===0&&!eyePress&&!holding&&drag==null)setView(!original);
};
canvas.addEventListener('pointermove',e=>{
  if(e.pointerType!=='mouse'||original||holding)return;
  const dx=4*(e.offsetX/viewWidth-.5),dy=2*(e.offsetY/viewHeight-.5);
  $('pupil').setAttribute('transform',`translate(${dx.toFixed(1)} ${dy.toFixed(1)})`);
});
canvas.onpointerleave=()=>$('pupil').removeAttribute('transform');
const release=()=>{if(holding){holding=false;setView(original)}};
window.addEventListener('blur',()=>{cancelEye();release()});
document.addEventListener('keyup',e=>{if(e.code==='Space')release()});
document.addEventListener('keydown',e=>{
  if(eyePress){if(e.key==='Escape')cancelEye();return}
  if($('guide').open || $('gallery').open || e.target.matches('input,textarea,select') || busy)return;
  if(e.code==='Space'&&(e.target===eye||!e.target.matches('button,summary'))&&!original&&drag==null){
    e.preventDefault();if(!e.repeat){holding=true;setView(false)}return;
  }
  if(e.key==='Escape'&&drag==null){start=null;if($('tool').value==='unknown')setMode('boundary');else draw()}
  if(e.key==='ArrowRight'&&drag==null)$('next').click();
  if(e.key==='ArrowLeft'&&drag==null)$('prev').click();
  if((e.metaKey||e.ctrlKey)&&e.code==='KeyZ'){e.preventDefault();$('undo').click()}
});
$('plus').onclick=()=>{zoom=Math.min(5,zoom+.5);fit()};
$('minus').onclick=()=>{zoom=Math.max(1,zoom-.5);fit()};
$('fit').onclick=()=>{zoom=1;fit()};
new ResizeObserver(fit).observe($('viewport'));
$('prev').onclick=()=>{const v=options();load(v[v.findIndex(r=>r.id===row.id)-1])};
$('next').onclick=()=>{const v=options();load(v[v.findIndex(r=>r.id===row.id)+1])};
$('filter').onchange=()=>{
  const v=options();
  if(!v.length){$('filter').value=filterValue;message('В этом списке пока нет планов.');return}
  if(!load(v.find(r=>r.id===row.id)||v[0])){$('filter').value=filterValue;return}
  filterValue=$('filter').value;
};
for(const b of document.querySelectorAll('[data-balcony]'))b.onclick=()=>{
  row.balcony=row.balcony===b.dataset.balcony?'':b.dataset.balcony;
  changed('balcony');
};
for(const name of fields)$(name).oninput=()=>{
  if(name==='expected'){
    if($('expected').value==='retake'&&row.boundary.length){
      if(!confirm('Для пересъёмки нужен пустой контур. Убрать его?')){$('expected').value=row.expected;return}
      before();row.boundary=[];draw();
    }else before();
  }
  row[name]=$(name).value;
  if(name==='expected'){drawing=row.boundary.length<3;setMode('boundary')}
  changed(name);
};
$('checked').onchange=$('groups').onchange=ready;
async function save(action){
  if(busy||!row||$(action).disabled)return;
  let next;
  busy=true;ready();
  document.querySelector('main').inert=true;
  try{
    const response=await fetch('/save',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({...row,action,checked:$('checked').checked,groups:$('groups').checked})});
    const result=await response.json();
    if(!response.ok)throw Error(result.error);
    rows[rows.findIndex(r=>r.id===row.id)]=result;row=copy(result);dirty=false;edits=[];
    $('checked').checked=$('groups').checked=result.approved;list();
    message(result.approved?'Проверка записана.':'Черновик сохранён на Mac.');
    if(result.approved&&['lab','extra'].includes($('filter').value)){
      const v=options(),i=v.findIndex(r=>r.id===row.id);
      next=v.slice(i+1).concat(v.slice(0,i)).find(r=>!r.approved);
      if(rows.filter(r=>r.approved&&r.split!=='train').length>=30){
        next=null;message('30 пар набрано. Проверьте состав выборки.');
      }
    }
  }catch(e){message(e.message,true)}
  finally{
    const text=$('message').textContent,error=$('message').classList.contains('error');
    busy=false;document.querySelector('main').inert=false;ready();
    if(next)load(next);else message(text,error);
  }
}
$('approve').onclick=()=>save('approve');$('draft').onclick=()=>save('draft');
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=''}};
fetch('/rows').then(v=>v.json()).then(data=>{
  zoneEditing=data.zoneEditing===true;
  rows=data.rows;fixed=data.fixed;queue=data.queue;load(options().find(r=>!r.approved)||options()[0]||rows[0]);
}).catch(e=>message('Ошибка загрузки. '+e.message,true));
