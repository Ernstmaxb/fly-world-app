import {Geometry,multiply,perspective,lookAt,projectPoint} from './geometry.mjs';
import {SIZE} from './engine.mjs';
const color=hex=>[1,3,5].map(i=>Number.parseInt(hex.slice(i,i+2),16)/255);
const C={floor:color('#29253e'),grid:color('#39354e'),rail:color('#73608e'),light:color('#aa8cd7'),rock:color('#796b9d'),coral:color('#d89480'),leaf:color('#638b84'),mint:color('#91efc5'),fly:color('#251f35'),eye:color('#f2b274'),wing:color('#cfbce7')};
export function scene(arena,episode,pose,time){
  const m=new Geometry(),half=SIZE/2;
  m.box(0,-.4,0,15,.65,15,color('#181624'));
  m.box(0,-.065,0,13,.12,13,C.floor);
  for(let i=0;i<=SIZE;i++){m.box(i-half,.005,0,.012,.012,13,C.grid);m.box(0,.005,i-half,13,.012,.012,C.grid);}
  for(const s of [-1,1]){m.box(s*6.65,.18,0,.15,.4,13.4,C.rail);m.box(0,.18,s*6.65,13.4,.4,.15,C.rail);m.box(s*6.65,.41,0,.06,.025,13.4,C.light);m.box(0,.41,s*6.65,13.4,.025,.06,C.light);}
  for(const o of arena.obstacles){const x=o.x-6,z=o.z-6;
    m.ellipsoid(x,.025,z,.53,.025,.53,color('#201c31'),8,2);
    if(o.kind===0){m.ellipsoid(x,o.height*.42,z,.43,o.height*.5,.43,C.rock,7,4);m.ellipsoid(x-.12,o.height*.8,z,.23,.22,.28,C.light,6,3);}
    else if(o.kind===1){m.box(x,o.height/2,z,.77,o.height,.77,C.coral,.18);m.box(x,o.height+.035,z,.8,.07,.8,color('#e8b6a1'),.18);}
    else{m.ellipsoid(x,.24,z,.46,.24,.46,C.leaf,7,3);m.ellipsoid(x-.08,.5,z,.24,.4,.22,color('#8aa598'),6,3);}
  }
  if(episode){
    for(let i=0;i<episode.trail.length;i++){const p=episode.trail[i];if(i%2){continue;}m.box(p.x-6,.022,p.z-6,.12,.02,.12,color(i>episode.trail.length-10?'#b497e0':'#66567b'));}
    const f=episode.food,fx=f.x-6,fz=f.z-6;
    m.ellipsoid(fx,.025,fz,.52,.025,.52,color('#3c7164'),12,2);
    const pulse=.05*Math.sin(time*3);
    m.ellipsoid(fx,.32+pulse,fz,.27,.25,.27,C.mint,10,5);m.box(fx+.04,.65+pulse,fz,.04,.18,.04,C.leaf,.25);
    m.ellipsoid(fx+.12,.69+pulse,fz,.17,.025,.09,C.mint,6,3);
    const {x,z,yaw}=pose,y=.48+Math.sin(time*5)*.045;
    const local=(lx,ly,lz)=>[x+lx*Math.cos(yaw)+lz*Math.sin(yaw),y+ly,z-lx*Math.sin(yaw)+lz*Math.cos(yaw)];
    m.ellipsoid(x,.045,z,.43,.025,.44,color('#151321'),10,2);
    m.ellipsoid(...local(0,0,-.12),.20,.17,.31,C.fly,10,5);
    m.ellipsoid(...local(0,.07,.18),.21,.19,.2,C.fly,10,5);
    for(const s of [-1,1]){
      m.ellipsoid(...local(s*.14,.12,.29),.105,.12,.085,C.eye,8,4);
      m.ellipsoid(...local(s*(.29+Math.sin(time*55)*.05),.13,-.10),.28,.025,.38,C.wing,8,3);
      for(let leg=0;leg<3;leg++){const p=local(s*.23,-.14,-.24+leg*.19);m.box(...p,.4,.025,.035,C.fly,yaw+s*(.4-leg*.4));}
      m.ellipsoid(...local(s*.09,.3,.28),.018,.12,.018,C.light,5,3);
    }
  }
  return new Float32Array(m.vertices);
}

