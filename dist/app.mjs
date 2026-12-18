import {Arena,Learner,Episode,ACTIONS,evaluate,clamp} from './engine.mjs';
import {WorldRenderer} from './renderer.mjs';
import {CIRCUIT} from './circuit-data.mjs';
const $=id=>document.getElementById(id),KEY='fly-world-learning-v1';
let arena,agent,episode,renderer,playing=true,busy=false,learningSeed=100,angle=.68,view='orbit',selectedNeuron=null,noticeTimer;
const zoom=1;
let pose={x:0,z:0,yaw:0},from={...pose},target={...pose},accumulator=0,hold=0,simTime=0,last=0,uiTime=0,baseline=null,lastTest=null;
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;

function notify(message){$('notice').textContent=message;$('notice').hidden=false;clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>$('notice').hidden=true,5000);}
function load(){
  try{const s=JSON.parse(localStorage.getItem(KEY)||'null');if(s&&s.version===1&&Number.isInteger(s.seed)&&s.seed>=0&&s.seed<1e9){arena=new Arena(s.seed);agent=new Learner(s.agent);learningSeed=100+agent.episodes;return;}}
  catch{notify('Saved learning could not be read. Starting a fresh experiment.');}
  arena=new Arena(42);agent=new Learner();
}
function save(){try{localStorage.setItem(KEY,JSON.stringify({version:1,seed:arena.seed,agent:agent.serialize()}));$('save-status').textContent='Learning saved on this browser.';}catch{$('save-status').textContent='Browser storage unavailable. Learning lasts for this session.';}}
function begin(){episode=new Episode(arena,agent,{seed:learningSeed++});const x=episode.x-6,z=episode.z-6;pose={x,z,yaw:0};from={...pose};target={...pose};accumulator=0;hold=0;}
function step(){
  from={...pose};const result=episode.step();target={x:episode.x-6,z:episode.z-6,yaw:[Math.PI,Math.PI/2,0,-Math.PI/2][episode.action]};
  while(target.yaw-from.yaw>Math.PI){target.yaw-=Math.PI*2;}while(target.yaw-from.yaw< -Math.PI){target.yaw+=Math.PI*2;}
  if(result?.done){hold=1.3;save();}return result;
}

for(const a of ACTIONS){
  const direction=document.createElement('span');direction.textContent=a.name[0];direction.title=a.name;$('directions').append(direction);
  const row=document.createElement('div');row.className='action-row';row.innerHTML=`<span>${a.name}</span><div class="action-track"><div class="action-bar"></div></div><output>0.0</output>`;$('actions').append(row);
}
function updateUI(){
  const tail=agent.history.slice(-20),wins=tail.filter(r=>r.success).length;
  $('episodes').textContent=agent.episodes.toLocaleString();$('success').textContent=tail.length?`${Math.round(wins/tail.length*100)}%`:'—';$('success-detail').textContent=tail.length?`${wins} finds in the last ${tail.length} practice trials`:'Complete a trial to begin';
  $('collisions').textContent=tail.length?(tail.reduce((n,r)=>n+r.hits,0)/tail.length).toFixed(1):'—';$('exploration').textContent=`${Math.round(agent.epsilon()*100)}%`;
  $('trial-label').textContent=`TRIAL ${agent.episodes+(episode.done?0:1)}`;
  $('step-label').textContent=`${episode.steps} / 90 steps · ${episode.hits} collisions`;
  $('fly-message').textContent=episode.done?(episode.success?'Food found. A lesson learned.':'Time to try another route.'):(episode.steps===0?'Exploring the arena':episode.reward<-.3?'Bumped an obstacle. Trying again.':`Trying a path ${ACTIONS[episode.action].name.toLowerCase()}`);
  $('status').textContent=busy?'Training in progress':playing?'Learning live':'Paused';$('brain-live').textContent=busy?'TRAINING':playing?'LIVE':'PAUSED';
  $('food-signal').value=1-episode.sensors.distance;$('food-reading').textContent=`${episode.distance().toFixed(1)} grid units away`;
  [...$('directions').children].forEach((el,i)=>{const blocked=!!episode.sensors.blocked[i];el.classList.toggle('blocked',blocked);el.title=`${ACTIONS[i].name}: ${blocked?'blocked':'open'}`;});
  const values=episode.actionValues;
  const range=Math.max(1,...values.map(Math.abs));
  [...$('actions').children].forEach((el,i)=>{el.classList.toggle('chosen',i===episode.action);el.querySelector('.action-bar').style.width=`${clamp((values[i]/range+1)*50,2,100)}%`;el.querySelector('output').textContent=values[i].toFixed(1);});
  $('choice').textContent=episode.steps?ACTIONS[episode.action].name:'Choosing';$('reward').textContent=`${episode.reward>0?'+':''}${episode.reward.toFixed(2)}`;$('reward').style.color=episode.reward<0?'var(--peach)':'var(--mint)';
  $('reward-reason').textContent=episode.done&&episode.success?'Food reward earned':episode.reward<-.3?'Collision penalty':episode.steps?'Step cost + distance feedback':'Ready to explore';
  $('play').textContent=playing?'Pause':'Resume';drawChart();
}

