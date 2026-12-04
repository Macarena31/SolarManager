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
