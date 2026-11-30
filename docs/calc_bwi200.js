const fs=require("fs"),E=require(require("path").join(__dirname,"..","simulator","engine.js"));
const D=f=>JSON.parse(fs.readFileSync(require("path").join(__dirname,"..","simulator","data",f)));
const legs=D("legs_base_2023-01-18.json"),PP=D("params.json"),P=PP.params,T100=PP.t100;
const L=E.prepare(legs,30),OFF=300;
const fmt=m=>{m=Math.round(m);const d=Math.floor(m/1440);m=((m%1440)+1440)%1440;return String(Math.floor(m/60)).padStart(2,"0")+":"+String(m%60).padStart(2,"0")+(d?" +1":"")};
const et=u=>fmt(u-OFF);
const A="BWI",DUR=+(process.argv[2]||200),S=435+OFF,EE=S+DUR;
const r=E.runScenario(L,P,{airports:[A],duration:DUR,startET:435,gridEnd:(24+4)*60+OFF});
const {run,base}=r; const out={dur:DUR};
const bwi=[...Array(L.n).keys()].filter(i=>L.o[i]===A);
out.bwiDeps=bwi.length;
// held
const held=bwi.filter(i=>run.ready[i]>=S&&run.ready[i]<EE);
out.held=held.length; out.heldWait=Math.round(held.reduce((s,i)=>s+run.dep[i]-run.ready[i],0));
out.heldFirstDep=et(Math.min(...held.map(i=>run.dep[i]))); out.heldLastDep=et(Math.max(...held.map(i=>run.dep[i])));
// readiness by hour in window
// slot table from slot containing EE
const k0=Math.floor(EE/15); const rows=[];
for(let k=k0;k<k0+14;k++){const t0=15*k,t1=t0+15;let served=0,newReady=0,back=0,bs=0,backBefore=0;
 for(const i of bwi){if(run.dep[i]>=t0&&run.dep[i]<t1)served++;if(run.ready[i]>=Math.max(t0,EE)&&run.ready[i]<t1)newReady++;if(run.ready[i]<t1&&run.dep[i]>=t1)back++;if(base.dep[i]>=t0&&base.dep[i]<t1)bs++;}
 let pct=0;for(let i=0;i<L.n;i++)if(E.isDMV(L.o[i])&&run.dep[i]>=t0&&run.dep[i]<t1)pct++;
 rows.push({slot:et(t0),newReady,served,back,bs,pct});}
