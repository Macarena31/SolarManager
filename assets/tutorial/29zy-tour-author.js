/* Prisma Solar · edición visual de focos y textos. Datos locales; ninguna acción Dash. */
(function(){'use strict';
const G=window.PrismaTourGeometry, KEY='prisma-tour-author-v1', MAX=30;
const roles=['primary','secondary','protected'], roleNames={primary:'Principal · borde ámbar',secondary:'Secundario · borde fino',protected:'Zona protegida · sin foco'};
const routeKey=/^[a-z]+:\d+$/;
const el=(tag,cl,text)=>{const n=document.createElement(tag);if(cl)n.className=cl;if(text!=null)n.textContent=text;return n};
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));const rnd=v=>Math.round(v*10000)/10000;
let store={},ctx=null,ui=null,report=null,pick=null,undo=[],redo=[],storageOK=true;
function validLocator(v){return v&&typeof v.selector==='string'&&v.selector.length<=1000&&(!v.semantic||typeof v.semantic==='string'&&v.semantic.length<=200);}
// Los IDs react-aria cambian entre sesiones; conservar la pestaña semántica.
function stableSelector(s){const m=typeof s==='string'&&s.startsWith('#react-aria')&&s.match(/-tabpane-(individual|criterios)$/);return m?`#page-body [id$="-tabpane-${m[1]}"]`:typeof s==='string'&&s.startsWith('#monitor-tabs [id$="-tabpane-')?s.replace('#monitor-tabs','#page-body'):s;}
function cleanFocus(f){if(!f||!roles.includes(f.role))return null;const r={role:f.role,label:typeof f.label==='string'?f.label.slice(0,100):'Elemento'};
 if(f.kind==='original'&&Number.isInteger(f.index)&&f.index>=0&&f.index<100&&typeof f.signature==='string'&&f.signature.length<2000)return {...r,kind:'original',index:f.index,signature:f.signature};
 if(f.kind==='element'&&validLocator(f.locator))return {...r,kind:'element',locator:{selector:stableSelector(f.locator.selector),semantic:f.locator.semantic||''}};
 if(f.kind==='region'&&(f.viewport===true||validLocator(f.locator))&&Array.isArray(f.rect)&&f.rect.length===4&&f.rect.every(n=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=1)&&f.rect[2]>f.rect[0]&&f.rect[3]>f.rect[1])return {...r,kind:'region',viewport:f.viewport===true,locator:f.viewport===true?null:{selector:stableSelector(f.locator.selector),semantic:f.locator.semantic||''},rect:f.rect};return null;}
