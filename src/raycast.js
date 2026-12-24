"use strict";
// SI throughout. Axis-aligned bus rectangles and straight approaches for the workbench.
const gravity=9.81,reaction=2.5,reference=.35,eyeSetback=2,step=.25,bisectIters=6;
function accel(f=reference,grade=0){return gravity*(f+grade/100)}
function stopping(v,f=reference,grade=0){return reaction*v+v*v/(2*accel(f,grade))}
function inverse(d,f=reference,grade=0){
  const a=accel(f,grade);return d<=0?0:3.6*(Math.sqrt((a*reaction)**2+2*a*d)-a*reaction)
}
function hit(x,y,u,v,b){
  let lo=0,hi=1;
  for(const [p,q,min,max] of [[x,u,b.x-b.l/2,b.x+b.l/2],[y,v,b.y-b.w/2,b.y+b.w/2]]){
    if(Math.abs(q-p)<1e-12){if(p<min-1e-9||p>max+1e-9)return false;continue}
    const s=(min-p)/(q-p),t=(max-p)/(q-p);
    lo=Math.max(lo,Math.min(s,t));hi=Math.min(hi,Math.max(s,t));
    if(lo>hi+1e-10)return false
  }
  return true
}
function evaluate(p,off=0,enc=0,mode=p.mode,double=p.double){
  const bus={x:p.x+p.dx+off,y:p.y+p.dy+enc,l:p.length,w:p.width},boxes=[bus];
  if(double)boxes.push({...bus,x:bus.x-bus.l-1.5});
  const rail=p.x+p.shift+p.length/2,front=bus.x+bus.l/2;
  let tx=mode==="A"?p.crossing:front+1,ty=mode==="A"?0:(p.curb?0:bus.y+bus.w/2+p.offset);
  const redirected=mode==="B"&&p.rail&&tx>=rail&&tx<rail+20;
  if(redirected)tx=rail+20;
  const [x0,x1,y0,y1]=p.bounds,dir=p.dir,lane=dir===1?p.lane:(p.laneNeg??.75*p.road);
  const grade=dir*(p.grade??0);
  const extent=dir*(tx-(dir===1?x0:x1)),v=p.speed/3.6,ssd=stopping(v,p.f,grade);
  const eps=p.ed+(reaction+v/accel(p.f,grade))*p.ev;
  const blocked=(x,y=lane)=>boxes.some(b=>hit(x,y,tx,ty,b));
  const pruned=extent<=0||tx<x0||tx>x1||ty<y0||ty>y1||boxes.some(b=>
    b.x-b.l/2<x0||b.x+b.l/2>x1||b.y-b.w/2<y0||b.y+b.w/2>y1||b.y+b.w/2>=.75*p.road);
  let d=0,bound=false,state="INDETERMINATE",hidden=false;
  if(!pruned)for(let i=0;;i++){
    const s=Math.min(extent,i*step);
    if(blocked(tx-dir*(s+eyeSetback))){
      if(i===0){hidden=true;break}
      let lo=d,hi=s;
      for(let k=0;k<bisectIters;k++){
        const mid=(lo+hi)/2;
        if(blocked(tx-dir*(mid+eyeSetback)))hi=mid;
        else lo=mid;
      }
      d=lo;break
    }
    d=s;if(s===extent){bound=true;break}
  }
  const margin=d-ssd;
  if(!pruned)state=bound?(margin>eps?"NO_DEFICIT":"INDETERMINATE_FOV_LIMITED"):
    hidden||margin < -eps?"DEFICIT":margin>eps?"NO_DEFICIT":"INDETERMINATE";
  return {d,bound,margin,eps,ssd,ref:inverse(d,p.f,grade),state,tx,ty,boxes,blocked,lane,rail,redirected,pruned,extent}
}
function matrix(p){
  let rows=[];
  for(const off of [-15,0,15])for(const enc of [0,1])for(const mode of ["A","B"])for(const twice of [false,true]){
    const s=evaluate(p,off,enc,mode,twice);
    rows.push({off,enc,mode,twice,state:s.pruned?"PRUNED":s.state,margin:s.margin,bound:s.bound})
  }
  return rows
}
