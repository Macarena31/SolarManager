"""Pruebas reproducibles, sin Internet ni base operativa de usuario."""
import itertools
import random
import sqlite3
import unittest
from datetime import date
from unittest.mock import patch
from database import connection, get_client
from services.optimizacion_geografica import BASE_OPERATIVA, haversine, tiempo_tramo, recorrido, coordenada, prioridad
from services.capacidad_jornadas import esquema, capacidad, optimizar_jornadas, sugerir_jornada, solicitar, responder


def visita(i, coord, duracion=30, fija=None):
    return dict(id=str(i),coord=coord,duracion=duracion,fija=fija)


def fuerza_bruta(vs, ini, fin, margen=30):
    resultados=[]
    for perm in itertools.permutations(vs):
        t=ini; costo=0; a=BASE_OPERATIVA
        for v in perm:
            tramo=tiempo_tramo(a,v['coord']); costo+=tramo; t+=tramo
            if v['fija'] is not None:
                if t>v['fija']: break
                t=v['fija']
            t+=v['duracion']; a=v['coord']
        else:
            tramo=tiempo_tramo(a,BASE_OPERATIVA); t+=tramo; costo+=tramo
            if t+margen<=fin: resultados.append((costo,t))
    return min(resultados) if resultados else None


class Geografia(unittest.TestCase):
    def test_distancia(self):
        self.assertEqual(haversine(BASE_OPERATIVA,BASE_OPERATIVA),0)
        self.assertAlmostEqual(haversine((0,0),(0,1)),111.1949,places=3)
        self.assertEqual(tiempo_tramo(BASE_OPERATIVA,BASE_OPERATIVA),5)
        self.assertAlmostEqual(haversine((-33,-71),(-32,-70)),haversine((-32,-70),(-33,-71)))

    def test_optimo_contra_enumeracion(self):
        rng=random.Random(42)
        for n in range(1,7):
            for k in range(5):
                vs=[visita(i,(BASE_OPERATIVA[0]+rng.uniform(-.04,.04),BASE_OPERATIVA[1]+rng.uniform(-.04,.04)),30, 620 if i==0 and k%2 else None) for i in range(n)]
                ref=fuerza_bruta(vs,510,850)
                x=recorrido(vs,510,850)
                self.assertEqual(x['factible'],ref is not None)
                if ref: self.assertEqual((x['traslado'],510+sum(v['duracion'] for v in vs)+x['traslado']+x['espera']),ref)

    def test_hora_fija_y_margen(self):
        a=visita(1,BASE_OPERATIVA,30,570); b=visita(2,BASE_OPERATIVA,30)
        x=recorrido([a,b],510,780)
        self.assertTrue(x['factible']); self.assertEqual(x['orden'],['2','1']); self.assertEqual(x['espera'],20)
        self.assertFalse(recorrido([visita(1,BASE_OPERATIVA,30,510)],510,780)['factible'])
        self.assertFalse(recorrido([a,b],510,610)['factible'])

    def test_coordenadas_ausentes(self):
        for a,b in [(None,0),(float('nan'),-71),(91,-71),(0,0)]: self.assertIsNone(coordenada(a,b))
        self.assertFalse(recorrido([visita(1,None)],510,780)['factible'])
        self.assertTrue(recorrido([],510,780)['factible'])

    def test_pesos(self):
        self.assertEqual(prioridad('Mantención vencida / Interrupción de generación')[1],180)
        self.assertEqual(prioridad('Bajo rendimiento')[1],120)
        self.assertEqual(prioridad('Mantención vencida')[1],60)
        self.assertEqual(prioridad('Mantención próxima')[1],30)
        self.assertEqual(prioridad('Visita técnica')[1],45)


