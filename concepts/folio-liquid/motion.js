// A short, user-controlled simulation. No network, persistent loop or physics library.
const $ = id => document.getElementById(id);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const meter = $('meter'), reading = $('reading'), scrub = $('scrub');
const paths = ['poolBack','poolFront','poolLight','meniscus','inkLevel','glimmer','beads'].map($);
const stepSeconds = 1/24;
const duration = 9;   // seconds of playback for a complete, accelerated preview
let current = {name:'Summer photos.zip', art:'zip', level:.60, paused:false};
let playing = false, inView = true, timer = 0, motion = !reduced.matches, last = 0;
let phase = .5, lean = 0, speed = 0, ripple = 0, previousPercent = -1;
const clamp = (x,lo,hi) => Math.max(lo, Math.min(hi,x));
const isCalm = () => !motion;
const onScreen = () => inView && !document.hidden && $('scrim').hidden;
const updating = () => playing || (!isCalm() && (ripple > .012 || Math.abs(lean) + Math.abs(speed)/10 > .015));
const done = () => current.level >= 1;
function setText(el,text) {
  if(el.textContent !== text) el.textContent = text;
}
function setAction(button,icon,label) {
  button.querySelector('use').setAttribute('href','#i-'+icon);
  setText(button.querySelector('span'),label);
}
function paintLevel(force=false) {
  const p = done() ? 100 : Math.min(99, Math.round(current.level*100));
  if(!force && previousPercent===p) return;
  previousPercent=p;
  const pct=p+'%';
  setText($('amount'),pct);
  setText($('level'),pct);
  meter.setAttribute('aria-valuenow',p);
  scrub.value=p;
  const left=Math.max(1,Math.ceil((1-current.level)*75));
  setText($('remaining'),current.paused ? 'Paused' : left+(left===1?' second left':' seconds left'));
}

