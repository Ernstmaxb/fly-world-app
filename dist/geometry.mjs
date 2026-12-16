// A small dependency-free WebGL renderer. Cars and scenery are real 3D meshes.
export const vecSub = (a,b) => a.map((v,i)=>v-b[i]);
export const dot = (a,b) => a.reduce((n,v,i)=>n+v*b[i],0);
export const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
export const normalize = v => { const length=Math.hypot(...v)||1;return v.map(n=>n/length); };
export function multiply(a,b) {
  const out=new Float32Array(16);
  for(let col=0;col<4;col++)for(let row=0;row<4;row++)for(let k=0;k<4;k++)out[col*4+row]+=a[k*4+row]*b[col*4+k];
  return out;
}
export function perspective(fov,aspect,near,far) {
  const f=1/Math.tan(fov/2),range=1/(near-far);
  return new Float32Array([f/aspect,0,0,0,0,f,0,0,0,0,(near+far)*range,-1,0,0,2*near*far*range,0]);
}
export function lookAt(eye,target) {
  const z=normalize(vecSub(eye,target)),x=normalize(cross([0,1,0],z)),y=cross(z,x);
  return new Float32Array([x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,eye),-dot(y,eye),-dot(z,eye),1]);
}
export function projectPoint(point,matrix,width,height) {
  const p=[...point,1],q=[0,0,0,0];
  for(let row=0;row<4;row++)for(let col=0;col<4;col++)q[row]+=matrix[col*4+row]*p[col];
  if(q[3]<=0)return null;
  const x=q[0]/q[3],y=q[1]/q[3],z=q[2]/q[3];
  if(z < -1 || z>1 || Math.abs(x)>1.2 || Math.abs(y)>1.2)return null;
  return {x:(x*.5+.5)*width,y:(.5-y*.5)*height};
}
function rgb(hex) { return [1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255); }

export class Geometry {
  constructor(){this.vertices=[];}
  triangle(a,b,c,color){
    const n=normalize(cross(vecSub(b,a),vecSub(c,a)));
    for(const p of [a,b,c])this.vertices.push(...p,...n,...color);
  }
  box(x,y,z,w,h,d,color,yaw=0){
    const p=[];for(const [dx,dy,dz] of [[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]]){
      const a=dx*w/2,b=dz*d/2;p.push([x+a*Math.cos(yaw)+b*Math.sin(yaw),y+dy*h/2,z-a*Math.sin(yaw)+b*Math.cos(yaw)]);
    }
    for(const [a,b,c,d] of [[0,3,2,1],[4,5,6,7],[0,4,7,3],[1,2,6,5],[3,7,6,2],[0,1,5,4]]){this.triangle(p[a],p[b],p[c],color);this.triangle(p[a],p[c],p[d],color);}
  }
  ellipsoid(x,y,z,rx,ry,rz,color,segments=8,rings=5){
    const p=(a,b)=>[x+Math.cos(a)*Math.sin(b)*rx,y+Math.cos(b)*ry,z+Math.sin(a)*Math.sin(b)*rz];
    for(let i=0;i<rings;i++)for(let j=0;j<segments;j++){
      const a=j/segments*Math.PI*2,b=(j+1)/segments*Math.PI*2,c=i/rings*Math.PI,d=(i+1)/rings*Math.PI;
      this.triangle(p(a,c),p(b,c),p(b,d),color);this.triangle(p(a,c),p(b,d),p(a,d),color);
    }
  }
  wheel(x,y,z,angle){
    const sides=10, radius=.34,width=.25;
    for(let i=0;i<sides;i++){
      const a=i/sides*Math.PI*2+angle,b=(i+1)/sides*Math.PI*2+angle;
      const p=[x-width/2,y+Math.cos(a)*radius,z+Math.sin(a)*radius],q=[x+width/2,y+Math.cos(a)*radius,z+Math.sin(a)*radius];
      const r=[x+width/2,y+Math.cos(b)*radius,z+Math.sin(b)*radius],s=[x-width/2,y+Math.cos(b)*radius,z+Math.sin(b)*radius];
      this.triangle(p,q,r,[.055,.047,.075]);this.triangle(p,r,s,[.055,.047,.075]);
      const color=i%3===0?[.68,.54,.88]:[.16,.13,.23];
      this.triangle([x-width/2,y,z],s,p,color);this.triangle([x+width/2,y,z],q,r,color);
    }
  }
}

