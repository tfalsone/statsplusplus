/* Advanced Scatter / Distribution tab controller (#142 slice 3f-1). Extracted verbatim from league.html. */
(function(){
  const SC = {};
  let loaded = false;
  const advContent=document.getElementById('advanced-content'), advStatus=document.getElementById('advanced-status'),
        svg=document.getElementById('adv-chart'), tip=document.getElementById('adv-tip'),
        xs=document.getElementById('adv-x'), ys=document.getElementById('adv-y'),
        yw=document.getElementById('adv-ywrap'), addb=document.getElementById('adv-add'),
        rmb=document.getElementById('adv-rm'), note=document.getElementById('adv-note'),
        corr=document.getElementById('adv-corr'), descEl=document.getElementById('adv-desc'),
        thr=document.getElementById('adv-thresh'), thrlab=document.getElementById('adv-thlabel'),
        poschips=document.getElementById('adv-poschips'),
        togchips=document.getElementById('adv-toggle-chips');
  let side='bat', mode2d=false, thresh=0, threshBB=50, posOn=new Set();
  // Chart indicators the user can toggle. Defaults keep the view clean (line +
  // mean + good-zone on; heavier analytical overlays off). Persisted per browser.
  const TOGGLES=[
    {k:'line',  label:'Regression line', def:true,  d2only:true},
    {k:'band',  label:'Confidence band', def:false, d2only:true},
    {k:'out',   label:'Outliers',        def:false, d2only:true},
    {k:'quad',  label:'Quadrants',       def:false, d2only:true},
    {k:'mean',  label:'Mean lines',      def:true,  d2only:false},
    {k:'zone',  label:'Good-zone shading',def:true, d2only:false},
    {k:'lgavg', label:'League avg',      def:false, d2only:false},
  ];
  let tog={};
  (function loadTog(){
    let saved={};
    try{ saved=JSON.parse(localStorage.getItem('advToggles')||'{}'); }catch(e){}
    TOGGLES.forEach(t=>{ tog[t.k] = (t.k in saved)?!!saved[t.k]:t.def; });
  })();
  function saveTog(){ try{ localStorage.setItem('advToggles', JSON.stringify(tog)); }catch(e){} }
  function on(k){ return !!tog[k]; }
  let _lastReg=null;  // {m,b} of the current 2D fit, for residual-on-hover
  function buildToggleChips(){
    togchips.innerHTML='';
    TOGGLES.forEach(t=>{
      const el=document.createElement('span');
      el.className='adv-poschip'+(tog[t.k]?' on':''); el.textContent=t.label;
      if(t.d2only) el.title='Applies to the 2-metric (scatter) view';
      el.onclick=()=>{ tog[t.k]=!tog[t.k]; el.classList.toggle('on', tog[t.k]); saveTog(); draw(); };
      togchips.appendChild(el);
    });
  }
  // Larger logical canvas; the SVG scales to the panel width via viewBox.
  let W=1000; const PAD_L=70, PAD_R=24;
  const wrap=document.getElementById('adv-wrap');
  // The chart is drawn at its own size: as wide as its box (700 to 1000), so type stays at its drawn size. Narrower than 700, it keeps 700
  // and scrolls sideways inside its box (a 14px tick would otherwise print at 5px).
  function fitWidth(){ const avail=wrap.clientWidth||1000; const narrow=avail<700;
    W = narrow ? 700 : Math.min(1000, avail); svg.style.width = narrow ? W+'px' : '100%'; wrap.style.overflowX = narrow ? 'auto' : '';
    if(narrow){ wrap.setAttribute('tabindex','0'); wrap.setAttribute('role','region'); wrap.setAttribute('aria-label','Advanced stats chart'); }
    else { wrap.removeAttribute('tabindex'); wrap.removeAttribute('role'); wrap.removeAttribute('aria-label'); } }
  function pool(){ return (side==='bat'?SC.hitters:SC.pitchers)||[]; }
  function stats(){ return (side==='bat'?SC.hitter_stats:SC.pitcher_stats)||[]; }
  function ratings(){ return (side==='bat'?SC.hitter_ratings:SC.pitcher_ratings)||[]; }
  function dir(k){ return (SC.direction&&SC.direction[k])||'neutral'; }  // 'high'|'low'|'neutral'
  function lgAvg(k){ return (SC.lgavg && k in SC.lgavg) ? SC.lgavg[k] : null; }
  function posList(){ return (side==='bat'?SC.hitter_pos:SC.pitcher_pos)||[]; }
  // Batted-ball metrics (the "Batted ball" group) count batted balls: the slider then reads "min N batted balls".
  function isBB(k){ return !!(SC.bb && SC.bb.keys && SC.bb.keys.includes(k)); }
  function usesBB(){ return isBB(xs.value) || (mode2d && isBB(ys.value)); }
  function ptOf(d){ return (usesBB() ? d.bip : d.pt) || 0; }
  function cutoff(){ return usesBB() ? threshBB : thresh; }
  function shown(){ return pool().filter(d=>ptOf(d)>=cutoff() && posOn.has(d.pos)); }
  function buildChips(){
    posOn=new Set(posList());  // all on by default
    poschips.innerHTML='';
    posList().forEach(pz=>{
      const el=document.createElement('span');
      el.className='adv-poschip on'; el.textContent=pz; el.dataset.pos=pz;
      el.onclick=()=>{ if(posOn.has(pz)){posOn.delete(pz); el.classList.remove('on');}
                       else {posOn.add(pz); el.classList.add('on');} draw(); };
      poschips.appendChild(el);
    });
  }
  window.advPosAll=function(on){ posOn=on?new Set(posList()):new Set();
    poschips.querySelectorAll('.adv-poschip').forEach(el=>el.classList.toggle('on', on)); draw(); };
  function setupSlider(){
    // span the server floor → ~1.5× the qualified mark; default at qualified.
    const qual = (side==='bat'?SC.pa_qual:SC.ip_qual)||1;
    thresh=qual; threshBB=(SC.bb&&SC.bb.bip_default)||50;
    syncSlider();
  }
  // The slider follows the metric: PA or IP for the stats, batted balls (default 50) for the batted-ball metrics.
  function syncSlider(){
    if(usesBB() && SC.bb){ thr.min=SC.bb.bip_floor||10; thr.max=SC.bb.bip_max||200; thr.step=SC.bb.bip_step||5; thr.value=threshBB; return; }
    const qual = (side==='bat'?SC.pa_qual:SC.ip_qual)||1;
    const floor = (side==='bat'?SC.pa_floor:SC.ip_floor)||1;
    const maxv = Math.max(floor, Math.round(qual*1.5));
    thr.min=floor; thr.max=maxv; thr.step=Math.max(1,Math.round((maxv-floor)/60));
    thresh=Math.max(floor, Math.min(maxv, thresh)); thr.value=thresh;
  }
  function fillSel(keep){
    const keepX=keep&&xs.value, keepY=keep&&ys.value;
    xs.innerHTML=''; ys.innerHTML='';
    // Grouped: a "Stats" optgroup then a "Ratings" optgroup (current tools,
    // normalized 20-80). The 2D regression over a rating × stat pair shows how
    // well a tool tracks production league-wide.
    const noStats = !!SC.bb && !SC.stats_season;    // a season with no stat line: stats and ratings would only give an empty chart
    function build(sel){
      const st=stats();
      if(!noStats && st.length){
        const gS=document.createElement('optgroup'); gS.label='Stats';
        st.forEach(s=>gS.appendChild(new Option(s,s)));
        sel.appendChild(gS);
      }
      const bbl=(side==='bat'?SC.hitter_bb:SC.pitcher_bb)||[];
      if(bbl.length){
        const gB=document.createElement('optgroup'); gB.label='Batted ball';
        bbl.forEach(s=>gB.appendChild(new Option(s,s)));
        sel.appendChild(gB);
      }
      const rr=noStats?[]:ratings();
      if(rr.length){
        const gR=document.createElement('optgroup'); gR.label='Ratings';
        rr.forEach(s=>gR.appendChild(new Option(s,s)));
        sel.appendChild(gR);
      }
    }
    build(xs); build(ys);
    if(xs.options.length){ xs.selectedIndex=0; ys.selectedIndex=Math.min(1, ys.options.length-1); }
    const has=(sel,v)=>[...sel.options].some(o=>o.value===v);
    if(keepX && has(xs,keepX)) xs.value=keepX;        // a new season keeps the metrics the user picked
    if(keepY && has(ys,keepY)) ys.value=keepY;
  }
  function range(k){ const v=shown().map(d=>d[k]).filter(x=>x!=null);
    if(!v.length) return [0,1];
    let lo=Math.min(...v), hi=Math.max(...v);
    if(SC.zero_axes && SC.zero_axes.includes(k)){ lo=Math.min(lo,0); hi=Math.max(hi,0); }   // a gap reads from 0
    const p=(hi-lo)*0.06||1;
    let loPad=lo-p; const hiPad=hi+p;
    // Don't pad below a natural floor of 0 when all values are non-negative
    // (e.g. HR, ERA, rate stats can't go negative — avoid an axis minimum of -2.3).
    if(lo>=0 && loPad<0) loPad=0;
    return [loPad,hiPad]; }
  function mean(k){ const v=shown().map(d=>d[k]).filter(x=>x!=null);
    return v.length? v.reduce((a,b)=>a+b,0)/v.length : null; }
  function fmt(v){ return +(+v).toFixed(3); }
  // Round ticks (1, 2 or 5 times a power of ten, whole numbers for integer axes) so a scale reads 0.00, 0.05, 0.10 and a range that
  // spans 0 has a tick at 0. Percentages and mph keep at least one decimal; xwOBA and the gap show what the step needs.
  function niceTicks(k, lo, hi){
    const span=hi-lo; if(!(span>0)) return {ticks:[lo], step:1};
    const raw=span/8, mag=Math.pow(10,Math.floor(Math.log10(raw))), f=raw/mag;
    let step=(f<=1?1:f<=2?2:f<=5?5:10)*mag;
    if(isIntAxis(k) && step<1) step=1;
    const ticks=[]; for(let v=Math.ceil(lo/step-1e-9)*step; v<=hi+step*1e-9; v+=step) ticks.push(Math.abs(v)<step*1e-9?0:+v.toFixed(10));
    return {ticks, step};
  }
  function fmtTick(k, v, step){
    if(isIntAxis(k)) return String(Math.round(v));
    const need=Math.max(0, -Math.floor(Math.log10(step)+1e-9)), dd=SC.decimals&&SC.decimals[k];
    return (+v).toFixed(Math.max(need, (dd!=null&&dd<=1)?dd:0));
  }
  // Whole-number axis ticks for integer-valued axes (ratings on the 20-80 scale,
  // HR, SB, Comp, IP) — fractional tick labels like "41.167" are meaningless for
  // these. Rate stats (ERA, AVG, OPS, K/9) keep decimals. Detected from the data:
  // an axis whose every shown value is an integer is an integer axis.
  function isIntAxis(k){ const v=shown().map(d=>d[k]).filter(x=>x!=null);
    return v.length>0 && v.every(x=>Number.isInteger(x)); }
  // Percentages and mph read in one decimal (SC.decimals), integer-valued stats stay whole, the rest keep their precision.
  function fmtAxis(k, v){ const dd=SC.decimals&&SC.decimals[k]; if(dd!=null) return (+v).toFixed(dd);
    return isIntAxis(k) ? Math.round(v) : fmt(v); }
  // Good-zone gradient: a very subtle green wash toward the "better" end (1D) or
  // corner (2D), so the desirable region reads at a glance WITHOUT inverting any
  // axis (the numbers stay honest). Driven by the per-stat direction map. Neutral
  // axes contribute no pull. Returns an SVG <defs>+<rect> string to draw UNDER
  // the gridlines/dots, or '' when neither axis has a direction.
  let _gzc=0;
  function goodZone1d(xk, bx, by, bw, bh){
    const d=dir(xk); if(d==='neutral') return '';
    // Good end: high → right (x2=1), low → left (x2=0).
    const x2 = d==='high' ? 1 : 0, x1 = d==='high' ? 0 : 1;
    const id='gz'+(++_gzc);
    return `<defs><linearGradient id="${id}" x1="${x1}" y1="0" x2="${x2}" y2="0">`
      +`<stop offset="0" stop-color="#4caf50" stop-opacity="0"/>`
      +`<stop offset="1" stop-color="#4caf50" stop-opacity="0.10"/></linearGradient></defs>`
      +`<rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="url(#${id})"/>`;
  }
  function goodZone2d(xk, yk, bx, by, bw, bh){
    const dxp=dir(xk), dyp=dir(yk);
    if(dxp==='neutral' && dyp==='neutral') return '';
    // Good corner in gradient coords (0,0)=top-left … x: high→right, low→left;
    // y: high→bottom-data = top-pixel, so "good" high-y is the TOP (y small).
    // SVG py() already maps high data values to small y (top), so:
    //   x good end: high→x2=1 (right), low→0 (left), neutral→center 0.5
    //   y good end: high→y2=0 (top),  low→1 (bottom), neutral→center 0.5
    const gx = dxp==='neutral'?0.5:(dxp==='high'?1:0);
    const gy = dyp==='neutral'?0.5:(dyp==='high'?0:1);
    const id='gz'+(++_gzc);
    // Radial wash centered on the good corner.
    return `<defs><radialGradient id="${id}" cx="${gx}" cy="${gy}" r="1.1">`
      +`<stop offset="0" stop-color="#4caf50" stop-opacity="0.12"/>`
      +`<stop offset="0.6" stop-color="#4caf50" stop-opacity="0.03"/>`
      +`<stop offset="1" stop-color="#4caf50" stop-opacity="0"/></radialGradient></defs>`
      +`<rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="url(#${id})"/>`;
  }
  function linreg(pts){ // pts: [[x,y]] -> {m,b,r2,r}
    const n=pts.length; if(n<3) return null;
    let sx=0,sy=0,sxx=0,syy=0,sxy=0;
    for(const [x,y] of pts){ sx+=x; sy+=y; sxx+=x*x; syy+=y*y; sxy+=x*y; }
    const dx=n*sxx-sx*sx; if(dx===0) return null;
    const m=(n*sxy-sx*sy)/dx, b=(sy-m*sx)/n;
    const dy=n*syy-sy*sy; const r=(dy>0)?(n*sxy-sx*sy)/Math.sqrt(dx*dy):0;
    return {m,b,r,r2:r*r};
  }
  function draw(){
    if(!loaded) return;
    fitWidth();
    const P=pool(), xk=xs.value;
    // shown items carry their index in the full pool (for tooltip lookup)
    const cut=cutoff();
    const unit = usesBB()?'batted balls':(side==='bat'?'PA':'IP');
    thrlab.textContent = 'min '+cut+' '+unit;
    corr.textContent='';
    descEl.textContent = [xs.value].concat(mode2d?[ys.value]:[]).map(k=>(SC.descriptions&&SC.descriptions[k])?k+': '+SC.descriptions[k]:'').filter(Boolean).join(' ');
    if(!P.length || !xk || (mode2d && !ys.value)){
      _lastReg=null; tip.style.display='none'; svg.innerHTML=''; svg.setAttribute('viewBox',`0 0 ${W} 120`);
      note.textContent = !P.length ? ('No qualifying '+(side==='bat'?'hitters':'pitchers')+' available for this season.') : 'No metrics available for this view.';
      return;
    }
    const data=P.map((d,i)=>({d,i})).filter(o=>ptOf(o.d)>=cut && posOn.has(o.d.pos));
    note.textContent = data.length+' '+(side==='bat'?'hitters':'pitchers')+' shown (≥'+cut+' '+unit+')'+
      (mode2d?' · each dot a player, hover for detail':' · vertical thickness = how many players share that value');
    let s='';
    if(!mode2d){
      _lastReg=null;
      const Hh=360; svg.setAttribute('viewBox',`0 0 ${W} ${Hh}`);
      const T=24,B=50,[x0,x1]=range(xk);
      const px=v=>PAD_L+(v-x0)/(x1-x0)*(W-PAD_L-PAD_R);
      const midY=T+(Hh-T-B)/2;
      if(on('zone')) s+=goodZone1d(xk, PAD_L, T, W-PAD_L-PAD_R, (Hh-B)-T);
      const xt=niceTicks(xk,x0,x1);
      for(const gx of xt.ticks){
        s+=`<line x1="${px(gx)}" y1="${T}" x2="${px(gx)}" y2="${Hh-B}" stroke="#262626"/>`;
        s+=`<text x="${px(gx)}" y="${Hh-B+18}" fill="#999" font-size="14" text-anchor="middle">${fmtTick(xk,gx,xt.step)}</text>`; }
      s+=`<line x1="${PAD_L}" y1="${midY}" x2="${W-PAD_R}" y2="${midY}" stroke="#333"/>`;
      s+=`<text x="${(PAD_L+W-PAD_R)/2}" y="${Hh-6}" fill="#ccc" font-size="16" text-anchor="middle">${xk}</text>`;
      // mean line (vertical) across the shown pool
      const mx=mean(xk);
      if(on('mean') && mx!=null){ const mxp=px(mx);
        s+=`<line x1="${mxp}" y1="${T}" x2="${mxp}" y2="${Hh-B}" stroke="#bbb" stroke-width="1.5"/>`;
        s+=`<text x="${mxp}" y="${T-4}" fill="#bbb" font-size="12" text-anchor="middle">mean ${fmtAxis(xk,mx)}</text>`; }
      // league-average reference line (distinct from the shown-pool mean)
      const la1=lgAvg(xk);
      if(on('lgavg') && la1!=null && la1>=x0 && la1<=x1){ const lap=px(la1);
        s+=`<line x1="${lap}" y1="${T}" x2="${lap}" y2="${Hh-B}" stroke="#e9c46a" stroke-width="1" stroke-dasharray="3 3" opacity="0.7"/>`;
        s+=`<text x="${lap}" y="${Hh-B+34}" fill="#e9c46a" font-size="11" text-anchor="middle">lg avg ${fmtAxis(xk,la1)}</text>`; }
      // Beeswarm: bin by pixel column, stack dots symmetrically outward from the
      // center line so denser x-values radiate wider (violin silhouette).
      const DOT=5, SP=10, COLW=11;
      const pts=data.filter(o=>o.d[xk]!=null).sort((a,b)=>a.d[xk]-b.d[xk]);
      const colCount={}; const placed=[];
      for(const o of pts){
        const xpix=px(o.d[xk]); const col=Math.round(xpix/COLW);
        const k=(colCount[col]||0); colCount[col]=k+1;
        const step=Math.ceil(k/2)*(k%2===1?1:-1);
        const cy=Math.max(T+DOT, Math.min(Hh-B-DOT, midY + step*SP));
        placed.push({o, cx:xpix, cy});
      }
      placed.sort((a,b)=>a.o.d.mine-b.o.d.mine).forEach(p=>{
        s+=`<circle class="advdot" data-i="${p.o.i}" cx="${p.cx.toFixed(1)}" cy="${p.cy.toFixed(1)}" r="${p.o.d.mine?6:4}" fill="${p.o.d.mine?'#4caf50':'#5aa9e6'}" fill-opacity="${p.o.d.mine?0.95:0.55}" stroke="${p.o.d.mine?'#fff':'none'}" stroke-width="0.8"/>`; });
    } else {
      const Hh=620; svg.setAttribute('viewBox',`0 0 ${W} ${Hh}`);
      const yk=ys.value, T=20,B=54,[x0,x1]=range(xk),[y0,y1]=range(yk);
      const px=v=>PAD_L+(v-x0)/(x1-x0)*(W-PAD_L-PAD_R), py=v=>Hh-B-(v-y0)/(y1-y0)*(Hh-T-B);
      if(on('zone')) s+=goodZone2d(xk, yk, PAD_L, T, W-PAD_L-PAD_R, (Hh-B)-T);
      const xt=niceTicks(xk,x0,x1), yt=niceTicks(yk,y0,y1);
      for(const gx of xt.ticks){
        s+=`<line x1="${px(gx)}" y1="${T}" x2="${px(gx)}" y2="${Hh-B}" stroke="#262626"/>`;
        s+=`<text x="${px(gx)}" y="${Hh-B+18}" fill="#999" font-size="14" text-anchor="middle">${fmtTick(xk,gx,xt.step)}</text>`; }
      for(const gy of yt.ticks){
        s+=`<line x1="${PAD_L}" y1="${py(gy)}" x2="${W-PAD_R}" y2="${py(gy)}" stroke="#262626"/>`;
        s+=`<text x="${PAD_L-8}" y="${py(gy)+4}" fill="#999" font-size="14" text-anchor="end">${fmtTick(yk,gy,yt.step)}</text>`; }
      s+=`<text x="${(PAD_L+W-PAD_R)/2}" y="${Hh-8}" fill="#ccc" font-size="16" text-anchor="middle">${xk}</text>`;
      s+=`<text x="18" y="${(T+Hh-B)/2}" fill="#ccc" font-size="16" text-anchor="middle" transform="rotate(-90 18 ${(T+Hh-B)/2})">${yk}</text>`;
      // Quadrant labels — name the four regions split at the two means, so each
      // corner is self-documenting (e.g. high-stuff/low-K = underperforming).
      if(on('quad')){
        const mX=mean(xk), mY=mean(yk);
        if(mX!=null && mY!=null){
          const lx=PAD_L+8, rx=W-PAD_R-8, ty=T+14, by2=Hh-B-8;
          const q=(x,y,anc,txt)=>`<text x="${x}" y="${y}" fill="#777" font-size="11" text-anchor="${anc}" font-style="italic">${txt}</text>`;
          s+=q(rx,ty,'end',`↑${yk} · ↑${xk}`);
          s+=q(lx,ty,'start',`↑${yk} · ↓${xk}`);
          s+=q(rx,by2,'end',`↓${yk} · ↑${xk}`);
          s+=q(lx,by2,'start',`↓${yk} · ↓${xk}`);
        }
      }
      // mean crosshairs over the shown pool
      const mx=mean(xk), my=mean(yk);
      if(on('mean') && mx!=null){ const mxp=px(mx);
        s+=`<line x1="${mxp}" y1="${T}" x2="${mxp}" y2="${Hh-B}" stroke="#bbb" stroke-width="1.3" opacity="0.8"/>`;
        s+=`<text x="${mxp+3}" y="${T+12}" fill="#bbb" font-size="11">mean ${fmtAxis(xk,mx)}</text>`; }
      if(on('mean') && my!=null){ const myp=py(my);
        s+=`<line x1="${PAD_L}" y1="${myp}" x2="${W-PAD_R}" y2="${myp}" stroke="#bbb" stroke-width="1.3" opacity="0.8"/>`;
        s+=`<text x="${W-PAD_R-3}" y="${myp-3}" fill="#bbb" font-size="11" text-anchor="end">mean ${fmtAxis(yk,my)}</text>`; }
      // league-average crosshairs (distinct from the shown-pool mean)
      const laX=lgAvg(xk), laY=lgAvg(yk);
      if(on('lgavg') && laX!=null && laX>=x0 && laX<=x1){ const p=px(laX);
        s+=`<line x1="${p}" y1="${T}" x2="${p}" y2="${Hh-B}" stroke="#e9c46a" stroke-width="1" stroke-dasharray="3 3" opacity="0.6"/>`; }
      if(on('lgavg') && laY!=null && laY>=y0 && laY<=y1){ const p=py(laY);
        s+=`<line x1="${PAD_L}" y1="${p}" x2="${W-PAD_R}" y2="${p}" stroke="#e9c46a" stroke-width="1" stroke-dasharray="3 3" opacity="0.6"/>`; }
      // regression line + r/R2 (+ optional confidence band + outlier rings)
      const pairs=data.filter(o=>o.d[xk]!=null&&o.d[yk]!=null).map(o=>[o.d[xk],o.d[yk]]);
      const reg=linreg(pairs);
      const SMALL_N=10;  // below this a line is noise — suppress it
      _lastReg = (reg && pairs.length>=SMALL_N) ? {m:reg.m, b:reg.b} : null;
      if(reg && pairs.length>=SMALL_N){
        // ±1 standard-error-of-estimate confidence band (how tight the fit is).
        if(on('band')){
          let sse=0; for(const [x,y] of pairs){ const e=y-(reg.m*x+reg.b); sse+=e*e; }
          const se=Math.sqrt(sse/(pairs.length-2));
          const clampY=v=>Math.max(y0,Math.min(y1,v));
          const yAu=reg.m*x0+reg.b+se, yBu=reg.m*x1+reg.b+se;
          const yAl=reg.m*x0+reg.b-se, yBl=reg.m*x1+reg.b-se;
          s+=`<polygon points="${px(x0)},${py(clampY(yAu))} ${px(x1)},${py(clampY(yBu))} ${px(x1)},${py(clampY(yBl))} ${px(x0)},${py(clampY(yAl))}" fill="#e9c46a" opacity="0.08"/>`;
        }
        if(on('line')){
          const yA=reg.m*x0+reg.b, yB=reg.m*x1+reg.b;
          s+=`<line x1="${px(x0)}" y1="${py(Math.max(y0,Math.min(y1,yA)))}" x2="${px(x1)}" y2="${py(Math.max(y0,Math.min(y1,yB)))}" stroke="#e9c46a" stroke-width="2" stroke-dasharray="6 4" opacity="0.85"/>`;
        }
        // Goodness-oriented r: when BOTH axes have a better-direction, flip the
        // displayed sign so POSITIVE always means "the relationship runs toward
        // better" (e.g. Stuff↑ × ERA↓ shows +, not −). r² unchanged.
        const dx_=dir(xk), dy_=dir(yk);
        let rShown=reg.r, oriented=false;
        if(dx_!=='neutral' && dy_!=='neutral'){
          oriented=true;
          const flip=(dx_==='low')!==(dy_==='low');
          rShown = flip ? -reg.r : reg.r;
        }
        const rHint = oriented ? ` <span style="opacity:0.7">(+ = toward better)</span>` : '';
        corr.innerHTML=`Correlation: <span style="color:#e9c46a">r = ${rShown>=0?'+':''}${rShown.toFixed(2)}</span> · R² = ${reg.r2.toFixed(2)} <span style="opacity:0.7">(n=${pairs.length})</span>${rHint}`;
      } else if(reg){
        corr.innerHTML=`<span style="opacity:0.7">Too few players (n=${pairs.length}) for a reliable fit — loosen the filter.</span>`;
      } else corr.textContent='';
      // Residual outliers — the players furthest from the regression prediction,
      // i.e. who most beat / miss their expected production. Ring the top few.
      let outSet=new Set();
      if(on('out') && reg && pairs.length>=SMALL_N){
        const withRes=data.filter(o=>o.d[xk]!=null&&o.d[yk]!=null)
          .map(o=>({o, res:o.d[yk]-(reg.m*o.d[xk]+reg.b)}));
        withRes.sort((a,b)=>Math.abs(b.res)-Math.abs(a.res));
        withRes.slice(0, Math.min(6, withRes.length)).forEach(w=>outSet.add(w.o.i));
      }
      data.filter(o=>o.d[xk]!=null&&o.d[yk]!=null).sort((a,b)=>a.d.mine-b.d.mine).forEach(o=>{
        const isOut=outSet.has(o.i);
        const rr=o.d.mine?6:(isOut?5.5:4);
        const stroke=isOut?'#e9c46a':(o.d.mine?'#fff':'none');
        const sw=isOut?1.6:0.8;
        s+=`<circle class="advdot" data-i="${o.i}" cx="${px(o.d[xk])}" cy="${py(o.d[yk])}" r="${rr}" fill="${o.d.mine?'#4caf50':'#5aa9e6'}" fill-opacity="${o.d.mine?0.95:0.55}" stroke="${stroke}" stroke-width="${sw}"/>`; });
    }
    svg.innerHTML=s;
  }
  svg.addEventListener('mousemove',e=>{ const t=e.target;
    if(t.classList && t.classList.contains('advdot')){ const d=pool()[+t.dataset.i], xk=xs.value;
      if(!d) return;
      let txt='<b>'+d.name+'</b> <span style="color:#888">'+d.team+' · '+d.pos+'</span><br>'+xk+': '+d[xk];
      if(mode2d) txt+=' · '+ys.value+': '+d[ys.value];
      if(mode2d && _lastReg && d[xs.value]!=null && d[ys.value]!=null){
        const pred=_lastReg.m*d[xs.value]+_lastReg.b;
        const res=d[ys.value]-pred;
        const sign=res>=0?'+':'';
        txt+=`<br><span style="color:#e9c46a; font-size:11px">${sign}${(+res).toFixed(2)} vs expected ${ys.value}</span>`;
      }
      const nn=[]; if(d.pt!=null) nn.push(d.pt+(side==='bat'?' PA':' IP')); if(d.bip!=null) nn.push(d.bip+' batted balls');
      txt+='<br><span style="color:#888">'+nn.join(' · ')+'</span>';
      txt+='<br><span style="color:#5aa9e6; font-size:11px">click → player page</span>';
      tip.innerHTML=txt; tip.style.display='block';
      const w=document.getElementById('adv-wrap').getBoundingClientRect();
      tip.style.left=(e.clientX-w.left+12)+'px'; tip.style.top=(e.clientY-w.top+12)+'px';
    } else tip.style.display='none'; });
  svg.addEventListener('mouseleave',()=>tip.style.display='none');
  // Click a dot → that player's page (point dicts carry pid).
  svg.addEventListener('click',e=>{ const t=e.target;
    if(t.classList && t.classList.contains('advdot')){
      const d=pool()[+t.dataset.i];
      if(d && d.pid) window.location.href='/player/'+d.pid;
    }});
  window.advSide=function(sd,el){ side=sd; tip.style.display='none'; document.querySelectorAll('.adv-side').forEach(x=>{ const on=x===el; x.classList.toggle('active',on); x.setAttribute('aria-pressed',on?'true':'false'); }); fillSel(); setupSlider(); buildChips(); draw(); };
  addb.onclick=()=>{ mode2d=true; yw.style.display=''; addb.style.display='none'; rmb.style.display=''; syncSlider(); draw(); };
  rmb.onclick=()=>{ mode2d=false; yw.style.display='none'; addb.style.display=''; rmb.style.display='none'; syncSlider(); draw(); };
  thr.oninput=()=>{ if(usesBB()) threshBB=+thr.value; else thresh=+thr.value; draw(); };
  xs.onchange=()=>{ syncSlider(); draw(); }; ys.onchange=xs.onchange;
  let lastBoxW=0;
  if(window.ResizeObserver) new ResizeObserver(()=>{ if(loaded && wrap.clientWidth>0 && wrap.clientWidth!==lastBoxW){ lastBoxW=wrap.clientWidth; draw(); } }).observe(wrap);
  const EMPTY_HTML='<div class="lt-empty"><p>No qualifying player stats available yet for Advanced Stats. Run Refresh from the top bar once season stats are loaded, or check your league setup in Settings.</p><a class="lt-cta" href="/settings">Open Settings</a></div>';
  function applyData(keep) {
    tip.style.display='none';
    const hasAny=(Array.isArray(SC.hitters)&&SC.hitters.length>0)||(Array.isArray(SC.pitchers)&&SC.pitchers.length>0);
    if(!hasAny){ loaded=false; advContent.classList.add('lt-hidden'); advStatus.innerHTML=EMPTY_HTML; return; }
    const wasHidden=advContent.classList.contains('lt-hidden');
    advStatus.innerHTML=''; loaded=true;
    if(!keep||wasHidden){
      side='bat'; mode2d=false;
      document.querySelectorAll('.adv-side').forEach(x=>{ const on=x.id==='adv-bat'; x.classList.toggle('active',on); x.setAttribute('aria-pressed',on?'true':'false'); });
      yw.style.display='none'; addb.style.display=''; rmb.style.display='none';
    }
    fillSel(keep&&!wasHidden);
    if(!keep||wasHidden){ setupSlider(); buildChips(); buildToggleChips(); } else syncSlider();
    advContent.classList.remove('lt-hidden'); lastBoxW=wrap.clientWidth; draw();
  }
  // The season stepper (advanced_season.js) hands over a new season's points; the chart updates in place.
  window.AdvChart = { data: SC, loaded: false, apply: function(next){
    Object.keys(SC).forEach(k=>delete SC[k]); if(next&&typeof next==='object') Object.assign(SC, next);
    applyData(true);
  }};
  LeagueTabs.register('advanced', {
    label: 'Advanced Stats', container: '#advanced-status', skeleton: { rows: 6, toolbar: true },
    load(ctx) {
      loaded=false; window.AdvChart.loaded=false; tip.style.display='none'; advContent.classList.add('lt-hidden');
      if(window.AdvSeason&&window.AdvSeason.cancel) window.AdvSeason.cancel();
      return fetch('/api/league/scatter', { signal: ctx.signal }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
    },
    render(data) {
      Object.keys(SC).forEach(k=>delete SC[k]); if(data&&typeof data==='object') Object.assign(SC, data);
      window.AdvChart.loaded=true;
      if(window.AdvSeason&&typeof window.AdvSeason.init==='function') window.AdvSeason.init(SC);
      applyData(false);
    },
    onShow() { if (loaded && !advContent.classList.contains('lt-hidden')) { lastBoxW = wrap.clientWidth; draw(); } },
  });
})();
