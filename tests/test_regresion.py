"""Pruebas de regresión sobre una copia temporal de SQLite; no requieren Dash."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import database
from config import DB
from services.agenda import book, check_slot, visit_change
from services.gestion_comunicaciones import register_contact
from services.mantenimientos import register_maintenance
from services.clientes import cartera
from services.fechas import hoy

class Regresion(unittest.TestCase):
    def test_flujo(self):
        self.assertTrue(DB.is_file(), 'Falta la base SQLite original del proyecto')
        with tempfile.TemporaryDirectory() as tmp:
            copia = Path(tmp) / 'prueba.db'
            shutil.copy2(DB, copia)
            with patch.object(database, 'DB', copia):
                database.init_db()
                self.assertFalse(cartera().empty)
                with database.connection() as con:
                    cid = con.execute('SELECT id_cliente FROM clientes ORDER BY id_cliente LIMIT 1').fetchone()[0]
                    from datetime import timedelta
                    fecha = hoy() + timedelta(days=90)
                    while fecha.weekday() >= 5 or con.execute('SELECT 1 FROM agenda WHERE substr(fecha,1,10)=?', (str(fecha),)).fetchone():
                        fecha += timedelta(days=1)
                    vid = book(con, cid, fecha, '09:00')
                    with self.assertRaises(ValueError):
                        check_slot(con, fecha, '09:30')
                    visit_change(con, vid, 'reschedule', fecha, '11:00')
                    visit_change(con, vid, 'cancel')
                    check_slot(con, fecha, '11:00')
                    _, aceptada = register_contact(con, cid, 'Correo', 'Aceptada', fecha, '14:00', 'Prueba')
                    self.assertIsNotNone(aceptada)
                    _, rechazada = register_contact(con, cid, 'Correo', 'Rechazada', fecha, '16:00', 'Prueba')
                    self.assertIsNone(rechazada)
                    anterior = con.execute('SELECT proxima_preventiva FROM estado_mantenimiento WHERE id_cliente=?', (cid,)).fetchone()[0]
                    register_maintenance(con, cid, 'Correctivo', hoy(), 'Prueba', 'Prueba', '', False)
                    posterior = con.execute('SELECT proxima_preventiva FROM estado_mantenimiento WHERE id_cliente=?', (cid,)).fetchone()[0]
                    self.assertEqual(anterior, posterior)
                    register_maintenance(con, cid, 'Preventivo', hoy(), 'Prueba', 'Prueba', '', True)
                    self.assertEqual(con.execute('SELECT ultima_preventiva FROM estado_mantenimiento WHERE id_cliente=?', (cid,)).fetchone()[0], str(hoy()))
                with database.connection() as con:
                    self.assertEqual(con.execute('SELECT estado FROM agenda WHERE id_visita=?', (vid,)).fetchone()[0], 'Cancelada')
                    self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

if __name__ == '__main__':
    unittest.main()
