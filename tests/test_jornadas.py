import sqlite3
import unittest
from datetime import timedelta
from database import connection
from services.fechas import hoy
from services.capacidad_jornadas import capacidad, solicitar, responder, esquema

class Jornadas(unittest.TestCase):
    def test_capacidad_y_respuesta(self):
        with connection() as source:
            con=sqlite3.connect(':memory:'); con.row_factory=sqlite3.Row; source.backup(con)
        try:
            esquema(con)
            d=hoy()+timedelta(days=30)
            while d.weekday()>=5: d+=timedelta(days=1)
            cid=con.execute('SELECT id_cliente FROM clientes LIMIT 1').fetchone()[0]
            con.execute("UPDATE clientes SET disponibilidad_cliente='A coordinar', estado_cliente='Activo' WHERE id_cliente=?",(cid,))
            before=capacidad(con,d,'Mañana')['n']
            sid=solicitar(con,cid,d,'Mañana',90,'Prueba','Correo')
            self.assertEqual(capacidad(con,d,'Mañana')['n'],before)
            vid=responder(con,sid,'Aceptada')
            self.assertTrue(vid)
            self.assertEqual(capacidad(con,d,'Mañana')['n'],before+1)
            with self.assertRaises(ValueError): responder(con,sid,'Aceptada')
            con.execute('INSERT INTO jornada_bloqueos VALUES (?,?)',(str(d),'Tarde'))
            self.assertFalse(capacidad(con,d,'Tarde')['factible'])
        finally: con.close()

    def test_sugerencias_respetan_preferencias_y_bloqueos(self):
        from datetime import date
        from services.capacidad_jornadas import evaluar_jornada, sugerir_jornada
        with connection() as source:
            con = sqlite3.connect(':memory:')
            con.row_factory = sqlite3.Row
            source.backup(con)
        try:
            esquema(con)
            cid = con.execute('SELECT id_cliente FROM clientes ORDER BY id_cliente LIMIT 1').fetchone()[0]
            con.execute("UPDATE clientes SET disponibilidad_cliente='Lunes a viernes · tarde', estado_cliente='Activo' WHERE id_cliente=?", (cid,))
            from database import get_client
            from services import fechas
            from unittest.mock import patch
            cliente = get_client(cid, con)
            # A controlled, empty day in the supported calendar; no real contact or reservation.
            for d in ('2026-12-25', '2026-12-28'):
                con.execute('DELETE FROM agenda WHERE substr(fecha,1,10)=?', (d,))
                con.execute('DELETE FROM jornada_bloqueos WHERE fecha=?', (d,))
            con.execute("DELETE FROM jornada_config WHERE dia IN (0,4)")
            con.execute("DELETE FROM jornada_feriados_habilitados WHERE fecha='2026-12-25'")
            from services.feriados_chile import restriccion_feriado
            with patch.object(fechas, '_modo', 'demostración'), patch.object(fechas, '_fecha_operativa', date(2026,12,1)):
                self.assertTrue(restriccion_feriado(con, date(2026,12,25), 'Tarde', hoy()))
                before = con.execute('SELECT COUNT(*) FROM jornada_solicitudes').fetchone()[0]
                self.assertFalse(evaluar_jornada(con, cliente, '2026-12-28', 'Mañana', 60)[0])
                self.assertEqual(sugerir_jornada(con, cliente, '2026-12-25', 60, dias=7), ('2026-12-28', 'Tarde'))
                self.assertEqual(con.execute('SELECT COUNT(*) FROM jornada_solicitudes').fetchone()[0], before)
        finally:
            con.close()
