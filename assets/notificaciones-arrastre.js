/* El widget vive fuera del contenido que Dash cambia al navegar. */
(function () {
  'use strict';
  let bound = null, drag = null, moved = false;
  const key = 'solar-manager-prisma-bell-pos-v1';
  function pos(root,x,y) {
    const b=root.querySelector('#notif-burbuja');
    root.classList.add('notif-desplazada');
    b.style.left=clamp(x,margin,innerWidth-b.offsetWidth-margin)+'px';
    b.style.top=clamp(y,margin,innerHeight-b.offsetHeight-margin)+'px';
    place(root);
  }
  function reset(root) {
    const b=root.querySelector('#notif-burbuja');
    root.classList.remove('notif-desplazada'); b.style.left=''; b.style.top='';
    try { localStorage.removeItem(key); } catch (_) {}
    place(root);
  }
  let seen = null, lastSnapshot = null, toastTimer = null, pulseTimer = null, toastKey = null;
  const margin = 10;
  const toastDuration = 60000;
  let pending = [], scrollKey = null;
  let toastRemaining = 0, toastDeadline = 0;
  function pauseToast() {
    if (toastTimer === null) return;
    clearTimeout(toastTimer); toastTimer = null;
    toastRemaining = Math.max(0, toastDeadline - performance.now());
  }
  function resumeToast(root) {
    const t = root.querySelector('#notif-toast');
    if (t.hidden || document.hidden || toastTimer !== null || t.matches(':hover') || t.contains(document.activeElement)) return;
    toastDeadline = performance.now() + toastRemaining;
    toastTimer = setTimeout(()=>dismissToast(root), toastRemaining);
  }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(v, Math.max(lo, hi))); }
  function place(root) {
    placeToast(root);
    const p = root.querySelector('#notif-panel'); if (!p || p.hidden) return;
    const b = root.querySelector('#notif-burbuja').getBoundingClientRect(), w = p.offsetWidth, h = p.offsetHeight;
    p.style.left = clamp(b.right - w, margin, innerWidth - w - margin) + 'px';
    p.style.top = clamp(b.bottom + 12, margin, innerHeight - h - margin) + 'px';
  }
  function toggle(root, show) {
    const p = root.querySelector('#notif-panel'), b = root.querySelector('#notif-burbuja');
    p.hidden = !show; b.setAttribute('aria-expanded', String(show));
    if (show) place(root);
  }
  function placeToast(root) {
    const t = root.querySelector('#notif-toast'); if (!t || t.hidden) return;
    const b=root.querySelector('#notif-burbuja').getBoundingClientRect(), w=t.offsetWidth, h=t.offsetHeight;
    let x=b.left-w-12, y=b.bottom-h;
    if(x<margin){x=b.right+12; if(x+w>innerWidth-margin){x=b.right-w;y=b.top-h-12; if(y<margin)y=b.bottom+12;}}
    t.style.left=clamp(x,margin,innerWidth-w-margin)+'px';
    t.style.top=clamp(y,margin,innerHeight-h-margin)+'px';
  }
  function hideToast(root) {
    clearTimeout(toastTimer); toastTimer=null; toastRemaining=0;
    root.querySelector('#notif-toast').hidden=true;
    root.classList.remove('notif-novedad');
  }
  function dismissToast(root) {
    hideToast(root);
    if (pending.length) signal(root, [pending.shift()]);
  }
  function signal(root, news) {
    // Priorizar una respuesta de cliente si llegan varios avisos juntos.
    news.sort((a,b)=>Number(b.categoria==='cliente')-Number(a.categoria==='cliente') || b.creada_utc-a.creada_utc);
    if (!root.querySelector('#notif-toast').hidden) { pending.push(...news); return; }
    const n=news[0], t=root.querySelector('#notif-toast'), b=root.querySelector('#notif-burbuja');
    pending.push(...news.slice(1));
    toastKey=n.clave;
    root.querySelector('#notif-toast-titulo').textContent=n.categoria==='cliente'?'Nueva respuesta de cliente':'Nueva notificación';
    root.querySelector('#notif-toast-cliente').textContent=n.nombre_completo||n.cid||'';
    root.querySelector('#notif-toast-detalle').textContent=(n.titulo||'')+(n.detalle?' · '+n.detalle:'');
    // No cortar el aviso por una actualización ni por abrir la bandeja.
    t.hidden=false;
    root.classList.add('notif-novedad'); placeToast(root);
    b.classList.remove('notif-pulso-nuevo'); void b.offsetWidth; b.classList.add('notif-pulso-nuevo');
    clearTimeout(pulseTimer); pulseTimer=setTimeout(()=>{b.classList.remove('notif-pulso-nuevo');if(t.hidden)root.classList.remove('notif-novedad');},2100);
    clearTimeout(toastTimer); toastTimer=null; toastRemaining=toastDuration;
    resumeToast(root);
  }
  function checkEvents(root) {
    const source=root.querySelector('#notif-eventos'); if(!source)return;
    const raw=source.textContent; if(!raw||raw===lastSnapshot)return;
    let rows; try{rows=JSON.parse(raw);}catch(_){return;}
    if(!Array.isArray(rows))return;
    lastSnapshot=raw;
    // Primera carga: los avisos existentes son el punto de partida, no novedades.
    if(seen===null){seen=new Set(rows.map(r=>r.clave));return;}
    const news=rows.filter(r=>r.clave&&!seen.has(r.clave)&&r.leida_utc==null);
    rows.forEach(r=>seen.add(r.clave));
    if(news.length)signal(root,news);
  }
  function bind() {
    const root = document.getElementById('notif-flotante'); if (!root || root === bound) return;
    bound = root; seen=null; lastSnapshot=null; pending=[]; scrollKey=null; clearTimeout(toastTimer); toastTimer=null; toastRemaining=0; clearTimeout(pulseTimer);
    const b = root.querySelector('#notif-burbuja');
    if (!b) { bound = null; return; }
    try { const saved=JSON.parse(localStorage.getItem(key)); if(saved && Number.isFinite(saved.x) && Number.isFinite(saved.y)) pos(root,saved.x,saved.y); } catch (_) {}
    b.addEventListener('pointerdown',e=>{
      if(e.button!==0 || !e.isPrimary) return;
      const r=b.getBoundingClientRect(); moved=false;
      drag={id:e.pointerId,x:e.clientX,y:e.clientY,l:r.left,t:r.top};
      b.setPointerCapture(e.pointerId);
    });
    b.addEventListener('pointermove',e=>{
      if(!drag || drag.id!==e.pointerId) return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      if(Math.hypot(dx,dy)>5) moved=true;
      if(moved) pos(root,drag.l+dx,drag.t+dy);
    });
    function end(e) {
      if(!drag || drag.id!==e.pointerId) return;
      drag=null;
      if(moved) { const r=b.getBoundingClientRect(); try { localStorage.setItem(key,JSON.stringify({x:r.left,y:r.top})); } catch (_) {} }
    }
    b.addEventListener('pointerup',end); b.addEventListener('pointercancel',end); b.addEventListener('lostpointercapture',end);
    b.addEventListener('click',e=>{if(moved && e.detail!==0){moved=false;e.preventDefault();return;} moved=false;toggle(root,root.querySelector('#notif-panel').hidden);});
    root.querySelector('#notif-restablecer').addEventListener('click',()=>reset(root));
    const toast = root.querySelector('#notif-toast');
    toast.addEventListener('pointerenter', pauseToast);
    toast.addEventListener('pointerleave', ()=>resumeToast(root));
    toast.addEventListener('focusin', pauseToast);
    toast.addEventListener('focusout', ()=>{setTimeout(()=>resumeToast(root),0);});
    root.querySelector('#notif-toast-cerrar').addEventListener('click',()=>dismissToast(root));
    root.querySelector('#notif-toast-ver').addEventListener('click',()=>{
      scrollKey=toastKey;
      dismissToast(root); toggle(root,true);
      const radio=root.querySelector('#notif-filtro input[value="no-leidas"]');
      if(radio && !radio.checked) radio.click();
      scrollToNotice(root);
    });
    root.querySelector('#notif-cerrar').addEventListener('click',()=>{toggle(root,false);b.focus();});
    root.addEventListener('click',e=>{if(e.target.closest('.notif-ir'))toggle(root,false);});
    root.addEventListener('keydown',e=>{if(e.key==='Escape'){toggle(root,false);b.focus();}});
    checkEvents(root);
    if (window.ResizeObserver) new ResizeObserver(()=>place(root)).observe(root.querySelector('#notif-panel'));
  }
  function scrollToNotice(root) {
    if(!scrollKey) return;
    const row=Array.from(root.querySelectorAll('[data-notif-clave]')).find(r=>r.dataset.notifClave===scrollKey);
    if(row){row.scrollIntoView({block:'nearest'});scrollKey=null;}
  }
  document.addEventListener('visibilitychange',()=>{if(!bound)return;if(document.hidden)pauseToast();else resumeToast(bound);});
  window.addEventListener('resize',()=>{if(!bound)return; if(bound.classList.contains('notif-desplazada')){const r=bound.querySelector('#notif-burbuja').getBoundingClientRect();pos(bound,r.left,r.top);}else place(bound);});
  window.addEventListener('scroll',()=>{if(bound)place(bound);},{passive:true});
  new MutationObserver(()=>{bind();if(bound){checkEvents(bound);scrollToNotice(bound);}}).observe(document.documentElement,{childList:true,subtree:true,characterData:true}); bind();
})();