function cleanData(src){const out={};if(!src||typeof src!=='object')return out;for(const [k,v] of Object.entries(src).slice(0,500)){if(!routeKey.test(k)||!v||typeof v!=='object')continue;const x={};if(typeof v.title==='string')x.title=v.title.slice(0,250);if(typeof v.text==='string')x.text=v.text.slice(0,3000);if(Array.isArray(v.foci))x.foci=v.foci.slice(0,MAX).map(cleanFocus).filter(Boolean);if(Object.keys(x).length||Object.keys(v).length===0)out[k]=x;}return out;}
// La configuración distribuida se aplica también en navegadores nuevos.
// Las ediciones locales prevalecen; {} conserva un restablecimiento explícito.
const approved=cleanData(window.PrismaTourApprovedFoci||{});
store={...approved};
try{store={...approved,...cleanData(JSON.parse(localStorage.getItem(KEY)||'{}'))}}catch(_){}
const key=()=>ctx?`${ctx.route}:${ctx.step}`:null;
const entry=()=>store[key()]||{};
const clone=v=>JSON.parse(JSON.stringify(v));
function persist(){try{localStorage.setItem(KEY,JSON.stringify(store));storageOK=true}catch(_){storageOK=false}}
function commit(next,{record=true}={}){const k=key();if(!k)return;if(record){undo.push({k,before:clone(entry()),after:clone(next)});if(undo.length>100)undo.shift();redo=[];}if(Object.keys(next).length||Object.prototype.hasOwnProperty.call(approved,k))store[k]=next;else delete store[k];persist();ui?.refresh();sync(true);}
function history(back){const src=back?undo:redo,dst=back?redo:undo;const i=src.findLastIndex(a=>a.k===key());if(i<0)return;const a=src.splice(i,1)[0];dst.push(a);commit(clone(back?a.before:a.after),{record:false});}
function unique(selector){try{const nodes=document.querySelectorAll(selector);return nodes.length===1?nodes[0]:null}catch(_){return null}}
function stableId(n){return n.id&&/^[A-Za-z][\w:-]*$/.test(n.id)&&unique('#'+CSS.escape(n.id))===n;}
function locator(n){if(!n||n===document.documentElement||n===document.body||ui.layer.contains(n))return null;const semantic=n.dataset.tourId||'';let cur=n,parts=[];while(cur&&cur!==document.body&&cur!==document.documentElement){if(stableId(cur)){parts.unshift('#'+CSS.escape(cur.id));break;}if(cur.dataset.tourId&&unique(`[data-tour-id="${CSS.escape(cur.dataset.tourId)}"]`)===cur){parts.unshift(`[data-tour-id="${CSS.escape(cur.dataset.tourId)}"]`);break;}if(cur.matches('.app-shell')){parts.unshift('.app-shell');break;}const tag=cur.localName;if(!tag)return null;const siblings=[...cur.parentElement?.children||[]].filter(x=>x.localName===tag);parts.unshift(`${CSS.escape(tag)}:nth-of-type(${siblings.indexOf(cur)+1})`);cur=cur.parentElement;}
 if(!parts.length)return null;const selector=parts.join(' > ');if(unique(selector)!==n)return null;return {selector,semantic:semantic&&unique(`[data-tour-id="${CSS.escape(semantic)}"]`)===n?semantic:''};}
function locate(l){if(!l)return null;const sem=l.semantic?unique(`[data-tour-id="${CSS.escape(l.semantic)}"]`):null;const n=sem||unique(l.selector);return n&&!ui?.layer.contains(n)?n:null;}
function label(n){return (n.dataset.tourId|| (stableId(n)?n.id:'')|| (n.getAttribute('role')||n.localName)+(n.classList.length?' · '+[...n.classList].slice(0,2).join(' '):'')).slice(0,100);}
function signature(t){return String(t.descriptor||t.id||t.node?.dataset.tourId||t.node?.id||t.node?.localName||'').slice(0,1800);}
function originals(){return report?.originalTargets||[];}
function originalEntries(){return originals().slice(0,MAX).map((t,i)=>({kind:'original',index:i,signature:signature(t),role:t.role|| (i===0?'primary':'secondary'),label:label(t.node)}));}
function currentFoci(){return entry().foci??originalEntries();}
function resolveFocus(f,original){let n,b;
 // Las zonas antiguas ancladas a la pestaña completa no siguen al gráfico al cambiar su altura.
 // Conservar su categoría y vincularlas al bloque real, que tiene caja estable.
 if(ctx?.route==='energia'&&ctx.step===5&&f.kind==='region'&&f.locator?.selector==='#monitor-tabs'){
   const t=original.find(t=>t.node.matches('#monitor-tabs .nav-link.active,#monitor-tabs [role="tab"][aria-selected="true"]'));
   if(t)return {...t,role:f.role};
 }
 if(ctx?.route==='energia'&&[6,7,8].includes(ctx.step)&&f.kind==='region'&&/tabpane-individual/.test(f.locator?.selector||'')){
   const t=original.find(t=>t.node.matches(ctx.step===6?'.prisma-individual-kpis':'.prisma-individual-grafico'));
   if(t)return {...t,role:f.role};
 }
 if(f.kind==='original'){const candidates=original.filter(t=>signature(t)===f.signature);const named=candidates.filter(t=>label(t.node)===f.label);const indexed=original[f.index];const t=named.length===1?named[0]:candidates.length===1?candidates[0]:indexed&&named.includes(indexed)?indexed:null;return t?{...t,role:f.role}:null;}
 if(f.kind==='region'&&f.viewport){n=document.documentElement;b=G.box(0,0,document.documentElement.clientWidth,innerHeight);}else{n=locate(f.locator);if(!n)return null;b=n.getBoundingClientRect();}
 if(f.kind==='region'){const [x,y,r,z]=f.rect;b=G.box(b.left+x*b.width,b.top+y*b.height,b.left+r*b.width,b.top+z*b.height);}
 return {node:n,box:b,role:f.role,whole:true,descriptor:f.label};}
