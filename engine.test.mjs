import test from 'node:test';
import assert from 'node:assert/strict';
import {Arena,Brain,Learner,Episode,ACTIONS,GOALS,SIZE,LIMIT,random,runEpisode,evaluate} from './dist/engine.mjs';
import {CIRCUIT} from './dist/circuit-data.mjs';
import {scene} from './dist/renderer.mjs';

test('every generated arena is connected and all food sites are reachable',()=>{
  for(const seed of [0,1,42,43,44,997]){const arena=new Arena(seed);assert.equal(arena.obstacles.length,27);assert.equal(arena.reachable(0,0).size,SIZE*SIZE-27);for(const g of GOALS){assert.ok(!arena.blocked(g.x,g.z));}}
});
test('wall and obstacle collisions never move the fly and receive penalties',()=>{
  const arena=new Arena(),q=new Learner(),e=new Episode(arena,q);e.x=0;e.z=0;let r=e.step(0);assert.equal(r.collision,true);assert.equal(e.z,0);assert.equal(e.hits,1);assert.ok(r.reward<0);
  const o=arena.obstacles[0];for(let i=0;i<4;i++){const a=ACTIONS[i];if(!arena.blocked(o.x-a.dx,o.z-a.dz)){e.x=o.x-a.dx;e.z=o.z-a.dz;const before=[e.x,e.z];r=e.step(i);assert.ok(r.collision);assert.deepEqual([e.x,e.z],before);break;}}
});
test('reaching food terminates once, rewards the action, and records one practice trial',()=>{
  const arena=new Arena(),q=new Learner(),e=new Episode(arena,q,{goalIndex:0});e.x=2;e.z=3;const old=e.key(),r=e.step(0);assert.ok(r.success&&r.done);assert.ok(r.reward>8);assert.ok(q.values(old)[0]>2);assert.equal(q.episodes,1);assert.equal(e.step(),null);assert.equal(q.episodes,1);
});
test('trials stop at the step limit even without reaching food',()=>{
  const e=new Episode(new Arena(),new Learner());e.x=0;e.z=0;for(let i=0;i<LIMIT+2;i++){e.step(0);}assert.equal(e.steps,LIMIT);assert.equal(e.success,false);assert.equal(e.agent.episodes,1);
});
test('controlled evaluation is repeatable and never changes learned values or history',()=>{
  const a=new Arena(),q=new Learner();for(let i=0;i<100;i++){runEpisode(a,q,{seed:100+i});}const before=JSON.stringify(q.serialize()),result=evaluate(a,q);assert.deepEqual(evaluate(a,q),result);assert.equal(JSON.stringify(q.serialize()),before);
});
test('practice improves held-out starts in the same arena and reduces collisions',()=>{
  const a=new Arena(),q=new Learner(),baseline=evaluate(a,q);for(let i=0;i<600;i++){runEpisode(a,q,{seed:100+i});}const after=evaluate(a,q);assert.ok(after.rate>=.6,JSON.stringify(after));assert.ok(after.rate>baseline.rate+.5);assert.ok(after.hits<baseline.hits*.15);assert.equal(q.episodes,600);
});
test('saved learning restores identical evaluation and rejects corrupt values',()=>{
  const a=new Arena(),q=new Learner();for(let i=0;i<100;i++){runEpisode(a,q,{seed:100+i});}
  const saved=JSON.stringify(q.serialize());
  const restored=new Learner(JSON.parse(saved));assert.deepEqual(evaluate(a,restored),evaluate(a,q));assert.equal(restored.episodes,100);assert.throws(()=>new Learner({version:1,episodes:0,q:[['0,0:0',[Number.NaN,0,0,0]]]}));assert.throws(()=>new Learner({version:9}));
});
test('the actual recurrent circuit responds to inputs and influences action selection',()=>{
  assert.equal(CIRCUIT.nodes.length,48);assert.equal(CIRCUIT.edges.length,307);const b=new Brain();const s={dx:.8,dz:-.5,blocked:[1,0,0,1],reward:0,distance:.5};for(let i=0;i<50;i++){b.step(s);}assert.ok([...b.activity].every(v=>Number.isFinite(v)&&Math.abs(v)<=1));assert.ok(Math.max(...b.activity)-Math.min(...b.activity)>.3);
  const q=new Learner(),fake={motor:[1,0,0,0]};assert.equal(q.choose('x',fake,random(1),false),0);fake.motor=[0,0,0,1];assert.equal(q.choose('x',fake,random(1),false),3);
});
test('displayed action scores belong to the decision that actually produced the move',()=>{
  const e=new Episode(new Arena(),new Learner());const scores=e.scores();e.step(1);assert.deepEqual(e.actionValues,scores);
});
test('a fresh learner clears experience, Q-values, and exploration decay',()=>{
  const q=new Learner();q.episodes=1000;q.q.set('1,1:0',[1,2,3,4]);assert.ok(q.epsilon()<.1);const fresh=new Learner();assert.equal(fresh.q.size,0);assert.equal(fresh.episodes,0);assert.equal(fresh.epsilon(),.55);
});
test('3D scene produces finite triangles for the arena, food, and fly',()=>{
  const a=new Arena(),e=new Episode(a,new Learner());const vertices=scene(a,e,{x:e.x-6,z:e.z-6,yaw:1},2);assert.equal(vertices.length%27,0);assert.ok(vertices.length>10_000);assert.ok(vertices.every(Number.isFinite));
});
