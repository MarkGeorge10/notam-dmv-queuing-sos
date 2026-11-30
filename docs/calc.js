const fs=require("fs"),E=require(require("path").join(__dirname,"..","simulator","engine.js"));
const D=f=>JSON.parse(fs.readFileSync(require("path").join(__dirname,"..","simulator","data",f)));
const legs=D("legs_base_2023-01-18.json"),P=D("params.json").params,geo=D("geo.json");
const L=E.prepare(legs,30),DMV=E.DMV,OFF=300;
const fmt=m=>{m=Math.round(m);const d=Math.floor(m/1440);m=((m%1440)+1440)%1440;return String(Math.floor(m/60)).padStart(2,"0")+":"+String(m%60).padStart(2,"0")+(d?" +1":"")};
const et=u=>fmt(u-OFF);
const out={};
// chain stats
let linked=0,first=0,tailSet=new Set(),dmvDep=0;for(let i=0;i<L.n;i++){tailSet.add(L.tail[i]);if(L.prev[i]>=0)linked++;else first++;if(E.isDMV(L.o[i]))dmvDep++;}
out.data={legs:L.n,tails:tailSet.size,linked,first,dmvDep,perAp:Object.fromEntries(DMV.map(a=>[a,[...Array(L.n).keys()].filter(i=>L.o[i]===a).length]))};
const scen={"S2-DCA":["DCA"],"S2-IAD":["IAD"],"S2-BWI":["BWI"],"S1":DMV};
const S=435+OFF,Eend=S+180;
for(const [name,aps] of Object.entries(scen)){
  const r=E.runScenario(L,P,{airports:aps,duration:180,startET:435,gridEnd:(24+4)*60+OFF});
  const run=r.run,base=r.base,o={};
  // held flights per stopped airport: DMV departures at stopped airport whose ready in [S,E)
  o.held={};o.heldWait={};
  for(const a of aps){let h=0,w=0;for(let i=0;i<L.n;i++)if(L.o[i]===a&&run.ready[i]>=S&&run.ready[i]<Eend){h++;w+=run.dep[i]-run.ready[i];}o.held[a]=h;o.heldWait[a]=Math.round(w);}
  // slot table per stopped airport from E for 16 slots
  o.slots={};
  for(const a of aps){const cap=Math.floor(P.mu[a]/4+1e-9);const rows=[];
    for(let k=0;k<20;k++){const t0=Eend+15*k,t1=t0+15;let served=0,newReady=0,back=0,baseServed=0;
      for(let i=0;i<L.n;i++)if(L.o[i]===a){if(run.dep[i]>=t0&&run.dep[i]<t1)served++;if(run.ready[i]>=t0&&run.ready[i]<t1)newReady++;if(run.ready[i]<t1&&run.dep[i]>=t1)back++;if(base.dep[i]>=t0&&base.dep[i]<t1)baseServed++;}
      rows.push({slot:et(t0),cap,newReady,served,backlogAfter:back,baseServed});}
    o.slots[a]=rows;}
  // PCT combined per slot (S1 and all)
  const pct=[];for(let k=0;k<16;k++){const t0=Eend+15*k,t1=t0+15;let c={DCA:0,IAD:0,BWI:0};for(let i=0;i<L.n;i++)if(E.isDMV(L.o[i])&&run.dep[i]>=t0&&run.dep[i]<t1)c[L.o[i]]++;pct.push({slot:et(t0),...c,total:c.DCA+c.IAD+c.BWI});}o.pct=pct;
  // decomposition of excess at DMV and elsewhere
  let dq=0,di=0,exD=0,exO=0,exOpos=0;for(let i=0;i<L.n;i++){const x=run.delay[i]-base.delay[i];if(E.isDMV(L.o[i])){exD+=x;dq+=run.waitQ[i]-base.waitQ[i];di+=run.waitIn[i]-base.waitIn[i];}else{exO+=x;exOpos+=Math.max(x,0);}}
  o.decomp={excessDMV:Math.round(exD),queuePart:Math.round(dq),inboundPart:Math.round(di),excessElsewhereNet:Math.round(exO),excessElsewherePos:Math.round(exOpos)};
  o.m=Object.fromEntries(Object.entries(r.m).filter(([k])=>!k.startsWith("_")));
  // TR table near TR
  const g=r.m._grid,md=r.m._md,mb=r.m._mdBase,P_=r.m._P;const tr=r.m._tr;
  const trRows=[];for(let k=0;k<g.length;k++){if(g[k]<Eend-60)continue;const ex=(md[k]-mb[k]);trRows.push({t:et(g[k]),runMean:isNaN(md[k])?null:+md[k].toFixed(1),baseMean:isNaN(mb[k])?null:+mb[k].toFixed(1),excess:isNaN(ex)?null:+ex.toFixed(1),ok:(isNaN(ex)?0:ex)<=15,P:+P_[k].toFixed(3)});}
  o.trRows=trRows;o.trAt=tr!=null?et(tr):null;
  // R: sum over window
  let Rsum=0,cnt=0;for(let k=0;k<g.length;k++)if(g[k]>=S&&g[k]<=(tr!=null?tr:g[g.length-1])){Rsum+=1-P_[k];cnt++;}o.R={points:cnt,sum1mP:+Rsum.toFixed(3),R:+(Rsum*0.25).toFixed(2)};
  // affected airports top
  const by=new Map();for(let i=0;i<L.n;i++){if(E.isDMV(L.o[i]))continue;const x=Math.max(run.delay[i]-base.delay[i],0);const e=by.get(L.o[i])||[0,0];e[0]+=x;e[1]++;by.set(L.o[i],e);}
  o.affTop=[...by].map(([a,[s,n]])=>({a,sum:Math.round(s),n,mean:+(s/n).toFixed(1)})).filter(x=>x.mean>15).sort((x,y)=>y.sum-x.sum).slice(0,8);
  o.affCount=[...by].filter(([a,[s,n]])=>s/n>15).length;
  // example chain: held leg at first stopped airport with the longest downstream cascade
  let best=null;for(let i=0;i<L.n;i++){if(!aps.includes(L.o[i])||!(run.ready[i]>=S&&run.ready[i]<Eend))continue;let j=L.next[i],gens=0,sum=0;while(j>=0&&(run.waitIn[j]-base.waitIn[j])>15){gens++;sum+=run.delay[j]-base.delay[j];j=L.next[j];}
    if(!best||gens>best.gens||(gens===best.gens&&sum>best.sum))best={i,gens,sum};}
  const chain=[];let j=best.i;for(let s=0;s<=best.gens&&j>=0;s++){const p=L.prev[j];chain.push({leg:L.o[j]+"→"+L.d[j],tail:L.tail[j],car:L.car[j],sched:et(L.sched[j]),own:+L.own[j].toFixed(1),schedTurn:p>=0?+L.schedTurn[j].toFixed(0):null,turn:+L.turn[j].toFixed(1),prevArr:p>=0?et(run.arr[p]):null,inboundReady:p>=0?et(run.arr[p]+L.turn[j]):null,ready:et(run.ready[j]),dep:et(run.dep[j]),block:L.block[j],air:L.air[j],arr:et(run.arr[j]),delay:Math.round(run.delay[j]),baseDelay:Math.round(base.delay[j]),excess:Math.round(run.delay[j]-base.delay[j]),waitIn:Math.round(run.waitIn[j]),waitQ:Math.round(run.waitQ[j])});j=L.next[j];}
  o.chain=chain;
  out[name]=o;
}
// additivity residual per leg
const runs={};for(const [n,aps] of Object.entries(scen))runs[n]=E.runScenario(L,P,{airports:aps,duration:180,startET:435,gridEnd:(24+4)*60+OFF});
const resid=[];let tot=0;for(let i=0;i<L.n;i++){if(!E.isDMV(L.o[i]))continue;const x1=runs.S1.run.delay[i]-runs.S1.base.delay[i];const x2=["S2-DCA","S2-IAD","S2-BWI"].reduce((s,k)=>s+runs[k].run.delay[i]-runs[k].base.delay[i],0);if(Math.abs(x1-x2)>0.5){resid.push({leg:L.o[i]+"→"+L.d[i],tail:L.tail[i],sched:et(L.sched[i]),S1:Math.round(x1),sumS2:Math.round(x2)});tot+=x1-x2;}}
out.additivity={residualTotal:Math.round(tot),legs:resid.slice(0,10),n:resid.length};
// PCT +25% identical departures?
const up=E.runScenario(L,P,{airports:DMV,duration:180,startET:435,cpct:P.C_PCT*1.25});let diff=0;for(let i=0;i<L.n;i++)if(up.run.dep[i]!==runs.S1.run.dep[i])diff++;out.pctUpDiffLegs=diff;
// fluid check
fs.writeFileSync(require("path").join(__dirname,"calc.json"),JSON.stringify(out,null,1));
for(const k of Object.keys(scen)){const o=out[k];console.log(k,JSON.stringify({held:o.held,heldWait:o.heldWait,decomp:o.decomp,m:o.m,trAt:o.trAt,R:o.R,aff:o.affCount}));}
console.log("additivity",out.additivity.residualTotal,out.additivity.n,"pct+25 diff legs",out.pctUpDiffLegs);console.log(JSON.stringify(out.data));