export class WorldRenderer{
  constructor(canvas){
    this.canvas=canvas;const gl=this.gl=canvas.getContext('webgl',{antialias:true,alpha:false});
    if(!gl){throw Error('This browser could not start 3D graphics. Try enabling WebGL or opening Fly World in a recent Safari or Chrome.');}
    const shader=(type,text)=>{const s=gl.createShader(type);gl.shaderSource(s,text);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)){throw Error(gl.getShaderInfoLog(s));}return s;};
    const vs=shader(gl.VERTEX_SHADER,'attribute vec3 p;attribute vec3 n;attribute vec3 c;uniform mat4 matrix;varying vec3 col;void main(){gl_Position=matrix*vec4(p,1.);float light=.52+.48*max(dot(normalize(n),normalize(vec3(-.6,1.,.5))),0.);col=c*light;}');
    const fs=shader(gl.FRAGMENT_SHADER,'precision mediump float;varying vec3 col;void main(){gl_FragColor=vec4(col,1.);}');
    this.program=gl.createProgram();gl.attachShader(this.program,vs);gl.attachShader(this.program,fs);gl.linkProgram(this.program);if(!gl.getProgramParameter(this.program,gl.LINK_STATUS)){throw Error('Could not link the 3D renderer.');}
    this.buffer=gl.createBuffer();this.matrix=gl.getUniformLocation(this.program,'matrix');this.attributes=['p','n','c'].map(n=>gl.getAttribLocation(this.program,n));this.lost=false;
    canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();this.lost=true;canvas.dispatchEvent(new CustomEvent('graphicslost'));});
    canvas.addEventListener('webglcontextrestored',()=>location.reload());
  }
  render(arena,episode,pose,{time=0,angle=.68,view='orbit',zoom=1}={}){
    const gl=this.gl;if(this.lost){return;}
    const w=this.canvas.clientWidth,h=this.canvas.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
    if(this.canvas.width!==Math.round(w*dpr)||this.canvas.height!==Math.round(h*dpr)){this.canvas.width=Math.round(w*dpr);this.canvas.height=Math.round(h*dpr);}
    const aspect=w/h,scale=zoom*Math.max(1,1/aspect);
    let eye=[Math.sin(angle)*18*scale,16*scale,Math.cos(angle)*18*scale],target=[0,0,0];
    if(view==='top'){eye=[.01,25*scale,.01];}
    if(view==='follow'){eye=[pose.x-Math.sin(pose.yaw)*6,6,pose.z-Math.cos(pose.yaw)*6];target=[pose.x,.3,pose.z];}
    const matrix=multiply(perspective(Math.PI/3.5,aspect,.1,120),lookAt(eye,target));
    gl.viewport(0,0,this.canvas.width,this.canvas.height);gl.clearColor(.061,.052,.095,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.enable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);gl.useProgram(this.program);gl.bindBuffer(gl.ARRAY_BUFFER,this.buffer);
    const vertices=scene(arena,episode,pose,time);gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.DYNAMIC_DRAW);
    this.attributes.forEach((loc,i)=>{gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,3,gl.FLOAT,false,36,i*12);});gl.uniformMatrix4fv(this.matrix,false,matrix);gl.drawArrays(gl.TRIANGLES,0,vertices.length/9);
    return {fly:projectPoint([pose.x,1.25,pose.z],matrix,w,h),food:projectPoint([episode.food.x-6,1.25,episode.food.z-6],matrix,w,h)};
  }
}
