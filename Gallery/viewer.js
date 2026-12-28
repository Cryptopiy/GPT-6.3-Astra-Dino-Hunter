'use strict';
const $=id=>document.getElementById(id);
let lang=0,edition='e24',mode='pairs',filtered=[],cursor=0,translated=false;
const t=(ru,en)=>lang?en:ru;
const clear=e=>e.replaceChildren();
const list=()=>mode==='style'?data.style:data[edition][mode];
const names={ankylosaurus:'Анкилозавр',deinonychus:'Дейноних',gallimimus:'Галлимим',trex:'Тираннозавр',pachy:'Пахицефалозавр',pachycephalosaurus:'Пахицефалозавр',para:'Паразауролоф',parasaurolophus:'Паразауролоф',tri:'Трицератопс',triceratops:'Трицератопс',drink:'водопой',eye:'глаз',head:'голова',river:'река',scope:'прицел',side:'вид сбоку',slope:'склон',trophy:'трофей',aspen:'осины',autumn:'осень',summer:'лето',bullet:'пуля',flight:'полёт',camp:'лагерь',day:'день',embers:'угли',fire:'костёр',menu:'меню',night:'ночь',table:'стол',tent:'палатка',creek:'ручей',fall:'падение',freeze:'настороженность',headside:'профиль головы',pounce:'прыжок',profile:'профиль',stream:'ручей',trail:'след',field:'поле',index:'оглавление',journal:'журнал',forest:'лес',winter:'зима',fp:'от первого лица',bolt:'затвор',carry:'переноска',case:'гильза',inspect:'осмотр',loading:'заряжание',prescope:'перед прицеливанием',raise:'вскидка',recoil:'отдача',run:'бег',flock:'стая',meadow:'луг',lake:'озеро',fog:'туман',morning:'утро',clear:'ясно',storm:'гроза',light:'свет',blue:'сумерки',hour:'час',shade:'тень',noon:'полдень',rain:'дождь',snow:'снег',sunset:'закат',dome:'купол',feed:'кормление',water:'вода',crest:'гребень',rare:'редкий окрас',rear:'стойка',ridge:'хребет',shore:'берег',dawn:'рассвет',rifle:'винтовка',right:'справа',style:'стиль',yawn:'зевок',ford:'брод',charge:'атака',climb:'подъём',young:'детёныш',ui:'интерфейс',controls:'управление',title:'заставка',evening:'вечер',shallows:'мелководье',wade:'переход вброд'};
function title(r){
 if(r.title)return r.title[lang];
 const raw=(r.game||r.path).split('/').pop().replace(/(_game)?\.[^.]+$/,'');
 let s=raw.replaceAll('_',' ');
 if(r.game&&!lang)s=raw.split('_').map(x=>names[x]||x).join(' · ');
 if(lang)s=s.replace(/\btrex\b/g,'T. rex').replace(/\bfp\b/g,'First person').replace(/\bpachy\b/g,'Pachycephalosaurus').replace(/\bpara\b/g,'Parasaurolophus').replace(/\btri\b/g,'Triceratops');
 return s[0].toUpperCase()+s.slice(1);
}
const btn=(id,f)=>$(id).addEventListener('click',f);
const link=path=>{
 const sections=path.replaceAll('\\','/').split('/');
 if(!['References','Style','Pairs','Work','Assets','Source_Assets','_scratch'].includes(sections[0])||sections.some(s=>!s||s==='..'||s==='.'||s.includes(':')))return null;
 return '../Game-'+edition.slice(1)+'h/'+sections.map(encodeURIComponent).join('/');
};
function figure(path,cap){
 const fig=document.createElement('figure'),box=document.createElement('a'),img=document.createElement('img'),label=document.createElement('figcaption');
 const href=link(path);
 if(!href)return;
 box.href=href;box.target='_blank';box.rel='noopener';
 img.alt=cap;img.decoding='async';
 img.onerror=()=>{
  if(!fig.isConnected)return;
  box.removeAttribute('href');
  box.textContent=t('Файл хранится в релизе','Available in release data');
  $('hint').hidden=false;
 };
 label.textContent=cap+' · '+path;
 box.append(img);fig.append(box,label);$('images').append(fig);img.src=href;
}
function show(){
 const row=filtered[cursor];
 document.querySelectorAll('#items button').forEach((el,i)=>el.classList.toggle('on',i===cursor));
 $('prev').disabled=cursor<=0;
 $('next').disabled=cursor>=filtered.length-1;
 $('hint').hidden=true;
 $('hint').textContent=t('Для просмотра остальных изображений распакуйте архивы Art в папку своей игры. Инструкция в Downloads/README.md.','For more images, extract the Art ZIPs into your game folder. See Downloads/README.md.');
 clear($('images'));clear($('inputs'));
 $('tag').textContent='';$('prompt').textContent='';
 $('goto').hidden=true;$('version').hidden=true;$('copy').hidden=true;
 if (!row){$('title').textContent=t('Совпадений нет','No matches');return;}
 $('title').textContent=title(row);
 const p=mode==='pairs'?data[edition].prompts[row.prompt]:row;
 $('tag').textContent=edition.slice(1)+'h   /   '+(cursor+1)+' · '+filtered.length+(p&&p.n?'    /    #'+p.n+'   '+p.model:'');
 figure(row.path,t('Ориентир','Reference'));
 if(row.game)figure(row.game,t('Игра','Game'));
 if(!p)return;
 $('goto').hidden=mode!=='pairs';
 $('goto').textContent=t('К записи журнала','Open ledger entry');
 $('version').hidden=!p.translation;
 $('version').textContent=translated?t('Оригинал','Original'):p.lang==='en'?'English · machine translation':'Русский · машинный перевод';
 $('prompt').textContent=translated&&p.translation?p.translation:p.original;
 $('copy').hidden=false;$('copy').textContent=t('Копировать промпт','Copy prompt');
 if(p.inputs&&p.inputs.length){
  const label=document.createElement('small');label.textContent=t('Исходные изображения','Input images');$('inputs').append(label);
  for(const path of p.inputs){
   const href=link(path);
   if(!href)continue;
   const a=document.createElement('a');a.textContent=path;a.target='_blank';a.rel='noopener';a.href=href;$('inputs').append(a);
  }
 }
}
function select(i){
 cursor=Math.max(0,Math.min(filtered.length-1,i));translated=false;show();
 const item=$('items').children[cursor];if(item)item.scrollIntoView({block:'nearest'});
 document.querySelector('main').scrollTop=0;
}
function build(focus){
 for(const id of ['ru','en','e24','e48','prompts','style','pairs']){
  const on=[t('ru','en'),edition,mode].includes(id);
  $(id).classList.toggle('on',on);$(id).setAttribute('aria-pressed',String(on));
 }
 $('brand').textContent=t('АРХИВ ПРОЕКТА','PROJECT ARCHIVE');
 $('style').textContent=t('Стиль','Style');
 $('pairs').textContent=t('Сравнения','Comparisons');
 $('prompts').textContent=t('Промпты','Prompts');
 $('find').placeholder=t('Поиск по архиву','Search archive');
 $('find').setAttribute('aria-label',$('find').placeholder);
 document.documentElement.lang=t('ru','en');
 const q=$('find').value.trim().toLowerCase();
 filtered=list().filter(r=>!q||[r.path,r.source,r.game,r.original,r.translation,r.model,title(r),r.n].join(' ').toLowerCase().includes(q));
 $('count').textContent=filtered.length+' / '+list().length;
 const group=document.createDocumentFragment();
 filtered.forEach((r,i)=>{
  const el=document.createElement('button'),prefix=document.createElement('span');
  prefix.textContent=(r.n?'#'+r.n+' · ':'')+(r.game?t('Сравнение','Comparison'):r.path.split('/').slice(0,-1).join(' / '));
  el.append(prefix,document.createTextNode(title(r)));
  el.onclick=()=>select(i);group.append(el);
 });
 $('items').replaceChildren(group);
 select(Math.max(0,filtered.indexOf(focus)));
}
function tab(m){mode=m;$('find').value='';build();}
for(const id of ['e24','e48'])btn(id,()=>{edition=id;tab(mode);});
for(const id of ['prompts','style','pairs'])btn(id,()=>tab(id));
for(const id of ['ru','en'])btn(id,()=>{lang=id==='en'?1:0;build(filtered[cursor]);});
btn('prev',()=>select(cursor-1));btn('next',()=>select(cursor+1));
btn('goto',()=>{const p=data[edition].prompts[filtered[cursor].prompt];mode='prompts';$('find').value='';build(p);});
btn('version',()=>{translated=!translated;show();});
btn('copy',async()=>{
 const node=$('prompt');
 try{await navigator.clipboard.writeText(node.textContent);$('copy').textContent=t('Скопировано','Copied');}
 catch{
  const range=document.createRange();range.selectNodeContents(node);const sel=window.getSelection();
  sel.removeAllRanges();sel.addRange(range);$('copy').textContent='Ctrl + C';
 }
});
$('find').oninput=()=>build();
document.addEventListener('keydown',e=>{
 if(e.target===$('find'))return;
 if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();select(cursor+(e.key==='ArrowRight'?1:-1));}
});
build();