out.slots=rows;
// lambda avg new ready per slot until clear
// decomposition
let dq=0,di=0,exD=0,exOpos=0,exBWI=0,exOther=0;for(let i=0;i<L.n;i++){const x=run.delay[i]-base.delay[i];if(E.isDMV(L.o[i])){exD+=x;dq+=run.waitQ[i]-base.waitQ[i];di+=run.waitIn[i]-base.waitIn[i];if(L.o[i]===A)exBWI+=x;else exOther+=x;}else exOpos+=Math.max(x,0);}
out.decomp={exD:Math.round(exD),dq:Math.round(dq),di:Math.round(di),exOpos:Math.round(exOpos),exBWI:Math.round(exBWI),exDCAIAD:Math.round(exOther)};
out.m=Object.fromEntries(Object.entries(r.m).filter(([k])=>!k.startsWith("_")));
const g=r.m._grid,md=r.m._md,mb=r.m._mdBase,Pt=r.m._P,tr=r.m._tr;
out.trAt=tr!=null?et(tr):null;
out.trRows=[];for(let k=0;k<g.length;k++){if(g[k]<EE-15||g[k]>(tr||EE)+90)continue;out.trRows.push([et(g[k]),+md[k].toFixed(1),+mb[k].toFixed(1),+(md[k]-mb[k]).toFixed(1),+Pt[k].toFixed(3)]);}
let Rs=0,c=0;for(let k=0;k<g.length;k++)if(g[k]>=S&&g[k]<=(tr!=null?tr:g[g.length-1])){Rs+=1-Pt[k];c++;}out.R={pts:c,sum:+Rs.toFixed(3),R:+(Rs*0.25).toFixed(2)};
out.Prows=[];for(let k=0;k<g.length;k++)if(g[k]>=S&&g[k]<=(tr||EE)&&((g[k]-S)%30===0))out.Prows.push([et(g[k]),+Pt[k].toFixed(3),+(1-Pt[k]).toFixed(3)]);
// affected
const by=new Map();for(let i=0;i<L.n;i++){if(E.isDMV(L.o[i]))continue;const x=Math.max(run.delay[i]-base.delay[i],0);const e=by.get(L.o[i])||[0,0];e[0]+=x;e[1]++;by.set(L.o[i],e);}
out.affCount=[...by].filter(([a,[s,n]])=>s/n>15).length;
out.affTop=[...by].map(([a,[s,n]])=>[a,Math.round(s),n,+(s/n).toFixed(1)]).filter(x=>x[3]>15).sort((x,y)=>y[1]-x[1]).slice(0,6);
// chain: held leg with longest cascade
let best=null;for(const i of held){let j=L.next[i],gens=0,sum=0;while(j>=0&&(run.delay[j]-base.delay[j])>15){gens++;sum+=run.delay[j]-base.delay[j];j=L.next[j];}if(!best||gens>best.gens||(gens===best.gens&&sum>best.sum))best={i,gens,sum};}
const chain=[];let j=best.i;const p0=L.prev[j];if(p0>=0)j=p0;
for(let s=0;s<=best.gens+1&&j>=0;s++){const p=L.prev[j];chain.push({leg:L.o[j]+"→"+L.d[j],tail:L.tail[j],car:L.car[j],sched:et(L.sched[j]),own:+L.own[j].toFixed(1),sigma:p>=0?Math.round(L.sched[j]-(L.sched[p]+L.block[p])):null,prevArr:p>=0?et(run.arr[p]):null,ready:et(run.ready[j]),dep:et(run.dep[j]),block:L.block[j],air:L.air[j],arr:et(run.arr[j]),delay:Math.round(run.delay[j]),base:Math.round(base.delay[j]),ex:Math.round(run.delay[j]-base.delay[j]),wq:Math.round(run.waitQ[j]),wi:Math.round(run.waitIn[j])});j=L.next[j];}
out.chain=chain;
// cost
const loads=[];for(let i=0;i<L.n;i++)if(E.isDMV(L.o[i])){const v=T100[L.car[i]+"|"+L.o[i]+"|"+L.d[i]];if(v)loads.push(v[0]);}loads.sort((a,b)=>a-b);const med=loads[Math.floor(loads.length/2)];
const pax=i=>{const v=T100[L.car[i]+"|"+L.o[i]+"|"+L.d[i]];return v?v[0]:med;};
const GATE=[13.97,30.31,46.65],VT=[50,66.4,82.2];
function cost(cancel){const cx=new Set();let d=0,wl=0,wh=0;
 if(cancel){const k=E.pyRound(P.h3.cancel_rate_obs[A]*bwi.length);bwi.filter(i=>run.delay[i]>60).sort((x,y)=>run.delay[y]-run.delay[x]).slice(0,k).forEach(i=>cx.add(i));for(const i of cx)d+=E.pyRound(pax(i));
  const w=[false,true].map(any=>E.switching(L,run,[A],r.start,{...P.h3},T100,any,P.h3.cancel_rate_obs).cancelled_mean_wait_h_if_staying).filter(isFinite);wl=Math.min(...w);wh=Math.max(...w);}
 let gm=0,ph=0,n=0,paxTot=0;for(let i=0;i<L.n;i++){if(cx.has(i)||!E.isDMV(L.o[i]))continue;const ex=Math.max(0,run.delay[i]-base.delay[i]);if(!ex)continue;gm+=ex;ph+=ex*pax(i)/60;n++;}
 const hotel=d*0.12/1.5*150,wm=(wl+wh)/2;
 const it={air:GATE.map(g=>gm*g),time:VT.map(v=>ph*v),cx:[d*wl*VT[0],d*wm*VT[1],d*wh*VT[2]],meals:[d*15+hotel*.5,d*27.5+hotel,d*40+hotel*2]};
 const tot=[0,1,2].map(k=>it.air[k]+it.time[k]+it.cx[k]+it.meals[k]);
 return {gm:Math.round(gm),ph:Math.round(ph),n,cxF:cx.size,d,wl:+wl.toFixed(2),wh:+wh.toFixed(2),it:Object.fromEntries(Object.entries(it).map(([k,v])=>[k,v.map(x=>Math.round(x))])),tot:tot.map(Math.round),shareP:[0,1,2].map(k=>+(100*(it.time[k]+it.cx[k]+it.meals[k])/tot[k]).toFixed(1)),refund:[0,d*138.5,d*277].map(Math.round)};}
out.cost0=cost(false);out.cost1=cost(true);out.med=med;
// sample pax for chain
out.chainPax=chain.map(c=>c.leg);
console.log(JSON.stringify(out,null,1));