function rawTargets(raw,original){
 const foci=entry().foci;
 if(pick?.kind==='edit'&&pick.drag&&pick.preview&&pick.key===key()){
  const list=Array.isArray(foci)?foci:originalEntries();
  return list.map((f,i)=>i===pick.selected?{node:document.documentElement,box:pick.preview,role:f.role,whole:true,descriptor:f.label}:resolveFocus(f,original)).filter(Boolean);
 }
 const resolved=Array.isArray(foci)?foci.map(f=>resolveFocus(f,original)).filter(Boolean):raw;
 // El antiguo rectángulo de la pestaña no incluía el período que explica este paso.
 if(ctx?.route==='energia'&&ctx.step===5&&Array.isArray(foci)&&foci.some(f=>f.kind==='region'&&f.locator?.selector==='#monitor-tabs')){
   const period=original.find(t=>t.node.matches('.prisma-individual-periodo'));
   if(period&&!resolved.some(t=>t.node===period.node))resolved.push(period);
 }
 return resolved;
}
function prepare(route,step,panel){const k=`${route}:${step}`;if(key()!==k){cancel();ctx={route,step,baseTitle:panel.querySelector('h2')?.textContent||'',baseText:panel.querySelector(':scope > p:not(.pt-note)')?.textContent||'',panel};report=null;sync(true);}const e=entry(),h=panel.querySelector('h2'),p=panel.querySelector(':scope > p:not(.pt-note)');if(h&&h.textContent!==(e.title??ctx.baseTitle))h.textContent=e.title??ctx.baseTitle;if(p&&p.textContent!==(e.text??ctx.baseText))p.textContent=e.text??ctx.baseText;}
function clear(){cancel();ctx=null;report=null;}
function addFocus(f){const list=clone(currentFoci());if(list.length>=MAX){ui.status.textContent='Máximo de 30 zonas por paso.';return;}if(!list.some(t=>t.role==='primary'))f.role='primary';list.push(f);commit({...entry(),foci:list});}
function changeFoci(fn){const a=clone(currentFoci());fn(a);commit({...entry(),foci:a});}
// Hit testing únicamente síncrono; la capa vuelve a estar activa antes de que el evento continúe.
function hit(x,y){const layer=ui.layer,app=document.querySelector('.app-shell'),inert=app?.inert;try{if(app)app.inert=false;return document.elementsFromPoint(x,y).find(n=>n!==layer&&!layer.contains(n)&&n!==document.documentElement&&n!==document.body)||null;}finally{if(app)app.inert=inert;}}
function meaningful(n,parent=false){if(!n||n===document.body||n===document.documentElement)return null;let a=n.closest('[data-tour-id],button,a,input,select,textarea,label,[role="tab"],.client-table-section,.card,section,table,[id]')||n;if(parent)a=a.parentElement;return a&&a!==document.body&&a!==document.documentElement?a:null;}
function boxPreview(b){if(!pick)return;Object.assign(pick.outline.style,{left:b.left+'px',top:b.top+'px',width:b.width+'px',height:b.height+'px'});pick.outline.hidden=false;}
function rectFrom(a,b){return G.box(Math.min(a.x,b.x),Math.min(a.y,b.y),Math.max(a.x,b.x),Math.max(a.y,b.y));}
function regionAnchor(b){const n=hit((b.left+b.right)/2,(b.top+b.bottom)/2);for(let a=n;a&&a!==document.body&&a!==document.documentElement;a=a.parentElement){const r=a.getBoundingClientRect();if(r.width<4||r.height<4||r.left>b.left+.5||r.right<b.right-.5||r.top>b.top+.5||r.bottom<b.bottom-.5)continue;if(!stableId(a)&&!a.dataset.tourId&&!a.matches('.app-shell,.client-table-section,.card,section,table'))continue;const l=locator(a);if(l)return {locator:l,b:r,label:label(a)};}return {viewport:true,b:G.box(0,0,document.documentElement.clientWidth,innerHeight),label:'Zona relativa a la pantalla'};}
function begin(kind,replaceIndex=null){if(!ctx||!report||!ui.canEdit())return;cancel();const overlay=el('div','pt-author-pick');overlay.tabIndex=-1;const msg=el('div','pt-author-pick-message',kind==='element'?'Selecciona un elemento · Shift + clic: contenedor superior · Esc: cancelar':'Arrastra para dibujar una zona · Esc: cancelar');const outline=el('div','pt-author-pick-outline');outline.hidden=true;overlay.append(msg,outline);ui.layer.append(overlay);ui.layer.classList.add('pt-author-picking');pick={kind,overlay,outline,start:null,key:key()};overlay.focus({preventScroll:true});
 const stop=e=>{e.preventDefault();e.stopImmediatePropagation();};overlay.addEventListener('click',stop);overlay.addEventListener('contextmenu',stop);overlay.addEventListener('wheel',stop,{passive:false});
 overlay.addEventListener('pointerdown',e=>{stop(e);if(e.button!==0||!pick)return;pick.start={x:e.clientX,y:e.clientY,id:e.pointerId};overlay.setPointerCapture(e.pointerId);});
 overlay.addEventListener('pointermove',e=>{stop(e);if(!pick)return;if(kind==='region'){if(pick.start)boxPreview(rectFrom(pick.start,{x:e.clientX,y:e.clientY}));}else{const n=meaningful(hit(e.clientX,e.clientY),e.shiftKey),b=n&&G.visible(n);if(b)boxPreview(b);else outline.hidden=true;}});
 overlay.addEventListener('pointerup',e=>{stop(e);if(!pick||!pick.start||pick.start.id!==e.pointerId)return;let f=null;if(kind==='element'){const n=meaningful(hit(e.clientX,e.clientY),e.shiftKey),l=locator(n);if(l&&G.visible(n))f={kind:'element',locator:l,label:label(n),role:'secondary'};}else{const b=rectFrom(pick.start,{x:e.clientX,y:e.clientY});if(b.width>=8&&b.height>=8){const a=regionAnchor(b),r=a.b;f={kind:'region',locator:a.locator||null,viewport:!!a.viewport,label:'Zona · '+a.label,role:'secondary',rect:[(b.left-r.left)/r.width,(b.top-r.top)/r.height,(b.right-r.left)/r.width,(b.bottom-r.top)/r.height].map(v=>rnd(clamp(v,0,1)))};}}
 // Dejar la superficie interceptora hasta que el navegador haya despachado el clic.
 const token=pick;setTimeout(()=>{if(pick!==token)return;cancel();if(f&&token.key===key()){if(replaceIndex===null)addFocus(f);else changeFoci(a=>{if(a[replaceIndex])a[replaceIndex]={...f,role:a[replaceIndex].role};});}else if(ui)ui.status.textContent='No se pudo identificar una zona válida. Intenta nuevamente.';},0);});overlay.addEventListener('pointercancel',()=>cancel());}
