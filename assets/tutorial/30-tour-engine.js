/* Prisma Solar · product tour. Solo navegación de lectura; no usa API, fetch ni callbacks propios. */
(function(){
  'use strict';
  const cfg=window.PrismaTourConfig, G=window.PrismaTourGeometry, E=window.PrismaTourLayoutEditor, C=window.PrismaTourAuthor;
  // El logo oficial compartido se encuentra un nivel por encima de assets/tutorial/.
  const logoUrl=document.currentScript?.src ? new URL('../solar-logo.svg',document.currentScript.src).href : new URL('assets/solar-logo.svg',document.baseURI).href;
  if(!cfg || !G || !E || !C || window.__prismaTourLoaded) return;
  window.__prismaTourLoaded=true;
  const modes={always:'Cada carga',session:'Sesión',first:'Primera visita',manual:'Manual'};
  const modeKey='prisma-tour-mode-v1', seenKey='prisma-tour-seen-v1';
  const get=(store,key)=>{try{return window[store].getItem(key)}catch(_){return null}};
  const put=(store,key,val)=>{try{window[store].setItem(key,val)}catch(_){}};
  let mode=get('localStorage',modeKey); if(!Object.hasOwn(modes,mode)) mode=cfg.defaultMode;
  let layer, panel, shade, mask, lines, app, oldInert, previousFocus, timer, raf, toastTimer;
  let course=null, pendingCompletion=null;
  const completionKey="prisma-tour-completed-v1";
  let state='closed', index=-1, generation=0, ready=false, lastGeometry='', started=false;
  let placementKey='', previousPlacement=null, progressBefore=null, animatedGeneration=-1;
  let debug=false, debugGroup, debugPanel, devControls, arrow, blurVeil, peekButton, peek=false, fallbackButton, pools=[], maskBase, lastReport=null, diagnostics=[], currentDefinition=null, scrollKey='', stableKey='', stableFrames=0, resizeWatcher, mutationWatcher, observed=new Set(), stepHeader=null, stepProgress=null;
  debug=new URLSearchParams(location.search).get('tourdebug')==='1';
  const activeStates=['step','ficha','jornada','energia','detector','decision','coordinar','respuesta','intervencion','disponibilidad','registro','mapa','avisos','trabajo'];
  const q=(s,root=document)=>root.querySelector(s);
  const el=(tag,cl,text)=>{const n=document.createElement(tag);if(cl)n.className=cl;if(text!=null)n.textContent=text;return n};
  const ns='http://www.w3.org/2000/svg';
  const svg=(tag,attrs={})=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);return n};
  const add=(parent,...children)=>{parent.append(...children);return parent};
  const button=(text,cl,fn)=>{const b=el('button',cl,text);b.type='button';b.addEventListener('click',fn);return b};
  function previousButton(fn,disabled=false){const b=button('← Anterior','',fn);b.dataset.ptPrev='';b.setAttribute('aria-keyshortcuts','ArrowLeft');b.title='Anterior (flecha izquierda del teclado)';b.disabled=disabled;return b}
  function markSeen(){put('sessionStorage',seenKey,'1');put('localStorage',seenKey,'1')}
  function setMode(m){if(!Object.hasOwn(modes,m))return;mode=m;put('localStorage',modeKey,m);if(state!=='closed')markSeen()}
  function modalOpen(){return state==='closed'&&[...document.querySelectorAll('.modal.show, [role="dialog"][aria-modal="true"]:not(#prisma-tour-layer)')].some(n=>n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden')}
  function createLayer(){
    layer=el('div');layer.id='prisma-tour-layer';layer.hidden=true;layer.setAttribute('role','dialog');layer.setAttribute('aria-modal','true');layer.setAttribute('aria-labelledby','prisma-tour-title');
    shade=svg('svg',{'class':'pt-shade','aria-hidden':'true'});
    const defs=svg('defs');mask=svg('mask',{id:'prisma-tour-mask',maskUnits:'userSpaceOnUse',x:0,y:0,width:'100%',height:'100%'});defs.append(mask);
    maskBase=svg('rect',{x:0,y:0,width:'100%',height:'100%',fill:'white'});mask.append(maskBase);
    shade.append(defs,svg('rect',{width:'100%',height:'100%',mask:'url(#prisma-tour-mask)'}));
    blurVeil=el('div','pt-filter-veil');blurVeil.setAttribute('aria-hidden','true');
    lines=svg('svg',{'class':'pt-lines','aria-hidden':'true'});
    panel=el('section','pt-panel');panel.tabIndex=-1;
    debugGroup=svg('g',{'class':'pt-debug-geometry'});lines.append(debugGroup);
    arrow=el('div','pt-context-arrow');arrow.hidden=true;arrow.setAttribute('aria-hidden','true');arrow.append(svg('svg',{viewBox:'-18 -18 36 36',width:'36',height:'36','aria-hidden':'true'}));arrow.firstElementChild.append(svg('path',{'class':'pt-arrow-fill'}),svg('path',{'class':'pt-arrow-edge'}));
    peekButton=button('Volver a la explicación','pt-peek-button',()=>setPeek(false));peekButton.hidden=true;
    debugPanel=el('pre','pt-debug-report');debugPanel.hidden=true;debugPanel.setAttribute('aria-hidden','true');
    devControls=createDevControls();
    layer.append(blurVeil,shade,lines,arrow,panel,peekButton,debugPanel,devControls);document.body.append(layer);
    resizeWatcher=new ResizeObserver(scheduleGeometry);resizeWatcher.observe(panel);
    mutationWatcher=new MutationObserver(records=>{if(records.some(r=>!layer.contains(r.target)))scheduleGeometry()});mutationWatcher.observe(document.body,{childList:true,subtree:true});
    layer.addEventListener('keydown',e=>{
      if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();close(state==='welcome'||state==='step'||state==='jornada'||state==='energia'||state==='detector');return}
      if(e.key==='Tab'&&devControls?.contains(e.target))return;
      if(e.key==='Tab'){
        const items=peek?[peekButton]:[...panel.querySelectorAll('button:not([disabled]):not([hidden]),a[href],input:not([disabled])')];
        if(!items.length){e.preventDefault();panel.focus();return}
        const pos=items.indexOf(document.activeElement);
        if(e.shiftKey&&(pos<=0)){e.preventDefault();items.at(-1).focus()}
        else if(!e.shiftKey&&(pos<0||pos===items.length-1)){e.preventDefault();items[0].focus()}
      }
    });
    // La capa intercepta el puntero incluso en los huecos SVG. El árbol Dash queda inerte.
    layer.addEventListener('wheel',e=>{if(!panel.contains(e.target)&&!devControls?.contains(e.target))e.preventDefault()},{passive:false});
    layer.addEventListener('touchmove',e=>{if(!panel.contains(e.target)&&!devControls?.contains(e.target))e.preventDefault()},{passive:false});
  }
  function open(){
    if(state==='closed'){
      if(modalOpen())return false;
      app=q('.app-shell');if(!app)return false;
      previousFocus=document.activeElement;oldInert=app.inert;app.inert=true;previousPlacement=null;progressBefore=null;placementKey='';
      if(!layer)createLayer();layer.hidden=false;
      if(timer)clearInterval(timer);timer=setInterval(scheduleGeometry,180);
    }
    const help=q('#prisma-help-toggle');if(help)help.setAttribute('aria-expanded','true');
    clearToast();return true;
  }
  function clearToast(){clearTimeout(toastTimer);q('#prisma-tour-toast')?.remove();q('#prisma-help-toggle')?.classList.remove('prisma-help-pulse')}
  function hint(){clearToast();const help=q('#prisma-help-toggle');help?.classList.add('prisma-help-pulse');const t=el('div',null,'Puedes volver a iniciar el recorrido desde el centro de ayuda.');t.id='prisma-tour-toast';t.setAttribute('role','status');document.body.append(t);toastTimer=setTimeout(clearToast,3100)}
  function close(omitted=false){
    if(omitted)pendingCompletion=null;
    if(course){if(course.kind==='trabajo')finishTrabajo(omitted);else if(course.kind==='avisos')finishAvisos(omitted);else if(course.kind==='mapa')finishMapa(omitted);else if(course.kind==='registro')finishRegistro(omitted);else if(course.kind==='disponibilidad')finishDisponibilidad(omitted);else if(course.kind==='intervencion')finishIntervencion(omitted);else if(course.kind==='respuesta')finishRespuesta(omitted);else if(course.kind==='coordinar')finishCoordinar(omitted);else if(course.kind==='decision')finishDecision(omitted);else finishFicha(omitted);return}
    if(pendingCompletion){const done=pendingCompletion;pendingCompletion=null;showCompletion(done);return;}
    generation++;state='closed';ready=false;index=-1;clearInterval(timer);timer=null;if(raf)cancelAnimationFrame(raf);raf=null;
    if(layer){layer.hidden=true;setPeek(false);hideFocus();}if(app)app.inert=oldInert;
    for(const n of observed)resizeWatcher?.unobserve(n);observed.clear();
    const help=q('#prisma-help-toggle');help?.setAttribute('aria-expanded','false');
    const f=previousFocus&&previousFocus.isConnected&&previousFocus!==document.body?previousFocus:help;
    f?.focus({preventScroll:true});if(omitted)hint();
  }
  function resetPanel(type,label,title,section=null){
    const isStep=type.includes('pt-step');const wasStep=panel.classList.contains('pt-step');const previousHeight=panel.offsetHeight;setPeek(false);fallbackButton=null;
    const keep=isStep&&panel.classList.contains('pt-step')&&stepHeader?.parentNode===panel;
    if(!keep){panel.replaceChildren();stepHeader=null;stepProgress=null;}
    else for(const n of [...panel.children])if(n!==stepHeader)n.remove();
    C.clear();E?.clear(layer,panel);panel.className='pt-panel '+type;panel.style.minHeight=isStep&&type.includes('pt-loading')&&wasStep?Math.min(previousHeight,innerHeight-24)+'px':'';placementKey='';stableKey='';stableFrames=0;lastGeometry='';
    if(isStep&&previousPlacement?.state===state){panel.style.left=previousPlacement.x+'px';panel.style.top=previousPlacement.y+'px';panel.style.right='auto';panel.style.bottom='auto';}
    else{panel.style.left='';panel.style.top='';panel.style.right='';panel.style.bottom='';}
    if(isStep){
      if(!stepHeader){stepHeader=el('div','pt-step-header');const x=button('×','pt-close',()=>close(state==='step'||state==='jornada'||state==='energia'||state==='detector'));x.setAttribute('aria-label','Cerrar');const labelRow=el('div','pt-label-row'),mark=el('span','pt-menu-icon');mark.setAttribute('aria-hidden','true');const texts=el('div','pt-label-texts');texts.append(el('div','pt-eyebrow'),el('div','pt-section-label'));labelRow.append(mark,texts);const h=el('h2');h.id='prisma-tour-title';stepHeader.append(x,labelRow,h);panel.append(stepHeader);}
      q('.pt-eyebrow',stepHeader).textContent=label;q('.pt-section-label',stepHeader).textContent=section||'';q('h2',stepHeader).textContent=title;
      const key=G.fold(section||'');let name=key.includes('notificacion')?'solar-bell.svg':key.includes('mi-trabajo')?'orbita-maleta.svg':key.includes('inicio')?'orbita-home.svg':key.includes('mapa')||key.includes('ubicacion')?'orbita-map.svg':key.includes('agenda')||key.includes('solicitud')||key.includes('disponibilidad')||key.includes('visita')||key.includes('intervencion')?'orbita-calendar.svg':key.includes('recomendacion')?'orbita-clipboard.svg':key.includes('energia')||key.includes('detector')?'orbita-chart.svg':key.includes('cliente')||key.includes('ficha')||key.includes('registro')||key.includes('registrar-instalacion')?'orbita-users.svg':'orbita-panel.svg';
      // Los iconos son exactamente los SVG existentes de Solar Manager.
      q('.pt-menu-icon',stepHeader).style.setProperty('--pt-menu-mask',`url("${new URL(name,logoUrl).href}")`);
    }else{const x=button('×','pt-close',()=>close(state==='welcome'));x.setAttribute('aria-label','Cerrar');const h=el('h2',null,title);h.id='prisma-tour-title';panel.append(x,el('div','pt-eyebrow',label));if(section)panel.append(el('div','pt-section-label',section));panel.append(h);}
    if(!isStep||type.includes('pt-loading'))hideFocus();
    scheduleGeometry();
  }
  function focusPanel(){
    if(activeStates.includes(state)&&!panel.classList.contains('pt-loading')&&q('.pt-actions',panel)&&!q('.pt-keyhint',panel))panel.append(el('div','pt-keyhint','← → para navegar · Esc para cerrar'));
    panel.focus({preventScroll:true})
  }
  function progress(n,total=cfg.steps.length+1){
    const p=activeStates.includes(state)?(stepProgress||(stepProgress=el('div','pt-progress'))):el('div','pt-progress');p.setAttribute('role','progressbar');p.setAttribute('aria-valuemin','0');p.setAttribute('aria-valuemax',String(total));p.setAttribute('aria-valuenow',String(n));p.setAttribute('aria-label','Progreso del recorrido');
    const bar=p.firstElementChild||el('span');const value=100*n/total,from=progressBefore?.state===state&&progressBefore.total===total?progressBefore.value:value;
    bar.style.width=from+'%';p.append(bar);progressBefore={state,total,value};
    requestAnimationFrame(()=>requestAnimationFrame(()=>{if(bar.isConnected)bar.style.width=value+'%'}));return p;
  }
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
    panel.append(hero(),el('p',null,cfg.welcomeText),progress(1),el('p','pt-note pt-mode-current','Inicio automático: '+modeDescription()));
    panel.append(add(el('div','pt-actions pt-welcome-actions'),button('Comenzar recorrido →','pt-primary-button',()=>showStep(0)),button('Omitir por ahora','',()=>close(true)),button('Centro de ayuda','',()=>showHelp())));
    panel.append(el('div','pt-rule'),modeControls());focusPanel();
  }
  const icons={play:'M8 5l12 7-12 7z',book:'M12 6c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1zm0 0v14',route:'M4 5h6v5H4z M14 14h6v5h-6z M10 7h7v7 M7 10v6h7',chart:'M4 20V11h4v9 M10 20V7h4v13 M16 20V3h4v17',info:'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18 M12 10v6 M12 7v1'};
  function helpLink(text,key,fn){const b=button('','pt-help-link',fn),s=svg('svg',{viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':1.7,'stroke-linejoin':'round','aria-hidden':'true'});s.append(svg('path',{d:icons[key]}));b.append(s,el('span',null,text),el('span',null,'›'));return b}
  // Centro de ayuda: navegación local, sin acciones sobre la aplicación.
  const helpGroups=window.PrismaTourCourses||[];
  Object.assign(icons,{calendar:'M4 5h16v16H4z M4 10h16 M8 3v4 M16 3v4',briefcase:'M3 8h18v12H3z M8 8V4h8v4 M3 13h18 M10 13v2h4v-2',settings:'M4 6h16 M4 12h16 M4 18h16 M8 3v6 M16 9v6 M10 15v6'});
  const fold=s=>String(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
  function showHelp(initialGroup=null){
    if(!open())return;generation++;state='help';ready=false;index=-1;
    resetPanel('pt-help','CENTRO DE AYUDA','Solar Manager');
    const head=el('div','pt-help-head');
    // Conservar el botón de cierre y el título creados por resetPanel.
    while(panel.firstChild)head.append(panel.firstChild);
    const input=el('input','pt-help-search');input.type='search';input.placeholder='Buscar una tarea…';input.setAttribute('aria-label','Buscar una tarea o documentación');
    head.append(input);
    const body=el('div','pt-help-body');body.setAttribute('role','region');body.setAttribute('aria-label','Contenido del centro de ayuda');
    const foot=el('div','pt-help-footer');
    const pref=button('Preferencias del tutorial','pt-help-preferences',()=>render({kind:'preferences',parent:view}));
    foot.append(pref,el('div','pt-help-credit','Ingeniería Civil Matemática · Universidad de Valparaíso · 2026'));
    panel.append(head,body,foot);
    let view={kind:'home'};
    const allCourses=helpGroups.flatMap((g,gi)=>g.courses.map(c=>({course:c,gi})));
    const docs=[...cfg.help,{title:'Modelo matemático de optimización',icon:'book',sections:[['Documentación del proyecto','La explicación matemática está en ingenieria_datos/optimizacion_agenda.html. Abre ese archivo HTML desde la carpeta del proyecto.'],['Alcance','La planificación utiliza estimaciones geográficas de desplazamiento, no rutas viales reales.']]}];
    const label=t=>el('div','pt-help-label',t);
    function back(v){body.append(button('← Volver','pt-help-back',()=>render(v||{kind:'home'})))}
    function row(t,key,fn,sub){const item=helpLink(t,key,fn);if(sub){const span=item.children[1];span.append(el('small','pt-help-sub',sub));}return item}
    function sections(items){for(const [title,text] of items)body.append(add(el('div','pt-topic'),el('h3',null,title),el('p',null,text)))}
    // Cada tarea inicia directamente su recorrido; sin página intermedia.
    const launches={
      jornada:[window.PrismaJornadaTour,()=>showJornada(0)],
      ficha:[window.PrismaFichaTour,startFicha],
      registro:[window.PrismaRegistroTour,startRegistro],
      energia:[window.PrismaEnergiaTour,()=>showEnergia(0)],
      detector:[window.PrismaDetectorTour,()=>showEnergia(0,'detector')],
      decision:[window.PrismaDecisionTour,startDecision],
      coordinar:[window.PrismaCoordinarTour,startCoordinar],
      respuesta:[window.PrismaRespuestaTour,startRespuesta],
      intervencion:[window.PrismaIntervencionTour,startIntervencion],
      disponibilidad:[window.PrismaDisponibilidadTour,startDisponibilidad],
      mapa:[window.PrismaMapaTour,startMapa],
      avisos:[window.PrismaAvisosTour,startAvisos],
      trabajo:[window.PrismaTrabajoTour,startTrabajo]
    };
    function courseRow(c){
      const entry=launches[c.id], available=!!entry?.[0]?.length;
      const b=row(c.title,'play',()=>{if(state==='help'&&available)entry[1]()},available?`${entry[0].length} etapas · ${c.location}`:'Recorrido no disponible');
      b.classList.add('pt-help-course');b.lastElementChild.textContent='';b.lastElementChild.hidden=true;
      b.setAttribute('aria-label',available?'Iniciar recorrido: '+c.title:c.title+' — no disponible');
      b.disabled=!available;
      if(isCompleted(c.id)){b.classList.add('pt-help-done');b.lastElementChild.hidden=false;b.lastElementChild.textContent='✓';b.lastElementChild.title='Recorrido completado';b.setAttribute('aria-label',b.getAttribute('aria-label')+' (completado)');}
      return b;
    }

    function render(v,keepFocus=false){
      view=v;body.replaceChildren();body.scrollTop=0;
      input.value=v.kind==='search'?v.query:(v.parent?.kind==='search'?v.parent.query:'');
      pref.disabled=v.kind==='preferences';
      if(v.kind==='home'){
        body.append(row('Conoce Solar Manager','play',welcome,'Recorrido guiado · '+(cfg.steps.length+1)+' etapas'));
        body.lastChild.classList.add('pt-help-feature');if(isCompleted('step')){body.lastChild.classList.add('pt-help-done');body.lastChild.lastElementChild.textContent='✓';body.lastChild.lastElementChild.title='Recorrido completado';body.lastChild.setAttribute('aria-label','Conoce Solar Manager (completado)');}
        body.append(label('TUTORIALES POR TAREA'));
        helpGroups.forEach((g,i)=>{const n=g.courses.filter(c=>isCompleted(c.id)).length;body.append(row(g.title,g.icon,()=>render({kind:'group',gi:i}),n?`${n} de ${g.courses.length} completados`:g.courses.length+' recorridos'));});
        body.append(label('DOCUMENTACIÓN'),row('Documentación y consulta','book',()=>render({kind:'docs'}),'Estados, flujo de trabajo y modelo'));
      }else if(v.kind==='group'){
        const g=helpGroups[v.gi];back({kind:'home'});body.append(el('h3','pt-help-heading',g.title));
        const n=g.courses.filter(c=>isCompleted(c.id)).length;const meter=el('div','pt-help-completion');meter.append(el('p',null,`${n} de ${g.courses.length} recorridos completados`));const bar=el('div','pt-help-meter');const fill=el('span');fill.style.width=(100*n/Math.max(1,g.courses.length))+'%';bar.append(fill);meter.append(bar);body.append(meter);
        g.courses.forEach(c=>body.append(courseRow(c)));
        body.append(el('p','pt-help-consult-note','Recorridos de consulta. Las fichas consultadas pueden aparecer en Mi trabajo.'));
      }else if(v.kind==='docs'){
        back({kind:'home'});body.append(el('h3','pt-help-heading','Documentación y consulta'));
        docs.forEach((d,i)=>body.append(row(d.title,d.icon,()=>render({kind:'doc',di:i,parent:v}))));
      }else if(v.kind==='doc'){
        back(v.parent);const d=docs[v.di];body.append(el('h3','pt-help-heading',d.title));sections(d.sections);
      }else if(v.kind==='preferences'){
        back(v.parent);body.append(el('h3','pt-help-heading','Preferencias del tutorial'),el('p','pt-mode-current pt-note','Inicio automático: '+modeDescription()),modeControls());
      }else if(v.kind==='search'){
        back({kind:'home'});body.append(label('RESULTADOS DE BÚSQUEDA'));
        const words=fold(v.query).split(/\s+/).filter(Boolean);const matches=s=>words.every(w=>fold(s).includes(w));let n=0;
        for(const {course:c,gi} of allCourses)if(matches([c.title,c.location,helpGroups[gi].title,...c.sections.flat()].join(' '))){body.append(courseRow(c));n++}
        docs.forEach((d,i)=>{if(matches([d.title,...d.sections.flat()].join(' '))){body.append(row(d.title,d.icon,()=>render({kind:'doc',di:i,parent:v}),'Documentación'));n++}});
        if(!n)body.append(el('p',null,'No se encontraron resultados. Prueba con otra palabra.'));
      }
      if(!keepFocus)focusPanel();
    }
    input.addEventListener('input',()=>render(input.value.trim()?{kind:'search',query:input.value}:{kind:'home'},true));
    render(Number.isInteger(initialGroup)&&helpGroups[initialGroup]?{kind:'group',gi:initialGroup}:{kind:'home'});
  }

  // Completion is requested only by the final action, not by Escape / Omitir / X.
  const completionMessages={
    step:'Ya conoces las principales herramientas de Solar Manager y cómo comenzar tu trabajo.',
    jornada:'Ya conoces cómo organizar tus prioridades, revisar casos y preparar tus próximas visitas.',
    ficha:'Ya puedes consultar los antecedentes de una instalación y recuperar su historial.',
    registro:'Ya conoces los datos necesarios para incorporar una instalación a tu cartera.',
    energia:'Ya conoces cómo consultar las mediciones y explorar el rendimiento de una instalación.',
    detector:'Ya conoces cómo comparar criterios de detección sobre el historial energético.',
    decision:'Ya conoces cómo consultar la evidencia y preparar la atención técnica de un caso.',
    coordinar:'Ya conoces cómo consultar la disponibilidad y preparar una propuesta de visita.',
    respuesta:'Ya conoces cómo consultar las respuestas del cliente y continuar su gestión.',
    intervencion:'Ya conoces cómo consultar una visita y documentar su resultado.',
    disponibilidad:'Ya conoces cómo organizar tus jornadas y sus excepciones.',
    mapa:'Ya conoces cómo localizar instalaciones y consultar sus coordenadas.',
    avisos:'Ya conoces cómo consultar las novedades y continuar desde cada aviso.',
    trabajo:'Ya conoces cómo recuperar tus consultas y retomar actividades pendientes.'
  };
  function completedSet(){try{const data=JSON.parse(get('localStorage',completionKey)||'[]');return new Set(Array.isArray(data)?data.filter(x=>activeStates.includes(x)):[])}catch(_){return new Set()}}
  function isCompleted(id){return completedSet().has(id)}
  function markCompleted(id){const done=completedSet();done.add(id);put('localStorage',completionKey,JSON.stringify([...done]));}
  function completeRoute(){
    if(pendingCompletion||!activeStates.includes(state)||!panel||panel.classList.contains('pt-loading')||course?.busy)return;
    const total=Number(q('.pt-progress',panel)?.getAttribute('aria-valuemax'))||0;
    const route=state,gi=helpGroups.findIndex(g=>g.courses.some(c=>c.id===route));
    const title=route==='step'?'Conoce Solar Manager':helpGroups[gi]?.courses.find(c=>c.id===route)?.title||'Recorrido guiado';
    pendingCompletion={route,gi,title,total};
    close(false); // dispatches to the existing course-specific cleanup, if needed
  }
  function repeatCompleted(route){
    if(modalView())return;
    const start={step:welcome,jornada:()=>showJornada(0),ficha:startFicha,registro:startRegistro,energia:()=>showEnergia(0),detector:()=>showEnergia(0,'detector'),decision:startDecision,coordinar:startCoordinar,respuesta:startRespuesta,intervencion:startIntervencion,disponibilidad:startDisponibilidad,mapa:startMapa,avisos:startAvisos,trabajo:startTrabajo}[route];
    start?.();
  }
  function showCompletion(done){
    generation++;state='complete';index=-1;ready=false;markCompleted(done.route);
    for(const n of observed)resizeWatcher?.unobserve(n);observed.clear();
    resetPanel('pt-complete','PRISMA SOLAR · EXPERIENCIA GUIADA','Recorrido completado');
    const seal=el('div','pt-complete-seal','✓');seal.setAttribute('aria-hidden','true');q('h2',panel).before(seal);
    panel.append(el('div','pt-complete-course',done.title),el('p','pt-complete-message',completionMessages[done.route]||'Ya puedes continuar explorando Solar Manager.'));
    if(done.total>0){panel.append(progress(done.total,done.total),el('div','pt-complete-count',`${done.total} de ${done.total} etapas completadas`));}
    const actions=el('div','pt-complete-actions');
    const hasModal=!!modalView();
    actions.append(button(done.route==='step'&&!hasModal?'Ir a Inicio →':'Continuar trabajando →','pt-primary-button',()=>{if(done.route==='step'&&!modalView())navigate('Inicio');close();}),button('Volver al Centro de ayuda','pt-complete-secondary',()=>showHelp(done.gi)),button('Repetir recorrido','pt-complete-repeat',()=>repeatCompleted(done.route)));
    // Do not launch another course while a modal is still open after cleanup.
    if(hasModal){actions.children[1].disabled=true;actions.children[2].disabled=true;panel.append(el('p','pt-note','Puedes continuar en la ventana actual y abrir el Centro de ayuda después de cerrarla.'));}
    panel.append(actions);focusPanel();
  }
  function navInput(page){return [...document.querySelectorAll('#page input[type="radio"]')].find(n=>n.value===page)||[...document.querySelectorAll('#page .nav-label')].find(n=>q('.orbita-nav-text',n)?.textContent.trim()===page)?.querySelector('input[type="radio"]')}
  function navigate(page){const n=navInput(page);if(!n)return false;if(!n.checked)n.click();return true}
  function waitFor(test,token,ms=6500){return new Promise(resolve=>{const start=performance.now();function check(){if(token!==generation){resolve(false);return}let result;try{result=test()}catch(_){result=false}if(result&&result instanceof Element&&(!result.getClientRects().length||getComputedStyle(result).visibility==='hidden'))result=false;if(result||performance.now()-start>ms){resolve(result||false);return}setTimeout(check,80)}check()})}
  async function showStep(i){
    if(!open())return;const token=++generation;state='step';index=i;ready=false;
    const step=cfg.steps[i];resetPanel('pt-step pt-loading','PRISMA SOLAR · '+String(i+2).padStart(2,'0')+' DE '+String(cfg.steps.length+1).padStart(2,'0'),'Preparando la vista…',step.section);
    panel.append(el('p',null,step.page?'Cargando '+step.page+'.':'Preparando '+step.section+'…'),button('Omitir recorrido','',()=>close(true)));focusPanel();
    let loaded=false;
    if(step.page===null)loaded=await waitFor(()=>q(step.ready),token);
    else if(navigate(step.page))loaded=await waitFor(()=>navInput(step.page)?.checked&&q(step.ready),token);
    if(token!==generation)return;
    ready=!!loaded;resetPanel('pt-step','PRISMA SOLAR / '+String(i+2).padStart(2,'0')+' DE '+String(cfg.steps.length+1).padStart(2,'0'),step.title,step.section);
    panel.append(el('p',null,step.text),progress(i+2),el('div','pt-stage',step.stage+' · Ruta operativa'));
    if(!loaded)panel.append(el('p','pt-note','La vista está cargando. Puedes seguir con la explicación.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>i===0?welcome():showStep(i-1)),button('Omitir','',()=>close(true)),button(i===cfg.steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>{if(i===cfg.steps.length-1){completeRoute()}else showStep(i+1)})));
    if(i<cfg.steps.length-1){
      const next=q('.pt-primary-button',panel);
      next.dataset.ptNext='';next.setAttribute('aria-keyshortcuts','ArrowRight');next.title='Siguiente (flecha derecha del teclado)';
    }
    // Solo en páginas principales, recuperar el primer control si está fuera de pantalla.
    // Las herramientas transversales no deben desplazar la página actual.
    if(ready&&step.page!==null){const target=resolveTargets(step)[0]?.node;if(target){const b=target.getBoundingClientRect();if(b.bottom<=0||b.top>=innerHeight)target.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})}}
    focusPanel();scheduleGeometry();
  }

  // Jornada: los únicos clics automáticos son radios de página y enlaces home-nav
  // con claves verificadas. No se abren formularios ni acciones de escritura.
  function homeNavigation(selector, predicate){
    return [...document.querySelectorAll(selector)].find(n=>{
      if(!n.getClientRects().length||n.disabled)return false;
      try{const id=JSON.parse(n.id);return id.type==='home-nav'&&predicate(id.key)}catch(_){return false}
    });
  }
  async function jornadaPage(page, selector,token){
    if(token!==generation||!navigate(page))return false;
    return !!await waitFor(()=>navInput(page)?.checked&&q(selector),token);
  }
  async function showJornada(i){
    if(!open())return;const steps=window.PrismaJornadaTour,step=steps[i];if(!step)return;
    const token=++generation;state='jornada';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);panel.append(button('Omitir','',()=>close(true)));focusPanel();
    let ok=false,note='';
    try{
      if(step.action==='home'){
        ok=await jornadaPage('Inicio','.home-page',token);
        if(ok&&step.result&&!q('.home-result-link'))note='En este momento no hay resultados pendientes de registrar.';
      }else if(await jornadaPage('Inicio','.home-page',token)&&token===generation){
        if(step.action==='cases'){
          const btn=homeNavigation('.home-cases-panel .home-state-count',k=>/^rec\|[^|]+\|cola-(pendientes|agendados|seguimiento|activos)$/.test(k)&&k.endsWith('|cola-pendientes'))||homeNavigation('.home-cases-panel .home-state-count',k=>/^rec\|[^|]+\|cola-(pendientes|agendados|seguimiento|activos)$/.test(k));
          if(btn){const key=JSON.parse(btn.id).key,status=key.split('|')[2];btn.click();ok=!!await waitFor(()=>navInput('Recomendaciones')?.checked&&q('#rec-type')&&[...document.querySelectorAll('#rec-status input')].some(n=>n.checked&&n.value===status)&&q('#rec-content'),token);}
          else{note='No hay cifras enlazadas para demostrar un caso. Mostramos la vista general de Recomendaciones.';ok=await jornadaPage('Recomendaciones','#rec-status',token);}
        }else if(step.action==='visit'){
          const btn=homeNavigation('.home-visits-list .home-visit-date',k=>/^agenda-dia\|\d{4}-\d{2}-\d{2}\|[^|]+$/.test(k));
          if(btn){btn.click();ok=!!await waitFor(()=>navInput('Agenda')?.checked&&[...document.querySelectorAll('#calendar-mode input')].some(n=>n.checked&&n.value==='Día')&&q('#calendar-content .prisma-day-detail'),token);}
          else{note='No hay próximas visitas confirmadas. Mostramos el calendario general.';ok=await jornadaPage('Agenda','#calendar-mode',token);}
        }
      }
    }catch(_){ok=false}
    if(token!==generation)return;
    ready=ok;resetPanel('pt-step pt-jornada',label,step.title,step.section);
    panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));
    if(!ok)panel.append(el('p','pt-note','La consulta no terminó de cargar. Puedes continuar o cerrar el recorrido.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showJornada(i-1),i===0),button('Omitir','',()=>close(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showJornada(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight');}
    if(ok){const node=step.scroll&&q(step.scroll);if(node){const r=node.getBoundingClientRect(),p=panel.getBoundingClientRect();if(!G.visible(node,r))node.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'});}}
    focusPanel();scheduleGeometry();
  }

  // Diagnóstico: comprobar render real, incluso cuando el objetivo está fuera del viewport.
  function diagRendered(n){
    if(!n||!n.isConnected)return false;
    for(let a=n;a&&a!==document.documentElement;a=a.parentElement){const c=getComputedStyle(a);if(a.hidden||c.display==='none'||c.visibility==='hidden'||c.visibility==='collapse')return false;}
    // #monitor-content usa display:contents: su caja es inexistente, no su contenido.
    if(getComputedStyle(n).display==='contents')return [...n.children].some(diagRendered);
    const b=n.getBoundingClientRect();return n.getClientRects().length>0&&b.width>0&&b.height>0;
  }
  function diagBox(n){
    if(!diagRendered(n))return null;
    if(getComputedStyle(n).display!=='contents')return n.getBoundingClientRect();
    const boxes=[...n.children].map(diagBox).filter(Boolean);
    return boxes.length?G.box(Math.min(...boxes.map(b=>b.left)),Math.min(...boxes.map(b=>b.top)),Math.max(...boxes.map(b=>b.right)),Math.max(...boxes.map(b=>b.bottom))):null;
  }
  function diagLoaded(n){return diagRendered(n)&&n.childElementCount>0&&!n.closest('[data-dash-is-loading="true"], [data-dash-is-loading="True"]')&&!n.querySelector('[data-dash-is-loading="true"], [data-dash-is-loading="True"]');}
  function diagFind(selector,root=document){return [...root.querySelectorAll(selector)].find(diagRendered)||null;}
  function energyHeading(title){return [...document.querySelectorAll('#vivo-contenido .prisma-vivo-card-title,#monitor-content .prisma-individual-grafico-titulo')].find(n=>diagRendered(n)&&fold(n.textContent)===fold(title))||null;}
  function energyTab(label){return [...document.querySelectorAll('#monitor-tabs .nav-link,#monitor-tabs [role="tab"]')].find(n=>diagRendered(n)&&fold(n.textContent)===fold(label))||null;}
  function detectorHeading(title){return [...document.querySelectorAll('#expl-content .prisma-det-subtitulo')].find(n=>diagRendered(n)&&fold(n.textContent)===fold(title))||null;}
  function detectorDetail(heading){for(let n=heading?.nextElementSibling;n&&!n.matches('.prisma-det-subtitulo');n=n.nextElementSibling)if(n.matches('table,.table-responsive,.muted.p-3')||n.querySelector('table'))return n;return null;}
  function detectorImpact(heading){for(let n=heading?.nextElementSibling;n&&!n.matches('.prisma-det-subtitulo');n=n.nextElementSibling)if(n.matches('.prisma-det-impacto'))return n;return null;}
  function diagCaseTable(){const h=diagFind('#modal-body .solar-op-section');const n=h?.nextElementSibling;return n?.matches('table,.table-responsive')?n:n?.querySelector('table')||null;}
  function diagOutput(step){return diagFind(step.view==='criterios'?'#expl-content':step.view==='vivo'?'#vivo-contenido':'#monitor-content');}
  function diagEnergyEmpty(step){const n=diagOutput(step);return n&&!n.querySelector(step.view==='criterios'?'.prisma-det-subtitulo':step.view==='vivo'?'.prisma-vivo-card':'.prisma-individual-grafico');}
  function diagEmptyNode(root){return root&&(diagFind('.muted.p-3',root)||diagFind('.prisma-individual-estado',root)||[...root.children].find(diagRendered));}
  // Esperar cajas de componentes reales, no nodos internos de Plotly ni identidad del DOM.
  // La espera de gráficos es acotada: los contenedores siguen siendo útiles si no hay trazas.
  async function diagWaitOutput(getNode,condition,token,step=null){
    let previous='',count=0,stableSince=0;
    return !!await waitFor(()=>{
      const n=getNode();if(!condition()||!diagLoaded(n)){previous='';count=0;return false;}
      const b=diagBox(n);if(!b){previous='';count=0;return false;}
      const anchors=step?step.targets.flatMap(t=>{if(t.cardHeading){const h=energyHeading(t.cardHeading);return h?[h.closest('.prisma-vivo-card,.prisma-individual-grafico')||h]:[];}if(t.detectorHeading){const h=detectorHeading(t.detectorHeading);return h?[h,h.nextElementSibling].filter(Boolean):[];}return t.selector?[...document.querySelectorAll(t.selector)].filter(diagRendered).slice(0,t.limit||1):[];}):[];
      const boxes=[b,...anchors.map(diagBox).filter(Boolean)];
      const signature=JSON.stringify(boxes.map(r=>[r.left,r.top,r.width,r.height].map(Math.round)));
      if(signature!==previous){previous=signature;count=1;stableSince=performance.now();return false;}count++;
      const plots=anchors.flatMap(a=>[...(a.matches('.prisma-vivo-plot,.prisma-individual-plot,.prisma-det-grafico')?[a]:[]),...a.querySelectorAll('.prisma-vivo-plot,.prisma-individual-plot,.prisma-det-grafico')]);
      const pending=plots.some(p=>{const graph=p.matches('.js-plotly-plot')?p:p.querySelector('.js-plotly-plot');return !graph||!graph.querySelector('.main-svg')||!diagRendered(graph);});
      return count>=3&&(!pending||performance.now()-stableSince>1800);
    },token,9000);
  }
  function diagScroll(step){
    if(step.scrollTop===true){const n=document.scrollingElement;if(n)n.scrollTop=0;const main=q('#page-body');if(main)main.scrollTop=0;return;}
    const h=step.scrollDetectorHeading?detectorHeading(step.scrollDetectorHeading):step.scrollHeading?energyHeading(step.scrollHeading):null;
    const row=step.requires==='case-row'?decisionOpener('caso-integrado','#rec-content',course?.key??null)?.closest('tr'):null;
    let n=h||row||(step.scroll&&diagFind(step.scroll));
    if((state==='energia'||state==='detector')&&step.requires&&diagEnergyEmpty(step))n=diagEmptyNode(diagOutput(step))||diagOutput(step);
    if(!n)return;
    // Cuando la sección cabe, mantener el contexto visible. Para gráficos grandes, alinear su encabezado.
    if(state==='energia'||state==='detector'){
      const items=resolveTargets(step).filter(t=>!t.node.closest('#page'));
      const boxes=items.map(t=>t.box).filter(b=>b.width>0&&b.height>0);
      const top=boxes.length?Math.min(...boxes.map(b=>b.top)):n.getBoundingClientRect().top;
      const bottom=boxes.length?Math.max(...boxes.map(b=>b.bottom)):n.getBoundingClientRect().bottom;
      if(top>=8&&bottom<=innerHeight-8)return;
      if(bottom-top<=innerHeight-24){const first=items.sort((a,b)=>a.box.top-b.box.top)[0]?.node||n;first.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'});return;}
    }
    n.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'});
  }
  async function showEnergia(i,kind='energia'){
    const detector=kind==='detector';const steps=detector?window.PrismaDetectorTour:window.PrismaEnergiaTour,step=steps?.[i];if(!step||!open())return;
    const token=++generation;state=kind;index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);panel.append(button('Omitir','',()=>close(true)));focusPanel();
    let ok=false,note='';
    try{
      if(await jornadaPage('Análisis energético','#monitor-tabs',token)&&token===generation){
        const tab=await waitFor(()=>energyTab(step.tab),token);if(tab&&token===generation){if(!activeTab(tab))tab.click();
          ok=await diagWaitOutput(()=>diagOutput(step),()=>!!activeTab(energyTab(step.tab)),token,step);
          if(ok&&step.requires&&diagEnergyEmpty(step))note=detector?'El período actual no tiene historial para comparar. Aquí podrás consultar los resultados cuando existan registros.':step.view==='vivo'?'Esta instalación todavía no tiene telemetría disponible. Aquí aparecerán sus mediciones cuando estén disponibles.':'El período seleccionado no contiene historial diario disponible. Aquí podrás consultar su evolución cuando existan registros.';
          else if(ok&&step.scrollDetectorHeading&&!detectorHeading(step.scrollDetectorHeading))note='Esta sección todavía no está disponible en la comparación actual.';
          else if(ok&&step.scrollHeading&&!energyHeading(step.scrollHeading))note='Este gráfico todavía no está disponible para la instalación seleccionada.';
        }
      }
    }catch(_){ok=false}
    if(token!==generation)return;
    ready=ok;if(ok)diagScroll(step);
    resetPanel('pt-step pt-energia',label,step.title,step.section);
    panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));
    if(!ok)panel.append(el('p','pt-note','Esta vista todavía no está disponible. Puedes continuar con la explicación o cerrar el recorrido.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showEnergia(i-1,kind),i===0),button('Omitir','',()=>close(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showEnergia(i+1,kind))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight')}
    focusPanel();scheduleGeometry();
  }

  function sidebarItem(page){
    if(page==='Mi trabajo')return q('#mi-trabajo-toggle');
    const text=[...document.querySelectorAll('#page .orbita-nav-text')].find(n=>fold(n.textContent)===fold(page));
    return text?.closest('.nav-label,[role="option"],.dash-options-list-option,label')||text?.parentElement||navInput(page)?.closest('.nav-label,[role="option"],.dash-options-list-option,label')||null;
  }
  function generalMenuTargets(raw){
    if(state!=='step'||!ready)return raw;
    const step=cfg.steps[index],name=step?.nav||(step?.section==='Mi trabajo'?'Mi trabajo':null);
    if(!name)return raw;const item=sidebarItem(name);if(!item||!diagRendered(item))return raw;
    const b=item.getBoundingClientRect(),ref=sidebarItem('Inicio')?.getBoundingClientRect()||b;
    const collapsed=document.documentElement.dataset.orbitaCollapsed==='true';
    // Un único patrón: cuadrado centrado en modo plegado; fila uniforme en modo expandido.
    const height=collapsed?Math.min(ref.width,ref.height):ref.height;
    const width=collapsed?height:ref.width;
    if(width<4||height<4)return raw;
    const cx=(b.left+b.right)/2,cy=(b.top+b.bottom)/2;
    const canonical=G.box(cx-width/2,cy-height/2,cx+width/2,cy+height/2);
    const side=q('.sidebar')?.getBoundingClientRect();
    const keep=raw.filter(t=>{
      if(t.node===item||item.contains(t.node)||t.node?.closest('#page,#mi-trabajo-toggle'))return false;
      // El editor anterior guardaba algunos iconos como regiones de .app-shell.
      if(side&&t.node?.matches('.app-shell')&&t.box){const x=(t.box.left+t.box.right)/2,y=(t.box.top+t.box.bottom)/2;if(x>=side.left&&x<=side.right&&y>=side.top&&y<=side.bottom)return false;}
      return true;
    });
    const id=name==='Mi trabajo'?'mi-trabajo-acceso':'menu-'+G.fold(name);
    item.dataset.tourId=id;
    return [...keep,{node:item,box:canonical,whole:true,role:'primary',descriptor:id}];
  }
  function resolveTargets(step){
    const result=[],seen=new Set();diagnostics=[];G.annotate();let spec=null;
    const addTarget=(n,t={})=>{if(!n||seen.has(n))return;const b=n.getBoundingClientRect(),s=getComputedStyle(n);if(b.width<=0||b.height<=0||s.visibility==='hidden'||s.display==='none')return;seen.add(n);if(!n.dataset.tourId&&spec){const semanticKey=spec.heading||spec.cardHeading||spec.detectorHeading||spec.availabilityCard||spec.selector||Object.keys(spec).find(k=>!['role','whole','fallback','all','limit','index','scope'].includes(k));if(semanticKey){const name='tour-'+G.fold(semanticKey);n.dataset.tourId=name+(spec.all?'-'+(result.length+1):'');}}result.push({node:n,box:b,whole:!!t.whole,fallback:t.fallback||null,role:spec?.role||t.role,descriptor:spec?JSON.stringify(spec):n.dataset.tourId})};
    for(const t of step.targets){
      spec=t;const count=result.length;try{
      let nodes;
      const sem=G.semantic(t);if(sem.length){const chosen=t.all?sem.slice(0,t.limit||4):[sem[t.index||0]].filter(Boolean);for(const n of chosen)addTarget(n,t.heading?{...t,fallback:n.querySelector('.client-table-heading')||null}:t);if(result.length>count)continue;}
      if(t.trabajoSection){const h=trabajoHeading(t.trabajoSection);if(h)addTarget(h.closest('.mi-trabajo-seccion')||h,{whole:true,fallback:h.closest('.mi-trabajo-titulo-fila')||h});continue;}
      if(t.mapFrame){const f=q('#map-content .solar-map-frame iframe');try{const n=f?.contentDocument?.querySelector(t.mapFrame);if(n){const b=n.getBoundingClientRect(),r=f.getBoundingClientRect(),sx=r.width/f.clientWidth,sy=r.height/f.clientHeight;const cs=f.contentWindow.getComputedStyle(n);if(b.width>0&&b.height>0&&cs.visibility!=='hidden'&&cs.display!=='none'&&b.left>=0&&b.top>=0&&b.right<=f.clientWidth&&b.bottom<=f.clientHeight){const left=r.left+b.left*sx,top=r.top+b.top*sy,width=b.width*sx,height=b.height*sy;result.push({node:f,box:{left,top,width,height,right:left+width,bottom:top+height},whole:true});}}}catch(_){}continue;}
      if(t.registroOpener){addTarget(registroOpener(t.registroOpener),{whole:true});continue;}
      if(t.registroTab){addTarget(registroTab(t.registroTab),{whole:true});continue;}
      if(t.registroField){addTarget(registroField(t.registroField),{whole:true});continue;}
      if(t.registroSave){const n=[...document.querySelectorAll('#alta-paso-activacion button')].find(n=>{try{const id=JSON.parse(n.id);return id.type==='action'&&id.kind==='add'&&id.key==='new'}catch(_){return false}});addTarget(n,{whole:true});continue;}
      if(t.availabilityTab){addTarget(availabilityTab(),{whole:true});continue;}
      if(t.availabilityCard){const h=availabilityHeading(t.availabilityCard);if(h)addTarget(h.closest('.prisma-av-card')||h,{whole:true,fallback:h});continue;}
      if(t.availabilityOpener){addTarget(availabilityOpener(t.availabilityOpener),{whole:true});continue;}
      if(t.intervencionVisit){addTarget(intervencionFindVisit(),{whole:true});continue;}
      if(t.intervencionOpener){addTarget(intervencionOpener(t.intervencionOpener),{whole:true});continue;}
      if(t.intervencionField){const n=document.getElementById(JSON.stringify({name:t.intervencionField,type:'field'}));if(n)addTarget(n.closest('.mb-2')||n,{whole:true});continue;}
      if(t.intervencionSave){const n=[...document.querySelectorAll('#modal-body button')].find(n=>{try{const id=JSON.parse(n.id);return id.type==='action'&&id.kind==='maintenance'}catch(_){return false}});addTarget(n,{whole:true});continue;}
      if(t.respuestaTab){addTarget(respuestaTab(),{whole:true});continue;}
      if(t.respuestaRow){const n=respuestaOpener(t.respuestaRow,course?.[t.respuestaRow==='resultado-solicitud'?'historyKey':'key']);if(n)addTarget(n.closest('tr')||n,{whole:true,fallback:n});continue;}
      if(t.respuestaOpener){addTarget(respuestaOpener(t.respuestaOpener,course?.[t.respuestaOpener==='resultado-solicitud'?'historyKey':'key']),{whole:true});continue;}
      if(t.coordinarOpener){addTarget(coordinarContact(),{whole:true});continue;}
      if(t.coordinarSave){const n=[...document.querySelectorAll('#modal-body button')].find(n=>{try{const id=JSON.parse(n.id);return id.type==='action'&&id.kind==='crear-jornada'}catch(_){return false}});addTarget(n,{whole:true});continue;}
      if(t.decisionRow){const n=decisionOpener('caso-integrado','#rec-content',state==='decision'?course?.key??null:null);if(n)addTarget(n.closest('tr')||n,{whole:true,fallback:n});continue;}
      if(t.diagnosticCaseTable){const n=diagCaseTable();if(n)addTarget(n,{whole:true});continue;}
      if(t.decisionOpener){const n=decisionOpener(t.decisionOpener,t.scope,state==='decision'&&t.decisionOpener==='caso-integrado'?course?.key??null:null);if(n)addTarget(n,{whole:true});continue;}
      if(t.detectorHeading){const heading=detectorHeading(t.detectorHeading);if(heading){if(t.impact){addTarget(detectorImpact(heading),{whole:true});}else{addTarget(heading,{whole:true});if(t.next){const next=t.detectorHeading.startsWith('Detalle de cambios')?detectorDetail(heading):heading.nextElementSibling;if(next&&!next.matches('.prisma-det-subtitulo'))addTarget(next,{whole:true});}}}continue;}
      if(t.cardHeading){const heading=energyHeading(t.cardHeading);if(heading)addTarget(heading.closest('.prisma-vivo-card,.prisma-individual-grafico')||heading,{whole:true,fallback:heading});continue;}
      if(t.heading){
        const heading=[...document.querySelectorAll('#modal-body .client-executive-content .client-table-heading')].find(n=>fold(n.querySelector('h6')?.textContent||n.textContent).startsWith(fold(t.heading)));
        if(heading)addTarget(heading.closest('.client-table-section')||heading,{whole:true,fallback:heading});
        continue;
      }
      nodes=[...document.querySelectorAll(t.selector)].filter(n=>{const b=n.getBoundingClientRect(),s=getComputedStyle(n);return b.width>0&&b.height>0&&s.visibility!=='hidden'&&s.display!=='none'});
      if(!nodes.length&&t.fallbackSelector)nodes=[...document.querySelectorAll(t.fallbackSelector)].filter(n=>n.getClientRects().length);
      nodes=t.all?nodes.slice(0,t.limit||4):[nodes[t.index||0]].filter(Boolean);
      for(const n of nodes)addTarget(n,t);
      }catch(error){diagnostics.push({target:JSON.stringify(t),status:'error: '+error.message});}finally{diagnostics.push({target:JSON.stringify(t),status:result.length>count?'encontrado':'sin coincidencia visible'});}
    }
    spec=null;
    // El radio puede estar oculto por CSS: iluminar la etiqueta completa, no el input.
    if(step.nav){const target=sidebarItem(step.nav);if(target){target.dataset.tourId='menu-'+G.fold(step.nav);addTarget(target,{role:'secondary'});}}
    return result;
  }
  function currentTargets(){
    if(!activeStates.includes(state)||!ready||panel.classList.contains('pt-loading')){currentDefinition=null;diagnostics=ready?[]:[{target:'Vista o consulta del paso',status:'no disponible / esperando render'}];return [];}
    const current=state==='trabajo'?window.PrismaTrabajoTour[index]:state==='avisos'?window.PrismaAvisosTour[index]:state==='mapa'?window.PrismaMapaTour[index]:state==='registro'?window.PrismaRegistroTour[index]:state==='disponibilidad'?window.PrismaDisponibilidadTour[index]:state==='intervencion'?window.PrismaIntervencionTour[index]:state==='respuesta'?window.PrismaRespuestaTour[index]:state==='coordinar'?window.PrismaCoordinarTour[index]:state==='decision'?window.PrismaDecisionTour[index]:state==='ficha'?window.PrismaFichaTour[index]:state==='jornada'?window.PrismaJornadaTour[index]:state==='detector'?window.PrismaDetectorTour[index]:state==='energia'?window.PrismaEnergiaTour[index]:cfg.steps[index];
    if(!current)return [];
    currentDefinition=current;
    const diagnostic=state==='energia'||state==='detector'||state==='decision';
    if(diagnostic){
      if(state==='decision'){
        if(current.view==='list'&&modalView()||current.view!=='list'&&(!decisionOwned()||modalKind()!==({case:'caso-integrado',evidence:'evidencia-alerta',pauta:'pauta-tecnica'}[current.view])))return [];
      }else if(!activeTab(energyTab(current.tab))||!diagRendered(diagOutput(current)))return [];
      if(state!=='decision'&&current.requires&&diagEnergyEmpty(current)){
        const n=diagEmptyNode(diagOutput(current))||diagOutput(current);return n?[{node:n,box:n.getBoundingClientRect(),whole:true,role:'primary',descriptor:'diagnostico-sin-datos'}]:[];
      }
    }
    const targets=resolveTargets(current);if(state==='ficha'&&current.label){const node=fichaTab(current.label);if(node)targets.push({node,box:node.getBoundingClientRect(),role:'secondary'})}
    if(state==='decision'&&current.requires==='case-row'&&!targets.length){const n=diagEmptyNode(q('#rec-content'));if(n)targets.push({node:n,box:n.getBoundingClientRect(),role:'primary',descriptor:'diagnostico-sin-casos'});}

    return targets;
  }
  function setPeek(value){
    peek=!!value;if(!panel)return;panel.classList.toggle('pt-peek-hidden',peek);if(peekButton)peekButton.hidden=!peek;
    if(!peek&&fallbackButton?.isConnected&&layer&&!layer.hidden)panel.focus({preventScroll:true});if(peek)peekButton.focus({preventScroll:true});
    if(arrow)arrow.hidden=true;lastGeometry='';scheduleGeometry();
  }
  function hideFocus(){C.cancel();if(lines)lines.style.opacity='0';if(shade)shade.classList.add('pt-no-holes');for(const p of pools){for(const n of [p.hole,p.ring]){n.getAnimations().filter(a=>a.id==='pt-step-reveal').forEach(a=>a.cancel());n.style.opacity='0';}}if(arrow)arrow.hidden=true;if(debugPanel)debugPanel.hidden=true;if(devControls)devControls.hidden=true;}
  function focusShapes(targets,entering=false){
    // Los mismos rectángulos SVG permanecen montados; el navegador interpola sus dimensiones.
    for(let i=0;i<targets.length;i++){
      let p=pools[i];const fresh=!p;if(!p){const hole=svg('rect',{fill:'black',class:'pt-hole',rx:7}),ring=svg('rect',{class:'pt-outline',rx:7});mask.append(hole);lines.insertBefore(ring,debugGroup);p={hole,ring};pools.push(p);}
      const {box:b,role}=targets[i],r={x:Math.max(1,b.left-3),y:Math.max(1,b.top-3),width:Math.min(document.documentElement.clientWidth-1,b.right+3)-Math.max(1,b.left-3),height:Math.min(innerHeight-1,b.bottom+3)-Math.max(1,b.top-3)};
      for(const n of [p.hole,p.ring]){
        // Inicializar los SVG nuevos antes de establecer el destino; conservar la geometría anterior de los reutilizados.
        if(fresh){for(const [k,v] of Object.entries(r))n.style.setProperty(k,`${v}px`);n.style.opacity='0';n.getBoundingClientRect();}
        for(const [k,v] of Object.entries(r))n.style.setProperty(k,`${v}px`);n.style.opacity='1';
        if(entering&&!matchMedia('(prefers-reduced-motion: reduce)').matches){const raw=getComputedStyle(layer).getPropertyValue('--pt-focus-duration').trim();const duration=parseFloat(raw)*(raw.endsWith('ms')?1:1000)||450; n.getAnimations().filter(a=>a.id==='pt-step-reveal').forEach(a=>a.cancel());const a=n.animate([{opacity:0},{opacity:1}],{duration,easing:'ease-out'});a.id='pt-step-reveal';}
      }
      p.ring.classList.toggle('pt-main',role==='primary');
    }
    for(const p of pools.slice(targets.length)){p.hole.style.opacity='0';p.ring.style.opacity='0';}
    shade.classList.remove('pt-no-holes');lines.style.opacity='1';
  }
  // Señalador corto: nace en un borde recto de la tarjeta y apunta al foco real.
  // Si no existe una dirección útil, se omite; nunca se modifica la posición guardada.
  function arrowPlacement(best,b,pw,ph,forced=false){
    const x=best.x,y=best.y,cx=(b.left+b.right)/2,cy=(b.top+b.bottom)/2;
    const clamp=(v,a,z)=>Math.max(a,Math.min(z,v));
    const pad=24,choices=[];
    const add=(side,ax,ay,nx,ny,gap)=>{
      if(gap<8||(!forced&&gap>120))return;
      // Apuntar hacia el punto más próximo del foco, no hacia una esquina arbitraria.
      const tx=clamp(ax,b.left,b.right),ty=clamp(ay,b.top,b.bottom);
      const dx=tx-ax,dy=ty-ay,d=Math.hypot(dx,dy);
      if(d<8||(!forced&&d>120))return;
      const ux=dx/d,uy=dy/d,alignment=ux*nx+uy*ny;
      if(alignment<.48)return;
      // Favorecer el borde más natural y la menor distancia, incluso en diagonales.
      choices.push({side,ax,ay,nx,ny,ux,uy,d,score:d+32*(1-alignment)});
    };
    if(ph>=2*pad){
      add('left',x,clamp(cy,y+pad,y+ph-pad),-1,0,x-b.right);
      add('right',x+pw,clamp(cy,y+pad,y+ph-pad),1,0,b.left-x-pw);
    }
    if(pw>=2*pad){
      add('top',clamp(cx,x+pad,x+pw-pad),y,0,-1,y-b.bottom);
      add('bottom',clamp(cx,x+pad,x+pw-pad),y+ph,0,1,b.top-y-ph);
    }
    choices.sort((a,b)=>a.score-b.score);return choices[0]||null;
  }
  function drawArrow(best,primary,pw,ph,conflict){
    const mode=E.arrowMode(),forced=mode==='on';
    if(peek||!primary||mode==='off'||(!forced&&(conflict||currentDefinition?.arrow===false||Number(getComputedStyle(layer).getPropertyValue('--pt-arrow'))===0))){arrow.hidden=true;return;}
    const p=arrowPlacement(best,primary.box,pw,ph,forced);
    if(!p){arrow.hidden=true;return;}
    const {side,ax,ay,nx,ny,ux,uy,d}=p;
    // Base de 13 px, punta redondeada y abierta hacia el interior de la tarjeta.
    const half=6.5, length=Math.min(13,d-3), bx=-nx*1.5,by=-ny*1.5,tx=-ny,ty=nx;
    const a=[bx+tx*half,by+ty*half],z=[bx-tx*half,by-ty*half],tip=[ux*length,uy*length];
    const near=(base)=>[tip[0]+(base[0]-tip[0])*.12,tip[1]+(base[1]-tip[1])*.12];
    const u=near(a),v=near(z),f=point=>point.map(n=>n.toFixed(2)).join(' ');
    const edge=`M ${f(a)} L ${f(u)} Q ${f(tip)} ${f(v)} L ${f(z)}`;
    arrow.querySelector('.pt-arrow-fill').setAttribute('d',edge+' Z');
    arrow.querySelector('.pt-arrow-edge').setAttribute('d',edge);
    arrow.dataset.side=side;arrow.style.left=ax+'px';arrow.style.top=ay+'px';arrow.hidden=false;
  }
  function createDevControls(){
    return E.attach(layer,panel,()=>{lastGeometry='';placementKey='';scheduleGeometry()},()=>debug&&activeStates.includes(state)&&!panel.classList.contains('pt-loading')&&!peek);
  }
  function debugDraw(report){
    debugGroup.replaceChildren();devControls.hidden=!debug;layer.toggleAttribute('data-tour-editing',debug);const visible=debug&&E.diagnostics();debugPanel.hidden=!visible;if(!visible)return;
    const rect=(b,color,dash='')=>svg('rect',{x:b.left,y:b.top,width:b.width,height:b.height,fill:'none',stroke:color,'stroke-width':1.5,'stroke-dasharray':dash});
    for(const t of report.zones)debugGroup.append(rect(t.box,'#00b7ff','5 3'));
    for(const t of report.targets)debugGroup.append(rect(t.box,t.role==='primary'?'#00dc75':'#f8db40','3 3'));
    for(const c of report.choices.slice(0,12))debugGroup.append(rect(G.box(c.x,c.y,c.x+report.pw,c.y+report.ph),'#ae78ff','3 5'));
    if(report.best)debugGroup.append(rect(G.box(report.best.x,report.best.y,report.best.x+report.pw,report.best.y+report.ph),'#ff4c91'));
    debugPanel.textContent=`Prisma · ${state} ${index+1} | ${report.targets.length} focos · ${report.zones.length} zonas · ${report.choices.length} candidatas\n${report.conflict?'SIN HUECO LIBRE: alternar lectura/foco':'Posición libre'} · ${report.best?`${report.best.x}, ${report.best.y}`:''}\n`+report.diagnostics.map(d=>`${d.status}: ${d.target}`).join('\n');
  }
  window.PrismaTourDev={debug(value=true){debug=!!value;if(!debug){C.cancel();E.stopScroll();}if(devControls)devControls.hidden=!debug;layer?.toggleAttribute('data-tour-editing',debug);lastGeometry='';placementKey='';scheduleGeometry();},report(){return lastReport;},set(name,value){if(!/^--pt-(shade-opacity|blur|saturation|glow|pulsing|arrow|card-duration|focus-duration|card-width|card-min-height|card-max-height|surface|ink|muted|action|gold)$/.test(name)||!layer)return false;layer.style.setProperty(name,String(value));lastGeometry='';placementKey='';scheduleGeometry();return true;},reset(){layer?.removeAttribute('style');lastGeometry='';placementKey='';scheduleGeometry();}};
  function scheduleGeometry(){if(state==='closed'||!layer||raf)return;raf=requestAnimationFrame(()=>{raf=null;geometry()})}
  function geometry(){
    if(state==='closed'||!layer)return;
    if(!activeStates.includes(state)||panel.classList.contains('pt-loading')){hideFocus();return;}
    const routeStep=state==='step'?index+2:index+1;C.prepare(state,routeStep,panel);
    // Aplicar el scroll del autor antes de calcular coordenadas y focos.
    const manual=E.prepare(state,routeStep,q('h2',panel)?.textContent,layer,panel);
    if(E.applyScroll(generation,ready)){scheduleGeometry();return;}
    const w=document.documentElement.clientWidth,h=innerHeight,originalRaw=generalMenuTargets(currentTargets()),originalTargets=G.normalize(originalRaw);
    const diagnostic=['energia','detector','decision'].includes(state);
    let raw=diagnostic&&(!ready||!originalRaw.length)?[]:C.rawTargets(originalRaw,originalTargets);
    if(diagnostic&&ready&&originalRaw.length&&!G.normalize(raw).length)raw=originalRaw;
    raw=generalMenuTargets(raw);
    let targets=G.normalize(raw);
    // Solo un desplazamiento inicial si el primer objetivo existe pero no es visible.
    const sk=state+':'+index+':'+generation;if(ready&&!E.scrollManual()&&scrollKey!==sk&&raw.length&&!'energia detector decision'.split(' ').includes(state)){scrollKey=sk;const first=raw.find(t=>t.role==='primary')||raw[0];if(!G.visible(first.node,first.box)&&first.node?.isConnected){first.node.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});scheduleGeometry();return;}}
    const explicit=targets.filter(t=>t.role==='protected');targets=targets.filter(t=>t.role!=='protected');const zones=[...G.protectedZones(currentDefinition,targets),...explicit];
    const nextObserved=new Set([...raw.map(t=>t.node),...zones.map(t=>t.node)].filter(n=>n?.isConnected));for(const n of observed)if(!nextObserved.has(n))resizeWatcher.unobserve(n);for(const n of nextObserved)if(!observed.has(n))resizeWatcher.observe(n);observed=nextObserved;
    const pw=panel.offsetWidth,ph=panel.offsetHeight;
    const key=JSON.stringify([w,h,state,index,ready,pw,ph,peek,debug,manual,E.arrowMode(),E.diagnostics(),targets.map(t=>[t.id,t.role,...Object.values(t.box).map(Math.round)]),zones.map(t=>Object.values(t.box).map(Math.round))]);
    if(key===lastGeometry)return;
    // Tras un render nuevo, esperar dos mediciones consecutivas del mismo objetivo.
    const signature=JSON.stringify([sk,targets.map(t=>[t.id,...Object.values(t.box).map(Math.round)])]);if(stableKey!==signature){stableKey=signature;stableFrames=0;scheduleGeometry();return;}if(stableFrames++<1){scheduleGeometry();return;}
    lastGeometry=key;
    const report=G.place({w,h,pw,ph,targets,zones,previous:previousPlacement?.state===state?previousPlacement:null,general:state==='step'});
    const override=E.choose(manual,{w,h,pw,ph,targets,zones},G);if(override){report.best=override;report.conflict=override.overlap>0;}
    const best=report.best;if(!best)return;
    const entering=animatedGeneration!==generation;if(entering){/* Consolidar la posición anterior antes de iniciar la transición CSS. */panel.getBoundingClientRect();animatedGeneration=generation;}
    panel.style.left=best.x+'px';panel.style.top=best.y+'px';panel.style.right='auto';panel.style.bottom='auto';previousPlacement={...best,state};
    // Si no hay espacio, no se elimina ningún foco. Lectura y observación alternables.
    if(report.conflict&&targets.length&&!fallbackButton){fallbackButton=button('Ver zona destacada','pt-peek-toggle',()=>setPeek(true));fallbackButton.title='Oculta temporalmente la explicación para observar todos los elementos';const actions=q('.pt-actions',panel);if(actions)actions.before(fallbackButton);else panel.append(fallbackButton);lastGeometry='';scheduleGeometry();}
    else if(fallbackButton)fallbackButton.hidden=!report.conflict;
    if(peek){const bw=peekButton.offsetWidth||150,bh=peekButton.offsetHeight||34;const bp=G.place({w,h,pw:bw,ph:bh,targets,zones,general:true}).best;if(bp){peekButton.style.left=bp.x+'px';peekButton.style.top=bp.y+'px';}}
    focusShapes(targets,entering);drawArrow(best,report.primary,pw,ph,report.conflict);
    lastReport={state,index,pw,ph,targets,zones,originalTargets,choices:report.choices,best,conflict:report.conflict,diagnostics:[...diagnostics]};debugDraw(lastReport);E.update(lastReport);C.update(lastReport);
  }

  // Recorrido de ficha. Nunca se invocan botones type=action ni formularios.
  function modalView(){const n=q('#modal-body [data-solar-modal-view]');if(!n||!n.getClientRects().length)return null;try{return JSON.parse(n.dataset.solarModalView)}catch(_){return null}}
  function modalKind(){return modalView()?.kind}
  function ownedFicha(){const v=modalView();if(!course||!v)return false;return v.kind==='client'&&String(v.key).split('|')[0]===course.cid}
  function ownedMap(){const v=modalView();return !!(course&&v?.kind==='map-location'&&v.parent?.kind==='client'&&String(v.parent.key).split('|')[0]===course.cid&&v.key===course.mapKey)}
  function openerId(n){try{const v=JSON.parse(n.id);return v.type==='open-modal'?v:null}catch(_){return null}}
  function fichaTab(label){return [...document.querySelectorAll('#modal-body .client-executive-tabs .nav-link')].find(n=>fold(n.textContent).replace(/\s*\(\d+\)$/,'')===fold(label))}
  function activeTab(n){return n?.classList.contains('active')||n?.getAttribute('aria-selected')==='true'}
  async function ensureFicha(token){
    if(ownedFicha())return true;
    if(ownedMap()){q('#close-modal')?.click();return !!await waitFor(ownedFicha,token)}
    if(modalView())return false;
    const btn=[...document.querySelectorAll('#client-list button.context-link:not(.address-link)')].find(n=>{const id=openerId(n);return id?.kind==='client'&&(!course.cid||String(id.key).split('|')[0]===course.cid)&&n.getClientRects().length});
    if(!btn)return false;const id=openerId(btn);course.cid=String(id.key).split('|')[0];btn.click();return !!await waitFor(ownedFicha,token);
  }
  async function closeOwned(token){
    if(ownedMap()){q('#close-modal')?.click();await waitFor(ownedFicha,token)}
    if(ownedFicha()){q('#close-modal-all')?.click();await waitFor(()=>!modalView(),token)}
    return !ownedFicha()&&!ownedMap();
  }
  function startFicha(){if(course||!open())return;course={cid:null,mapKey:null,busy:false,ending:false};showFicha(0)}
  async function finishFicha(omitted=false){
    if(!course)return;course.ending=true;course.omitted=omitted;
    if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    resetPanel('pt-step pt-loading','PRISMA SOLAR · FICHA','Cerrando recorrido…');focusPanel();
    try{await closeOwned(token)}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showFicha(i){
    if(!course||course.busy||course.ending)return;course.busy=true;const token=++generation;state='ficha';index=i;ready=false;
    const steps=window.PrismaFichaTour,step=steps[i],label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);focusPanel();let ok=false;
    try{
      if(step.action==='list'){
        await closeOwned(token);
        if(!modalView()&&navigate('Clientes'))ok=!!await waitFor(()=>navInput('Clientes')?.checked&&q('#client-list'),token);
      }else if(await ensureFicha(token)){
        if(step.action==='map'){
          // La dirección de la ficha pertenece al cliente de este recorrido.
          if(!activeTab(fichaTab('Cliente y propiedad'))){fichaTab('Cliente y propiedad')?.click();await waitFor(()=>ownedFicha()&&activeTab(fichaTab('Cliente y propiedad'))&&q('#modal-body .client-table-address .address-link'),token)}
          const btn=q('#modal-body .client-table-address .address-link'),id=btn&&openerId(btn);
          if(ownedFicha()&&id?.kind==='map-location'){course.mapKey=id.key;btn.click();ok=!!await waitFor(ownedMap,token)}
        }else if(step.action==='tab'){
          const tab=fichaTab(step.label);if(tab){if(!activeTab(tab))tab.click();const marker=new RegExp(step.marker,'i');ok=!!await waitFor(()=>ownedFicha()&&activeTab(fichaTab(step.label))&&marker.test(q('#modal-body .client-executive-content')?.textContent||''),token)}
        }else if(step.action==='explain'){ok=true}
      }
    }catch(_){ok=false}
    if(!course)return;course.busy=false;if(course.ending){finishFicha(course.omitted);return}if(token!==generation)return;
    ready=ok;resetPanel('pt-step pt-ficha',label,step.title,step.section);
    panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(!ok)panel.append(el('p','pt-note','Esta consulta no está disponible ahora. Puedes conocer su funcionamiento y continuar.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showFicha(i-1),i===0),button('Omitir','',()=>finishFicha(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showFicha(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight')}
    focusPanel();scheduleGeometry();
  }
  // Recomendaciones: lista cerrada de consultas, identidad de caso y retorno contextual.
  function decisionOpener(kind,scope,key=null){
    if(!['caso-integrado','evidencia-alerta','pauta-tecnica'].includes(kind))return null;
    const root=q(scope);if(!root)return null;
    return [...root.querySelectorAll('button')].find(n=>{const id=openerId(n);return id?.kind===kind&&(key===null||id.key===key)&&!n.disabled&&n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden'});
  }
  function decisionOwned(v=modalView()){
    if(course?.kind!=='decision'||!v||!course.key)return false;
    if(v.kind==='caso-integrado')return v.key===course.key;
    return ['evidencia-alerta','pauta-tecnica'].includes(v.kind)&&v.parent?.kind==='caso-integrado'&&v.parent.key===course.key&&v.key===course.childKey;
  }
  async function decisionBack(token,all=false){
    const v=modalView();if(!v)return true;if(!decisionOwned(v))return false;
    if(all){q('#close-modal-all')?.click();return !!await waitFor(()=>!modalView(),token)}
    if(v.kind==='caso-integrado')return true;
    q('#close-modal')?.click();return !!await waitFor(()=>decisionOwned()&&modalKind()==='caso-integrado',token);
  }
  async function decisionCase(token){
    if(course.ending||token!==generation)return false;
    if(modalView()){if(!await decisionBack(token)||course.ending)return false;return !!await waitFor(()=>decisionOwned()&&modalKind()==='caso-integrado'&&diagLoaded(q('#modal-body')),token);}
    if(!await jornadaPage('Recomendaciones','#rec-status',token)||course.ending)return false;
    if(!await diagWaitOutput(()=>q('#rec-content'),()=>!modalView(),token))return false;
    if(token!==generation||course.ending)return false;
    const btn=decisionOpener('caso-integrado','#rec-content',course.key);if(!btn)return false;
    course.key=openerId(btn).key;btn.click();return !!await waitFor(()=>decisionOwned()&&modalKind()==='caso-integrado'&&diagLoaded(q('#modal-body')),token);
  }
  function startDecision(){if(course||!open())return;course={kind:'decision',key:null,childKey:null,busy:false,ending:false};showDecision(0)}
  async function finishDecision(omitted=false){
    if(course?.kind!=='decision')return;course.ending=true;course.omitted=omitted;if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    resetPanel('pt-step pt-loading','PRISMA SOLAR · RECOMENDACIONES','Cerrando recorrido…');focusPanel();
    try{await decisionBack(token,true)}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showDecision(i){
    if(course?.kind!=='decision'||course.busy||course.ending)return;
    const steps=window.PrismaDecisionTour,step=steps[i];if(!step)return;
    course.busy=true;const token=++generation;state='decision';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);focusPanel();let ok=false,note='';
    try{
      if(step.view==='list'){
        if(await decisionBack(token,true)&&!course.ending&&await jornadaPage('Recomendaciones','#rec-status',token)){
          ok=await diagWaitOutput(()=>q('#rec-content'),()=>!modalView(),token);
          if(ok&&step.requires==='case-row'&&!course.key){const btn=decisionOpener('caso-integrado','#rec-content');if(btn)course.key=openerId(btn).key;}
          if(ok&&!decisionOpener('caso-integrado','#rec-content',course.key))note='El listado actual no contiene el caso de ejemplo. Cuando haya casos disponibles podrás consultar sus antecedentes.';
        }
      }else if(await decisionCase(token)){
        if(course.ending)return;
        if(step.view==='case'){ok=!!await waitFor(()=>decisionOwned()&&modalKind()==='caso-integrado'&&diagFind('#modal-body .solar-op-panel'),token);if(ok&&step.requires==='followup'&&!diagFind('#modal-body .solar-op-followup'))note='Este caso todavía no muestra un seguimiento energético. Su situación operativa indica cómo continuar.';}
        else{
          const kind=step.view==='evidence'?'evidencia-alerta':'pauta-tecnica';const btn=decisionOpener(kind,'#modal-body');
          if(btn&&decisionOwned()&&modalKind()==='caso-integrado'&&!course.ending){course.childKey=openerId(btn).key;btn.click();ok=!!await waitFor(()=>decisionOwned()&&modalKind()===kind&&diagLoaded(q('#modal-body'))&&diagFind(kind==='evidencia-alerta'?'#modal-body .solar-evidence-head':'#modal-body .pauta-executive'),token);}
        }
      }
    }catch(_){ok=false}finally{if(course?.kind==='decision')course.busy=false;if(course?.ending){finishDecision(course.omitted);}}
    if(token!==generation||course?.kind!=='decision'||course.ending)return;
    ready=ok;if(ok)diagScroll(step);resetPanel('pt-step pt-ficha',label,step.title,step.section);panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));if(!ok)panel.append(el('p','pt-note','Esta consulta no está disponible para el caso actual. Puedes conocer el procedimiento y continuar.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showDecision(i-1),i===0),button('Omitir','',()=>finishDecision(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showDecision(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight')}
    focusPanel();scheduleGeometry();
  }
  // Coordinación: solo se abren consultas. No se pulsa Usar, Guardar ni campos.
  function coordinarContact(){
    return [...document.querySelectorAll('#modal-body button')].find(n=>{const id=openerId(n);return id?.kind==='contact'&&!n.disabled&&n.getClientRects().length});
  }
  function coordinarOwned(v=modalView()){
    if(course?.kind!=='coordinar'||!v||!course.key)return false;
    if(v.kind==='caso-integrado')return v.key===course.key;
    return v.kind==='contact'&&v.key===course.childKey&&v.parent?.kind==='caso-integrado'&&v.parent.key===course.key;
  }
  function coordinarFloating(){const n=q('#propuesta-agenda-modal');return n&&!n.hidden&&n.getClientRects().length?n:null}
  async function coordinarBack(token,all=false){
    const v=modalView();if(!v)return true;if(!coordinarOwned(v))return false;
    if(all){q('#close-modal-all')?.click();return !!await waitFor(()=>!modalView(),token)}
    if(v.kind==='caso-integrado')return true;
    q('#close-modal')?.click();return !!await waitFor(()=>coordinarOwned()&&modalKind()==='caso-integrado',token);
  }
  async function coordinarCase(token){
    if(course.ending||token!==generation)return false;
    if(modalView())return coordinarBack(token);
    if(!await jornadaPage('Recomendaciones','#rec-status',token)||course.ending)return false;
    await waitFor(()=>{const n=q('#rec-content');return n?.childElementCount&&n.getAttribute('data-dash-is-loading')!=='true'},token);
    if(token!==generation||course.ending)return false;
    const btn=decisionOpener('caso-integrado','#rec-content',course.key);if(!btn)return false;
    course.key=openerId(btn).key;btn.click();return !!await waitFor(()=>coordinarOwned()&&modalKind()==='caso-integrado',token);
  }
  async function coordinarProposal(token){
    if(course.ending||token!==generation)return false;
    if(coordinarOwned()&&modalKind()==='contact')return !!q('#propuesta-preferencias-contexto, #propuesta-preferencias-vista');
    if(!await coordinarCase(token)||course.ending)return false;
    const n=coordinarContact();if(!n)return false;
    course.childKey=openerId(n).key;n.click();
    if(!await waitFor(()=>coordinarOwned()&&modalKind()==='contact',token))return false;
    return !!q('#propuesta-preferencias-vista');
  }
  function startCoordinar(){if(course||!open())return;course={kind:'coordinar',key:null,childKey:null,busy:false,ending:false};showCoordinar(0)}
  async function finishCoordinar(omitted=false){
    if(course?.kind!=='coordinar')return;course.ending=true;course.omitted=omitted;if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    resetPanel('pt-step pt-loading','PRISMA SOLAR · COORDINACIÓN','Cerrando recorrido…');focusPanel();
    try{await coordinarBack(token,true)}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showCoordinar(i){
    if(course?.kind!=='coordinar'||course.busy||course.ending)return;
    const steps=window.PrismaCoordinarTour,step=steps[i];if(!step)return;
    course.busy=true;const token=++generation;state='coordinar';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);focusPanel();let ok=false,note='';
    try{
      if(step.view==='list'){
        if(await coordinarBack(token,true)&&!course.ending&&await jornadaPage('Recomendaciones','#rec-status',token)){
          ok=!!await waitFor(()=>{const n=q('#rec-content');return n?.childElementCount&&n.getAttribute('data-dash-is-loading')!=='true'},token);
          if(ok&&!decisionOpener('caso-integrado','#rec-content'))note='No hay casos en el filtro actual. El recorrido continuará con explicaciones.';
        }
      }else if(step.view==='case'){
        ok=await coordinarCase(token);
        if(ok&&!coordinarContact())note='Este caso no ofrece una nueva coordinación. Puede tener una gestión vigente, estar en seguimiento o ser histórico.';
      }else if(await coordinarProposal(token)){
        if(!course.ending){
          if(step.view==='floating'){
            if(!coordinarFloating())q('#propuesta-consultar-agenda')?.click();
            ok=!!await waitFor(()=>coordinarFloating()&&q('#propuesta-agenda-contenido')?.childElementCount,token);
          }else{
            if(coordinarFloating()){q('#propuesta-agenda-cerrar')?.click();await waitFor(()=>!coordinarFloating(),token)}
            ok=!!q('#propuesta-preferencias-vista')&&!coordinarFloating();
          }
        }
      }else{note='No hay una propuesta de visita disponible para este caso. Puede requerir verificación remota o tener una gestión vigente. Continúa con la explicación sin crear otra solicitud.';}
    }catch(_){ok=false}finally{if(course?.kind==='coordinar')course.busy=false;if(course?.ending){finishCoordinar(course.omitted);}}
    if(token!==generation||course?.kind!=='coordinar'||course.ending)return;
    ready=ok;resetPanel('pt-step pt-ficha',label,step.title,step.section);panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));else if(!ok)panel.append(el('p','pt-note','La consulta no está disponible o no terminó de cargar. Puedes continuar con la explicación.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showCoordinar(i-1),i===0),button('Omitir','',()=>finishCoordinar(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showCoordinar(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight')}
    if(ok&&step.scroll){const n=q(step.scroll);if(n)n.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'});}
    focusPanel();scheduleGeometry();
  }

  // Respuestas: navegación de lectura. Las únicas aperturas permitidas son
  // Gestionar contacto y Ver gestión. No se cambian canales ni campos; no se guarda.
  function respuestaTab(){
    const base=q('#agenda-tabs');if(!base)return null;
    const parent=base.closest('.tab-parent')||base;
    const tabs=[...new Set([...base.querySelectorAll('.tab'),...parent.querySelectorAll('.tab-container > .tab')])];
    return tabs.find(n=>fold(n.textContent)==='solicitudes'&&n.getClientRects().length);
  }
  function respuestaTabActive(n){return !!n&&(n.classList.contains('tab--selected')||n.getAttribute('aria-selected')==='true');}
  function respuestaList(){const n=q('.solicitudes-listado');return n&&n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden'?n:null;}
  function respuestaOpener(kind,key=null){
    if(!['respuesta-jornada','resultado-solicitud'].includes(kind))return null;
    const list=respuestaList();if(!list)return null;
    return [...list.querySelectorAll('button')].find(n=>{const id=openerId(n);return id?.kind===kind&&/^\d+$/.test(String(id.key))&&(key==null||String(id.key)===String(key))&&!n.disabled&&n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden'});
  }
  function respuestaOwned(v=modalView()){
    if(course?.kind!=='respuesta'||!v||v.parent)return false;
    return (v.kind==='respuesta-jornada'&&course.key!==null&&String(v.key)===course.key)||(v.kind==='resultado-solicitud'&&course.historyKey!==null&&String(v.key)===course.historyKey);
  }
  async function respuestaClose(token){
    if(!modalView())return true;if(!respuestaOwned())return false;
    q('#close-modal-all')?.click();return !!await waitFor(()=>!modalView(),token);
  }
  async function respuestaListPage(token){
    if(course?.ending||token!==generation)return false;
    if(!await respuestaClose(token)||course?.ending)return false;
    if(!await jornadaPage('Agenda','#agenda-tabs',token)||course?.ending)return false;
    const tab=await waitFor(respuestaTab,token);if(!tab||course?.ending)return false;
    if(!respuestaTabActive(tab))tab.click();
    return !!await waitFor(()=>respuestaTabActive(respuestaTab())&&respuestaList(),token);
  }
  async function respuestaModal(kind,token){
    const keyName=kind==='respuesta-jornada'?'key':'historyKey';
    if(course?.ending||token!==generation)return false;
    if(respuestaOwned()&&modalKind()===kind)return true;
    if(!await respuestaListPage(token)||course?.ending)return false;
    const n=respuestaOpener(kind,course[keyName]);if(!n)return false;
    course[keyName]=String(openerId(n).key);n.click();
    return !!await waitFor(()=>respuestaOwned()&&modalKind()===kind,token);
  }
  function startRespuesta(){if(course||!open())return;course={kind:'respuesta',key:null,historyKey:null,busy:false,ending:false};showRespuesta(0)}
  async function finishRespuesta(omitted=false){
    if(course?.kind!=='respuesta')return;course.ending=true;course.omitted=omitted;if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    resetPanel('pt-step pt-loading','PRISMA SOLAR · CONTACTO','Cerrando recorrido…');focusPanel();
    try{await respuestaClose(token)}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showRespuesta(i){
    if(course?.kind!=='respuesta'||course.busy||course.ending)return;
    const steps=window.PrismaRespuestaTour,step=steps[i];if(!step)return;
    course.busy=true;const token=++generation;state='respuesta';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);focusPanel();let ok=false,note='';
    try{
      if(step.view==='list'){
        ok=await respuestaListPage(token);
        if(ok&&!respuestaOpener('respuesta-jornada',course.key))note='No hay solicitudes pendientes disponibles. Puedes continuar para conocer el procedimiento.';
      }else if(step.view==='history'){
        ok=await respuestaModal('resultado-solicitud',token);
        if(!ok)note='No hay una gestión cerrada disponible en el listado actual. La explicación sigue siendo válida.';
      }else{
        ok=await respuestaModal('respuesta-jornada',token);
        if(ok&&!q('#modal-body .solar-contact-form'))ok=false;
        if(!ok)note='No hay una solicitud pendiente disponible para abrir Gestionar contacto. Continúa con la explicación, sin crear una solicitud.';
        if(ok&&step.manual){
          // Details nativo: desplegar solo la sección de lectura/formulario; sin clicks de acción.
          const d=q('#modal-body details.solar-contact-manual');if(d)d.open=true;
        }
        if(ok&&step.view==='contact'&&!step.manual){const d=q('#modal-body details.solar-contact-manual');if(d)d.open=false;}
      }
    }catch(_){ok=false}finally{if(course?.kind==='respuesta')course.busy=false;if(course?.ending)finishRespuesta(course.omitted)}
    if(token!==generation||course?.kind!=='respuesta'||course.ending)return;
    ready=ok;resetPanel('pt-step pt-ficha',label,step.title,step.section);panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));else if(!ok)panel.append(el('p','pt-note','La consulta no terminó de cargar. Puedes continuar con la explicación.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showRespuesta(i-1),i===0),button('Omitir','',()=>finishRespuesta(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showRespuesta(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight')}
    if(ok&&step.scroll){const n=q(step.scroll);if(n)n.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'});}
    focusPanel();scheduleGeometry();
  }
  // Intervención: solo accesos de consulta verificados, con identidad estable de visita.
  function intervencionVisible(n){return n&&!n.disabled&&n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden';}
  function intervencionOpener(kind){
    if(!['maintenance','pauta-tecnica'].includes(kind)||!intervencionOwned()||modalKind()!=='visita-detalle')return null;
    const vid=String(course.key).split('|')[0];
    return [...document.querySelectorAll('#modal-body button')].find(n=>{const id=openerId(n),parts=String(id?.key||'').split('|');return id?.kind===kind&&parts.at(-1)===vid&&(kind!=='pauta-tecnica'||parts[1]==='visita')&&intervencionVisible(n)});
  }
  function intervencionOwned(v=modalView()){
    if(course?.kind!=='intervencion'||!v)return false;
    if(v.kind==='home-resultados')return v.key==='pendientes'&&!v.parent&&course.source==='home';
    if(v.kind==='visita-detalle')return course.key!=null&&v.key===course.key&&(course.source==='home'?v.parent?.kind==='home-resultados'&&v.parent.key==='pendientes'&&!v.parent.parent:!v.parent);
    return ['pauta-tecnica','maintenance'].includes(v.kind)&&v.key===course.childKey&&!!v.parent&&intervencionOwned(v.parent);
  }
  async function intervencionClose(token){
    if(!modalView())return true;if(!intervencionOwned())return false;
    q('#close-modal-all')?.click();return !!await waitFor(()=>!modalView(),token);
  }
  async function intervencionHome(token){
    if(course.ending||token!==generation||!await intervencionClose(token)||course.ending)return false;
    return jornadaPage('Inicio','.home-page',token);
  }
  function intervencionFindVisit(){
    const root=course?.source==='home'?q('#modal-body .home-results-scroll'):q('#calendar-content');if(!root)return null;
    const nodes=[...root.querySelectorAll('button')].filter(n=>{const id=openerId(n);return id?.kind==='visita-detalle'&&intervencionVisible(n)&&!n.classList.contains('cancelled')&&!n.closest('.agenda-visit-cancelled')&&(course.key==null||id.key===course.key)});
    return nodes.find(n=>n.classList.contains('agenda-event-pending')||n.closest('.agenda-visit-card')?.querySelector('[data-visit-state="Pendiente de registrar resultado"]'))||nodes[0];
  }
  async function intervencionList(token){
    if(course.ending||token!==generation)return false;
    if(intervencionOwned()&&modalKind()==='home-resultados')return true;
    if(!await intervencionHome(token)||course.ending)return false;
    const link=q('.home-result-link'),id=link&&openerId(link);
    if(course.source!=='calendar'&&id?.kind==='home-resultados'&&id.key==='pendientes'&&intervencionVisible(link)){
      course.source='home';link.click();if(await waitFor(()=>intervencionOwned()&&modalKind()==='home-resultados',token)&&!course.ending){if(intervencionFindVisit()||course.key)return true;if(!await intervencionClose(token))return false;}else return false;
    }
    if(course.source==='home'&&course.key)return false;
    course.source='calendar';if(course.ending||!await jornadaPage('Agenda','#agenda-tabs',token)||course.ending)return false;
    const base=q('#agenda-tabs'),parent=base.closest('.tab-parent')||base;
    const tab=[...new Set([...base.querySelectorAll('.tab'),...parent.querySelectorAll('.tab-container > .tab')])].find(n=>fold(n.textContent)==='calendario'&&intervencionVisible(n));
    if(!tab)return false;if(!respuestaTabActive(tab))tab.click();
    return !!await waitFor(()=>respuestaTabActive(tab)&&q('#calendar-content')?.childElementCount,token);
  }
  async function intervencionVisit(token){
    if(course.ending||token!==generation)return false;
    if(intervencionOwned()&&modalKind()==='visita-detalle')return !!q('#modal-body .visit-executive');
    if(intervencionOwned()&&['maintenance','pauta-tecnica'].includes(modalKind())){
      q('#close-modal')?.click();return !!await waitFor(()=>intervencionOwned()&&modalKind()==='visita-detalle'&&q('#modal-body .visit-executive'),token);
    }
    if(!await intervencionList(token)||course.ending)return false;
    const n=intervencionFindVisit();if(!n)return false;course.key=openerId(n).key;n.click();
    return !!await waitFor(()=>intervencionOwned()&&modalKind()==='visita-detalle'&&q('#modal-body .visit-executive'),token);
  }
  async function intervencionChild(kind,token){
    if(course.ending||token!==generation)return false;
    const marker=kind==='maintenance'?'.solar-activities':'.pauta-executive';
    if(intervencionOwned()&&modalKind()===kind)return !!q('#modal-body '+marker);
    if(!await intervencionVisit(token)||course.ending)return false;
    const n=intervencionOpener(kind);if(!n)return false;course.childKey=openerId(n).key;n.click();
    return !!await waitFor(()=>intervencionOwned()&&modalKind()===kind&&q('#modal-body '+marker),token);
  }
  function startIntervencion(){if(course||!open())return;course={kind:'intervencion',source:null,key:null,childKey:null,busy:false,ending:false};showIntervencion(0)}
  async function finishIntervencion(omitted=false){
    if(course?.kind!=='intervencion')return;course.ending=true;course.omitted=omitted;if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    resetPanel('pt-step pt-loading','PRISMA SOLAR · INTERVENCIÓN','Cerrando recorrido…');focusPanel();
    try{await intervencionClose(token)}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showIntervencion(i){
    if(course?.kind!=='intervencion'||course.busy||course.ending)return;
    const steps=window.PrismaIntervencionTour,step=steps[i];if(!step)return;
    course.busy=true;const token=++generation;state='intervencion';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);focusPanel();let ok=false,note='';
    try{
      if(step.view==='home'){ok=await intervencionHome(token);if(ok&&!q('.home-result-link'))note='No hay resultados pendientes de registrar en Inicio.';}
      else if(step.view==='list'){ok=await intervencionList(token);if(ok&&!intervencionFindVisit())note='No hay una visita disponible en el listado o calendario actual. Puedes continuar con las explicaciones.';else if(ok&&course.source==='calendar')note='Mostramos una visita del calendario porque no hay resultados pendientes disponibles.';}
      else if(step.view==='visit'){ok=await intervencionVisit(token);if(ok&&i===4&&!intervencionOpener('maintenance'))note='Esta visita no permite registrar una intervención en este momento.';}
      else if(step.view==='pauta'){ok=await intervencionChild('pauta-tecnica',token);if(!ok)note='La pauta no está disponible para esta consulta. No se descargará ningún archivo.';}
      else if(step.view==='form'){
        ok=await intervencionChild('maintenance',token);
        if(!ok)note='No hay un registro disponible para esta visita. Se explica el formulario sin abrirlo ni crear una intervención.';
        // Details nativo: mostrar únicamente los apartados opcionales de lectura; no elegir valores.
        if(ok){const details=[...document.querySelectorAll('#modal-body details.interv-extra')];details.forEach((d,j)=>d.open=!!step.extras&&j<2);}
      }
    }catch(_){ok=false}finally{if(course?.kind==='intervencion')course.busy=false;if(course?.ending)finishIntervencion(course.omitted)}
    if(token!==generation||course?.kind!=='intervencion'||course.ending)return;
    ready=ok;resetPanel('pt-step pt-ficha',label,step.title,step.view==='list'&&course.source==='calendar'?'Agenda · Calendario':step.section);panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));else if(!ok)panel.append(el('p','pt-note','No se pudo mostrar la consulta. Puedes continuar con la explicación.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showIntervencion(i-1),i===0),button('Omitir','',()=>finishIntervencion(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showIntervencion(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight')}
    if(ok&&step.scroll){const n=q(step.scroll);if(n)n.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'});}
    focusPanel();scheduleGeometry();
  }
  // Disponibilidad: únicamente aperturas de lectura, con identidad comprobada.
  function availabilityVisible(n){return !!n&&!n.disabled&&n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden';}
  function availabilityTab(){
    const base=q('#agenda-tabs');if(!base)return null;const parent=base.closest('.tab-parent')||base;
    return [...new Set([...base.querySelectorAll('.tab'),...parent.querySelectorAll('.tab-container > .tab')])].find(n=>fold(n.textContent)==='disponibilidad'&&availabilityVisible(n));
  }
  function availabilityHeading(title){return [...document.querySelectorAll('.prisma-availability .prisma-av-head')].find(n=>fold(n.textContent)===fold(title)&&availabilityVisible(n));}
  function availabilityOpener(kind){
    if(!['config-jornada','bloquear-jornada'].includes(kind))return null;
    return [...document.querySelectorAll('.prisma-availability button')].find(n=>{const id=openerId(n);return id?.kind===kind&&id.key==='new'&&availabilityVisible(n)});
  }
  function availabilityOwned(v=modalView()){return course?.kind==='disponibilidad'&&!!v&&!v.parent&&['config-jornada','bloquear-jornada'].includes(v.kind)&&v.kind===course.modal&&v.key==='new';}
  async function availabilityClose(token){
    if(!modalView())return true;if(!availabilityOwned())return false;
    const n=q('#close-modal-all');if(!n)return false;n.click();return !!await waitFor(()=>!modalView(),token);
  }
  async function availabilityPage(token){
    if(course.ending||token!==generation||!await availabilityClose(token)||course.ending)return false;
    if(!await jornadaPage('Agenda','#agenda-tabs',token)||course.ending)return false;
    const tab=await waitFor(availabilityTab,token);if(!tab||course.ending)return false;
    if(!respuestaTabActive(tab))tab.click();
    return !!await waitFor(()=>respuestaTabActive(availabilityTab())&&availabilityVisible(q('.prisma-availability')),token);
  }
  async function availabilityModal(kind,token){
    if(course.ending||token!==generation)return false;
    if(availabilityOwned()&&modalKind()===kind)return !!q('#modal-body .prisma-av-form');
    if(!await availabilityPage(token)||course.ending)return false;
    const n=availabilityOpener(kind);if(!n)return false;course.modal=kind;n.click();
    return !!await waitFor(()=>availabilityOwned()&&modalKind()===kind&&q('#modal-body .prisma-av-form'),token);
  }
  function startDisponibilidad(){if(course||!open())return;course={kind:'disponibilidad',modal:null,busy:false,ending:false};showDisponibilidad(0)}
  async function finishDisponibilidad(omitted=false){
    if(course?.kind!=='disponibilidad')return;course.ending=true;course.omitted=omitted;if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    resetPanel('pt-step pt-loading','PRISMA SOLAR · DISPONIBILIDAD','Cerrando recorrido…');focusPanel();
    try{await availabilityClose(token)}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showDisponibilidad(i){
    if(course?.kind!=='disponibilidad'||course.busy||course.ending)return;
    const steps=window.PrismaDisponibilidadTour,step=steps?.[i];if(!step)return;
    course.busy=true;const token=++generation;state='disponibilidad';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);focusPanel();let ok=false,note='';
    try{
      ok=step.view==='page'?await availabilityPage(token):await availabilityModal(step.view,token);
      if(ok&&step.view==='config-jornada'&&i===3&&q('#config-jornada-horarios')?.hidden)note='La jornada mostrada está deshabilitada. Los campos de horario y máximo aparecen cuando se habilita; el recorrido no cambia su estado.';
    }catch(_){ok=false}finally{if(course?.kind==='disponibilidad')course.busy=false;if(course?.ending)finishDisponibilidad(course.omitted)}
    if(token!==generation||course?.kind!=='disponibilidad'||course.ending)return;
    ready=ok;resetPanel('pt-step pt-ficha',label,step.title,step.section);panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));else if(!ok)panel.append(el('p','pt-note','No se pudo abrir esta consulta. Puedes continuar con la explicación. No se guardarán cambios.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showDisponibilidad(i-1),i===0),button('Omitir','',()=>finishDisponibilidad(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showDisponibilidad(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight')}
    if(ok){const n=step.scrollCard?availabilityHeading(step.scrollCard):step.scroll&&q(step.scroll);if(n&&availabilityVisible(n))n.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'});}
    focusPanel();scheduleGeometry();
  }

  // Alta: únicamente navegación y apertura de formularios nuevos, sin acciones de escritura.
  function registroVisible(n){return !!n&&!n.disabled&&n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden';}
  function registroOpener(kind){
    if(!['registrar-instalacion','add'].includes(kind))return null;
    const root=kind==='add'?q('#modal-body .solar-choice-grid'):q('.prisma-client-filters');if(!root)return null;
    return [...root.querySelectorAll('button')].find(n=>{const id=openerId(n);return id?.kind===kind&&id.key==='new'&&registroVisible(n)});
  }
  function registroTab(label){return [...document.querySelectorAll('#alta-tabs .nav-link')].find(n=>fold(n.textContent)===fold(label)&&registroVisible(n));}
  function registroField(name){const n=document.getElementById(JSON.stringify({name,type:name==='install-date'?'date-field':'field'}));return n?.closest('.mb-2')||n;}
  function registroChoice(v){return !!v&&v.kind==='registrar-instalacion'&&v.key==='new'&&!v.parent;}
  function registroOwned(v=modalView()){return course?.kind==='registro'&&(registroChoice(v)||!!v&&v.kind==='add'&&v.key==='new'&&registroChoice(v.parent));}
  async function registroClose(token){if(!modalView())return true;if(!registroOwned())return false;const n=q('#close-modal-all');if(!n)return false;n.click();return !!await waitFor(()=>!modalView(),token);}
  async function registroPage(token){if(course.ending||token!==generation||!await registroClose(token)||course.ending)return false;return await jornadaPage('Clientes','#client-list',token);}
  async function registroSelect(token){
    if(course.ending||token!==generation)return false;
    if(registroOwned()&&registroChoice(modalView()))return !!q('#modal-body .solar-choice-grid');
    if(registroOwned()&&modalKind()==='add'){const back=q('#close-modal');if(!back)return false;back.click();return !!await waitFor(()=>registroOwned()&&registroChoice(modalView())&&q('#modal-body .solar-choice-grid'),token);}
    if(!await registroPage(token)||course.ending)return false;
    const n=registroOpener('registrar-instalacion');if(!n)return false;n.click();return !!await waitFor(()=>registroOwned()&&registroChoice(modalView())&&q('#modal-body .solar-choice-grid'),token);
  }
  async function registroForm(step,token){
    if(course.ending||token!==generation)return false;
    if(!(registroOwned()&&modalKind()==='add')){
      if(!await registroSelect(token)||course.ending)return false;
      const n=registroOpener('add');if(!n)return false;n.click();
      if(!await waitFor(()=>registroOwned()&&modalKind()==='add'&&q('#alta-tabs'),token)||course.ending)return false;
    }
    const tab=await waitFor(()=>registroTab(step.label),token);if(!tab||course.ending)return false;
    if(!activeTab(tab))tab.click();
    return !!await waitFor(()=>registroOwned()&&modalKind()==='add'&&activeTab(registroTab(step.label))&&registroVisible(q('#alta-paso-'+step.view)),token);
  }
  function startRegistro(){if(course||!open())return;course={kind:'registro',busy:false,ending:false};showRegistro(0)}
  async function finishRegistro(omitted=false){
    if(course?.kind!=='registro')return;course.ending=true;course.omitted=omitted;if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    resetPanel('pt-step pt-loading','PRISMA SOLAR · REGISTRO','Cerrando recorrido…');focusPanel();
    try{await registroClose(token)}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showRegistro(i){
    if(course?.kind!=='registro'||course.busy||course.ending)return;
    const steps=window.PrismaRegistroTour,step=steps?.[i];if(!step)return;
    course.busy=true;const token=++generation;state='registro';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);focusPanel();let ok=false;
    try{ok=step.view==='page'?await registroPage(token):step.view==='choice'?await registroSelect(token):await registroForm(step,token);}
    catch(_){ok=false}finally{if(course?.kind==='registro')course.busy=false;if(course?.ending)finishRegistro(course.omitted)}
    if(token!==generation||course?.kind!=='registro'||course.ending)return;
    ready=ok;resetPanel('pt-step pt-ficha',label,step.title,step.section);panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(!ok)panel.append(el('p','pt-note','No se pudo abrir esta consulta. Puedes continuar con la explicación. No se guardará ningún registro.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showRegistro(i-1),i===0),button('Omitir','',()=>finishRegistro(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showRegistro(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight')}
    if(ok){const n=step.scrollField?registroField(step.scrollField):step.scroll&&q(step.scroll);if(n&&registroVisible(n))n.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'});}
    focusPanel();scheduleGeometry();
  }

  // Mapa: solo navegación de página y apertura/cierre del gráfico alternativo.
  // El canvas de MapLibre no expone marcadores como nodos DOM; no se simulan clics en coordenadas.
  function mapaToggle(){const n=q('#map-coordinate-toggle');return n&&!n.disabled&&n.getClientRects().length?n:null;}
  function mapaExpanded(){return mapaToggle()?.getAttribute('aria-expanded')==='true';}
  async function mapaSetExpanded(wanted,token){
    if(token!==generation||!navInput('Mapa')?.checked)return false;
    const n=mapaToggle();if(!n)return false;
    if(mapaExpanded()!==wanted){n.click();return !!await waitFor(()=>mapaExpanded()===wanted,token,3000);}
    return true;
  }
  function mapaFrameStatus(){
    const f=q('#map-content .solar-map-frame iframe');if(!f)return 'empty';
    try{const doc=f.contentDocument,st=doc?.querySelector('#status');if(!st)return 'loading';if(!st.hidden)return /cartograf[ií]a no disponible/i.test(st.textContent)?'offline':'loading';return 'ready';}catch(_){return 'unknown';}
  }
  function startMapa(){if(course||!open())return;course={kind:'mapa',initial:null,busy:false,ending:false};showMapa(0)}
  async function finishMapa(omitted=false){
    if(course?.kind!=='mapa')return;course.ending=true;course.omitted=omitted;if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    try{if(course.initial!==null&&navInput('Mapa')?.checked)await mapaSetExpanded(course.initial,token);}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showMapa(i){
    if(course?.kind!=='mapa'||course.busy||course.ending)return;
    const steps=window.PrismaMapaTour,step=steps?.[i];if(!step)return;
    course.busy=true;const token=++generation;state='mapa';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);panel.append(button('Omitir','',()=>finishMapa(true)));focusPanel();
    let ok=false,note='';
    try{
      ok=await jornadaPage('Mapa','#map-coordinate-toggle',token);
      if(ok&&!course.ending&&token===generation){
        if(course.initial===null)course.initial=mapaExpanded();
        if(step.view==='coordinates'){
          ok=await mapaSetExpanded(true,token);
          if(ok&&!course.ending)ok=!!await waitFor(()=>{const n=q('#map-coordinate-graph');return n?.getClientRects().length&&n.childElementCount&&n.getAttribute('data-dash-is-loading')!=='true';},token,4500);
          if(ok&&!q('#map-coordinate-graph .js-plotly-plot'))note='No hay puntos disponibles para los filtros actuales. Puedes consultar sus coordenadas cuando existan registros.';
        }else{
          if(mapaExpanded()!==course.initial)await mapaSetExpanded(course.initial,token);
          if(['markers','controls'].includes(step.view)&&!course.ending){
            await waitFor(()=>{const n=q('#map-content');return n?.childElementCount&&n.getAttribute('data-dash-is-loading')!=='true';},token,2500);
            if(mapaFrameStatus()==='empty')note='No hay coordenadas para los filtros actuales. La explicación sigue disponible.';
            else if(mapaFrameStatus()==='offline')note='La cartografía no está disponible. Puedes utilizar el listado o la vista de coordenadas.';
            else if(mapaFrameStatus()!=='ready')note='Si la cartografía aún está cargando, sus controles aparecerán cuando esté disponible.';
          }
          if(step.view==='list'&&!q('#map-table-list tbody tr'))note='No hay instalaciones en el listado actual o todavía está cargando.';
        }
      }
    }catch(_){ok=false}finally{if(course?.kind==='mapa')course.busy=false;if(course?.ending)finishMapa(course.omitted)}
    if(token!==generation||course?.kind!=='mapa'||course.ending)return;
    ready=ok;resetPanel('pt-step pt-ficha',label,step.title,step.section);panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));if(!ok)panel.append(el('p','pt-note','La consulta no terminó de cargar. Puedes continuar con la explicación.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showMapa(i-1),i===0),button('Omitir','',()=>finishMapa(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showMapa(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight');}
    if(ok&&step.scroll){const n=q(step.scroll);if(n)n.scrollIntoView({block:'start',inline:'nearest',behavior:'instant'});}
    focusPanel();scheduleGeometry();
  }

  // Bandeja: el botón de la campana únicamente alterna el atributo hidden.
  // No se cambian filtros: su callback sincroniza y escribe estados de la bandeja.
  function avisosOpen(){const n=q('#notif-panel');return !!n&&!n.hidden;}
  async function avisosSetOpen(wanted,token){
    if(token!==generation)return false;
    const n=q('#notif-panel'),b=q('#notif-burbuja');if(!n||!b||b.disabled)return false;
    if(avisosOpen()!==wanted){b.click();return !!await waitFor(()=>avisosOpen()===wanted,token,1800);}
    return true;
  }
  function avisosAnchor(){
    if(course?.kind!=='avisos')return;
    /* Posicionamiento centralizado. */
  }
  function startAvisos(){
    if(course||!open())return;
    const b=q('#notif-burbuja'),n=q('#notif-panel');
    const r=n&&!n.hidden?n.getBoundingClientRect():b?.getBoundingClientRect();
    course={kind:'avisos',initial:n?avisosOpen():null,left:!r||(r.left+r.right)/2>innerWidth/2,busy:false,ending:false};showAvisos(0);
  }
  async function finishAvisos(omitted=false){
    if(course?.kind!=='avisos')return;course.ending=true;course.omitted=omitted;if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    try{if(course.initial!==null)await avisosSetOpen(course.initial,token);}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showAvisos(i){
    if(course?.kind!=='avisos'||course.busy||course.ending)return;
    const steps=window.PrismaAvisosTour,step=steps?.[i];if(!step)return;
    course.busy=true;const token=++generation;state='avisos';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);avisosAnchor();panel.append(button('Omitir','',()=>finishAvisos(true)));focusPanel();
    let ok=false,note='';
    try{
      const available=await waitFor(()=>q('#notif-panel')&&q('#notif-burbuja'),token,1800);
      if(available&&!course.ending){
        if(course.initial===null)course.initial=avisosOpen();
        ok=await avisosSetOpen(step.view!=='bell',token);
        if(ok&&step.view!=='bell'&&!course.ending){
          if(['origin','access','organize'].includes(step.view)){
            await waitFor(()=>q('#notif-lista')?.childElementCount,token,1800);
            if(!q('#notif-lista .notif-fila'))note='No hay avisos en el filtro actual o todavía están cargando. Puedes continuar con la explicación.';
            else if(step.view==='access'&&!q('#notif-lista .notif-ir'))note='Los avisos de esta vista no ofrecen un acceso directo en este momento.';
          }
        }
      }
    }catch(_){ok=false}finally{if(course?.kind==='avisos')course.busy=false;if(course?.ending)finishAvisos(course.omitted)}
    if(token!==generation||course?.kind!=='avisos'||course.ending)return;
    ready=ok;resetPanel('pt-step pt-ficha',label,step.title,step.section);avisosAnchor();panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));if(!ok)panel.append(el('p','pt-note','La bandeja no está disponible. Puedes continuar con la explicación.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showAvisos(i-1),i===0),button('Omitir','',()=>finishAvisos(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showAvisos(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight');}
    focusPanel();scheduleGeometry();
  }


  // Mi trabajo: apertura de panel, consulta de una ficha reciente y cierre propio.
  // Nunca se ejecuta una gestión pendiente ni se limpia el historial.
  function trabajoOpen(){const n=q('#mi-trabajo-panel');return !!n&&!n.hidden;}
  function trabajoHeading(title){return [...document.querySelectorAll('#mi-trabajo-contenido .mi-trabajo-seccion h5')].find(n=>fold(n.textContent)===fold(title));}
  function trabajoRecent(){
    return [...document.querySelectorAll('#mi-trabajo-contenido button.mi-trabajo-reciente')].find(n=>{
      const id=openerId(n),parts=String(id?.key||'').split('|');
      return id?.kind==='client'&&parts.length===3&&parts[0]&&parts[1]==='mi-trabajo'&&['propiedad','tecnica','monitoreo','mantenciones','contactos','bitacora','alertas','visitas'].includes(parts[2])&&(!course.cid||course.cid===parts[0])&&n.getClientRects().length&&!n.disabled;
    });
  }
  function trabajoOwned(v=modalView()){return course?.kind==='trabajo'&&!!course.cid&&v?.kind==='client'&&v.key===course.cid&&!v.parent;}
  async function trabajoCloseFicha(token){
    if(!modalView())return true;if(!trabajoOwned())return false;
    const b=q('#close-modal-all');if(!b)return false;b.click();return !!await waitFor(()=>!modalView(),token);
  }
  async function trabajoSetOpen(wanted,token){
    if(token!==generation)return false;
    const n=q('#mi-trabajo-panel'),b=q(wanted?'#mi-trabajo-toggle':'#mi-trabajo-cerrar');if(!n||!b||b.disabled)return false;
    if(trabajoOpen()!==wanted){b.click();if(!await waitFor(()=>trabajoOpen()===wanted,token,3500))return false;}
    if(wanted)await waitFor(()=>q('#mi-trabajo-contenido')?.childElementCount,token,2500);
    return trabajoOpen()===wanted;
  }
  function trabajoScroll(title){
    const body=q('#mi-trabajo-contenido'),h=trabajoHeading(title);if(!body||!h)return;
    const a=body.getBoundingClientRect(),b=h.getBoundingClientRect();body.scrollTop+=b.top-a.top-12;
  }
  function trabajoAnchor(){}
  function startTrabajo(){
    if(course||!open()||modalView())return;
    const n=q('#mi-trabajo-contenido');course={kind:'trabajo',initial:trabajoOpen(),scroll:n?.scrollTop||0,cid:null,busy:false,ending:false};showTrabajo(0);
  }
  async function finishTrabajo(omitted=false){
    if(course?.kind!=='trabajo')return;course.ending=true;course.omitted=omitted;if(course.busy)return;
    course.busy=true;ready=false;const token=++generation;
    try{if(await trabajoCloseFicha(token)){await trabajoSetOpen(course.initial,token);const n=q('#mi-trabajo-contenido');if(n)n.scrollTop=course.scroll;}}finally{const hintNeeded=course?.omitted;course=null;close(hintNeeded)}
  }
  async function showTrabajo(i){
    if(course?.kind!=='trabajo'||course.busy||course.ending)return;
    const steps=window.PrismaTrabajoTour,step=steps?.[i];if(!step)return;
    course.busy=true;const token=++generation;state='trabajo';index=i;ready=false;
    const label='PRISMA SOLAR / '+String(i+1).padStart(2,'0')+' DE '+String(steps.length).padStart(2,'0');
    resetPanel('pt-step pt-loading',label,'Preparando la consulta…',step.section);trabajoAnchor();panel.append(button('Omitir','',()=>finishTrabajo(true)));focusPanel();
    let ok=false,note='';
    try{
      if(step.view==='restore'&&trabajoOwned())ok=true;
      else if(await trabajoCloseFicha(token)&&!course.ending){
        ok=await trabajoSetOpen(step.view!=='access',token);
        if(ok&&!course.ending){
          if(step.view==='restore'){
            const b=trabajoRecent();if(b){const id=openerId(b);course.cid=String(id.key).split('|')[0];b.click();ok=!!await waitFor(trabajoOwned,token);if(ok)await waitFor(()=>q('#modal-body .client-executive-tabs .nav-link.active'),token,2000);}
            else{ok=false;note='No hay una ficha reciente disponible para recuperar. Puedes continuar con la explicación.';}
          }else if(step.view==='continue'){
            if(trabajoHeading('Continuar trabajando'))trabajoScroll('Continuar trabajando');else note='No hay una actividad reciente pendiente para continuar en este momento.';
          }else if(step.view==='recent'||step.view==='clear'){
            trabajoScroll('Vistos recientemente');if(!q('#mi-trabajo-panel .mi-trabajo-reciente'))note='Todavía no hay consultas recientes en esta sesión.';
          }else if(step.view==='pending'){
            trabajoScroll('Gestiones pendientes');if(!trabajoHeading('Gestiones pendientes')?.closest('.mi-trabajo-seccion')?.querySelector('.mi-trabajo-fila'))note='No hay otras gestiones pendientes en este momento.';
          }
        }
      }
    }catch(_){ok=false}finally{if(course?.kind==='trabajo')course.busy=false;if(course?.ending)finishTrabajo(course.omitted)}
    if(token!==generation||course?.kind!=='trabajo'||course.ending)return;
    ready=ok;resetPanel('pt-step pt-ficha',label,step.title,step.section);trabajoAnchor();panel.append(el('p',null,step.text),progress(i+1,steps.length));
    if(note)panel.append(el('p','pt-note',note));else if(!ok)panel.append(el('p','pt-note','Esta consulta no está disponible ahora; puedes seguir con la explicación.'));
    panel.append(add(el('div','pt-actions'),previousButton(()=>showTrabajo(i-1),i===0),button('Omitir','',()=>finishTrabajo(true)),button(i===steps.length-1?'Finalizar':'Siguiente →','pt-primary-button',()=>i===steps.length-1?completeRoute():showTrabajo(i+1))));
    if(i<steps.length-1){const b=q('.pt-primary-button',panel);b.dataset.ptNext='';b.setAttribute('aria-keyshortcuts','ArrowRight');}
    focusPanel();scheduleGeometry();
  }

  // El modal Dash puede tener trampa de foco propia: el recorrido retiene el teclado.
  window.addEventListener('focusin',e=>{if(course&&layer&&!layer.hidden&&layer.contains(e.target))e.stopImmediatePropagation()},true);
  window.addEventListener('keydown',e=>{
    if(!layer||layer.hidden)return;
    if(C.isPicking()){if(e.key==='Escape')C.cancel();e.preventDefault();e.stopImmediatePropagation();return;}
    const editable=e.target.closest?.('input,textarea,select,[contenteditable]:not([contenteditable="false"]),[role="textbox"],[role="combobox"],[role="slider"]');
    if(e.key==='Enter'&&!editable&&!e.repeat&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.isComposing&&!e.target.closest?.('button,a[href]')&&(state==='welcome'||activeStates.includes(state))){e.preventDefault();e.stopImmediatePropagation();if(!course?.busy&&!panel.classList.contains('pt-loading')){const b=q('.pt-primary-button',panel);b?.click();}return;}
    const arrow=e.key==='ArrowRight'||e.key==='ArrowLeft';
    if(arrow&&activeStates.includes(state)){
      if(editable||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.isComposing||e.target.closest?.('input,textarea,select,[contenteditable]:not([contenteditable="false"]),[role="textbox"]'))return;
      e.preventDefault();e.stopImmediatePropagation();
      if(!course?.busy&&!panel.classList.contains('pt-loading')&&!e.repeat){const b=q(e.key==='ArrowLeft'?'[data-pt-prev]':'[data-pt-next]',panel)||(e.key==='ArrowRight'?q('.pt-primary-button',panel):null);b?.click();}return;
    }
    if(!course)return;
    if(e.key==='Tab'&&devControls?.open&&devControls.contains(e.target))return;
    if(['Escape','Tab'].includes(e.key)){
      e.preventDefault();e.stopImmediatePropagation();
      if(e.key==='Escape'){close(true);return}
      const items=peek?[peekButton]:[...panel.querySelectorAll('button:not([disabled]):not([hidden])')];if(!items.length){focusPanel();return}const pos=items.indexOf(document.activeElement);items[e.shiftKey?(pos<=0?items.length-1:pos-1):(pos+1)%items.length].focus();
    }else if(!layer.contains(e.target)){e.preventDefault();e.stopImmediatePropagation();focusPanel()}
  },true);

  function init(){
    if(started||!q('#prisma-help-toggle')||!q('.app-shell'))return;started=true;observer.disconnect();
    const help=q('#prisma-help-toggle');help.setAttribute('aria-expanded','false');help.addEventListener('click',()=>showHelp());
    const auto=mode==='always'||(mode==='session'&&!get('sessionStorage',seenKey))||(mode==='first'&&!get('localStorage',seenKey));
    if(auto){const start=performance.now();const check=()=>{if(state!=='closed')return;if(q('.home-page')&&!modalOpen())welcome();else if(performance.now()-start<12000)setTimeout(check,120)};check()}
  }
  const observer=new MutationObserver(init);observer.observe(document.documentElement,{childList:true,subtree:true});init();
  window.addEventListener('resize',scheduleGeometry);window.addEventListener('scroll',scheduleGeometry,true);
})();
