// Design interactions only. A pasted address supplies a sample name, never a request.
const filters=[...document.querySelectorAll('[data-filter]')];
let filter='all', focusBefore, noticeTimer;
let other={name:'Workshop.mp4',art:'video',level:.27,paused:true};
const title=document.querySelector('.work h1');
function refreshFilter() {
  const query=$('search').value.toLowerCase().trim();
  const states={current:$('current').dataset.status,movie:other.paused?'paused':'done',guide:'done'};
  let count=0;
  for(const [id,status] of Object.entries(states)) {
    const row=$(id);
    row.hidden=(filter!=='all' && status!==filter) || !row.querySelector('h2').textContent.toLowerCase().includes(query);
    if(!row.hidden) count++;
  }
  $('empty').hidden=count!==0;
  setText($('empty'),query?'No matching downloads':'No '+(filter==='paused'?'paused':'finished')+' downloads');
}
function selectFilter(value) {
  filter=value;
  filters.forEach(b=>{
    const selected=b.dataset.filter===value;
    b.setAttribute('aria-pressed',String(selected));
    if(selected) setText(title,b.textContent.trim());
  });
  refreshFilter();
}
function revealSample(){
  if($('current').hidden || filter!=='all'){
    $('search').value='';
    selectFilter('all');
  }
}
function note(text){
  clearTimeout(noticeTimer);
  setText($('notice'),text);
  $('notice').hidden=false;
  noticeTimer=setTimeout(()=>$('notice').hidden=true,2900);
}
function showPanel(heading,description,options=[]) {
  setText($('dialogTitle'),heading);
  const body=$('body');
  body.replaceChildren();
  if(description) {
    const detail=document.createElement('strong');
    detail.textContent=description;
    body.appendChild(detail);
  }
  for(const [label,action,selected] of options) {
    const button=document.createElement('button');
    button.textContent=label;
    if(selected) button.className='selected';
    button.onclick=()=>{closePanel();action()};
    body.appendChild(button);
  }
  focusBefore=document.activeElement;
  $('scrim').hidden=false;
  for(const el of document.querySelectorAll('aside,.work,.transport')) el.inert=true;
  visibility();
  $('close').focus();
}
function closePanel(){
  if($('scrim').hidden) return;
  $('scrim').hidden=true;
  for(const el of document.querySelectorAll('aside,.work,.transport')) el.inert=false;
  focusBefore?.focus();
  visibility();
}
$('close').onclick=closePanel;
$('scrim').onclick=e=>{if(e.target===$('scrim')) closePanel()};
document.addEventListener('keydown',e=>{if(e.key==='Escape') closePanel()});
function showFolder(name) {
  showPanel($('destination').textContent,name,[['Back to downloads',()=>{}]]);
}
$('change').onclick=()=>showPanel('Save new downloads to','',['Downloads','Desktop','Documents'].map(dir=>[
  dir,()=>setText($('destination'),dir),dir===$('destination').textContent
]));
function swapLogo(){
  $('dropMark').hidden=!$('dropMark').hidden;
  $('foldMark').hidden=!$('dropMark').hidden;
  $('switchLogo').setAttribute('aria-pressed',String($('dropMark').hidden));
}
$('switchLogo').onclick=swapLogo;
$('waves').onclick=()=>setWaves(!motion);
$('settings').onclick=()=>showPanel('Settings','',[
  [motion?'Turn off liquid motion':'Turn on liquid motion',()=>setWaves(!motion)],
  [$('courier').hidden?'Show the courier':'Hide the courier',()=>$('courier').hidden=!$('courier').hidden],
  ['Swap logo',swapLogo],['Reset preview',resetPreview]
]);
filters.forEach(b=>b.onclick=()=>selectFilter(b.dataset.filter));
$('search').oninput=refreshFilter;
function putArt(el,art){
  el.replaceChildren($('art-'+art).content.cloneNode(true));
}
function showQueue(){
  setText($('filename'),current.name);
  $('filename').title=current.name;
  putArt($('fileArt'),current.art);
  const row=$('movie');
  setText(row.querySelector('h2'),other.name);
  row.querySelector('h2').title=other.name;
  putArt(row.querySelector('.type'),other.art);
  setText(row.querySelector('.info > div'),other.paused?'Paused':'Finished');
  if(other.paused) setAction(row.querySelector('button'),'play','Resume');
  else setAction(row.querySelector('button'),'folder','Show in folder');
}
function focusFile(item) {
  if(item===other) {
    other={...current,paused:!done()};
  }
  current=item;
  showQueue();
  $('search').value='';
  selectFilter('all');
  start();
}
$('movie').querySelector('button').onclick=()=>{
  if(other.paused) focusFile(other);
  else showFolder(other.name);
};
$('guide').querySelector('button').onclick=()=>showFolder('Travel guide.pdf');
$('linkForm').onsubmit=e=>{
  e.preventDefault();
  let address;
  try{
    address=new URL($('url').value.trim());
    if(!['https:','http:'].includes(address.protocol)) throw Error();
  }catch{
    note('Paste a full http or https file link.');
    $('url').focus();
    return;
  }
  let name=address.pathname.split('/').pop() || address.hostname;
  try{name=decodeURIComponent(name)}catch{}
  const ext=name.split('.').pop().toLowerCase();
  const art=({mp4:'video',mkv:'video',mov:'video',zip:'zip',pdf:'pdf'})[ext];
  $('url').value='';
  focusFile({name,art:typeof art==='string'?art:'file',level:0,paused:false});
  note('Preview only. No file is downloaded.');
};
$('toggle').onclick=()=>{
  if(done()) showFolder(current.name);
  else if(current.paused){revealSample();start()}
  else pause();
};
$('play').onclick=()=>{
  revealSample();
  if(playing) pause();
  else start(!current.paused);
};
$('courier').onclick=()=>{
  if(done()) {revealSample();start(true)}
  else if(current.paused) {revealSample();start()}
  else if(motion) impulse(11);
  else note('Turn on Waves to see the liquid move.');
};
scrub.oninput=()=>{
  revealSample();
  seek(+scrub.value/100);
};
function resetPreview(){
  playing=false;settle();
  current={name:'Summer photos.zip',art:'zip',level:.6,paused:false};
  other={name:'Workshop.mp4',art:'video',level:.27,paused:true};
  $('search').value=$('url').value='';
  $('destination').textContent='Downloads';
  $('courier').hidden=false;
  if($('dropMark').hidden) swapLogo();
  setWaves(!reduced.matches);
  showQueue();paintState();selectFilter('all');
}
paintState();
// A single ripple when the design appears. No looping animation while idle.
setWaves(!reduced.matches);
