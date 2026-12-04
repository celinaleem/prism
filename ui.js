"use strict";
const $ = id => document.getElementById(id);
const escape = value => String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const fmt = n => Number(n).toLocaleString("ko-KR",{maximumFractionDigits:2});
const labels = {revenue:"매출",customers:"유료 고객 수",margin:"매출총이익률",runway:"런웨이",fixed:"고정비",profit:"영업이익",market:"시장 규모",cogs:"매출원가",products:"제품 매출",services:"서비스 매출"};
const units = k => ({customers:"명",margin:"%",runway:"개월"}[k] || (report?.apple?"십억 달러":"억원"));
const sliders = {acquisition:["신규 고객 유입률",0,150],churn:["고객 이탈률",0,90],price:["고객당 매출 변화율",-50,100],volatility:["기본 표준편차",0,80],unitcost:["고객당 서비스 원가 변화율",-70,100],fixedgrowth:["고정비 증가율",-70,100]};
const appleSliders={product:["제품 매출 성장률",-50,50],service:["서비스 매출 성장률",-50,50],volatility:["부문별 표준편차",0,30]};
const activeSliders=()=>report?.apple?appleSliders:sliders;
let report, timer, sequence=0, querySequence=0;
async function api(path,data) {
  const res=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  const value=await res.json();
  if(!res.ok)throw Error(value.error);
  return value;
}
function tab(id){
  for(const b of document.querySelectorAll("[data-tab]")){
    const on=b.dataset.tab===id;
    b.classList.toggle("active",on); $(b.dataset.tab).hidden=!on;
  }
}
function refs(ids){
  return [...new Set(ids||[])].map(i=>'<button class="ref" data-ref="'+escape(i)+'">'+escape(i)+'</button>').join(" ");
}
function hit(c){
  return '<div class="hit"><small>'+escape(c.id)+' · '+escape(c.source)+' · '+escape(c.loc)+'</small><p>'+escape(c.text)+'</p>'+(c.url?'<a href="'+escape(c.url)+'" target="_blank" rel="noopener">SEC 공시 원문 ↗</a>':'')+'</div>';
}
function chart(rows){
  const entries=Object.entries(rows).filter(([,r])=>r.revenue||r.cogs);
  if(!entries.length)return "연간 매출 또는 매출원가를 확인할 자료가 필요합니다.";
  const max=Math.max(1,...entries.flatMap(([,r])=>[r.revenue?.v||0,r.cogs?.v||0]));
  const w=Math.max(370,entries.length*84+50), dx=(w-50)/entries.length;
  let svg='<svg role="img" aria-label="연도별 매출과 원가 막대그래프" viewBox="0 0 '+w+' 190">';
  for(let i=0;i<=4;i++){const y=153-i*32;svg+='<path stroke="#e1e6e3" d="M38 '+y+'h'+(w-40)+'"/><text x="0" y="'+(y+4)+'">'+fmt(max*i/4)+'</text>'}
  entries.forEach(([year,r],i)=>{
    const cx=40+dx*(i+.5);
    ["revenue","cogs"].forEach((k,j)=>{
      if(!r[k])return;
      const h=128*r[k].v/max;
      svg+='<rect x="'+(cx-22+j*23)+'" y="'+(153-h)+'" width="20" height="'+h+'" fill="'+(j?"#be895b":"#357964")+'"><title>'+year+' '+labels[k]+' '+fmt(r[k].v)+units(k)+'</title></rect>';
    });
    svg+='<text x="'+cx+'" y="177" text-anchor="middle">'+year+'</text>';
  });
  return svg+'</svg><div class="legend"><b>■</b> 매출 &nbsp; <em>■</em> 매출원가</div>';
}
function trend(rows,metric){
  const points=Object.entries(rows).map(([year,r])=>{
    const previous=rows[year-1]?.revenue?.v;
    const v=metric==="margin"?r.margin?.v:(previous>0 && r.revenue?100*(r.revenue.v/previous-1):null);
    return {year,v};
  }).filter(p=>p.v!=null);
  const label=metric==="margin"?"매출총이익률":"전년 대비 매출 성장률";
  if(!points.length)return '<div><b>'+label+'</b><p>관측 자료 부족</p></div>';
  const min=Math.min(...points.map(p=>p.v)),max=Math.max(...points.map(p=>p.v));
  const w=Math.max(240,points.length*68), first=Number(points[0].year),span=Number(points.at(-1).year)-first;
  const coords=points.map(p=>[span?35+(p.year-first)*(w-70)/span:w/2,max===min?45:65-(p.v-min)*35/(max-min)]);
  let drawing="";
  points.forEach((p,i)=>{
    const [x,y]=coords[i];
    if(i && (metric!=="revenue" || p.year-points[i-1].year===1))
      drawing+='<path fill="none" stroke="#367764" stroke-width="2" d="M'+coords[i-1].join(" ")+'L'+x+' '+y+'"/>';
    drawing+='<circle cx="'+x+'" cy="'+y+'" r="3" fill="#285d4d"/><text text-anchor="middle" x="'+x+'" y="'+(y-9)+'">'+fmt(p.v)+'%</text><text text-anchor="middle" x="'+x+'" y="88">'+p.year+'</text>';
  });
  return '<div><b>'+label+'</b><svg role="img" aria-label="'+label+'" viewBox="0 0 '+w+' 100">'+drawing+'</svg></div>';
}
function renderModel(sim){
  const probs=sim ? [2,1,0].map(i=>{
    const pct=(sim.prob[i]*100).toFixed(2);
    return '<div class="prob"><div><span>'+["Bear","Base","Bull"][i]+' <small>'+(report.apple?["0% 미만","0% 이상 10% 미만","10% 이상"]:["20% 미만","20% 이상 50% 미만","50% 이상"])[i]+'</small></span><b>'+pct+'%</b></div><div class="bar"><i style="--c:'+["#c38f71","#8da9b3","#67b59a"][i]+';width:'+pct+'%"></i></div></div>';
  }).join("") : "산출 유보 · 같은 해의 양수 매출과 고객 수가 필요합니다.";
  $("summaryProb").innerHTML=$("modelProb").innerHTML=probs;
  if(report.apple){
    $("outcomes").textContent="FY2027 매출 중앙값 "+fmt(sim.p50)+"십억 달러 · 10~90백분위 "+fmt(sim.p10)+"~"+fmt(sim.p90)+"십억 달러";
    return;
  }
  $("outcomes").innerHTML=sim ? '<p>매출 중앙값 <b>'+fmt(sim.p50)+'억원</b><br>10~90백분위 '+fmt(sim.p10)+'~'+fmt(sim.p90)+'억원<br>매출총이익률 중앙값 '+(sim.margin==null?"원가 자료 필요":fmt(sim.margin)+"%")+'<br>모형상 손실 확률 '+(sim.loss==null?"원가·고정비 자료 필요":fmt(sim.loss*100)+"%")+'</p><small>민감도 · 다른 가정이 일정할 때 신규 유입률 +1%p당 매출 +'+fmt(sim.sensitivity)+'억원 (평균 가정 기준)</small>' : "";
}
function graphDiagram(edges){
  const nodes=[...new Set(edges.flatMap(e=>[e.x,e.y]))];
  const width=640,height=Math.max(280,50*nodes.length);
  const pos=new Map(nodes.map((name,i)=>{
    const angle=2*Math.PI*i/nodes.length-Math.PI/2;
    return [name,[width/2+205*Math.cos(angle),height/2+(height/2-34)*Math.sin(angle)]];
  }));
  let body="";
  for(const edge of edges){
    const [a,b]=pos.get(edge.x),[c,d]=pos.get(edge.y),color=edge.sign>0?"#287663":"#ad6644";
    const length=Math.hypot(c-a,d-b);
    if(!length)continue;
    const dx=(c-a)/length,dy=(d-b)/length;
    const offset=Math.min(53/Math.max(.01,Math.abs(dx)),18/Math.max(.01,Math.abs(dy)))+4;
    const endX=c-offset*dx,endY=d-offset*dy;
    body+='<path stroke="'+color+'" stroke-width="2" fill="none" d="M'+a+' '+b+'L'+endX+' '+endY+'"/><path fill="'+color+'" d="M'+endX+' '+endY+'l'+(-10*dx+4*dy)+' '+(-10*dy-4*dx)+'l'+(-8*dy)+' '+(8*dx)+'Z"/>';
  }
  for(const [name,[x,y]] of pos){
    body+='<rect x="'+(x-53)+'" y="'+(y-18)+'" width="106" height="36" rx="7" fill="#edf3ef" stroke="#c3d3c9"/><text text-anchor="middle" x="'+x+'" y="'+(y+4)+'">'+escape(name.slice(0,12))+'</text>';
  }
  return '<svg role="img" aria-label="투자 변수 간 방향성 가설" viewBox="0 0 '+width+' '+height+'">'+body+'</svg><p class="legend"><b>━ 양의 영향 가설</b> &nbsp; <em>━ 음의 영향 가설</em></p>';
}
function render(data){
  clearTimeout(timer);sequence++;querySequence++;report=data;
  const {rows,year}=data, curr=rows[year]||{}, prev=rows[year-1]||{};
  $("notice").textContent=data.warnings.join(" ");
  $("company").textContent=data.company;
  $("kind").textContent=data.apple?"NASDAQ · AAPL  /  소비자 기술":data.demo?"가상 기업  /  AI SaaS · Pre-Series A":"기업 투자 심사";
  $("period").textContent=(year?year+"년 연간 실적":"연간 실적 미확인")+"  ·  문서 "+new Set(data.chunks.map(c=>c.source)).size+"개"+(data.demo?"  ·  예시 자료":"");
  $("opinion").textContent=data.opinion;
  $("chart").previousElementSibling.textContent="연간 실적 · "+units("revenue");
  $("sliders").previousElementSibling.textContent=data.apple?"FY2027 · 부문별 연간 매출 성장 가정":"기초 고객 수 대비 연간 변화 · 슬라이더로 가정 변경";
  $("appleMethod").hidden=!data.apple;
  $("genericMethod").hidden=!!data.apple;
  $("kpis").innerHTML=(data.apple?["revenue","margin","profit","services"]:["revenue","margin","customers","runway"]).map(k=>{
    let change="전년 비교 자료 부족";
    if(curr[k] && prev[k] && (k==="margin" || prev[k].v>0)){
      const d=k==="margin"?curr[k].v-prev[k].v:100*(curr[k].v/prev[k].v-1);
      change="전년 대비 "+(d>0?"+":"")+fmt(d)+(k==="margin"?"%p":"%");
    }
    return '<div class="kpi">'+labels[k]+'<strong>'+(curr[k]?fmt(curr[k].v)+units(k):"자료 부족")+'</strong><small>'+change+'</small> '+refs(curr[k]?.ids)+'</div>';
  }).join("");
  $("chart").innerHTML=chart(rows);
  $("chart").innerHTML+='<div class="trends">'+trend(rows,"revenue")+trend(rows,"margin")+'</div>';
  if(curr.revenue && curr.cogs && prev.revenue?.v>0 && prev.cogs?.v>0){
    const rg=100*(curr.revenue.v/prev.revenue.v-1),cg=100*(curr.cogs.v/prev.cogs.v-1);
    $("chart").innerHTML+='<p>전년 대비 매출 변화율은 '+fmt(rg)+'%, 원가 변화율은 '+fmt(cg)+'%입니다. '+(cg>rg?"원가 증가 압력이 매출총이익률에 미친 영향을 확인하세요.":"고객당 매출과 원가 변화의 지속성을 확인하세요.")+'</p>';
  }
  $("cases").innerHTML=["bull","bear"].map((side,i)=>{
    const a=data[side],op=data[i?"bull":"bear"];
    return '<article><small class="eyebrow">'+(i?"BEAR CASE":"BULL CASE")+'</small><h2>'+(i?"위험 요인":"성장 요인")+'</h2><ul>'+a.claims.map(c=>'<li>'+escape(c.text)+' '+refs(c.ids)+' <small>'+escape(c.status)+'</small></li>').join("")+'</ul>'+(!a.claims.length?"검증된 주장 부족":"")+'<p class="sub">관련 문서 '+refs(a.evidence)+'</p>'+(op.claims.length?'<div class="metricrow"><b>상대측 반대 근거</b><p>'+escape(op.claims[0].text)+' '+refs(op.claims[0].ids)+'</p></div>':'')+'</article>';
  }).join("");
  $("questions").innerHTML='<ul>'+(data.apple?[data.bull.question,data.bear.question,"현재 주가에는 향후 어느 정도의 매출 성장과 마진 개선이 반영되어 있는가?"]:[data.bull.question,data.bear.question,curr.runway?.v<12?"현재 런웨이 안에 손익분기점에 도달할 수 있나요?":"추가 자금 조달 시점과 손익분기점의 가정은 무엇인가요?","투자 단가와 희석률을 반영한 예상 회수금액은 얼마인가요?"]).map(t=>'<li>'+escape(t)+'</li>').join("")+'</ul>';
  $("edges").innerHTML=data.graph.map(e=>'<div class="graphrow"><b>'+escape(e.x)+' &nbsp; '+(e.sign>0?"＋":"−")+' → &nbsp; '+escape(e.y)+'</b><p>'+escape(e.hypothesis)+'</p><small>관측 '+e.n+'쌍 · '+(e.r==null?"통계 추정 유보":"Pearson r "+fmt(e.r)+" · 기울기 "+fmt(e.beta))+'</small> '+refs(e.ids)+'</div>').join("");
  $("edges").insertAdjacentHTML("afterbegin",graphDiagram(data.graph));
  $("sliders").innerHTML=Object.entries(activeSliders()).map(([k,[label,min,max]])=>'<label>'+label+'<output id="out-'+k+'">'+data.defaults[k]+(k==="volatility"?"%p":"%")+'</output><input type="range" id="'+k+'" min="'+min+'" max="'+max+'" value="'+data.defaults[k]+'"></label>').join("");
  $("values").innerHTML='<table><thead><tr><th>연도</th><th>지표</th><th>수치</th><th>근거</th></tr></thead><tbody>'+Object.entries(rows).reverse().flatMap(([y,r])=>Object.entries(r).map(([k,v])=>'<tr><td>'+y+'</td><td>'+labels[k]+'</td><td>'+fmt(v.v)+units(k)+'</td><td>'+refs(v.ids)+'</td></tr>')).join("")+'</tbody></table>';
  $("conflicts").innerHTML=data.conflicts.map(c=>'<p>수치 충돌 · '+c.year+'년 '+labels[c.key]+' · 분석 제외 '+refs(c.ids)+'</p>').join("");
  $("hits").innerHTML=data.chunks.slice(0,8).map(hit).join("");$("query").value="";
  $("llm").disabled=!data.llm;
  renderModel(data.sim);tab("overview");
}
document.addEventListener("click",e=>{
  const b=e.target.closest("button");if(!b)return;
  if(b.dataset.tab||b.dataset.go)tab(b.dataset.tab||b.dataset.go);
  if(b.dataset.ref){const c=report.chunks.find(c=>c.id===b.dataset.ref);if(c){$("quoted").innerHTML=hit(c);$("citation").showModal();}}
});
$("upload").onclick=()=>$("dialog").showModal();$("cancel").onclick=()=>$("dialog").close();
$("closeQuote").onclick=()=>$("citation").close();
$("sliders").oninput=()=>{
  const params=Object.fromEntries(Object.keys(activeSliders()).map(k=>[k,Number($(k).value)]));
  for(const [k,v] of Object.entries(params))$("out-"+k).value=v+(k==="volatility"?"%p":"%");
  const seq=++sequence;clearTimeout(timer);
  timer=setTimeout(async()=>{try{const s=await api("/simulate",{params,session:report.session});if(seq===sequence)renderModel(s);}catch(err){$("notice").textContent=err.message;}},120);
};
$("searchForm").onsubmit=async e=>{
  e.preventDefault();const seq=++querySequence;
  try{const hits=await api("/search",{query:$("query").value,session:report.session});
  if(seq===querySequence)$("hits").innerHTML=hits.map(hit).join("")||"관련 근거를 찾지 못했습니다.";}catch(err){$("notice").textContent=err.message;}
};
async function encoded(file){
  const bytes=new Uint8Array(await file.arrayBuffer());
  let str="";for(let p=0;p<bytes.length;p+=8192)str+=String.fromCharCode(...bytes.subarray(p,p+8192));
  return {name:file.name,data:btoa(str)};
}
$("uploadForm").onsubmit=async e=>{
  e.preventDefault();$("submit").disabled=true;$("formStatus").textContent="문서 분석 중…";
  try{const files=[...$("files").files];
    if(files.length>20 || files.reduce((s,f)=>s+f.size,0)>16777216)throw Error("최대 20개, 합계 16MB까지 선택하세요.");
    const data=await api("/analyze",{company:$("name").value,files:await Promise.all(files.map(encoded)),llm:$("llm").checked});
    render(data);$("dialog").close();$("formStatus").textContent="";
  }catch(err){$("formStatus").textContent=err.message;}finally{$("submit").disabled=false;}
};
api(location.hash==="#demo"?"/demo":"/apple",{}).then(render).catch(err=>$("notice").textContent=err.message);