class Seleccion(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(':memory:'); self.con.row_factory=sqlite3.Row
        with connection() as c: c.backup(self.con)
        self.addCleanup(self.con.close)
        p=patch('services.fechas._fecha_operativa',date(2026,12,1)); p.start(); self.addCleanup(p.stop)
        p=patch('services.fechas._modo','demostración'); p.start(); self.addCleanup(p.stop)
        esquema(self.con)
        self.con.execute('DELETE FROM agenda'); self.con.execute('DELETE FROM jornada_visitas'); self.con.execute('DELETE FROM jornada_config'); self.con.execute('DELETE FROM jornada_bloqueos'); self.con.execute('DELETE FROM jornada_solicitudes')
        self.ids=[r[0] for r in self.con.execute('SELECT id_cliente FROM clientes ORDER BY id_cliente LIMIT 3')]
        for cid in self.ids:
            self.con.execute("UPDATE clientes SET disponibilidad_cliente='A coordinar',estado_cliente='Activo' WHERE id_cliente=?",(cid,))
            self.con.execute('UPDATE instalaciones SET lat=?,lon=? WHERE id_instalacion=(SELECT id_instalacion FROM clientes WHERE id_cliente=?)',(*BASE_OPERATIVA,cid))
        self.cliente=get_client(self.ids[0],self.con)
        self.fecha='2026-12-09'

    def agendar_pm(self):
        s=solicitar(self.con,self.ids[1],self.fecha,'Tarde',60,'Visita técnica','Teléfono')
        return responder(self.con,s,'Aceptada')

    def test_mejora_y_no_modifica_agenda(self):
        self.agendar_pm()
        antes=[tuple(r) for r in self.con.execute('SELECT * FROM agenda')]
        r=optimizar_jornadas(self.con,self.cliente,self.fecha,60,'Mañana',dias=14,motivo='Mantención vencida')
        self.assertEqual(r['primera']['jornada'],'Mañana')
        self.assertEqual(r['mejor']['jornada'],'Tarde')
        self.assertEqual(r['mejor']['fecha'],self.fecha)
        self.assertEqual(r['primera']['objetivo'],100); self.assertEqual(r['mejor']['objetivo'],65)
        self.assertEqual(r['mejor']['objetivo'],min(x['objetivo'] for x in r['alternativas']))
        self.assertEqual(sugerir_jornada(self.con,self.cliente,self.fecha,60,'Mañana',dias=14,motivo='Mantención vencida'),(self.fecha,'Tarde'))
        self.assertEqual(antes,[tuple(r) for r in self.con.execute('SELECT * FROM agenda')])

    def test_bloqueo_y_preferencia(self):
        self.agendar_pm()
        self.con.execute('INSERT INTO jornada_bloqueos VALUES (?,?)',(self.fecha,'Tarde'))
        r=optimizar_jornadas(self.con,self.cliente,self.fecha,60,'Mañana',dias=0)
        self.assertEqual(r['mejor']['jornada'],'Mañana')
        self.con.execute("UPDATE clientes SET disponibilidad_cliente='Lunes a viernes · tarde' WHERE id_cliente=?",(self.ids[0],))
        self.assertIsNone(optimizar_jornadas(self.con,get_client(self.ids[0],self.con),self.fecha,60,dias=0))

    def test_candidata_sin_coordenadas(self):
        self.con.execute('UPDATE instalaciones SET lat=NULL WHERE id_instalacion=?',(self.cliente['id_instalacion'],))
        self.assertFalse(capacidad(self.con,self.fecha,'Mañana',self.ids[0],60)['factible'])
        self.assertIsNone(optimizar_jornadas(self.con,self.cliente,self.fecha,60,dias=2))

    def test_espera_prioridad(self):
        # Same coordinate as another visit, distant from base, allows saving a long trip by waiting one day.
        for cid in self.ids[:2]:
            self.con.execute('UPDATE instalaciones SET lat=?,lon=? WHERE id_instalacion=(SELECT id_instalacion FROM clientes WHERE id_cliente=?)',(-33.16,-71.45,cid))
        d='2026-12-10'; s=solicitar(self.con,self.ids[1],d,'Mañana',30,'Prueba','Teléfono'); responder(self.con,s,'Aceptada')
        a=optimizar_jornadas(self.con,self.cliente,self.fecha,30,dias=1,motivo='Mantención próxima')
        b=optimizar_jornadas(self.con,self.cliente,self.fecha,30,dias=1,motivo='Interrupción de generación')
        self.assertEqual(a['mejor']['fecha'],d); self.assertEqual(b['mejor']['fecha'],self.fecha)

    def test_reprogramacion_excluye_original_y_preserva_registro(self):
        vid=self.agendar_pm(); c=get_client(self.ids[1],self.con)
        r=optimizar_jornadas(self.con,c,self.fecha,60,'Tarde',vid,dias=1)
        self.assertIsNotNone(r)
        self.assertEqual(capacidad(self.con,self.fecha,'Tarde',self.ids[1],60,vid)['n'],1)
        self.assertEqual(self.con.execute('SELECT fecha FROM agenda WHERE id_visita=?',(vid,)).fetchone()[0],self.fecha)

if __name__=='__main__': unittest.main()
