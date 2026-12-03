"""Consulta única, explícita, secuencial; conserva solo calle y localidad, nunca numeración real."""
import argparse, json, time, urllib.request, urllib.parse, unicodedata
from pathlib import Path
from database import init_db, connection
from services.perfiles import guardar
from config import ROOT

def norm(x):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(x).casefold()) if not unicodedata.combining(c)).strip()

def main():
    p=argparse.ArgumentParser(); p.add_argument('--email',required=True,help='Correo autorizado para identificar la consulta'); a=p.parse_args()
    if '@' not in a.email: p.error('Indica un correo válido')
    init_db(); cache=ROOT/'ingenieria_datos'/'datos_sinteticos'/'cache_calles.json'; cache.parent.mkdir(parents=True,exist_ok=True)
    data=json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
    with connection() as c:
        rows=c.execute("SELECT c.id_cliente,c.comuna,i.lat,i.lon FROM clientes c JOIN instalaciones i USING(id_instalacion) WHERE c.perfil_origen='Sintético' AND (c.calle IS NULL OR c.calle='') AND i.lat IS NOT NULL AND i.lon IS NOT NULL").fetchall()
    for cid,comuna,lat,lon in rows:
        key=f'{lat},{lon}'
        if key not in data:
            params=urllib.parse.urlencode(dict(lat=lat,lon=lon,format='jsonv2',zoom=17,addressdetails=1,**{'accept-language':'es'}))
            req=urllib.request.Request('https://nominatim.openstreetmap.org/reverse?'+params,headers={'User-Agent':f'SolarManager-UV-academic/1.0 ({a.email})'})
            try:
                with urllib.request.urlopen(req,timeout=25) as response: addr=json.load(response).get('address',{})
            except Exception as e:
                print('Consulta detenida; se conservaron los resultados previos:',e); break
            data[key]={'calle':addr.get('road') or addr.get('pedestrian') or addr.get('residential'), 'localidades':[addr[k] for k in ('city','town','village','municipality','city_district','county') if addr.get(k)]}
            tmp=cache.with_suffix('.tmp'); tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(cache)
            time.sleep(1.2)
        result=data[key]
        if result['calle'] and norm(comuna) in [norm(x) for x in result['localidades']]:
            with connection() as c:
                # Never overwrite an edited address.
                if not c.execute('SELECT calle FROM clientes WHERE id_cliente=?',(cid,)).fetchone()[0]: guardar(c,cid,{'calle':result['calle'],'fuente_calle':'OpenStreetMap / Nominatim (referencial)'})
            print(cid, 'OK',result['calle'])
        else: print(cid,'Revisión manual:',result)
    print('Cartografía © OpenStreetMap contributors · https://www.openstreetmap.org/copyright')
if __name__=='__main__': main()
