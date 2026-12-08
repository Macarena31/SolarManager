import sqlite3
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch
from services.mi_trabajo import estado_sesion, consulta, historial_vacio

class MiTrabajo(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(':memory:'); self.con.row_factory=sqlite3.Row
        self.con.executescript('''CREATE TABLE clientes(id_cliente TEXT,nombre_completo TEXT,comuna TEXT,estado_cliente TEXT);
        INSERT INTO clientes VALUES ('CLI1','Uno','Quilpué','Activo'),('CLI2','Dos','Limache','Activo'),('CLI3','Tres','Quillota','Inactivo');
        CREATE TABLE agenda(id_visita TEXT,id_cliente TEXT,fecha TEXT,hora TEXT,duracion_min INTEGER,estado TEXT);
        INSERT INTO agenda VALUES ('VIS1','CLI1','2026-12-06','11:00',60,'Confirmada'),('VIS2','CLI2','2026-12-10','11:00',60,'Confirmada'),('VIS3','CLI2','2026-12-06','11:00',60,'Realizada');
        CREATE TABLE jornada_solicitudes(id INTEGER,cid TEXT,fecha TEXT,jornada TEXT,estado TEXT);
        INSERT INTO jornada_solicitudes VALUES (1,'CLI1','2026-12-10','Mañana','Pendiente'),(2,'CLI2','2026-12-10','Tarde','Rechazada'),(3,'CLI2','2026-12-10','Remota','Pendiente'),(4,'CLI3','2026-12-10','Tarde','Pendiente');''')
        self.t=datetime(2026,12,8,12,0,tzinfo=ZoneInfo('America/Santiago'))
    def tearDown(self): self.con.close()
    def vista(self,s):
        # Verifica los estados temporales usando la implementación real y la fecha controlada.
        return consulta(self.con,s,momento=self.t)
    def test_recientes_tab_dedupe(self):
        s=estado_sesion({}, {'kind':'client','key':'CLI1|x'}, [{'cid':'CLI1'}],['bitacora'])
        s=estado_sesion(s, {'kind':'client','key':'CLI2'}, [{'cid':'CLI2'}],['visitas'])
        s=estado_sesion(s, {'kind':'client','key':'CLI1'}, [{'cid':'CLI1'}],['monitoreo'])
        self.assertEqual([(r['cid'],r['tab']) for r in s['recientes']],[('CLI1','monitoreo'),('CLI2','visitas')])
        self.assertEqual(estado_sesion(s,{'kind':'client','key':'CLI3'},[{'cid':'CLI1'}],['propiedad']),s)
    def test_limite(self):
        s={}
        for i in range(12):
            cid=str(i); s=estado_sesion(s,{'kind':'client','key':cid},[{'cid':cid}],['propiedad'])
        self.assertEqual(len(s['recientes']),8); self.assertEqual(s['recientes'][0]['cid'],'11')
    def test_pendientes_reales_y_sin_cambios(self):
        _,p,c=self.vista({}); self.assertIsNone(c)
        self.assertEqual({r['key'] for r in p},{'VIS1','1','3'})
        self.assertEqual(self.con.execute('SELECT estado FROM agenda WHERE id_visita="VIS1"').fetchone()[0],'Confirmada')
    def test_continuar_sin_duplicar_y_desaparece_al_cerrar(self):
        s=estado_sesion({}, {'kind':'respuesta-jornada','key':'1'},[],[])
        _,p,c=self.vista(s); self.assertEqual(c['key'],'1'); self.assertNotIn('1',[r['key'] for r in p])
        self.con.execute('UPDATE jornada_solicitudes SET estado="Rechazada" WHERE id=1')
        self.assertIsNone(self.vista(s)[2])
    def test_ultima_gestion_recuperable(self):
        s=estado_sesion({}, {'kind':'respuesta-jornada','key':'3'},[],[])
        s=estado_sesion(s,{'kind':'visita-detalle','key':'VIS2'},[],[])
        self.assertEqual(self.vista(s)[2]['key'],'3')
        s=estado_sesion(s,{'kind':'maintenance','key':'CLI1|VIS1'},[],[])
        self.assertEqual(self.vista(s)[2]['key'],'VIS1')
    def test_ficha_archivada_y_borrada(self):
        s=estado_sesion({}, {'kind':'client','key':'CLI3'},[{'cid':'CLI3'}],['alertas'])
        self.assertTrue(self.vista(s)[0][0]['archivada'])
        self.con.execute('DELETE FROM clientes WHERE id_cliente="CLI3"')
        self.assertEqual(self.vista(s)[0],[])

    def test_visitas_recientes_confirmadas_realizadas_y_dedupe(self):
        s=estado_sesion({}, {'kind':'visita-detalle','key':'VIS2|calendario'},[],[])
        s=estado_sesion(s, {'kind':'visita-detalle','key':'VIS3|historial'},[],[])
        s=estado_sesion(s, {'kind':'visita-detalle','key':'VIS2|mi-trabajo-reciente'},[],[])
        r,p,c=self.vista(s)
        self.assertEqual([(x['key'],x['estado']) for x in r], [('VIS2','Confirmada'),('VIS3','Realizada')])
        self.assertFalse(any(x['key'] in ('VIS2','VIS3') for x in p))
        self.assertIsNone(c)

    def test_visitas_recientes_mismo_cliente_y_estado_actual(self):
        s=estado_sesion({}, {'kind':'visita-detalle','key':'VIS2'},[],[])
        s=estado_sesion(s, {'kind':'visita-detalle','key':'VIS3'},[],[])
        s=estado_sesion(s, {'kind':'client','key':'CLI2'},[{'cid':'CLI2'}],['visitas'])
        self.con.execute("UPDATE agenda SET estado='Cancelada' WHERE id_visita='VIS2'")
        r,_,_=self.vista(s)
        self.assertEqual(r[0]['tab'],'visitas')
        self.assertEqual([(x['key'],x['estado']) for x in r[1:]], [('VIS3','Realizada'),('VIS2','Cancelada')])
        self.con.execute("DELETE FROM agenda WHERE id_visita='VIS2'")
        self.assertEqual(len(self.vista(s)[0]),2)

    def test_migracion_sesion_y_limite_visitas(self):
        s={'recientes':[], 'referencias':[{'kind':'visita-detalle','key':'VIS2'}]}
        self.assertEqual(self.vista(s)[0][0]['key'],'VIS2')
        s=estado_sesion(s,None,[],[])
        self.assertEqual(s['visitas_recientes'],['VIS2'])
        for i in range(12):
            s=estado_sesion(s,{'kind':'visita-detalle','key':'VIS'+str(i)},[],[])
        self.assertEqual(len(s['visitas_recientes']),8)
        self.assertEqual(s['visitas_recientes'][0],'VIS11')

    def test_gestiones_recientes_resultado_y_estado_actual(self):
        s=estado_sesion({}, {'kind':'respuesta-jornada','key':'1'},[],[])
        s=estado_sesion(s, {'kind':'resultado-solicitud','key':'2|notificacion'},[],[])
        s=estado_sesion(s, {'kind':'resultado-solicitud','key':'1'},[],[])
        self.assertEqual(s['gestiones_recientes'],['1','2'])
        self.con.execute("UPDATE jornada_solicitudes SET estado='Aceptada' WHERE id=1")
        r,p,c=self.vista(s)
        self.assertEqual([(x['key'],x['kind'],x['estado']) for x in r],
            [('1','resultado-solicitud','Aceptada'),('2','resultado-solicitud','Rechazada')])
        self.assertIsNone(c)
        self.assertNotIn('1',[x['key'] for x in p])
        self.con.execute('DELETE FROM jornada_solicitudes WHERE id=2')
        self.assertEqual(len(self.vista(s)[0]),1)

    def test_limpiar_historial_no_borra_pendientes(self):
        s=estado_sesion({}, {'kind':'respuesta-jornada','key':'1'},[],[])
        s=estado_sesion(s, {'kind':'visita-detalle','key':'VIS1'},[],[])
        s=estado_sesion(s, {'kind':'client','key':'CLI1'},[{'cid':'CLI1'}],['bitacora'])
        self.assertTrue(self.vista(s)[0])
        r,p,c=self.vista(historial_vacio())
        self.assertEqual(r,[]); self.assertIsNone(c)
        self.assertEqual({x['key'] for x in p},{'VIS1','1','3'})
        self.assertEqual(self.con.execute('SELECT COUNT(*) FROM jornada_solicitudes').fetchone()[0],4)
        self.assertEqual(self.con.execute('SELECT COUNT(*) FROM agenda').fetchone()[0],3)

    def test_migracion_y_limite_gestiones(self):
        s={'referencias':[{'kind':'respuesta-jornada','key':'1'}]}
        self.assertEqual(self.vista(s)[0][0]['key'],'1')
        for i in range(12):
            s=estado_sesion(s,{'kind':'resultado-solicitud','key':str(i)},[],[])
        self.assertEqual(s['gestiones_recientes'],[str(i) for i in range(11,3,-1)])

if __name__=='__main__': unittest.main()
