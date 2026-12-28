// Run only in the local test copy built by pack.mjs with --check.
// Advance a deterministic clock to exercise the visible preview controls.
function confirmInMock(condition, label){if(!condition) throw Error(label)}
function hit(n){$(n).click()}
function readLevel(n){scrub.value=n;scrub.dispatchEvent(new Event("input"))}
let clock=100, ticks=0, work=0;

const calls=new Map();
stopClock();
performance.now=()=>clock;
const realSet=window.setTimeout,realClear=window.clearTimeout;
window.setTimeout=(callback,interval)=>{calls.set(++ticks,{callback,interval});return ticks};
window.clearTimeout=id=>calls.delete(id);
function nextTick(){
 const q=calls.get(timer); if(!q) throw Error('Missing frame');
 calls.delete(timer); clock+=q.interval;q.callback();work++;
 confirmInMock(calls.size<=1,'Two callbacks');
}
function untilQuiet(){let i=0;while(timer && i++<280)nextTick();confirmInMock(i<=280 && calls.size===0,'Scheduled while idle');return i}
console.log('Host reduced motion',reduced.matches);resetPreview();if(!motion) hit('waves');hit('courier');let coast=untilQuiet();confirmInMock(coast<=48,'Slow settlement');
hit('play');for(let i=0;i<25;i++)nextTick();
const frame=current.level;confirmInMock(frame>0&&frame<.2,'Not advancing');hit('toggle');confirmInMock(!timer&&current.paused&&calls.size===0,'Pause timer');
hit('toggle');confirmInMock(playing&&current.level===frame,'Resume jump');inView=false;visibility();confirmInMock(!timer && !calls.size,'Offscreen');inView=true;visibility();
hit('settings');confirmInMock(!timer&&calls.size===0,'Settings open');hit('close');
untilQuiet();
confirmInMock(done()&&$('sealCheck').getAttribute('display')==='inline'&&$('level').value==='100%','Finish');
hit('play');confirmInMock(playing&&current.level===0,'Replay');const frames=untilQuiet();confirmInMock(frames<=216&&done(),'Frame count');
hit('waves');hit('play');const calm=untilQuiet();confirmInMock(calm<=36,'Reduced motion');
hit('waves');readLevel(35);untilQuiet();confirmInMock(!done()&&current.level===.35,'Scrubber');
hit('switchLogo');confirmInMock($('dropMark').hidden&&!$('foldMark').hidden,'Logo');
filters[1].click();confirmInMock($('current').hidden&&!$('movie').hidden,'Paused filter');
$('movie').querySelector('button').click();confirmInMock(current.name==='Workshop.mp4'&&playing,'Switch active item');hit('toggle');
$('search').value='zzzz';$('search').oninput();confirmInMock(!$('empty').hidden,'Empty');
$('url').value='https://example.test/short.zip';$('linkForm').requestSubmit();
confirmInMock(current.name==='short.zip','Test link');clearTimeout(noticeTimer);$('notice').hidden=true;
$('url').value='not-a-link';$('linkForm').requestSubmit();confirmInMock(!$('notice').hidden&&$('notice').textContent.includes('http'),'Invalid link');
clearTimeout(noticeTimer);$('notice').hidden=true;
resetPreview();untilQuiet();$('url').blur();window.setTimeout=realSet;window.clearTimeout=realClear;
delete performance.now;
console.log(JSON.stringify({coast,frames,calm,work,idle:calls.size,width:$('app').clientWidth,heights:['.brand svg','.type svg','nav svg','.action .glyph','.action'].map(q=>Math.round(document.querySelector(q).getBoundingClientRect().height))}));
console.log("Folio checks passed");
