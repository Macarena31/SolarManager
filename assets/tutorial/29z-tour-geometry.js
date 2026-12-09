/* Prisma Solar · geometría semántica y posicionamiento. Sin acciones operativas. */
(function(){'use strict';
const clamp=(v,a,b)=>Math.max(a,Math.min(Math.max(a,b),v));
const box=(left,top,right,bottom)=>({left,top,right,bottom,width:Math.max(0,right-left),height:Math.max(0,bottom-top)});
const area=b=>b.width*b.height;
const intersect=(a,b)=>box(Math.max(a.left,b.left),Math.max(a.top,b.top),Math.min(a.right,b.right),Math.min(a.bottom,b.bottom));
const overlap=(a,b)=>area(intersect(a,b));
const viewport=()=>box(0,0,document.documentElement.clientWidth,innerHeight);
const gap=(a,b)=>Math.hypot(Math.max(0,a.left-b.right,b.left-a.right),Math.max(0,a.top-b.bottom,b.top-a.bottom));
const fold=s=>String(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
// IDs nativos no se alteran. Los atributos de presentación se vuelven a aplicar tras cada render Dash.
const registry={
 'inicio-kpis':'.home-kpi','inicio-estados':'.home-cases-panel thead','inicio-visitas':'.home-visits-panel .home-section-title',
 'clientes-busqueda':'#client-search','clientes-listado':'#client-list','clientes-comuna':'#client-town','clientes-estado':'#client-state','clientes-orden':'#client-order',
 'energia-pestanas':'#monitor-tabs .nav-link','energia-instalacion':'#monitor-client','recomendaciones-estado':'#rec-status','recomendaciones-tipo':'#rec-type','recomendaciones-orden':'#rec-order',
 'agenda-pestanas':'#agenda-tabs .tab','agenda-vista':'#calendar-mode','mapa-comuna':'#map-town','mapa-prioridad':'#map-level','mapa-coordenadas':'#map-coordinate-toggle',
 'ficha-pestanas':'#modal-body .client-executive-tabs .nav-link','ficha-acciones':'#modal-body .client-executive-actions','ficha-direccion':'#modal-body .client-table-address .address-link',
 'notificaciones-acceso':'#notif-burbuja','notificaciones-panel':'#notif-panel','mi-trabajo-acceso':'#mi-trabajo-toggle','mi-trabajo-panel':'#mi-trabajo-panel'};
function annotate(){
 for(const [id,sel] of Object.entries(registry)){
  const nodes=[...document.querySelectorAll(sel)];nodes.forEach((n,i)=>{const key=nodes.length===1?id:id+'-'+(i+1);if(n.dataset.tourId!==key)n.dataset.tourId=key});
 }
 for(const n of document.querySelectorAll('#page .nav-label')){const label=n.querySelector('.orbita-nav-text')?.textContent||n.querySelector('input')?.value;if(label&&n.dataset.tourId!=='menu-'+fold(label))n.dataset.tourId='menu-'+fold(label);}
 for(const h of document.querySelectorAll('#modal-body .client-table-heading')){const n=h.closest('.client-table-section')||h;const label=h.querySelector('h6')?.textContent||h.textContent;if(label&&n.dataset.tourId!=='ficha-'+fold(label))n.dataset.tourId='ficha-'+fold(label);}
}
function semantic(t){
 if(t.tourId)return [...document.querySelectorAll('[data-tour-id]')].filter(n=>n.dataset.tourId===t.tourId||t.all&&n.dataset.tourId.startsWith(t.tourId+'-'));
 if(t.heading)return [...document.querySelectorAll('#modal-body [data-tour-id]')].filter(n=>n.dataset.tourId==='ficha-'+fold(t.heading));
 const id=Object.keys(registry).find(k=>registry[k]===t.selector);if(!id)return [];
 return [...document.querySelectorAll('[data-tour-id]')].filter(n=>(n.dataset.tourId===id||n.dataset.tourId.startsWith(id+'-'))&&n.matches(t.selector));
}
function visible(node,raw=node?.getBoundingClientRect()){
 if(!node||!node.isConnected||!raw||raw.width<2||raw.height<2)return null;
 let r=intersect(raw,viewport());
 for(let a=node;a&&a!==document.documentElement;a=a.parentElement){
  const s=getComputedStyle(a);if(a.hidden||s.display==='none'||s.visibility==='hidden'||s.visibility==='collapse'||Number(s.opacity)===0)return null;
  if(a!==node){const b=a.getBoundingClientRect();const cx=/auto|scroll|hidden|clip/.test(s.overflowX),cy=/auto|scroll|hidden|clip/.test(s.overflowY);
   if(cx||cy)r=box(cx?Math.max(r.left,b.left+a.clientLeft):r.left,cy?Math.max(r.top,b.top+a.clientTop):r.top,cx?Math.min(r.right,b.left+a.clientLeft+a.clientWidth):r.right,cy?Math.min(r.bottom,b.top+a.clientTop+a.clientHeight):r.bottom);
  }
  if(s.position==='fixed')break;
 }
 return r.width>=4&&r.height>=4?r:null;
}
function normalize(targets){
 const list=[];
 for(const [i,t] of targets.entries()){
  const raw=t.box||t.node?.getBoundingClientRect();let b=visible(t.node,raw);if(!b)continue;
  // Mantener la parte realmente visible de una sección; nunca eliminar por la tarjeta.
  const role=t.role||(i===0?'primary':'secondary');if(list.some(x=>x.role===role&&overlap(x.box,b)>=area(b)-1))continue;
  list.push({...t,box:b,role,id:t.node?.dataset.tourId||t.descriptor||t.node?.id||'objetivo-'+(i+1),partial:area(b)<area(raw)*.97});
 }
 return list;
}
function protectedZones(step,targets){
 const selectors=['#page .nav-label','#modal-body .client-executive-tabs','#modal-body .client-executive-actions','#agenda-tabs .tab','#monitor-tabs .nav-link','#notif-burbuja','#mi-trabajo-toggle','.modal.show .modal-header','.modal.show .modal-footer','#propuesta-agenda-modal .modal-header',...(step?.protected||[]).map(x=>typeof x==='string'?x:x.selector)];
 const out=[];for(const s of selectors){if(!s)continue;let nodes=[];try{nodes=[...document.querySelectorAll(s)]}catch(_){}for(const n of nodes){const b=visible(n);if(!b||targets.some(t=>overlap(t.box,b)>=area(b)*.98))continue;if(out.some(t=>overlap(t.box,b)>=area(b)*.98))continue;out.push({node:n,box:b,id:n.dataset.tourId||s});}}
 return out;
}
function place({w,h,pw,ph,targets,zones,previous,general=false}){
 const margin=12,g=14,primary=targets.find(t=>t.role==='primary')||targets[0];const choices=[];
 const add=(x,y)=>{x=Math.round(clamp(x,margin,w-pw-margin));y=Math.round(clamp(y,margin,h-ph-margin));if(!choices.some(c=>c.x===x&&c.y===y))choices.push({x,y});};
 for(const x of [margin,(w-pw)/2,w-pw-margin])for(const y of [margin,(h-ph)/2,h-ph-margin])add(x,y);
 if(previous)add(previous.x,previous.y);
 for(const t of [...targets,...zones]){const b=t.box;for(const y of [b.top,b.top+(b.height-ph)/2,b.bottom-ph]){add(b.right+g,y);add(b.left-pw-g,y)}for(const x of [b.left,b.left+(b.width-pw)/2,b.right-pw]){add(x,b.bottom+g);add(x,b.top-ph-g)}}
 // Intersecciones de bordes de zonas: encuentra huecos entre controles, no solo esquinas.
 const xs=[margin,w-pw-margin],ys=[margin,h-ph-margin];for(const t of [...targets,...zones]){const b=t.box;xs.push(b.left-pw-g,b.right+g);ys.push(b.top-ph-g,b.bottom+g)}
 for(const x of xs)for(const y of ys)add(x,y);
 for(const c of choices){const r=box(c.x,c.y,c.x+pw,c.y+ph);let main=0,secondary=0,protectedArea=0;
  for(const t of targets){const a=overlap(r,t.box);if(t.role==='primary')main+=a;else secondary+=a;}
  for(const t of zones)protectedArea+=overlap(r,t.box);
  const d=primary?gap(r,primary.box):0,stable=previous?Math.hypot(c.x-previous.x,c.y-previous.y):0;
  c.overlap=main+secondary+protectedArea;c.main=main;c.secondary=secondary;c.protected=protectedArea;
  c.score=(main*8+secondary*4+protectedArea*6)/Math.max(1,pw*ph)*10000+d*(general?.10:.48)+stable*(general?.35:.21);
 }
 choices.sort((a,b)=>Number(a.overlap>0)-Number(b.overlap>0)||a.score-b.score);
 return {best:choices[0],choices,conflict:choices[0]?.overlap>0,primary};
}
window.PrismaTourGeometry={annotate,semantic,visible,normalize,protectedZones,place,box,overlap,fold};
})();