function setupCanvas(canvas){const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio||1,2);if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);return {ctx,w,h};}
const brainPositions=Array.from({length:48},(_,i)=>{const side=i<24?-1:1,j=i%24,a=j*2.39996323,r=Math.sqrt((j+.5)/24);return {x:.5+side*.19+Math.cos(a)*r*.23,y:.49+Math.sin(a)*r*.43};});
function drawBrain(){const {ctx:c,w,h}=setupCanvas($('brain')),values=episode.brain.activity;
  for(const [a,b,weight] of CIRCUIT.edges){const p=brainPositions[a],q=brainPositions[b],strength=Math.abs(values[a]);c.strokeStyle=weight<0?`rgba(145,239,197,${.025+strength*.13})`:`rgba(195,163,244,${.025+strength*.13})`;c.lineWidth=.55;c.beginPath();c.moveTo(p.x*w,p.y*h);c.lineTo(q.x*w,q.y*h);c.stroke();}
  brainPositions.forEach((p,i)=>{const v=values[i],r=2.2+Math.abs(v)*2.5;c.beginPath();c.arc(p.x*w,p.y*h,r+3,0,Math.PI*2);c.fillStyle=v<0?`rgba(145,239,197,${Math.abs(v)*.12})`:`rgba(195,163,244,${Math.abs(v)*.16})`;c.fill();c.beginPath();c.arc(p.x*w,p.y*h,r,0,Math.PI*2);c.fillStyle=v<0?`rgba(145,239,197,${.2+Math.abs(v)*.8})`:`rgba(206,176,251,${.2+Math.abs(v)*.8})`;c.fill();if(i===selectedNeuron){c.strokeStyle='#fff';c.lineWidth=1;c.beginPath();c.arc(p.x*w,p.y*h,r+4,0,Math.PI*2);c.stroke();}});
  $('neuron-detail').textContent=selectedNeuron===null?'Click a neuron to inspect its activity.':`ID ${CIRCUIT.nodes[selectedNeuron]} · ${values[selectedNeuron].toFixed(3)}`;
}
$('brain').addEventListener('click',e=>{const r=$('brain').getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;let best=null,d=17;brainPositions.forEach((p,i)=>{const dist=Math.hypot(p.x*r.width-x,p.y*r.height-y);if(dist<d){best=i;d=dist;}});selectedNeuron=best;});
$('brain').addEventListener('keydown',e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();selectedNeuron=selectedNeuron===null?0:(selectedNeuron+(e.key==='ArrowRight'?1:47))%48;}});

