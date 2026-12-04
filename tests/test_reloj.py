"""Prueba del reloj y vencimientos en una copia temporal de SQLite."""
import shutil
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
import database
from reloj_operativo import preparar_reloj, ultima_fecha
from services import fechas
from services.mantenimientos import register_maintenance


class RelojOperativo(unittest.TestCase):
    def test_avance_y_mantenciones(self):
        with tempfile.TemporaryDirectory() as tmp:
            copia = Path(tmp) / 'prueba.db'
            shutil.copy2(database.DB, copia)
            with patch.object(database, 'DB', copia), patch.object(fechas, '_fecha_operativa', fechas.hoy()), patch.object(fechas, '_modo', fechas.modo_reloj()):
                with database.connection() as con:
                    anterior = ultima_fecha(con)
                    monitoreo = con.execute('SELECT count(*) FROM monitoreo').fetchone()[0]
                    cid = con.execute('SELECT id_cliente FROM clientes ORDER BY id_cliente LIMIT 1').fetchone()[0]
                fecha = anterior + timedelta(days=8)
                preparar_reloj(fecha)
                with database.connection() as con:
                    estado = con.execute('SELECT * FROM estado_mantenimiento WHERE id_cliente=?',(cid,)).fetchone()
                    vencimiento = estado['proxima_preventiva']
                    self.assertEqual(estado['dias_para_mantencion'], (fechas.to_date(vencimiento)-fecha).days)
                    self.assertEqual(estado['fecha_referencia'], str(fecha))
                    register_maintenance(con,cid,'Correctivo',fecha,'Prueba','Prueba','',False)
                    self.assertEqual(con.execute('SELECT proxima_preventiva FROM estado_mantenimiento WHERE id_cliente=?',(cid,)).fetchone()[0],vencimiento)
                    register_maintenance(con,cid,'Preventivo',fecha,'Prueba','Prueba','',True)
                    self.assertEqual(con.execute('SELECT ultima_preventiva FROM estado_mantenimiento WHERE id_cliente=?',(cid,)).fetchone()[0],str(fecha))
                    self.assertEqual(con.execute('SELECT count(*) FROM monitoreo').fetchone()[0],monitoreo)
                    self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                    n = con.execute('SELECT count(*) FROM alertas').fetchone()[0]
                self.assertEqual(preparar_reloj(),fecha)
                with database.connection() as con:
                    self.assertEqual(con.execute('SELECT count(*) FROM alertas').fetchone()[0],n)
                with self.assertRaises(ValueError):
                    preparar_reloj(anterior)


if __name__ == '__main__':
    unittest.main()
