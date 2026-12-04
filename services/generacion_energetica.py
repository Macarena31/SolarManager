"""Modelo sintético intradiario, basado en Faiman/PVWatts del QMD 05."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import hashlib
import numpy as np

ZONA = ZoneInfo('America/Santiago')
PASO = 15


def reloj():
    return datetime.now(ZONA)


def limites(dia):
    a = datetime.combine(dia, time(), ZONA).timestamp()
    b = datetime.combine(dia + timedelta(days=1), time(), ZONA).timestamp()
    return int(a), int(b)


def semilla(*partes):
    return int.from_bytes(hashlib.sha256('|'.join(map(str, partes)).encode()).digest()[:8], 'big')


def perfil(dia, p):
    """Malla de 15 s. Potencia media por intervalo; integración rectangular.

    Meteorología sintética a partir de un día histórico de la misma estación.
    La elevación solar es aproximada; irradiación del plano se calibra con el
    total diario histórico, no es una predicción meteorológica ni un sensor real.
    """
    a, b = limites(dia)
    t = np.arange(a, b, PASO, dtype=np.int64)
    horas = ((t + PASO/2 - a) / 3600)
    utc_h = ((t + PASO/2) % 86400) / 3600
    g = 2*np.pi/365 * (dia.timetuple().tm_yday - 1)
    decl = (0.006918 - 0.399912*np.cos(g) + 0.070257*np.sin(g)
            - 0.006758*np.cos(2*g) + 0.000907*np.sin(2*g)
            - 0.002697*np.cos(3*g) + 0.00148*np.sin(3*g))
    eq = 229.18*(0.000075+0.001868*np.cos(g)-0.032077*np.sin(g)
                 -0.014615*np.cos(2*g)-0.040849*np.sin(2*g))
    h = np.deg2rad((utc_h*60+eq+4*p['lon'])/4-180)
    lat = np.deg2rad(p['lat'])
    elev = np.sin(lat)*np.sin(decl)+np.cos(lat)*np.cos(decl)*np.cos(h)
    east = -np.cos(decl)*np.sin(h)
    north = np.cos(lat)*np.sin(decl)-np.sin(lat)*np.cos(decl)*np.cos(h)
    tilt, az = np.deg2rad([p['tilt'],p['az']])
    incidence = elev*np.cos(tilt)+np.sin(tilt)*(east*np.sin(az)+north*np.cos(az))
    rng = np.random.default_rng(semilla(dia,p['iid']))
    phase = rng.uniform(0,2*np.pi,3)
    cloud = np.clip(1 + .12*np.sin(horas*1.8+phase[0]) + .05*np.sin(horas*17+phase[1]) + .015*np.sin(horas*130+phase[2]), .65, 1.35)
    def irr(shape, total):
        shape = np.where(elev>0,np.maximum(shape,0)*cloud,0)
        integral = shape.sum()*PASO/3600
        return np.minimum(shape*total*1000/integral,1100) if integral>0 else shape
    horizontal = irr(elev,p['irr_h'])
    tilted = irr(.8*np.maximum(incidence,0)+.2*np.maximum(elev,0),p['irr_p'])
    amp = max(0,p['temp_max']-p['temp'])
    ambient = p['temp'] + amp*np.cos(2*np.pi*(horas-15)/24)
    module = ambient + tilted/(25+6.84*p['wind'])
    dc = np.maximum(0,p['dc']*tilted/1000*(1+p['coef']*(module-25)))
    expected = np.minimum(dc*p['eff']/100*.95,p['ac'])
    simulated = np.minimum(p['ac'],expected*(1-p['dirt'])*p['degradation']*p['fault']*p['noise'])
    return dict(t=t, horizontal=horizontal, irradiance=tilted, ambient=ambient, module=module, expected=expected, simulated=simulated)
