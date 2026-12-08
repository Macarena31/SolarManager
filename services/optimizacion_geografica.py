"""Optimización determinista local de traslados; sin servicios externos."""
from math import radians, sin, cos, asin, sqrt, ceil, isfinite

# Punto de referencia sintético, no domicilio ni ubicación GPS.
BASE_OPERATIVA = (-33.050152, -71.447855)
RADIO_KM = 6371.0
FACTOR_VIAL = 1.35
VELOCIDAD_KMH = 35.0
ACCESO_MIN = 5
MARGEN_MIN = 30


def coordenada(lat, lon):
    try:
        a, b = float(lat), float(lon)
        if isfinite(a) and isfinite(b) and -90 <= a <= 90 and -180 <= b <= 180 and (a,b) != (0,0):
            return a,b
    except (TypeError, ValueError):
        pass
    return None


def haversine(a, b):
    p, q = radians(a[0]), radians(b[0])
    u, v = radians(b[0]-a[0]), radians(b[1]-a[1])
    h = sin(u/2)**2 + cos(p)*cos(q)*sin(v/2)**2
    return 2*RADIO_KM*asin(sqrt(max(0.,min(1.,h))))


def tiempo_tramo(a,b):
    return ceil(ACCESO_MIN + 60*FACTOR_VIAL*haversine(a,b)/VELOCIDAD_KMH)


def prioridad(motivo):
    """Política de atención: penalización en minutos equivalentes por día."""
    s = str(motivo or '').casefold()
    for claves, nombre, peso in [
        (('interrupción de generación','interrupcion de generacion'), 'Interrupción',180),
        (('bajo rendimiento','pérdida comprobada','perdida comprobada'), 'Pérdida comprobada',120),
        (('mantención vencida','mantencion vencida','preventiva vencida','mantenimiento vencido'), 'Preventiva vencida',60),
        (('mantención próxima','mantencion proxima','preventiva próxima','preventiva proxima','mantenimiento próximo'), 'Preventiva próxima',30),
    ]:
        if any(k in s for k in claves): return nombre,peso
    return 'Visita técnica general',45


def recorrido(visitas, inicio, fin, margen=MARGEN_MIN):
    """DP de subconjuntos con etiquetas no dominadas (traslado, término, orden).

    Cada visita: id, coord, duracion, fija (minuto exacto o None). Para futuras
    visitas por ventana no se promete una hora. Se conservan horas históricas
    exactas. Si no hay solución se devuelve el mínimo geográfico sin ventanas
    como referencia, marcado explícitamente no factible.
    """
    n=len(visitas)
    if not n:
        return dict(traslado=0, espera=0, orden=[], km=0., factible=True, motivo=None)
    if any(v['coord'] is None for v in visitas):
        return dict(traslado=0, espera=0, orden=[], km=None, factible=False,
                    motivo='Faltan coordenadas válidas de una o más instalaciones; no se puede validar el recorrido.')
    if n>10:
        return dict(traslado=0, espera=0, orden=[], km=None, factible=False,
                    motivo='Más de 10 visitas: supera el máximo admitido por el optimizador.')
    puntos=[BASE_OPERATIVA]+[v['coord'] for v in visitas]
    dist=[[haversine(a,b) for b in puntos] for a in puntos]
    t=[[0 if i==j else tiempo_tramo(a,b) for j,b in enumerate(puntos)] for i,a in enumerate(puntos)]
    full=(1<<n)-1
    def resolver(respetar):
        estados={(0,0):[(0,inicio,())]}
        for mask in range(full):
            for ultimo in range(n+1):
                for costo,termino,orden in estados.get((mask,ultimo),()):
                    for k,v in enumerate(visitas):
                        bit=1<<k
                        if mask&bit: continue
                        i=k+1; llegada=termino+t[ultimo][i]; fija=v['fija'] if respetar else None
                        if fija is not None and llegada>fija: continue
                        nuevo=(costo+t[ultimo][i],(fija if fija is not None else llegada)+v['duracion'],orden+(i,))
                        key=(mask|bit,i); ls=estados.setdefault(key,[])
                        if any(a<=nuevo[0] and b<=nuevo[1] for a,b,_ in ls): continue
                        ls[:]=[(a,b,r) for a,b,r in ls if not (nuevo[0]<=a and nuevo[1]<=b)]
                        ls.append(nuevo)
        finales=[(c+t[i][0],f+t[i][0],r) for i in range(1,n+1) for c,f,r in estados.get((full,i),())]
        validos=[x for x in finales if x[1]+margen<=fin]
        if validos: return min(validos),True
        return (min(finales,key=lambda x:(x[1],x[0],x[2])) if finales else None),False
    res,ok=resolver(True)
    motivo=None if ok else 'El recorrido no cabe en la jornada respetando las horas exactas y el margen.'
    if res is None:
        res,_=resolver(False)
        motivo='No existe recorrido compatible con las horas exactas registradas; estimación geográfica de referencia.'
    costo,termino,orden=res
    trabajo=sum(v['duracion'] for v in visitas)
    ruta=(0,)+orden+(0,)
    return dict(traslado=costo, espera=max(0,termino-inicio-costo-trabajo),
                orden=[visitas[i-1]['id'] for i in orden],
                km=sum(dist[a][b] for a,b in zip(ruta,ruta[1:])),factible=ok,motivo=motivo)