// One small droplet and a slim bar. Both share the same damped displacement.
function drawLiquid() {
  const fill=current.level;
  const amp=isCalm() ? 0 : clamp((playing ? .69 : 0)+ripple*.76+Math.abs(lean)*.36,0,1);
  const tilt=isCalm()?0:clamp(lean,-1,1)*Math.min(1,fill*7,(1-fill)*7);
  const d=liquidPaths(fill,phase,amp);
  for (const [index,key] of ['back','front','shine'].entries()) {
    paths[index].setAttribute('d',d[key]);
    if(Math.abs(tilt)>.002) paths[index].setAttribute('transform','matrix(1 '+(.17*tilt).toFixed(3)+' 0 1 0 '+(-8.5*tilt).toFixed(2)+')');
    else paths[index].removeAttribute('transform');
  }
  // A curved leading edge with a thin, lighter rim in front.
  const x=600*fill;
  const range=Math.min(1,x/18,(600-x)/18);
  const roll=range*(Math.sin(phase)*amp*3+tilt*6);
  const bend=range*(5.5+2.9*Math.cos(phase)*amp);
  const y=12+range*amp*2.2*Math.sin(phase+.6);
  const paint=(edge,spread,bank,lip) => {
    const k=spread+lip;
    return 'M0 0H'+(edge-bank-k*.38).toFixed(2)+
      ' C'+(edge-bank+1.65*k).toFixed(2)+' 3 '+(edge+.6*k).toFixed(2)+' 9 '+edge.toFixed(2)+' '+y.toFixed(2)+
      ' S'+(edge+bank-1.65*k).toFixed(2)+' 21 '+(edge+bank+k*.38).toFixed(2)+' 24H0Z';
  };
  paths[3].setAttribute('d',paint(x+7*range,bend*.72,-roll*.65,-2.5*range));
  paths[4].setAttribute('d',paint(x,bend,roll,0));
  paths[5].setAttribute('d',x>32?'M10 4H'+(x-16).toFixed(1):'');
  paths[6].setAttribute('transform','translate('+(x-5+roll*.5).toFixed(1)+' '+(y-12).toFixed(1)+')');
  paths[6].setAttribute('opacity',fill>0&&fill<1?'1':'0');
}
function paintState() {
  const saved=done(), paused=current.paused;
  const status=saved?'done':paused?'paused':'active';
  $('current').dataset.status=status;
  reading.hidden=saved;
  $('complete').hidden=!saved;
  $('rate').hidden=paused;
  $('courier').title=saved?'Replay fill':paused?'Resume fill':'Tap for a ripple';
  $('courier').setAttribute('aria-label',$('courier').title);
  for(const [id,visible] of Object.entries({
    brightEyes: !paused&&!saved, restEyes: paused, happyEyes:saved, snore:paused,
    holdHand:!saved, waveHand:saved, sealCheck:saved
  })) $(id).setAttribute('display',visible?'inline':'none');
  if(saved) setAction($('toggle'),'folder','Show in folder');
  else if(paused) setAction($('toggle'),'play','Resume');
  else setAction($('toggle'),'pause','Pause');
  if(playing) setAction($('play'),'pause','Pause fill');
  else if(saved) setAction($('play'),'replay','Replay');
  else setAction($('play'),'play',paused?'Resume fill':'Play fill');
  paintLevel(true);
  drawLiquid();
  refreshFilter();
}
function stopClock() {
  clearTimeout(timer);
  timer=0;
  last=0;
}
function schedule() {
  if(timer || !updating() || !onScreen()) return;
  if(!last) last=performance.now();
  timer=setTimeout(tick,isCalm()?250:Math.ceil(stepSeconds*1000));
}
function visibility() {
  if(!onScreen()) stopClock();
  else schedule();
}
function settle() {
  stopClock();
  lean=0;speed=0;ripple=0;
}
function impulse(amount) {
  if(isCalm()||current.paused||done()) return;
  speed=clamp(speed+amount,-12,12);
  ripple=1;
  schedule();
}
function step(dt) {
  // Semi-implicit Euler with short steps keeps the spring stable on slow frames.
  let remaining=dt;
  while(remaining>0) {
    const h=Math.min(1/60,remaining);
    speed+=(-94*lean-6.1*speed)*h;
    lean+=speed*h;
    remaining-=h;
  }
  phase=(phase+dt*3.2)%(Math.PI*2);
  ripple*=Math.exp(-dt*2.35);
}
function tick() {
  timer=0;
  if(!onScreen()) {stopClock();return}
  const now=performance.now();
  const dt=clamp((now-last)/1000,0,.32);
  last=now;
  if(playing) {
    current.level=Math.min(1,current.level+dt/duration);
    if(done()) {
      playing=false;
      settle();
      paintState();
      return;
    }
    paintLevel();
  }
  if(!isCalm()) step(dt);
  if(!updating()) settle();
  drawLiquid();
  schedule();
}
function start(fromStart=false) {
  if(fromStart || done()) current.level=0;
  current.paused=false;
  playing=true;
  settle();
  paintState();
  impulse(7);
  schedule();
}
function pause() {
  if(done()) return;
  current.paused=true;
  playing=false;
  settle();
  paintState();
}
function seek(value) {
  const old=current.level;
  current.level=clamp(value,0,1);
  playing=false;
  if(done()) current.paused=false;
  if(done() || current.paused) settle();
  if(previousPercent===100 || done()) paintState();
  else {
    paintLevel();
    drawLiquid();
    setAction($('play'),'play',current.paused?'Resume fill':'Play fill');
  }
  impulse((current.level-old)*42);
}
function setWaves(enabled) {
  motion=enabled;
  $('waves').setAttribute('aria-pressed',String(enabled));
  setText($('waves'),enabled?'Waves on':'Waves off');
  settle();
  drawLiquid();
  if(enabled) impulse(8);
  schedule();
}
document.addEventListener('visibilitychange',visibility);
window.addEventListener('pagehide',stopClock);
window.addEventListener('pageshow',visibility);
reduced.addEventListener('change',()=>setWaves(!reduced.matches));
if('IntersectionObserver' in window) {
  const observer=new IntersectionObserver(entries=>{
    inView=entries[entries.length-1].isIntersecting;
    visibility();
  });
  observer.observe($('app'));
}