function drawChart(){const {ctx:c,w,h}=setupCanvas($('chart')),left=31,right=w-8,top=10,bottom=h-23;c.font='10px ui-sans-serif, sans-serif';c.textAlign='right';
  for(const v of [0,.5,1]){const y=bottom-v*(bottom-top);c.strokeStyle='#393142';c.lineWidth=1;c.beginPath();c.moveTo(left,y);c.lineTo(right,y);c.stroke();c.fillStyle='#a99bb9';c.fillText(`${v*100}%`,left-7,y+3);}
  const groups=[];for(let i=0;i<agent.history.length;i+=20){const chunk=agent.history.slice(i,i+20);if(chunk.length===20){groups.push({rate:chunk.filter(r=>r.success).length/20,trial:agent.episodes-agent.history.length+i+20});}}
  if(!groups.length){c.fillStyle='#a99bb9';c.textAlign='center';c.fillText('Your first learning curve appears after 20 trials.',(left+right)/2,(top+bottom)/2);return;}
  const x=i=>left+8+i/Math.max(1,groups.length-1)*(right-left-16),y=v=>bottom-v*(bottom-top);
  c.beginPath();c.moveTo(x(0),bottom);groups.forEach((g,i)=>c.lineTo(x(i),y(g.rate)));c.lineTo(x(groups.length-1),bottom);c.closePath();const gradient=c.createLinearGradient(0,top,0,bottom);gradient.addColorStop(0,'#a78bcc50');gradient.addColorStop(1,'#a78bcc04');c.fillStyle=gradient;c.fill();
  c.beginPath();groups.forEach((g,i)=>i?c.lineTo(x(i),y(g.rate)):c.moveTo(x(i),y(g.rate)));c.strokeStyle='#c3a3f4';c.lineWidth=2;c.stroke();groups.forEach((g,i)=>{c.fillStyle='#cbb0ed';c.beginPath();c.arc(x(i),y(g.rate),2.7,0,Math.PI*2);c.fill();});
  c.fillStyle='#a99bb9';c.textAlign='left';c.fillText(`Trial ${groups[0].trial}`,left,bottom+17);c.textAlign='right';c.fillText(`Trial ${groups.at(-1).trial}`,right,bottom+17);
}

function setBusy(value){busy=value;for(const id of ['train','evaluate','reset','new-arena','play','speed']){$(id).disabled=value;}}
async function train(){
  if(busy){return;}const wasPlaying=playing;playing=false;setBusy(true);
  try{for(let batch=0;batch<10;batch++){for(let i=0;i<20;i++){
      // Show the real last training trial in the arena and brain panel.
      episode=new Episode(arena,agent,{seed:learningSeed++});while(!episode.done){episode.step();}
    }pose={x:episode.x-6,z:episode.z-6,yaw:[Math.PI,Math.PI/2,0,-Math.PI/2][episode.action]};target={...pose};from={...pose};$('train').textContent=`Training ${(batch+1)*20} / 200`;updateUI();await new Promise(resolve=>{setTimeout(resolve,20);});}
    save();lastTest=null;$('trained').textContent='Retest';$('test-detail').textContent='Learning changed. Run a fresh controlled test.';notify('200 practice trials complete. Test Pip to measure its progress.');
  }finally{setBusy(false);playing=wasPlaying&&!document.hidden;$('train').textContent='Train 200 trials';begin();updateUI();}
}
async function test(){
  if(busy){return;}const wasPlaying=playing;playing=false;setBusy(true);$('evaluate').textContent='Testing…';await new Promise(resolve=>{setTimeout(resolve,30);});
  try{baseline=evaluate(arena,new Learner());lastTest=evaluate(arena,agent);$('baseline').textContent=`${Math.round(baseline.rate*100)}% found food`;$('trained').textContent=`${Math.round(lastTest.rate*100)}% found food`;$('test-detail').textContent=`Current: ${lastTest.wins}/40 finds · ${lastTest.hits.toFixed(1)} collisions/trial · ${lastTest.steps.toFixed(1)} steps/trial. Tests do not update learning.`;notify('Controlled test complete. Your learned values were unchanged.');}
  finally{setBusy(false);playing=wasPlaying&&!document.hidden;$('evaluate').textContent='Test without learning';updateUI();}
}

