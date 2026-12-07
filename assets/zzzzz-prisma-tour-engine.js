/* Prisma Solar · product tour. Solo navegación de lectura; no usa API, fetch ni callbacks propios. */
(function(){
  'use strict';
  const cfg=window.PrismaTourConfig;
  // Resolver el SVG oficial junto a este archivo, incluso con prefijo de Dash.
  const logoUrl=new URL('solar-logo.svg',document.currentScript?.src||new URL('assets/',document.baseURI)).href;
  if(!cfg || window.__prismaTourLoaded) return;
  window.__prismaTourLoaded=true;
  const modes={always:'Cada carga',session:'Sesión',first:'Primera visita',manual:'Manual'};
  const modeKey='prisma-tour-mode-v1', seenKey='prisma-tour-seen-v1';
  const get=(store,key)=>{try{return window[store].getItem(key)}catch(_){return null}};
  const put=(store,key,val)=>{try{window[store].setItem(key,val)}catch(_){}};
  let mode=get('localStorage',modeKey); if(!Object.hasOwn(modes,mode)) mode=cfg.defaultMode;
  let layer, panel, shade, mask, lines, app, oldInert, previousFocus, timer, raf, toastTimer;
  let state='closed', index=-1, generation=0, ready=false, lastGeometry='', lastScrollTarget=null, started=false, animatedGeneration=-1;
  const q=(s,root=document)=>root.querySelector(s);
  const el=(tag,cl,text)=>{const n=document.createElement(tag);if(cl)n.className=cl;if(text!=null)n.textContent=text;return n};
  const ns='http://www.w3.org/2000/svg';
  const svg=(tag,attrs={})=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);return n};
  const add=(parent,...children)=>{parent.append(...children);return parent};
  const button=(text,cl,fn)=>{const b=el('button',cl,text);b.type='button';b.addEventListener('click',fn);return b};
  function markSeen(){put('sessionStorage',seenKey,'1');put('localStorage',seenKey,'1')}
  function setMode(m){if(!Object.hasOwn(modes,m))return;mode=m;put('localStorage',modeKey,m);if(state!=='closed')markSeen()}
  function modalOpen(){return state==='closed'&&[...document.querySelectorAll('.modal.show, [role="dialog"][aria-modal="true"]:not(#prisma-tour-layer)')].some(n=>n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden')}
  function createLayer(){
    layer=el('div');layer.id='prisma-tour-layer';layer.hidden=true;layer.setAttribute('role','dialog');layer.setAttribute('aria-modal','true');layer.setAttribute('aria-labelledby','prisma-tour-title');
    shade=svg('svg',{'class':'pt-shade','aria-hidden':'true'});
    const defs=svg('defs');mask=svg('mask',{id:'prisma-tour-mask',maskUnits:'userSpaceOnUse',x:0,y:0,width:'100%',height:'100%'});defs.append(mask);
    shade.append(defs,svg('rect',{width:'100%',height:'100%',fill:'#101923','fill-opacity':'.32',mask:'url(#prisma-tour-mask)'}));
    lines=svg('svg',{'class':'pt-lines','aria-hidden':'true'});
    panel=el('section','pt-panel');panel.tabIndex=-1;
    layer.append(shade,lines,panel);document.body.append(layer);
    layer.addEventListener('keydown',e=>{
      if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();close(state==='welcome'||state==='step');return}
      // Flecha derecha: solo avanzar en el recorrido activo, nunca en bienvenida o ayuda.
      if(e.key==='ArrowRight'&&state==='step'&&!panel.classList.contains('pt-loading')){
        if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.isComposing)return;
        if(e.target.closest?.('input,textarea,select,[contenteditable]:not([contenteditable="false"]),[role="textbox"]'))return;
        e.preventDefault();e.stopImmediatePropagation();
        if(!e.repeat&&index<cfg.steps.length-1)q('[data-pt-next]',panel)?.click();
        return;
      }
      if(e.key==='Tab'){
        const items=[...panel.querySelectorAll('button:not([disabled]),a[href],input:not([disabled])')];
        if(!items.length){e.preventDefault();panel.focus();return}
        const pos=items.indexOf(document.activeElement);
        if(e.shiftKey&&(pos<=0)){e.preventDefault();items.at(-1).focus()}
        else if(!e.shiftKey&&(pos<0||pos===items.length-1)){e.preventDefault();items[0].focus()}
      }
    });
    // La capa intercepta el puntero incluso en los huecos SVG. El árbol Dash queda inerte.
    layer.addEventListener('wheel',e=>{if(!panel.contains(e.target))e.preventDefault()},{passive:false});
    layer.addEventListener('touchmove',e=>{if(!panel.contains(e.target))e.preventDefault()},{passive:false});
  }
  function open(){
    if(state==='closed'){
      if(modalOpen())return false;
      app=q('.app-shell');if(!app)return false;
      previousFocus=document.activeElement;oldInert=app.inert;app.inert=true;
      if(!layer)createLayer();layer.hidden=false;
      if(timer)clearInterval(timer);timer=setInterval(scheduleGeometry,180);
    }
    const help=q('#prisma-help-toggle');if(help)help.setAttribute('aria-expanded','true');
    clearToast();return true;
  }
  function clearToast(){clearTimeout(toastTimer);q('#prisma-tour-toast')?.remove();q('#prisma-help-toggle')?.classList.remove('prisma-help-pulse')}
  function hint(){clearToast();const help=q('#prisma-help-toggle');help?.classList.add('prisma-help-pulse');const t=el('div',null,'Puedes volver a iniciar el recorrido desde el centro de ayuda.');t.id='prisma-tour-toast';t.setAttribute('role','status');document.body.append(t);toastTimer=setTimeout(clearToast,3100)}
  function close(omitted=false){
    generation++;state='closed';ready=false;index=-1;clearInterval(timer);timer=null;if(raf)cancelAnimationFrame(raf);raf=null;
    if(layer)layer.hidden=true;if(app)app.inert=oldInert;
    const help=q('#prisma-help-toggle');help?.setAttribute('aria-expanded','false');
    const f=previousFocus&&previousFocus.isConnected&&previousFocus!==document.body?previousFocus:help;
    f?.focus({preventScroll:true});if(omitted)hint();
  }
  function resetPanel(type,label,title,section=null){
    panel.replaceChildren();panel.className='pt-panel '+type;panel.style.left='';panel.style.top='';panel.style.right='';panel.style.bottom='';
    const x=button('×','pt-close',()=>close(state==='welcome'||state==='step'));x.setAttribute('aria-label','Cerrar');
    const h=el('h2',null,title);h.id='prisma-tour-title';panel.append(x,el('div','pt-eyebrow',label));
    if(section)panel.append(el('div','pt-section-label',section));
    panel.append(h);
    lastGeometry='';scheduleGeometry();
  }
  function focusPanel(){panel.focus({preventScroll:true})}
  function progress(n){const p=el('div','pt-progress');p.setAttribute('role','progressbar');p.setAttribute('aria-valuemin','0');p.setAttribute('aria-valuemax',String(cfg.steps.length+1));p.setAttribute('aria-valuenow',String(n));p.setAttribute('aria-label','Progreso del recorrido');for(let i=0;i<cfg.steps.length+1;i++)p.append(el('span',i<n?'pt-active':''));return p}
  function modeControls(){
    const wrap=el('div');wrap.append(el('div','pt-mode-title','MODO DE ACTIVACIÓN'));
    const group=el('div','pt-modes');group.setAttribute('role','group');group.setAttribute('aria-label','Inicio automático');
    for(const [key,label] of Object.entries(modes)){
      const b=button(label,'',()=>{setMode(key);for(const c of group.children)c.setAttribute('aria-pressed',String(c.dataset.mode===mode));const status=q('.pt-mode-current',panel);if(status)status.textContent='Inicio automático: '+modeDescription()});b.dataset.mode=key;b.setAttribute('aria-pressed',String(mode===key));group.append(b);
    }wrap.append(group);return wrap;
  }
  function modeDescription(){return {always:'cada carga',session:'una vez por sesión',first:'solo primera visita',manual:'desactivado'}[mode]}
  function hero(){
    const mark=el('img','pt-hero');
    mark.src=logoUrl;
    mark.alt='';
    mark.setAttribute('aria-hidden','true');
    return mark;
  }
  function welcome(){
    if(!open())return;generation++;state='welcome';index=-1;ready=false;markSeen();
    resetPanel('pt-welcome','PRISMA SOLAR · EXPERIENCIA GUIADA','Bienvenido a Solar Manager');
    panel.append(hero(),el('p',null,'Explora el flujo de trabajo del técnico fotovoltaico: detecta problemas, prioriza casos, coordina visitas y verifica resultados desde un único entorno de gestión.'),progress(1),el('p','pt-note pt-mode-current','Inicio automático: '+modeDescription()));
    panel.append(add(el('div','pt-actions pt-welcome-actions'),button('Comenzar recorrido →','pt-primary-button',()=>showStep(0)),button('Omitir por ahora','',()=>close(true)),button('Centro de ayuda','',()=>showHelp())));
    panel.append(el('div','pt-rule'),modeControls());focusPanel();
  }
  const icons={play:'M8 5l12 7-12 7z',book:'M12 6c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1zm0 0v14',route:'M4 5h6v5H4z M14 14h6v5h-6z M10 7h7v7 M7 10v6h7',chart:'M4 20V11h4v9 M10 20V7h4v13 M16 20V3h4v17',info:'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18 M12 10v6 M12 7v1'};
  function helpLink(text,key,fn){const b=button('','pt-help-link',fn),s=svg('svg',{viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':1.7,'stroke-linejoin':'round','aria-hidden':'true'});s.append(svg('path',{d:icons[key]}));b.append(s,el('span',null,text),el('span',null,'›'));return b}
  function showHelp(topic=null){
    if(!open())return;generation++;state='help';ready=false;
    resetPanel('pt-help','CENTRO DE AYUDA',topic===null?'Solar Manager · Prisma Solar':cfg.help[topic].title);
    if(topic===null){panel.append(el('p',null,'Accede al tutorial, consulta el flujo de trabajo y revisa los principales estados del sistema.'),helpLink('Reiniciar tutorial guiado','play',welcome));cfg.help.forEach((x,i)=>panel.append(helpLink(x.title,x.icon,()=>showHelp(i))));panel.append(el('div','pt-rule'),el('p','pt-mode-current pt-note','Inicio automático: '+modeDescription()),modeControls());}
    else{panel.append(button('← Centro de ayuda','',()=>showHelp()));for(const [title,text] of cfg.help[topic].sections)panel.append(add(el('div','pt-topic'),el('h3',null,title),el('p',null,text)));}
    panel.append(el('div','pt-rule'),el('p','pt-note','Ingeniería Civil Matemática · Universidad de Valparaíso · 2026'));focusPanel();
  }
  function navInput(page){return [...document.querySelectorAll('#page input[type="radio"]')].find(n=>n.value===page)||[...document.querySelectorAll('#page .nav-label')].find(n=>q('.orbita-nav-text',n)?.textContent.trim()===page)?.querySelector('input[type="radio"]')}
  function navigate(page){const n=navInput(page);if(!n)return false;if(!n.checked)n.click();return true}
  function waitFor(test,token,ms=6500){return new Promise(resolve=>{const start=performance.now();function check(){if(token!==generation){resolve(false);return}let result;try{result=test()}catch(_){result=false}if(result||performance.now()-start>ms){resolve(result||false);return}setTimeout(check,80)}check()})}
  async function showStep(i){
    if(!open())return;const token=++generation;state='step';index=i;ready=false;lastScrollTarget=null;
    const step=cfg.steps[i];resetPanel('pt-loading','PRISMA SOLAR · '+String(i+2).padStart(2,'0')+' DE '+String(cfg.steps.length+1).padStart(2,'0'),'Preparando la vista…',step.section);
    panel.append(el('p',null,'Cargando '+step.page+'.'),button('Omitir recorrido','',()=>close(true)));focusPanel();
    let loaded=false;
    if(navigate(step.page))loaded=await waitFor(()=>navInput(step.page)?.checked&&q(step.ready),token);
    if(token!==generation)return;
    if(loaded&&step.day){
      const day=[...document.querySelectorAll('#calendar-mode input[type="radio"]')].find(n=>n.value==='Día')||[...document.querySelectorAll('#calendar-mode label')].find(n=>n.textContent.trim()==='Día')?.querySelector('input');
      if(day&&!day.checked)day.click();if(day)await waitFor(()=>q('.prisma-day-shift'),token,3500);
    }
    if(token!==generation)return;
    ready=!!loaded;resetPanel('','PRISMA SOLAR / '+String(i+2).padStart(2,'0')+' DE '+String(cfg.steps.length+1).padStart(2,'0'),step.title,step.section);
    panel.append(el('p',null,step.text),progress(i+2),el('div','pt-stage',step.stage+' · Ruta operativa'));
    if(!loaded)panel.append(el('p','pt-note','La vista no terminó de cargar. Puedes continuar sin el foco visual.'));
    panel.append(add(el('div','pt-actions'),button('← Anterior','',()=>i===0?welcome():showStep(i-1)),button('Omitir','',()=>close(true)),button(i===cfg.steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>{if(i===cfg.steps.length-1){navigate('Inicio');close()}else showStep(i+1)})));
    if(i<cfg.steps.length-1){
      const next=q('.pt-primary-button',panel);
      next.dataset.ptNext='';next.setAttribute('aria-keyshortcuts','ArrowRight');next.title='Siguiente (flecha derecha del teclado)';
    }
    if(ready){const target=resolveTargets(step)[0]?.node;if(target){lastScrollTarget=target;const b=target.getBoundingClientRect();if(b.top<12||b.top>innerHeight*.62)target.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'})}}
    focusPanel();scheduleGeometry();
  }
  function resolveTargets(step){
    const result=[];
    for(const t of step.targets){let nodes=[...document.querySelectorAll(t.selector)];if(!nodes.length&&t.fallback)nodes=[...document.querySelectorAll(t.fallback)];nodes=t.all?nodes.slice(0,t.limit||4):[nodes[t.index||0]].filter(Boolean);for(const n of nodes){const b=n.getBoundingClientRect();if(b.width>0&&b.height>0&&getComputedStyle(n).visibility!=='hidden')result.push({node:n,box:b,maxHeight:t.maxHeight})}}
    return result;
  }
  const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
  function rects(){if(state!=='step'||!ready)return [];return resolveTargets(cfg.steps[index]).map(({box:b,maxHeight})=>{const x=clamp(b.left-4,4,innerWidth-4),y=clamp(b.top-4,4,innerHeight-4),r=clamp(b.right+4,4,innerWidth-4),bottom=clamp(Math.min(b.bottom+4,b.top+(maxHeight||Infinity)+4),4,innerHeight-4);return{x,y,w:r-x,h:bottom-y}}).filter(r=>r.w>8&&r.h>8)}
  function scheduleGeometry(){if(state==='closed'||!layer||raf)return;raf=requestAnimationFrame(()=>{raf=null;geometry()})}
  function geometry(){
    if(state==='closed')return;const w=innerWidth,h=innerHeight,rs=rects();
    const key=JSON.stringify([w,h,state,index,rs.map(r=>Object.values(r).map(Math.round)),panel.offsetWidth,panel.offsetHeight]);if(key===lastGeometry)return;lastGeometry=key;
    mask.replaceChildren(svg('rect',{x:0,y:0,width:w,height:h,fill:'white'}));lines.replaceChildren();
    for(const [i,r] of rs.entries()){
      mask.append(svg('rect',{x:r.x,y:r.y,width:r.w,height:r.h,rx:9,fill:'black'}));
      lines.append(svg('rect',{x:r.x,y:r.y,width:r.w,height:r.h,rx:9,class:'pt-outline'+(i===0?' pt-primary':'')}));
    }
    if(state!=='step'||panel.classList.contains('pt-loading'))return;
    const pw=panel.offsetWidth,ph=panel.offsetHeight,pad=12;
    const left=rs.length?Math.min(...rs.map(r=>r.x)):0,right=rs.length?Math.max(...rs.map(r=>r.x+r.w)):0,top=rs.length?Math.min(...rs.map(r=>r.y)):0,bottom=rs.length?Math.max(...rs.map(r=>r.y+r.h)):0;
    const candidates=rs.length?[[right-pw,bottom+18],[right+18,top],[left-pw-18,top],[right-pw,top-ph-18],[w-pw-pad,h-ph-pad],[pad,h-ph-pad],[w-pw-pad,pad]]:[[w-pw-pad,h-ph-pad]];
    if(cfg.steps[index].position==='right'&&rs.length)candidates.unshift([right+18,top]);
    let best,score=Infinity;
    for(const [x0,y0] of candidates){const x=clamp(x0,pad,w-pw-pad),y=clamp(y0,pad,h-ph-pad);let overlap=0;for(const r of rs)overlap+=Math.max(0,Math.min(x+pw,r.x+r.w)-Math.max(x,r.x))*Math.max(0,Math.min(y+ph,r.y+r.h)-Math.max(y,r.y));const s=overlap+Math.abs(x-x0)*2+Math.abs(y-y0)*2;if(s<score){score=s;best={x,y}}}
    panel.style.left=best.x+'px';panel.style.top=best.y+'px';
    if(!rs.length)return;
    // Ruta entre focos; los nodos no son controles. Evita líneas horizontales largas sobre áreas no relacionadas.
    if(rs.length>1&&rs.every(r=>Math.abs(r.y-rs[0].y)<30)){
      const y=Math.max(10,top-10),nodes=rs.map(r=>({x:r.x+Math.min(24,r.w/2),y}));lines.append(svg('path',{d:'M'+nodes.map(n=>`${n.x} ${n.y}`).join(' L'),class:'pt-wire'}));nodes.forEach((n,j)=>{lines.append(svg('rect',{x:n.x-12,y:n.y-10,width:24,height:20,rx:5,class:'pt-marker'}));const label=svg('text',{x:n.x,y:n.y+1,class:'pt-marker-text'});label.textContent=String(j+1).padStart(2,'0');lines.append(label)});
    }
    const r=rs[0],px=best.x,py=best.y;
    let a,b;
    if(py>=r.y+r.h){a=[r.x+r.w*.72,r.y+r.h];b=[clamp(a[0],px+12,px+pw-12),py]}
    else if(py+ph<=r.y){a=[r.x+r.w*.72,r.y];b=[clamp(a[0],px+12,px+pw-12),py+ph]}
    else if(px>=r.x+r.w){a=[r.x+r.w,r.y+r.h*.5];b=[px,clamp(a[1],py+12,py+ph-12)]}
    else if(px+pw<=r.x){a=[r.x,r.y+r.h*.5];b=[px+pw,clamp(a[1],py+12,py+ph-12)]}
    if(a&&b){const mid=(a[0]+b[0])/2;lines.append(svg('path',{d:`M${a[0]} ${a[1]} L${mid} ${a[1]} L${mid} ${b[1]} L${b[0]} ${b[1]}`,class:'pt-wire'}));for(const p of [a,b])lines.append(svg('circle',{cx:p[0],cy:p[1],r:3.5,class:'pt-node'}))}
    if(animatedGeneration!==generation){animatedGeneration=generation;for(const wire of lines.querySelectorAll('.pt-wire')){wire.setAttribute('pathLength','1');wire.classList.add('pt-trace')}}
  }
  function init(){
    if(started||!q('#prisma-help-toggle')||!q('.app-shell'))return;started=true;observer.disconnect();
    const help=q('#prisma-help-toggle');help.setAttribute('aria-expanded','false');help.addEventListener('click',()=>showHelp());
    const auto=mode==='always'||(mode==='session'&&!get('sessionStorage',seenKey))||(mode==='first'&&!get('localStorage',seenKey));
    if(auto){const start=performance.now();const check=()=>{if(state!=='closed')return;if(q('.home-page')&&!modalOpen())welcome();else if(performance.now()-start<12000)setTimeout(check,120)};check()}
  }
  const observer=new MutationObserver(init);observer.observe(document.documentElement,{childList:true,subtree:true});init();
  window.addEventListener('resize',scheduleGeometry);window.addEventListener('scroll',scheduleGeometry,true);
})();
