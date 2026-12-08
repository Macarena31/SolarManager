"""MapLibre y navegación contextual sin escrituras en SQLite."""

import json
from dash import html
from config import COLORS
from recursos_locales import local_or_remote
from services.optimizacion_geografica import BASE_OPERATIVA, coordenada
from services.clientes import cartera
from services.perfiles import direccion
from components.comunes import link_cliente, empty, opener

from dash import Input, State, ctx
from dash import Output
import dash_bootstrap_components as dbc
from dash import dcc
from components.comunes import link_direccion
from components.comunes import options
from components.comunes import panel
import plotly.express as px
from database import read
from components.graficos import stylefig
from components.comunes import table
from components.comunes import title


# El visor sigue aislado en el iframe: los callbacks de navegación existentes
# reciben exactamente los mismos mensajes, sin exponer la base SQLite.
_MAPLIBRE_CDN = "https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.0/dist/"
_VECTOR_HTML = r"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="__CSS__">
<style>
:root{font:14px/1.45 'Segoe UI',system-ui,sans-serif;color:#22374e;background:#e7eff3;--surface:#fff;--ink:#22374e;--muted:#536b7d;--action:#397e83;--address:#78521c;--line:#d4e0e9}
:root[data-mode=dark]{color-scheme:dark;background:#182937;--surface:#22374e;--ink:#edf5fa;--muted:#b4c8d6;--action:#80c6c9;--address:#f2cb82;--line:#3c5367}
*{box-sizing:border-box}body{margin:0}#map{position:absolute;inset:0}#status{position:absolute;top:12px;left:12px;right:60px;max-width:440px;z-index:5;padding:12px 14px;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--ink);box-shadow:0 3px 12px #0002}#status[hidden]{display:none}#status button{font:inherit;color:var(--action);background:var(--surface);border:1px solid var(--action);border-radius:5px;padding:5px 9px;margin-top:8px;cursor:pointer}#status p{margin:4px 0;color:var(--muted)}.maplibregl-popup-content{font:14px/1.45 'Segoe UI',system-ui,sans-serif;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:9px;padding:13px 20px 13px 13px;box-shadow:0 4px 16px #0003}.maplibregl-popup-anchor-bottom .maplibregl-popup-tip{border-top-color:var(--surface)}.maplibregl-popup-anchor-top .maplibregl-popup-tip{border-bottom-color:var(--surface)}.maplibregl-popup-anchor-left .maplibregl-popup-tip{border-right-color:var(--surface)}.maplibregl-popup-anchor-right .maplibregl-popup-tip{border-left-color:var(--surface)}.maplibregl-popup-close-button{color:var(--ink);font-size:20px;padding:0 5px}.solar-popup-client{color:var(--action);font-weight:600;font-size:15px}.solar-popup-address{color:var(--address)}.solar-popup-client,.solar-popup-address{text-decoration:none}.solar-popup-client:hover,.solar-popup-address:hover{text-decoration:underline}.solar-map-meta{font-size:12px;color:var(--muted);margin:4px 0}.solar-map-priority{display:flex;align-items:center;gap:6px;margin:5px 0}.solar-map-dot{width:9px;height:9px;border-radius:50%;display:inline-block;flex:none}.solar-map-item+.solar-map-item{margin-top:10px;border-top:1px solid var(--line);padding-top:10px}.maplibregl-ctrl-attrib{font-size:10px}.maplibregl-ctrl-group button{cursor:pointer}#legend{position:absolute;bottom:29px;left:10px;background:var(--surface);color:var(--ink);padding:6px 9px;border:1px solid var(--line);border-radius:6px;font-size:11px;display:flex;flex-wrap:wrap;gap:4px 11px;max-width:calc(100% - 24px);pointer-events:none;box-shadow:0 2px 6px #0001}#legend span{display:flex;align-items:center;gap:4px}#legend[hidden]{display:none}.solar-base-symbol{display:inline-block;width:12px;height:12px;transform:rotate(45deg);background:#243a54;border:1px solid #e8bd68}.solar-map-hover{pointer-events:none}.solar-map-hover .maplibregl-popup-content{padding:6px 9px;font-size:12px}.maplibregl-canvas:focus-visible{outline:2px solid var(--action);outline-offset:-2px}
.maplibregl-ctrl-group .solar-map-reset{width:30px;min-width:30px;height:30px;padding:0;justify-content:center;font:600 12px/1 'Segoe UI',system-ui,sans-serif;color:#22374e;display:flex;align-items:center;gap:5px;white-space:nowrap}.solar-map-reset svg{width:15px;height:15px;flex:none}.solar-popup-client:focus-visible,.solar-popup-address:focus-visible{outline:2px solid var(--action);outline-offset:2px}
</style></head><body><div id="map" aria-label="Mapa interactivo de instalaciones"></div><div id="status" role="status"><strong>Cargando mapa…</strong></div><div id="legend" hidden></div>
<script id="solar-data" type="application/json">__DATA__</script>
<script src="__JS__"></script>
<script>
(function(){'use strict';
const cfg=JSON.parse(document.getElementById('solar-data').textContent), status=document.getElementById('status'), legend=document.getElementById('legend');
const el=(tag,txt,cls)=>{const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n;};
function mode(){try{return parent.document.documentElement.dataset.solarMode==='dark'?'dark':'light';}catch(_){return 'light';}}
function syncTheme(){document.documentElement.dataset.mode=mode();try{const css=parent.getComputedStyle(parent.document.documentElement), dark=mode()==='dark';const a=css.getPropertyValue(dark?'--solar-address-dark':'--solar-address-light').trim();if(a)document.documentElement.style.setProperty('--address',a);else document.documentElement.style.removeProperty('--address');}catch(_){}}
syncTheme();
function failure(){status.hidden=false;status.replaceChildren(el('strong','Cartografía no disponible'),el('p','Comprueba la conexión a Internet o la compatibilidad WebGL del navegador. Los datos de las instalaciones se conservan.'));if(!cfg.selected){const b=el('button','Ver coordenadas');b.onclick=()=>{try{const t=parent.document.getElementById('map-coordinate-toggle');if(t&&t.getAttribute('aria-expanded')!=='true')t.click();else parent.document.getElementById('map-coordinate-panel')?.scrollIntoView({block:'start'});}catch(_){}};status.append(b);}else{const xy=cfg.features[0].geometry.coordinates;status.append(el('p',`Latitud: ${xy[1].toFixed(6)} · Longitud: ${xy[0].toFixed(6)}`));}const retry=el('button','Reintentar');retry.style.marginLeft='6px';retry.onclick=()=>{try{const frame=window.frameElement;if(frame){frame.srcdoc=frame.srcdoc;return;}}catch(_){}location.reload();};status.append(retry);}
if(!window.maplibregl){failure();return;}
let map, popup, tip, currentMode=mode(), ready=false, timer, selectedPopup=false, fitted=false, lastError="", viewRequest=0;
const styleUrl=()=> 'https://tiles.openfreemap.org/styles/'+(currentMode==='dark'?'dark':'liberty');
const featureCollection={type:'FeatureCollection',features:cfg.features};
const coords=cfg.features.map(f=>f.geometry.coordinates);
const mean=coords.reduce((a,p)=>[a[0]+p[0]/coords.length,a[1]+p[1]/coords.length],[0,0]);
function link(label,type,id){const a=el('a',label,type==='client'?'solar-popup-client':'solar-popup-address');a.href='#';a.addEventListener('click',async e=>{e.preventDefault();e.stopPropagation();const doc=document.fullscreenElement?document:(parent.document.fullscreenElement?parent.document:null);if(doc){try{await doc.exitFullscreen();}catch(_){}}parent.postMessage(type==='client'?{type:'solar-map-client',cid:id}:{type:'solar-map-location',iid:id},parent.location.origin);});return a;}
function detail(features){const wrapper=el('div');for(const f of features){const p=f.properties, box=el('div',undefined,'solar-map-item');box.append(link(p.name,'client',p.cid),el('div',p.iid+' · '+p.town,'solar-map-meta'));const row=el('div',undefined,'solar-map-priority'),dot=el('span',undefined,'solar-map-dot');dot.style.backgroundColor=p.color;row.append(dot,el('span',p.priority));box.append(row,cfg.selected?el('div',p.address):link(p.address,'location',p.iid));wrapper.append(box);}return wrapper;}
function showDetail(features,at){if(popup)popup.remove();popup=new maplibregl.Popup({maxWidth:'310px',offset:13,closeButton:true,focusAfterOpen:false}).setLngLat(at).setDOMContent(detail(features)).addTo(map);}
function fit(){if(coords.length===1||cfg.selected){map.jumpTo({center:coords[0],zoom:cfg.selected?17:15,bearing:0,pitch:0});return;}const b=new maplibregl.LngLatBounds(coords[0],coords[0]);coords.forEach(p=>b.extend(p));map.fitBounds(b,{padding:45,maxZoom:15,duration:0,bearing:0,pitch:0});}
// Recupera el encuadre inicial del conjunto filtrado, sin reconstruir el iframe.
function resetView(){viewRequest++;map.stop();if(popup)popup.remove();if(tip)tip.remove();fit();}
class ResetControl{
 onAdd(){const group=el('div',undefined,'maplibregl-ctrl maplibregl-ctrl-group');const button=el('button',undefined,'solar-map-reset');button.type='button';button.title='Restablecer encuadre';button.setAttribute('aria-label','Restablecer encuadre del mapa');
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d','M3 9a9 9 0 1 1 1.6 8.4M3 3v6h6');path.setAttribute('fill','none');path.setAttribute('stroke','currentColor');path.setAttribute('stroke-width','2');path.setAttribute('stroke-linecap','round');path.setAttribute('stroke-linejoin','round');svg.append(path);button.append(svg);button.addEventListener('click',resetView);group.append(button);this.container=group;return group;}
 onRemove(){this.container?.remove();}
}

function layers(){if(map.getSource('solar-installations'))return;
map.addSource('solar-installations',{type:'geojson',data:featureCollection,cluster:!cfg.selected,clusterMaxZoom:16,clusterRadius:42});
map.addLayer({id:'solar-clusters',type:'circle',source:'solar-installations',filter:['has','point_count'],paint:{'circle-color':'#397e83','circle-radius':['step',['get','point_count'],17,10,21,25,25],'circle-stroke-width':2,'circle-stroke-color':'#ffffff'}});
map.addLayer({id:'solar-cluster-label',type:'symbol',source:'solar-installations',filter:['has','point_count'],layout:{'text-field':['get','point_count_abbreviated'],'text-size':13,'text-font':['Noto Sans Regular'],'text-allow-overlap':true},paint:{'text-color':'#ffffff'}});
map.addLayer({id:'solar-points',type:'circle',source:'solar-installations',filter:['!',['has','point_count']],paint:{'circle-color':['get','color'],'circle-radius':cfg.selected?9:7,'circle-stroke-width':2,'circle-stroke-color':'#ffffff'}});
if(!cfg.selected){map.addSource('solar-base',{type:'geojson',data:{type:'Feature',geometry:{type:'Point',coordinates:cfg.base},properties:{}}});map.addLayer({id:'solar-base-point',type:'circle',source:'solar-base',paint:{'circle-radius':10,'circle-color':'#243a54','circle-stroke-color':'#efc16c','circle-stroke-width':3}},'solar-points');}
}
// style.load indica que se leyó el estilo, no que el worker dibujó los datos.
function prepare(){try{layers();if(!fitted){fitted=true;fit();}}catch(e){lastError=e.message;console.error(e);failure();}}
function complete(){if(ready)return;try{
 if(!map.getSource('solar-installations')||!map.isSourceLoaded('solar-installations'))return;
 const points=map.queryRenderedFeatures({layers:['solar-points','solar-clusters']});
 if(!points.length)return;
 const basemap=map.queryRenderedFeatures().some(f=>f.source&&!f.source.startsWith('solar-'));
 if(!basemap)return;
 ready=true;clearTimeout(timer);status.hidden=true;legend.hidden=false;
 if(cfg.selected&&!selectedPopup){selectedPopup=true;showDetail(cfg.features,coords[0]);}
 }catch(e){lastError=e.message;console.warn(e);}}
function watch(){clearTimeout(timer);timer=setTimeout(()=>{if(!ready){console.warn('Solar Manager: el mapa no terminó de dibujar las capas.',lastError);failure();}},25000);}
try{map=new maplibregl.Map({container:'map',style:styleUrl(),center:mean,zoom:cfg.selected?17:10,maxZoom:20,attributionControl:true});map.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-right');map.addControl(new maplibregl.FullscreenControl(),'top-right');map.addControl(new ResetControl(),'top-right');watch();map.on('style.load',prepare);map.on('load',()=>{prepare();complete();});map.on('idle',complete);map.on('render',complete);map.on('error',e=>{if(e.error){lastError=e.error.message||String(e.error);console.warn('Solar Manager / MapLibre:',lastError);}});
map.on('click','solar-clusters',async e=>{const f=e.features&&e.features[0];if(!f)return;const request=++viewRequest;try{const z=await map.getSource('solar-installations').getClusterExpansionZoom(f.properties.cluster_id);if(request===viewRequest)map.easeTo({center:f.geometry.coordinates,zoom:z});}catch(_){}});
map.on('click','solar-points',e=>{const features=e.features||[];if(!features.length)return;if(tip)tip.remove();const seen=new Set();showDetail(features.filter(f=>!seen.has(f.properties.iid)&&seen.add(f.properties.iid)),features[0].geometry.coordinates);});
if(!cfg.selected)map.on('click','solar-base-point',e=>{if(map.queryRenderedFeatures(e.point,{layers:['solar-points','solar-clusters']}).length)return;if(popup)popup.remove();const b=el('div');b.append(el('strong','Base operativa · Quilpué'),el('div','Punto ficticio de referencia para la optimización. No es una ubicación GPS.','solar-map-meta'));popup=new maplibregl.Popup({offset:12,focusAfterOpen:false}).setLngLat(cfg.base).setDOMContent(b).addTo(map);});
map.on('mousemove','solar-points',e=>{const f=e.features&&e.features[0];if(!f)return;map.getCanvas().style.cursor='pointer';if(popup&&popup.isOpen())return;if(!tip)tip=new maplibregl.Popup({closeButton:false,closeOnClick:false,focusAfterOpen:false,offset:10,className:'solar-map-hover'});tip.setLngLat(f.geometry.coordinates).setText(f.properties.name+' · '+f.properties.priority).addTo(map);});map.on('mouseleave','solar-points',()=>{map.getCanvas().style.cursor='';if(tip)tip.remove();});
for(const id of ['solar-clusters',...(!cfg.selected?['solar-base-point']:[])]){map.on('mouseenter',id,()=>{map.getCanvas().style.cursor='pointer';});map.on('mouseleave',id,()=>{map.getCanvas().style.cursor='';});}
for(const [label,color] of Object.entries(cfg.colors)){if(!cfg.features.some(f=>f.properties.priority===label))continue;const item=el('span'),dot=el('i',undefined,'solar-map-dot');dot.style.backgroundColor=color;item.append(dot,el('span',label));legend.append(item);}if(!cfg.selected){const item=el('span'),dot=el('i',undefined,'solar-map-dot');dot.style.cssText='background:#243a54;border:2px solid #efc16c;width:12px;height:12px';item.append(dot,el('span','Base operativa'));legend.append(item);}
try{const obs=new MutationObserver(()=>{syncTheme();const next=mode();if(next===currentMode)return;currentMode=next;ready=false;lastError='';status.hidden=false;status.replaceChildren(el('strong','Cargando cartografía…'));if(popup)popup.remove();selectedPopup=false;watch();map.setStyle(styleUrl());});obs.observe(parent.document.documentElement,{attributes:true,attributeFilter:['data-solar-mode','data-bs-theme']});window.addEventListener('pagehide',()=>{obs.disconnect();clearTimeout(timer);map.remove();},{once:true});}catch(_){}
}catch(e){console.error(e);failure();}
})();
</script></body></html>"""


def _vector_document(features, selected):
    """GeoJSON local; escapa delimitadores para que los datos no sean código."""
    payload = json.dumps(
        {
            "features": features,
            "selected": bool(selected),
            "base": [BASE_OPERATIVA[1], BASE_OPERATIVA[0]],
            "colors": COLORS,
        },
        ensure_ascii=True,
        allow_nan=False,
    )
    payload = (
        payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    )
    return (
        _VECTOR_HTML.replace(
            "__CSS__",
            local_or_remote(
                "maplibre-gl-5.24.0.css", _MAPLIBRE_CDN + "maplibre-gl.css"
            ),
        )
        .replace(
            "__JS__",
            local_or_remote("maplibre-gl-5.24.0.js", _MAPLIBRE_CDN + "maplibre-gl.js"),
        )
        .replace("__DATA__", payload)
    )


def mapa_frame(c, scope, selected=False):
    features, buttons = [], []
    for r in c.itertuples():
        coord = coordenada(r.lat, r.lon)
        if coord is None:
            continue
        cid, iid = str(r.id_cliente), str(r.id_instalacion)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [coord[1], coord[0]]},
                "properties": {
                    "cid": cid,
                    "iid": iid,
                    "name": str(r.nombre_completo),
                    "town": str(r.comuna),
                    "priority": str(r.nivel),
                    "address": str(direccion(r.calle, r.numero_sintetico, r.comuna)),
                    "color": COLORS.get(r.nivel, "#64748b"),
                },
            }
        )
        if not selected:
            buttons.append(
                html.Button(
                    "Ver ubicación",
                    id={
                        "type": "open-modal",
                        "kind": "map-location",
                        "key": f"{iid}|map-bridge-{scope}",
                    },
                    n_clicks=0,
                    type="button",
                    **{"data-map-location": iid},
                    style={"display": "none"},
                    tabIndex=-1,
                )
            )
        buttons.append(
            html.Button(
                "Abrir ficha",
                id={
                    "type": "open-modal",
                    "kind": "client",
                    "key": f"{cid}|map-bridge-{scope}",
                },
                n_clicks=0,
                type="button",
                **{"data-map-client": cid},
                style={"display": "none"},
                tabIndex=-1,
            )
        )
    if not features:
        return empty("No hay coordenadas disponibles para esta instalación.")
    return html.Div(
        [
            html.Iframe(
                srcDoc=_vector_document(features, selected),
                style={
                    "width": "100%",
                    "height": "420px" if selected else "520px",
                    "border": "0",
                    "borderRadius": "10px",
                },
                title="Mapa de instalaciones",
                allow="fullscreen",
            ),
            *buttons,
        ],
        className="solar-map-frame",
    )


def mapa_individual(iid):
    from database import read_filtered

    clients = read_filtered("clientes", installation=iid)
    if clients.empty:
        raise ValueError("Instalación no encontrada.")
    c = cartera(clients.iloc[0].id_cliente, include_loss=False)
    c = c[c.id_instalacion.eq(iid)]
    if c.empty:
        raise ValueError("Instalación no encontrada.")
    r = c.iloc[0]
    return [
        html.H5(link_cliente(r.id_cliente, r.nombre_completo, "map-detail")),
        html.P(direccion(r.calle, r.numero_sintetico, r.comuna)),
        mapa_frame(c, "individual", selected=True),
        html.Div(
            opener("map-general", iid, "Ver en mapa general", outline=True),
            className="my-2",
        ),
        html.Small(
            "Cartografía OpenFreeMap · © OpenStreetMap contributors. Ubicación referencial; numeración sintética.",
            className="muted",
        ),
    ]


# ---------- Vista y callbacks de página ----------


def _filtered_map(town=None, level=None):
    c = cartera()
    c = c[c.estado_cliente.ne("Inactivo")]
    if town:
        c = c[c.comuna.eq(town)]
    if level:
        c = c[c.nivel.eq(level)]
    c = c.dropna(subset=["lat", "lon"])
    return c.loc[[coordenada(a, b) is not None for a, b in zip(c.lat, c.lon)]]


def map_content(town=None, level=None, *, filtered=None):
    c = _filtered_map(town, level) if filtered is None else filtered
    if c.empty:
        return empty("No hay coordenadas para este filtro.")
    return [
        mapa_frame(c, "general"),
        html.Small(
            "Cartografía OpenFreeMap · © OpenStreetMap contributors. Ubicaciones de referencia, no clientes reales.",
            className="muted",
        ),
    ]


def map_coordinates(c):
    # Misma figura y custom_data: el callback de fichas sigue intacto.
    if c.empty:
        return empty("No hay coordenadas para este filtro.")
    fig = px.scatter(
        c,
        x="lon",
        y="lat",
        color="nivel",
        color_discrete_map=COLORS,
        hover_name="nombre_completo",
        custom_data=["id_cliente"],
        labels={"lon": "Longitud", "lat": "Latitud", "nivel": "Prioridad"},
    )
    return dcc.Graph(
        config={"displayModeBar": False},
        id={"type": "client-graph", "scope": "map"},
        figure=stylefig(fig),
    )


def _map_records(c):
    # Solo los datos que ya se muestran en la tabla; conserva el orden de cartera().
    return [
        dict(
            iid=str(r.id_instalacion),
            cid=str(r.id_cliente),
            name=str(r.nombre_completo),
            address=str(direccion(r.calle, r.numero_sintetico, r.comuna)),
            priority=str(r.nivel),
        )
        for r in c.itertuples()
    ]


def _map_slice(records, page, size):
    size = 10 if str(size) == "10" else 5
    count = len(records)
    pages = max(1, (count + size - 1) // size)
    page = max(1, min(int(page or 1), pages))
    start = (page - 1) * size
    return records[start : start + size], page, pages, start


def _map_priority(level):
    tone = {"Alta": "high", "Media": "medium", "Baja": "low"}.get(level, "none")
    return html.Span(
        [
            html.Span(
                className="prisma-map-priority-dot",
                style={"backgroundColor": COLORS.get(level, "#64748b")},
                **{"aria-hidden": "true"},
            ),
            level,
        ],
        className="prisma-map-priority " + tone,
    )


def _map_table(records, page, size):
    rows, page, pages, start = _map_slice(records, page, size)
    count = len(records)
    summary = (
        f"Mostrando {start + 1}–{start + len(rows)} de {count} instalaciones · Página {page} de {pages}"
        if count
        else "0 instalaciones con coordenadas para los filtros seleccionados"
    )
    body = (
        table(
            ["Instalación", "Cliente", "Dirección referencial", "Prioridad"],
            [
                [
                    r["iid"],
                    link_cliente(r["cid"], r["name"], "map-table"),
                    link_direccion(r["iid"], r["address"], "map-table"),
                    _map_priority(r["priority"]),
                ]
                for r in rows
            ],
        )
        if rows
        else empty("No hay instalaciones para mostrar.")
    )
    return body, summary, page, pages


def page_map():
    return [
        title(
            "Mapa de instalaciones",
            "Ubicaciones de referencia y prioridad de atención.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.Dropdown(
                                id="map-town",
                                options=options(
                                    sorted(read("clientes").comuna.dropna().unique())
                                ),
                                placeholder="Todas las comunas",
                            ),
                            md=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id="map-level",
                                options=options(COLORS),
                                placeholder="Todas las prioridades",
                                searchable=False,
                            ),
                            md=6,
                        ),
                        dbc.Col(
                            html.Button(
                                [
                                    html.Span(
                                        className="prisma-map-coord-icon",
                                        **{"aria-hidden": "true"},
                                    ),
                                    html.Span("Coordenadas"),
                                ],
                                id="map-coordinate-toggle",
                                type="button",
                                n_clicks=0,
                                title="Mostrar u ocultar el gráfico de coordenadas de las instalaciones (vista alternativa al mapa base)",
                                className="prisma-map-coordinate-toggle",
                                **{
                                    "aria-expanded": "false",
                                    "aria-controls": "map-coordinate-panel",
                                },
                            ),
                            width="auto",
                        ),
                    ],
                    className="g-2 mb-3 prisma-map-toolbar",
                ),
                html.Div(id="map-content"),
                dbc.Collapse(
                    html.Section(
                        [
                            html.H5(
                                "Vista alternativa de coordenadas",
                                className="prisma-map-coord-title",
                            ),
                            html.P(
                                "Selecciona un punto para abrir la ficha del cliente.",
                                className="muted prisma-map-coord-hint",
                            ),
                            html.Div(id="map-coordinate-graph"),
                        ],
                        className="prisma-map-coord-card",
                    ),
                    id="map-coordinate-panel",
                    is_open=False,
                ),
                dcc.Store(id="map-table-records", storage_type="memory"),
                html.Section(
                    [
                        html.Div(
                            [
                                html.Div(
                                    [
                                        html.H5(
                                            "Instalaciones en el mapa",
                                            className="prisma-map-list-title",
                                        ),
                                        html.Div(
                                            id="map-table-count",
                                            className="muted prisma-map-count",
                                        ),
                                    ]
                                ),
                                html.Div(
                                    [
                                        html.Label(
                                            "Por página", htmlFor="map-table-size"
                                        ),
                                        dcc.Dropdown(
                                            id="map-table-size",
                                            options=[
                                                {"label": "5", "value": 5},
                                                {"label": "10", "value": 10},
                                            ],
                                            value=5,
                                            clearable=False,
                                            searchable=False,
                                        ),
                                    ],
                                    className="prisma-map-size",
                                ),
                            ],
                            className="prisma-map-list-head",
                        ),
                        html.Div(id="map-table-list"),
                        dbc.Pagination(
                            id="map-table-page",
                            active_page=1,
                            max_value=1,
                            first_last=True,
                            previous_next=True,
                            className="mt-3 mb-0",
                        ),
                    ],
                    id="map-results",
                ),
            ]
        ),
    ]


def registrar_callbacks_pagina(app):
    app.clientside_callback(
        """function(clicks, isOpen) {
            if (!clicks) return [window.dash_clientside.no_update, window.dash_clientside.no_update];
            const next = !isOpen;
            if (next) {
                // Espera la transición de Collapse y permite a Plotly ajustar su ancho.
                window.setTimeout(function() {
                    const panel = document.getElementById('map-coordinate-panel');
                    const button = document.getElementById('map-coordinate-toggle');
                    if (!panel || !button || button.getAttribute('aria-expanded') !== 'true') return;
                    window.dispatchEvent(new Event('resize'));
                    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
                    panel.scrollIntoView({behavior: reduce ? 'auto' : 'smooth', block: 'start'});
                }, 400);
            }
            return [next, next ? 'true' : 'false'];
        }""",
        Output("map-coordinate-panel", "is_open"),
        Output("map-coordinate-toggle", "aria-expanded"),
        Input("map-coordinate-toggle", "n_clicks"),
        State("map-coordinate-panel", "is_open"),
        prevent_initial_call=True,
    )

    @app.callback(
        Output("map-content", "children"),
        Output("map-table-records", "data"),
        Output("map-coordinate-graph", "children"),
        Input("map-town", "value"),
        Input("map-level", "value"),
    )
    def filter_map(town, level):
        c = _filtered_map(town, level)
        return map_content(filtered=c), _map_records(c), map_coordinates(c)

    @app.callback(
        Output("map-table-list", "children"),
        Output("map-table-count", "children"),
        Output("map-table-page", "active_page"),
        Output("map-table-page", "max_value"),
        Input("map-table-records", "data"),
        Input("map-table-size", "value"),
        Input("map-table-page", "active_page"),
    )
    def paginate_map(records, size, page):
        if ctx.triggered_id != "map-table-page":
            page = 1
        return _map_table(records or [], page, size)
