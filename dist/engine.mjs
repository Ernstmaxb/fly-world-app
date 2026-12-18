import { CIRCUIT } from './circuit-data.mjs';

export const SIZE=13, LIMIT=90;
export const ACTIONS=[{name:'North',dx:0,dz:-1},{name:'East',dx:1,dz:0},{name:'South',dx:0,dz:1},{name:'West',dx:-1,dz:0}];
export const GOALS=[{x:2,z:2},{x:10,z:10},{x:2,z:10},{x:10,z:2}];
export const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
export function random(seed=1){return ()=>{let t=seed+=0x6D_2B_79_F5;t=Math.imul(t^t>>>15,t|1);t^=t+Math.imul(t^t>>>7,t|61);return ((t^t>>>14)>>>0)/4_294_967_296;};}
const cell=(x,z)=>`${x},${z}`;

export class Arena{
  constructor(seed=42){
    this.seed=seed;this.blocks=new Set();this.obstacles=[];const rng=random(seed);
    // Keep every open square connected. Food and its immediate neighbours stay open.
    for(let i=0;i<600&&this.blocks.size<27;i++){
      const x=1+Math.floor(rng()*(SIZE-2)),z=1+Math.floor(rng()*(SIZE-2));
      if(GOALS.some(g=>Math.abs(g.x-x)+Math.abs(g.z-z)<=1)||this.blocks.has(cell(x,z))){continue;}
      this.blocks.add(cell(x,z));
      if(this.reachable(0,0).size!==SIZE*SIZE-this.blocks.size){this.blocks.delete(cell(x,z));continue;}
      this.obstacles.push({x,z,kind:this.obstacles.length%3,height:.65+rng()*.95});
    }
    this.open=[];for(let z=0;z<SIZE;z++){for(let x=0;x<SIZE;x++){if(!this.blocked(x,z)){this.open.push({x,z});}}}
  }
  blocked(x,z){return x<0||z<0||x>=SIZE||z>=SIZE||this.blocks.has(cell(x,z));}
  reachable(x,z){const seen=new Set([cell(x,z)]),queue=[{x,z}];for(let i=0;i<queue.length;i++){for(const a of ACTIONS){const nx=queue[i].x+a.dx,nz=queue[i].z+a.dz,k=cell(nx,nz);if(!this.blocked(nx,nz)&&!seen.has(k)){seen.add(k);queue.push({x:nx,z:nz});}}}return seen;}
  start(rng,goal){const options=this.open.filter(p=>Math.hypot(p.x-goal.x,p.z-goal.z)>=5);return {...options[Math.floor(rng()*options.length)]};}
}

// Recurrent reservoir with actual selected FlyWire edges; sensory assignments and
// rate dynamics below are engineered, not known functions of these individual cells.
export class Brain{
  constructor(){this.activity=new Float64Array(48);this.norm=new Float64Array(48).fill(1);for(const [,b,w] of CIRCUIT.edges){this.norm[b]+=Math.abs(w);}this.motor=[0,0,0,0];}
  step(sensors){
    const drive=new Float64Array(48);
    for(const [a,b,w] of CIRCUIT.edges){drive[b]+=this.activity[a]*w/this.norm[b];}
    for(let i=0;i<48;i++){
      let input=i<8?sensors.dx:i<16?sensors.dz:i<32?sensors.blocked[Math.floor((i-16)/4)]*1.5-.3:sensors.reward*.4+(1-sensors.distance)*.35;
      if(i%2){input*=.8;}
      this.activity[i]=.45*this.activity[i]+.55*Math.tanh(drive[i]*1.3+input);
    }
    this.motor=ACTIONS.map((_,a)=>{let sum=0;for(let i=0;i<12;i++){sum+=this.activity[a*12+i];}return sum/12;});
    return this.motor;
  }
}