// Edición directa: cada gesto modifica una sola entrada y genera un único Deshacer.
const handles=['nw','n','ne','e','se','s','sw','w'];
function editableBox(f){const t=resolveFocus(f,originals());return t&&G.visible(t.node,t.box);}
function regionFromBox(b,old){
 // Reutilizar el ancla de una zona manual si todavía contiene el rectángulo.
 let a=null;
 if(old.kind==='region'&&!old.viewport){const n=locate(old.locator),r=n?.getBoundingClientRect();if(r&&r.width>0&&r.height>0&&r.left<=b.left&&r.top<=b.top&&r.right>=b.right&&r.bottom>=b.bottom)a={locator:old.locator,b:r};}
 if(!a)a=regionAnchor(b);const r=a.b;
 if(!r.width||!r.height)return null;
 return cleanFocus({kind:'region',locator:a.locator||null,viewport:!!a.viewport,role:old.role,label:old.label,rect:[(b.left-r.left)/r.width,(b.top-r.top)/r.height,(b.right-r.left)/r.width,(b.bottom-r.top)/r.height].map(v=>rnd(clamp(v,0,1)))});
}
function positionOutline(n,b){Object.assign(n.style,{left:b.left+'px',top:b.top+'px',width:b.width+'px',height:b.height+'px'});}
function renderEdit(){
 if(pick?.kind!=='edit'||pick.drag)return;const p=pick,list=currentFoci();p.canvas.replaceChildren();p.boxes=[];
 list.forEach((f,i)=>{const b=editableBox(f);if(b)p.boxes.push({i,b,f});});
 // Los rectángulos pequeños se sitúan delante de los grandes; los tiradores del activo encima de todos.
 p.boxes.sort((a,b)=>b.b.width*b.b.height-a.b.width*a.b.height);
 for(const {i,b,f} of p.boxes){const n=el('div','pt-author-edit-box');n.dataset.focusIndex=String(i);n.dataset.role=f.role;n.title=`${i+1}. ${f.label}`;positionOutline(n,b);const tag=el('span','pt-author-edit-number',String(i+1));n.append(tag);p.canvas.append(n);}
 const selected=p.boxes.find(x=>x.i===p.selected);p.selection.hidden=!selected;
 if(selected){positionOutline(p.selection,selected.b);p.selection.dataset.focusIndex=String(selected.i);p.caption.textContent=`${selected.i+1}. ${selected.f.label} · arrastra el centro o los bordes`;}
 else p.caption.textContent='Haz clic en un foco para seleccionarlo.';
}
function beginEdit(index=null){
 if(!ctx||!report||!ui.canEdit())return;cancel();const overlay=el('div','pt-author-pick pt-author-edit');overlay.tabIndex=-1;
 const toolbar=el('div','pt-author-edit-toolbar'),caption=el('span',null,'Selecciona un foco y arrastra sus bordes.');const done=el('button',null,'Terminar edición');done.type='button';toolbar.append(caption,done);
 const canvas=el('div','pt-author-edit-canvas'),selection=el('div','pt-author-edit-selected');selection.hidden=true;
 for(const h of handles){const n=el('span','pt-author-handle');n.dataset.handle=h;selection.append(n);}overlay.append(canvas,selection,toolbar);ui.layer.append(overlay);ui.layer.classList.add('pt-author-picking','pt-author-editing-foci');
 pick={kind:'edit',overlay,canvas,selection,caption,selected:index,key:key(),drag:null,preview:null};renderEdit();overlay.focus({preventScroll:true});
 const stop=e=>{e.preventDefault();e.stopImmediatePropagation();};
 done.addEventListener('pointerdown',e=>e.stopPropagation());done.addEventListener('click',e=>{stop(e);cancel();ui.refresh();});
 overlay.addEventListener('click',stop);overlay.addEventListener('contextmenu',stop);overlay.addEventListener('wheel',stop,{passive:false});
 overlay.addEventListener('pointerdown',e=>{if(e.target.closest('.pt-author-edit-toolbar'))return;stop(e);if(e.button!==0||pick?.kind!=='edit')return;
  const p=pick,handle=e.target.dataset.handle,hit=e.target.closest('[data-focus-index]');if(!hit)return;
  let i=Number(hit.dataset.focusIndex);if(!handle&&!e.target.closest('.pt-author-edit-selected')){const candidates=p.boxes.filter(({b})=>e.clientX>=b.left&&e.clientX<=b.right&&e.clientY>=b.top&&e.clientY<=b.bottom);if(candidates.length)i=candidates[candidates.length-1].i;}
  const v=p.boxes.find(x=>x.i===i);if(!v)return;p.selected=i;renderEdit();p.drag={id:e.pointerId,x:e.clientX,y:e.clientY,b:v.b,handle:handle||'move',changed:false};p.preview=v.b;overlay.setPointerCapture(e.pointerId);ui.layer.classList.add('pt-author-focus-dragging');
 });
 overlay.addEventListener('pointermove',e=>{if(e.target.closest('.pt-author-edit-toolbar')&&!pick?.drag)return;stop(e);const p=pick,d=p?.drag;if(!d||d.id!==e.pointerId)return;const dx=e.clientX-d.x,dy=e.clientY-d.y,w=document.documentElement.clientWidth,h=innerHeight,b=d.b;let l=b.left,t=b.top,r=b.right,z=b.bottom;
  if(d.handle==='move'){l=clamp(l+dx,0,Math.max(0,w-b.width));t=clamp(t+dy,0,Math.max(0,h-b.height));r=l+b.width;z=t+b.height;}
  else{if(d.handle.includes('w'))l=clamp(l+dx,0,r-8);if(d.handle.includes('e'))r=clamp(r+dx,l+8,w);if(d.handle.includes('n'))t=clamp(t+dy,0,z-8);if(d.handle.includes('s'))z=clamp(z+dy,t+8,h);}
  d.changed=d.changed||Math.abs(dx)+Math.abs(dy)>2;p.preview=G.box(l,t,r,z);positionOutline(p.selection,p.preview);const old=p.canvas.querySelector(`[data-focus-index="${p.selected}"]`);if(old)positionOutline(old,p.preview);ui.refresh();
 });
 overlay.addEventListener('pointerup',e=>{stop(e);const p=pick,d=p?.drag;if(!d||d.id!==e.pointerId)return;const b=p.preview,i=p.selected,old=currentFoci()[i];p.drag=null;p.preview=null;ui.layer.classList.remove('pt-author-focus-dragging');if(d.changed&&b&&old){const f=regionFromBox(b,old);if(f)changeFoci(a=>{if(a[i])a[i]=f;});}ui.refresh();renderEdit();});
 overlay.addEventListener('pointercancel',()=>{if(pick?.kind==='edit'){pick.drag=null;pick.preview=null;ui.layer.classList.remove('pt-author-focus-dragging');ui.refresh();renderEdit();}});
}
function cancel(){if(!pick)return false;const editing=pick.kind==='edit';pick.overlay.remove();pick=null;ui?.layer.classList.remove('pt-author-picking','pt-author-editing-foci','pt-author-focus-dragging');if(editing)ui?.refresh();return true;}
function download(name,content,type){const url=URL.createObjectURL(new Blob([content],{type})),a=el('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
function exportData(){return {version:1,layout:ui.layout.exportLayout(),customizations:clone(store)};}
function importData(v){if(!v||v.version!==1||typeof v.customizations!=='object'||!v.customizations||Array.isArray(v.customizations))throw Error('Formato de respaldo no válido');const incoming=cleanData(v.customizations);ui.layout.importLayout(v.layout||{});store={...store,...incoming};undo=[];redo=[];persist();ui.refresh();sync(true);}
function attach({layer,panel,body,cardBody,status,refresh,canEdit,layout}){const tabs=el('div','pt-author-tabs');const focusPane=el('div','pt-author-pane'),textPane=el('div','pt-author-pane');const tabButtons={};let active='card';const show=(id)=>{active=id;cardBody.hidden=id!=='card';focusPane.hidden=id!=='focus';textPane.hidden=id!=='text';for(const [k,b] of Object.entries(tabButtons))b.setAttribute('aria-pressed',String(k===id));sync(true);};
 for(const [id,t] of [['card','Tarjeta'],['focus','Focos'],['text','Textos']]){const b=el('button',null,t);b.type='button';b.addEventListener('click',()=>show(id));tabs.append(b);tabButtons[id]=b;}status.after(tabs);cardBody.after(focusPane,textPane);
 const list=el('div','pt-author-focus-list'),msg=el('div','pt-editor-hint');focusPane.append(el('div','pt-editor-hint','Haz clic en el nombre de un foco para editarlo. Principal y secundario iluminan por igual: cambia el contorno y la prioridad de la flecha/posición. Puedes tener varios principales. Añadir elemento selecciona un control completo; Dibujar zona permite delimitarlo a mano.'),list,msg);
 const makeButton=(p,t,fn)=>{const b=el('button',null,t);b.type='button';b.addEventListener('click',fn);p.append(b);return b;};
 const tools=el('div','pt-editor-actions');focusPane.append(tools);makeButton(tools,'Editar focos existentes',()=>beginEdit());makeButton(tools,'Añadir elemento (clic)',()=>begin('element'));makeButton(tools,'Dibujar zona',()=>begin('region'));makeButton(tools,'Restaurar focos originales',()=>{const e={...entry()};delete e.foci;commit(e)});
 const title=el('input'),text=el('textarea');title.type='text';title.maxLength=250;text.rows=5;text.maxLength=3000;for(const [name,input] of [['Título',title],['Explicación',text]]){const l=el('label','pt-author-text-label',name);l.append(input);textPane.append(l);}const ta=el('div','pt-editor-actions');textPane.append(ta);makeButton(ta,'Aplicar textos',()=>{if(ctx&&canEdit())commit({...entry(),title:title.value,text:text.value});});makeButton(ta,'Restaurar textos',()=>{const e={...entry()};delete e.title;delete e.text;commit(e)});textPane.append(el('div','pt-editor-hint','Los textos son comunes a todas las resoluciones. Aplicar actualiza la tarjeta actual.'));
 const footer=el('div','pt-author-footer');body.append(footer);const u=makeButton(footer,'Deshacer',()=>history(true)),r=makeButton(footer,'Rehacer',()=>history(false));makeButton(footer,'Vista previa limpia',()=>window.PrismaTourDev.debug(false));makeButton(footer,'Descargar respaldo JSON',()=>download('tour-customizations.json',JSON.stringify(exportData(),null,2),'application/json'));const input=el('input');input.type='file';input.accept='.json,application/json';input.hidden=true;footer.append(input);makeButton(footer,'Importar respaldo JSON',()=>input.click());input.addEventListener('change',async()=>{try{const f=input.files[0];if(!f)return;if(f.size>2000000)throw Error('Archivo demasiado grande');const v=JSON.parse(await f.text());importData(v);msg.textContent='Respaldo incorporado.';}catch(e){msg.textContent=e.message;status.textContent='No se importó: '+e.message;}finally{input.value='';}});
 ui={layer,panel,status,refresh,canEdit,layout,list,msg,title,text,undo:u,redo:r,active:()=>active,focusPane,textPane};show('card');}
let lastList='';function sync(force=false){if(!ui||!ctx)return;const e=entry();if(force&&document.activeElement!==ui.title)ui.title.value=e.title??ctx.baseTitle;if(force&&document.activeElement!==ui.text)ui.text.value=e.text??ctx.baseText;ui.undo.disabled=!undo.some(a=>a.k===key());ui.redo.disabled=!redo.some(a=>a.k===key());if(ui.active()!=='focus')return;const list=currentFoci();const visible=list.map(f=>{const t=resolveFocus(f,originals());return !!(t&&G.visible(t.node,t.box));});const sig=JSON.stringify([key(),list,visible]);if(sig!==lastList||force){lastList=sig;ui.list.replaceChildren();list.forEach((f,i)=>{const row=el('div','pt-author-focus-row'),head=el('div','pt-author-focus-head');const edit=el('button','pt-author-focus-name',`${i+1}. ${f.label}${visible[i]?'':' · No visible'}`);edit.type='button';edit.title='Editar este foco con el mouse';edit.disabled=!visible[i];edit.addEventListener('click',()=>beginEdit(i));head.append(edit);const del=el('button',null,'×');del.type='button';del.title='Quitar foco';del.addEventListener('click',()=>changeFoci(a=>a.splice(i,1)));head.append(del);const sel=el('select');sel.setAttribute('aria-label','Tipo de foco '+(i+1));for(const role of roles){const op=el('option',null,roleNames[role]);op.value=role;sel.append(op);}sel.value=f.role;sel.addEventListener('change',()=>changeFoci(a=>{a[i].role=sel.value;}));row.append(head,sel);if(f.kind==='region'){const b=el('button',null,'Redibujar zona');b.type='button';b.addEventListener('click',()=>begin('region',i));row.append(b);}ui.list.append(row);});if(!list.length)ui.list.append(el('div','pt-editor-hint','No hay focos seleccionados. Puedes añadir uno o restaurar los originales.'));}
 ui.msg.textContent=`${e.foci?'Focos personalizados':'Focos originales'} · ${list.length} zonas · ${Object.keys(store).length} pasos editados${storageOK?'':' · almacenamiento no disponible'}`;}
function update(r){report=r;sync();if(pick?.kind==='edit'&&!pick.drag)renderEdit();}
window.PrismaTourAuthor={attach,prepare,clear,rawTargets,update,cancel,isPicking:()=>!!pick,exportData,importData};
})();
