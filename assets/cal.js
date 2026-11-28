// 空席カレンダーの共通処理。各ページが SEAT.start(設定) を呼ぶ
(function(){
  const WD=["日","月","火","水","木","金","土"];
  const $=id=>document.getElementById(id);
  const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const toD=iso=>{const p=iso.split("-").map(Number);return new Date(p[0],p[1]-1,p[2]);};
  const iso=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
  const md=s=>{const d=toD(s);return (d.getMonth()+1)+"/"+d.getDate()+"（"+WD[d.getDay()]+"）";};
  const kind=m=>m==="○"?"ok":m==="△"?"few":m==="×"?"ng":"na";
  const word={"○":"空席あり","△":"残りわずか","×":"満席","－":"設定なし"};

  function start(C){
    const st={route:C.defaultRoute,cls:C.defaultClass,day:null};
    const routeOf=id=>C.routes.find(r=>r.id===id);

    function cellState(route,date,cls){
      if(!route.runs(date)) return {s:"off"};
      if(date>C.saleLimit) return {s:"pre"};
      const v=C.get(route.id,date,cls);
      if(!v||!v.mark) return {s:"unk"};
      return {s:kind(v.mark),v};
    }

    function found(){
      const out=[];
      for(const r of C.routes) for(const d of r.dates) {
        if(d>C.saleLimit) continue;
        const hits=C.classes.filter(c=>!c.hideInFound).map(c=>({c,v:C.get(r.id,d,c.id)})).filter(x=>x.v&&(x.v.mark==="○"||x.v.mark==="△"));
        if(hits.length) out.push({r,d,hits});
      }
      out.sort((a,b)=>a.d<b.d?-1:a.d>b.d?1:0);
      $("found").innerHTML=out.length?out.map((o,i)=>`<li><button type="button" data-i="${i}"><span class="fd">${md(o.d)}</span><span class="ft">${esc(o.r.label)}　${o.hits.map(h=>esc(h.c.name)).join("、")}</span><span class="fm">${o.hits.map(h=>`<span class="mk ${kind(h.v.mark)}">${h.v.mark}</span>`).join(" ")}</span></button></li>`).join(""):"";
      $("found-empty").hidden=out.length>0;
      const hidden=C.classes.filter(c=>c.hideInFound);
      const hn=hidden.length?C.routes.reduce((n,r)=>n+r.dates.filter(d=>d<=C.saleLimit&&hidden.some(c=>{const v=C.get(r.id,d,c.id);return v&&(v.mark==="○"||v.mark==="△");})).length,0):0;
      $("found-more").hidden=!hn;
      if(hn)$("found-more").textContent=`${hidden.map(c=>c.name).filter((x,i,a)=>a.indexOf(x)===i).join("・")}なら、空きがある日が${hn}日あります。下のカレンダーで設備を切り替えると見られます。`;
      $("found").querySelectorAll("button").forEach(b=>b.onclick=()=>{const o=out[+b.dataset.i];st.route=o.r.id;st.cls=o.hits[0].c.id;st.day=o.d;draw();$("detail").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth",block:"nearest"});});
    }

    function pickers(){
      $("routes").innerHTML=C.routes.map(r=>`<button type="button" data-id="${r.id}" aria-pressed="${r.id===st.route}">${esc(r.label)}</button>`).join("");
      $("classes").innerHTML=C.classes.map(c=>`<button type="button" data-id="${c.id}" aria-pressed="${c.id===st.cls}">${esc(c.short||c.name)}</button>`).join("");
      $("routes").querySelectorAll("button").forEach(b=>b.onclick=()=>{st.route=b.dataset.id;draw();});
      $("classes").querySelectorAll("button").forEach(b=>b.onclick=()=>{st.cls=b.dataset.id;draw();});
    }

    function months(){
      const route=routeOf(st.route);
      const first=toD(C.firstDate), last=toD(C.lastDate);
      let html="";
      for(let m=new Date(first.getFullYear(),first.getMonth(),1);m<=last;m=new Date(m.getFullYear(),m.getMonth()+1,1)){
        html+=`<section class="month"><h3>${m.getFullYear()}年${m.getMonth()+1}月</h3><div class="grid" role="group" aria-label="${m.getMonth()+1}月">`;
        html+=WD.map((w,i)=>`<div class="dow${i===0?" sun":i===6?" sat":""}">${w}</div>`).join("");
        // 最初の日より前の週と、最後の日より後の週は出さない
        const wk0=new Date(first.getFullYear(),first.getMonth(),first.getDate()-first.getDay());
        const wk1=new Date(last.getFullYear(),last.getMonth(),last.getDate()+(6-last.getDay()));
        const mEnd=new Date(m.getFullYear(),m.getMonth()+1,0);
        const from=m<wk0?wk0:m, to=mEnd>wk1?wk1:mEnd;
        for(let i=0;i<from.getDay();i++) html+=`<div class="blank"></div>`;
        for(let dd=from.getDate();dd<=to.getDate();dd++){
          const d=iso(new Date(m.getFullYear(),m.getMonth(),dd));
          if(d<C.firstDate||d>C.lastDate){html+=`<div class="day off" aria-hidden="true"><span class="n">${dd}</span></div>`;continue;}
          const c=cellState(route,d,st.cls);
          if(c.s==="off"){html+=`<div class="day off"><span class="n">${dd}</span></div>`;continue;}
          const mark=c.s==="pre"?"発売前":c.s==="unk"?"確認中":c.v.mark;
          const tag=route.tag&&route.tag(d)?`<span class="tag">${esc(route.tag(d))}</span>`:"";
          const label=`${md(d)} ${c.s==="pre"?"発売前":c.s==="unk"?"確認中":word[c.v.mark]||c.v.mark}`;
          html+=`<button type="button" class="day ${c.s}" data-d="${d}" aria-pressed="${d===st.day}" aria-label="${esc(label)}"><span class="n">${dd}</span><span class="m">${esc(mark)}</span>${tag}</button>`;
        }
        html+=`</div></section>`;
      }
      $("cal").innerHTML=html;
      $("cal").querySelectorAll("button.day").forEach(b=>b.onclick=()=>{st.day=b.dataset.d;draw();});
    }

    function detail(){
      const route=routeOf(st.route), box=$("detail");
      if(!st.day||!route.runs(st.day)){box.hidden=true;return;}
      box.hidden=false;
      const d=st.day, pre=d>C.saleLimit;
      const rows=C.classes.map(c=>{
        const v=C.get(route.id,d,c.id);
        const mk=pre?`<span class="mk na">発売前</span>`:v&&v.mark?`<span class="mk ${kind(v.mark)}">${v.mark}</span> <small>${word[v.mark]||""}</small>`:`<span class="mk na">確認中</span>`;
        return `<tr><td>${esc(c.name)}${c.sub?` <small>${esc(c.sub)}</small>`:""}</td><td>${mk}</td></tr>`;
      }).join("");
      const at=C.classes.map(c=>C.get(route.id,d,c.id)).filter(v=>v&&v.at).map(v=>v.at).sort().pop();
      box.innerHTML=`<h3>${md(d)}　${esc(route.label)}</h3><p class="when">${esc(route.times(d)||"")}${at?`　｜　${esc(at)} に確認`:""}${route.tag&&route.tag(d)?`　｜　${esc(route.tag(d))}`:""}</p><table>${rows}</table>${pre?`<p class="when">発売は乗車日の1カ月前の10時からです。</p>`:`<a class="go" href="${esc(C.bookUrl)}" rel="noopener">e5489で予約する</a>`}`;
    }

    function draw(){pickers();months();detail();found();}

    fetch("data.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw new Error("HTTP "+r.status);return r.json();}).then(data=>{
      C.load(data);
      $("stamp").textContent=data.updated.slice(5).replace("-","/").replace(" ","　")+" に確認";
      draw();
    }).catch(e=>{$("stamp").textContent="データを読み込めませんでした";$("cal").innerHTML=`<p class="err">空席データを読み込めませんでした（${esc(e.message)}）。少し待ってから再読み込みしてください。</p>`;});
  }
  window.SEAT={start,toD,iso};
})();