export class Learner{
  constructor(saved=null){this.q=new Map();this.episodes=0;this.history=[];if(saved){this.restore(saved);}}
  values(key){return this.q.get(key)||[0,0,0,0];}
  epsilon(){return Math.max(.07,.55*Math.exp(-this.episodes/180));}
  choose(key,brain,rng,learning){
    if(learning&&rng()<this.epsilon()){return Math.floor(rng()*4);}
    const q=this.values(key),scores=q.map((v,i)=>v+.025*brain.motor[i]),best=Math.max(...scores);
    const ties=scores.map((v,i)=>({v,i})).filter(o=>best-o.v<1e-8);return ties[Math.floor(rng()*ties.length)].i;
  }
  update(key,action,reward,next,done){const row=[...this.values(key)],target=reward+(done?0:.97*Math.max(...this.values(next)));row[action]+=.28*(target-row[action]);this.q.set(key,row);}
  record(result){this.episodes++;this.history.push(result);if(this.history.length>400){this.history.shift();}}
  serialize(){return {version:1,episodes:this.episodes,q:[...this.q],history:this.history};}
  restore(s){
    if(s.version!==1||!Number.isInteger(s.episodes)||s.episodes<0||!Array.isArray(s.q)||s.q.length>676){throw Error('Invalid learning data');}
    for(const [k,v] of s.q){if(!/^\d{1,2},\d{1,2}:\d$/.test(k)||!Array.isArray(v)||v.length!==4||!v.every(n=>Number.isFinite(n)&&Math.abs(n)<100)){throw Error('Invalid action values');}this.q.set(k,v);}
    this.episodes=s.episodes;this.history=Array.isArray(s.history)?s.history.slice(-400).filter(h=>h&&typeof h.success==='boolean'&&Number.isFinite(h.steps)&&Number.isFinite(h.hits)):[];
  }
}

export class Episode{
  constructor(arena,agent,{seed=1,learning=true,goalIndex=null}={}){
    this.arena=arena;this.agent=agent;this.rng=random(seed);this.learning=learning;this.goalIndex=goalIndex??Math.floor(this.rng()*GOALS.length);this.food=GOALS[this.goalIndex];
    Object.assign(this,arena.start(this.rng,this.food));this.brain=new Brain();this.steps=0;this.hits=0;this.reward=0;this.totalReward=0;this.done=false;this.success=false;this.action=0;this.trail=[{x:this.x,z:this.z}];this.observe();this.actionValues=this.scores();
  }
  key(){return `${this.x},${this.z}:${this.goalIndex}`;}
  distance(){return Math.hypot(this.x-this.food.x,this.z-this.food.z);}
  scores(){return this.agent.values(this.key()).map((v,i)=>v+.025*this.brain.motor[i]);}
  observe(){this.sensors={dx:(this.food.x-this.x)/12,dz:(this.food.z-this.z)/12,distance:this.distance()/17,blocked:ACTIONS.map(a=>+this.arena.blocked(this.x+a.dx,this.z+a.dz)),reward:this.reward};this.brain.step(this.sensors);return this.sensors;}
  step(action=null){
    if(this.done){return null;}
    const old=this.key(),before=this.distance();this.actionValues=this.scores();this.action=action??this.agent.choose(old,this.brain,this.rng,this.learning);const a=ACTIONS[this.action];
    const collision=this.arena.blocked(this.x+a.dx,this.z+a.dz);
    if(collision){this.hits++;}else{this.x+=a.dx;this.z+=a.dz;}
    this.steps++;this.success=this.distance()<.1;this.done=this.success||this.steps>=LIMIT;
    // Potential-based distance shaping: helps discovery without prescribing a path.
    this.reward=(this.success?8:collision?-.8:-.04)+.24*(before-.97*this.distance());
    this.totalReward+=this.reward;
    if(this.learning){this.agent.update(old,this.action,this.reward,this.key(),this.done);}
    this.trail.push({x:this.x,z:this.z});if(this.trail.length>80){this.trail.shift();}this.observe();
    if(this.done&&this.learning){this.agent.record({success:this.success,steps:this.steps,hits:this.hits});}
    return {collision,reward:this.reward,done:this.done,success:this.success,action:this.action};
  }
}

export function runEpisode(arena,agent,options){const e=new Episode(arena,agent,options);while(!e.done){e.step();}return {success:e.success,steps:e.steps,hits:e.hits};}
export function evaluate(arena,agent,{count=40,seed=9000}={}){let wins=0,steps=0,hits=0;for(let i=0;i<count;i++){const e=runEpisode(arena,agent,{learning:false,seed:seed+i,goalIndex:i%4});wins+=+e.success;steps+=e.steps;hits+=e.hits;}return {count,wins,rate:wins/count,steps:steps/count,hits:hits/count};}
