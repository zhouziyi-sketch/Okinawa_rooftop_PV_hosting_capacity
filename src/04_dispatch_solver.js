"use strict";
const {eta,dt,load,unit,days,specs,capacities,limits,tol}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const jobs=[], audit={maxerr:0, maxsocerr:0, maxover:0, maxfloor:0, maxzero:0, end:0, runs:0, caperr:0};
for(const spec of specs){
 const {F,k,P,E,profile}=spec;
 const head=load.map((v,i)=>Math.max(0,v-F*dt[i]));
 const below=head.filter((x,i)=>load[i]<F*dt[i]).length;
 function sim(mw, trace=false){
    const cap=E??(k*mw), power=P??Infinity;
    let soc=0, direct=0, sent=0, charge=0, spill=0, gen=0, hours=0, n=0, over=0, vf=0, socerr=0, pErr=0;
    const detail=[];
    for(let i=0;i<load.length;i++){
      const solar=unit[i]*mw, limit=power*dt[i], use=Math.min(head[i],solar);
      let input=0, out=0;
      if(solar>head[i]){
        input=Math.min(solar-use,cap-soc,limit);
        soc+=input;
      }else{
        const withdraw=Math.min(soc,Math.min(head[i]-use,limit)/eta);
        soc-=withdraw;
        out=withdraw*eta;
      }
      const rejected=solar-use-input, non=load[i]-use-out;
      if(rejected>1e-10){hours+=dt[i];n++}
      if(trace && days[i])detail.push([non,use,input,out,rejected,soc,solar]);
      gen+=solar;direct+=use;sent+=out;charge+=input;spill+=rejected;
      socerr=Math.max(socerr,-soc,soc-cap);
      over=Math.max(over,use+out-head[i]);
      if(out>0) vf=Math.max(vf,F*dt[i]-non);
      pErr=Math.max(pErr,input-limit,out-limit);
    }
    const loss=sent*(1/eta-1);
    const unused=spill+soc, rate=gen?spill/gen:0, oldRate=gen?(unused+loss)/gen:0;
    audit.runs++;
    audit.maxerr=Math.max(audit.maxerr,Math.abs(gen-direct-sent-loss-unused));
    audit.maxsocerr=Math.max(audit.maxsocerr,Math.abs(charge-sent-loss-soc));
    audit.maxover=Math.max(audit.maxover,over);
    audit.maxfloor=Math.max(audit.maxfloor,vf);
    audit.maxzero=Math.max(audit.maxzero,socerr);
    audit.caperr=Math.max(audit.caperr,pErr);
    audit.end=Math.max(audit.end,soc);
    return {mw,gen,direct,sent,charge,loss,spill,soc,unused,rate,oldRate,hours,n,below,detail};
 }
 const grid=capacities.map(mw=>sim(mw,profile&&mw===capacities.at(-1)));
 const host=['rate','oldRate'].flatMap(field=>limits.map(t=>{
    const ok=grid.filter(x=>x[field]<=t).at(-1);
    let left=ok, right=grid.find(x=>x.mw>left.mw);
    const bracket=!!right;
    while(right&&right.mw-left.mw>tol){
       const mid=sim((left.mw+right.mw)/2);
       if(mid[field]<=t)left=mid;
       else right=mid;
    }
    if(left[field]>t||right&&right[field]<=t)throw Error("unbracketed");
    return {t,field,bracket,left,rightMW:right?.mw,gridMW:ok.mw};
 }));
 jobs.push({grid,host});
}
process.stdout.write(JSON.stringify({jobs,audit}));
