"""Escenario académico: añade visitas por jornada sin tocar el historial.
Sin argumentos: simulación en memoria. --aplicar: respaldo y escritura explícita.
Ejecutar con Solar Manager y el emulador detenidos.
"""
import argparse
import sqlite3
from datetime import date, datetime, timedelta
from contextlib import closing
from config import DB
from database import get_client, event
from services.fechas import configurar_fecha, hoy, fecha_visible
from services.capacidad_jornadas import (
    esquema, responder, evaluar_jornada, jornadas_preferidas,
    dia_preferido, duracion_cliente, ventana,
)
from services.gestion_comunicaciones import iniciar, preparar_esquema
from services.nomenclatura_jornadas import jornada_visible

MARCA = 'DEMOSTRACIÓN 09/12/2026 · aceptación sintética; sin contacto real.'
TIPOS = ('Interrupción de generación', 'Bajo rendimiento', 'Mantención vencida', 'Mantención próxima')


def generar(con, cantidad=4, inicio=date(2026, 12, 10), fin=date(2026, 12, 23)):
    preparar_esquema(con)
    prev = con.execute('SELECT id_visita FROM agenda WHERE nota=?', (MARCA,)).fetchall()
    if prev:
        return [], ['Ya existe un escenario de esta demostración; no se crearán duplicados.']
    # Solo alertas realmente presentes y gestionables, sin otra visita abierta.
    rows = con.execute('''SELECT a.* FROM alertas a JOIN clientes c USING(id_cliente)
        LEFT JOIN gestion_alertas g USING(id_alerta)
        WHERE a.estado='Activa' AND COALESCE(c.estado_cliente,'Activo')!='Inactivo'
        AND COALESCE(g.gestion,'Pendiente') NOT IN ('Atendida','Descartada','En seguimiento')
        AND NOT EXISTS (SELECT 1 FROM agenda v WHERE v.id_cliente=a.id_cliente
            AND v.estado IN ('Confirmada','Agendada'))
        AND NOT EXISTS (SELECT 1 FROM jornada_solicitudes s WHERE s.cid=a.id_cliente AND s.estado='Pendiente')
        ORDER BY a.fecha_deteccion, a.id_alerta''').fetchall()
    # Alternar tipos antes de repetir preventivas; no convertir pérdida de comunicación en visita automática.
    grupos = {t: [r for r in rows if r['tipo_alerta']==t] for t in TIPOS}
    candidatos = []
    while any(grupos.values()):
        for t in TIPOS:
            if grupos[t]: candidatos.append(grupos[t].pop(0))
    resultado, avisos, usados, fechas_usadas = [], [], set(), set()
    inicio=max(inicio,hoy()+timedelta(days=1))
    for a in candidatos:
        if len(resultado)>=cantidad: break
        cid=a['id_cliente']
        if cid in usados: continue
        cliente=get_client(cid,con)
        duracion=duracion_cliente(cliente)
        dias=[inicio+timedelta(days=i) for i in range(max(0,(fin-inicio).days+1))]
        dias.sort(key=lambda d:(d in fechas_usadas,d))
        plan=None
        for d in dias:
            if not dia_preferido(cliente,d): continue
            js=list(jornadas_preferidas(cliente))
            if len(resultado)%2: js.reverse()
            for j in js:
                ok,_=evaluar_jornada(con,cliente,d,j,duracion)
                if ok:
                    plan=(d,j); break
            if plan: break
        if not plan: continue
        d,j=plan
        con.execute('SAVEPOINT demo_visita')
        try:
            sid=iniciar(con,cid,[a['id_alerta']],False,str(d),j,duracion,a['tipo_alerta'],'Teléfono')
            # Se usa el servicio de aceptación sin pasar por el envío/cola Gmail.
            vid=responder(con,sid,'Aceptada')
            con.execute('UPDATE agenda SET nota=? WHERE id_visita=?',(MARCA,vid))
            event(con,cid,cliente['id_instalacion'],hoy(),'Demostración','Visita sintética preparada',MARCA,vid)
            con.execute('RELEASE demo_visita')
        except ValueError as e:
            con.execute('ROLLBACK TO demo_visita'); con.execute('RELEASE demo_visita')
            avisos.append(f'{cid}: {e}'); continue
        _,ini,finj,_=ventana(con,d,j)
        resultado.append((vid,cliente['nombre_completo'],fecha_visible(d),jornada_visible(j,inicio=ini,fin=finj),a['tipo_alerta'],duracion))
        usados.add(cid); fechas_usadas.add(d)
    if len(resultado)<cantidad: avisos.append(f'Solo {len(resultado)} de {cantidad} visitas factibles sin alterar compromisos existentes.')
    return resultado,avisos


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--aplicar',action='store_true',help='Guardar visitas en la base local tras crear un respaldo.')
    parser.add_argument('--cantidad',type=int,default=4)
    args=parser.parse_args()
    if not 1<=args.cantidad<=8: parser.error('La cantidad debe estar entre 1 y 8.')
    if not DB.is_file(): parser.error('No existe la base local. No se creará una nueva.')
    configurar_fecha(real=True)
    if args.aplicar:
        with closing(sqlite3.connect(DB,timeout=15)) as con:
            con.row_factory=sqlite3.Row
            respaldo=DB.with_name(DB.stem+'_respaldo_demo_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.db')
            with closing(sqlite3.connect(respaldo)) as dest: con.backup(dest)
            print('Respaldo:',respaldo.name)
            with con:
                con.execute('BEGIN IMMEDIATE')
                rows,avisos=generar(con,args.cantidad)
    else:
        with closing(sqlite3.connect(DB.resolve().as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(':memory:')) as con:
            con.row_factory=sqlite3.Row
            src.backup(con)
            rows,avisos=generar(con,args.cantidad)
    print('\nESCENARIO ACADÉMICO · '+('GUARDADO' if args.aplicar else 'VISTA PREVIA (sin cambios en SQLite)'))
    for r in rows: print(' | '.join(map(str,r)))
    for a in avisos: print('Aviso:',a)
    print('No se enviaron correos ni se generaron confirmaciones Gmail.')

if __name__=='__main__': main()