$('play').onclick=()=>{playing=!playing;updateUI();};$('train').onclick=train;$('evaluate').onclick=test;
function reset(newLayout=false){if(busy){return;}arena=new Arena(newLayout?(arena.seed+1)%1e9:arena.seed);agent=new Learner();learningSeed=100;baseline=null;lastTest=null;$('baseline').textContent='—';$('trained').textContent='—';$('test-detail').textContent='Press “Test without learning” to compare.';begin();save();updateUI();notify(newLayout?'New arena created. Learning starts fresh for this layout.':'Learning reset. Pip is starting fresh in this arena.');}
$('reset').onclick=()=>reset();$('new-arena').onclick=()=>reset(true);
$('view').onchange=e=>view=e.target.value;$('rotate').onclick=()=>{view='orbit';$('view').value='orbit';angle+=Math.PI/4;};
$('about').onclick=()=>$('guide').showModal();$('close-guide').onclick=()=>$('guide').close();$('guide').onclick=e=>{if(e.target===$('guide')){const r=e.target.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom){e.target.close();}}};
let dragging=false,dragX=0;
$('world').addEventListener('pointerdown',e=>{if(e.pointerType==='touch'&&view!=='orbit'){return;}dragging=true;dragX=e.clientX;$('world').setPointerCapture(e.pointerId);});
$('world').addEventListener('pointermove',e=>{if(dragging){angle-=(e.clientX-dragX)*.009;dragX=e.clientX;view='orbit';$('view').value='orbit';}});
for(const type of ['pointerup','pointercancel']){$('world').addEventListener(type,()=>dragging=false);}
$('world').addEventListener('keydown',e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();angle+=(e.key==='ArrowLeft'?-1:1)*.15;view='orbit';$('view').value='orbit';}if(e.code==='Space'){e.preventDefault();if(!busy){playing=!playing;updateUI();}}});
$('world').addEventListener('graphicslost',()=>{playing=false;$('graphics-error').hidden=false;$('graphics-error').textContent='3D graphics were interrupted. Learning is saved; reload to restore the view.';updateUI();});
document.addEventListener('visibilitychange',()=>{if(document.hidden){playing=false;save();updateUI();}});
window.addEventListener('pagehide',save);

function label(id,p){const el=$(id);if(!p){el.style.opacity=0;return;}el.style.opacity=1;el.style.left=`${p.x}px`;el.style.top=`${p.y}px`;}
function frame(stamp){
  const dt=Math.min(.05,(stamp-(last||stamp))/1000);last=stamp;
  if(playing&&!busy&&!document.hidden){const delta=dt*Number($('speed').value);simTime+=delta;
    if(episode.done){const t=clamp(accumulator/.26,0,1);pose={x:from.x+(target.x-from.x)*t,z:from.z+(target.z-from.z)*t,yaw:target.yaw};accumulator+=delta;hold-=delta;if(hold<=0){begin();}}
    else{accumulator+=delta;if(accumulator>=.26){pose={...target};step();accumulator=0;}const t=reduced?1:clamp(accumulator/.26,0,1);pose={x:from.x+(target.x-from.x)*t,z:from.z+(target.z-from.z)*t,yaw:from.yaw+(target.yaw-from.yaw)*t};}
  }
  try{const labels=renderer?.render(arena,episode,pose,{time:simTime,angle,view,zoom});if(labels){label('fly-label',labels.fly);label('food-label',labels.food);}}catch(error){playing=false;$('graphics-error').hidden=false;$('graphics-error').textContent=error.message;renderer=null;}
  drawBrain();uiTime+=dt;if(uiTime>.15){updateUI();uiTime=0;}
  requestAnimationFrame(frame);
}
load();begin();try{renderer=new WorldRenderer($('world'));}catch(error){playing=false;$('graphics-error').hidden=false;$('graphics-error').textContent=error.message;}
updateUI();requestAnimationFrame(frame);
