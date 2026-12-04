import sqlite3
import unittest
from datetime import timedelta
from database import connection
from services.fechas import hoy
from services.gestion_comunicaciones import iniciar, resolver, es_remota, cerrar_visita, enlaces_prueba

class Comunicaciones(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(':memory:'); self.con.row_factory=sqlite3.Row
        with connection() as source: source.backup(self.con)
        # Escenario controlado, independiente de decisiones previas de la demo.
        self.con.execute('DELETE FROM gestion_alertas')
        if self.con.execute("SELECT 1 FROM sqlite_master WHERE name='jornada_solicitudes'").fetchone():
            # Conservar los IDs y sus relaciones históricas; liberar solo las pendientes en la copia.
            self.con.execute("UPDATE jornada_solicitudes SET estado='Cancelada' WHERE estado='Pendiente'")
    def tearDown(self): self.con.close()
    def test_remota(self):
        c=self.con
        a=c.execute("SELECT id_alerta,id_cliente FROM alertas WHERE estado='Activa' AND tipo_alerta='Sin comunicación' LIMIT 1").fetchone()
        before=c.execute('SELECT count(*) FROM agenda').fetchone()[0]
        sid=iniciar(c,a['id_cliente'],[a['id_alerta']],True,None,None,None,'','Correo')
        self.assertTrue(es_remota(c,sid))
        self.assertIsNone(resolver(c,sid,'Conectividad restablecida'))
        self.assertEqual(before,c.execute('SELECT count(*) FROM agenda').fetchone()[0])
    def test_conjunta(self):
        c=self.con
        cid=c.execute("SELECT id_cliente FROM alertas WHERE estado='Activa' AND tipo_alerta='Bajo rendimiento' AND id_cliente IN (SELECT id_cliente FROM alertas WHERE estado='Activa' AND tipo_alerta LIKE 'Mantención%') LIMIT 1").fetchone()[0]
        aids=[r[0] for r in c.execute("SELECT id_alerta FROM alertas WHERE id_cliente=? AND estado='Activa' AND (tipo_alerta='Bajo rendimiento' OR tipo_alerta LIKE 'Mantención%')",(cid,))]
        c.execute("UPDATE clientes SET disponibilidad_cliente='A coordinar',estado_cliente='Activo' WHERE id_cliente=?",(cid,))
        d=hoy()+timedelta(days=30)
        while d.weekday()>=5:d+=timedelta(days=1)
        sid=iniciar(c,cid,aids,False,d,'Mañana',90,'','Correo')
        self.assertEqual(len(aids),c.execute('SELECT count(*) FROM solicitud_casos WHERE sid=?',(sid,)).fetchone()[0])
        vid=resolver(c,sid,'Aceptada'); self.assertTrue(vid)
        cerrar_visita(c,vid,'Preventivo')
        self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
    def test_destino(self):
        self.assertTrue(enlaces_prueba('test@example.invalid','Mensaje').startswith('mailto:'))
        with self.assertRaises(ValueError): enlaces_prueba('', 'Mensaje')

    def test_gmail_editable(self):
        from services.gestion_comunicaciones import enlace_contacto
        from urllib.parse import urlparse, parse_qs
        url=enlace_contacto('Correo','compa@gmail.com','Visita técnica','Hola & gracias')
        q=parse_qs(urlparse(url).query)
        self.assertEqual(q['to'],['compa@gmail.com'])
        self.assertEqual(q['su'],['Visita técnica'])
        self.assertEqual(q['body'],['Hola & gracias'])
        with self.assertRaises(ValueError): enlace_contacto('Correo','x@example.invalid','Prueba','Hola')
        self.assertTrue(enlace_contacto('WhatsApp','+56912345678','','Hola').startswith('https://wa.me/56912345678?'))
