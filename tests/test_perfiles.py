import unittest, tempfile, shutil
from pathlib import Path
from unittest.mock import patch
import database
from config import DB
from services.perfiles import duracion, actualizar
class Perfiles(unittest.TestCase):
    def test_migracion(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'prueba.db'; shutil.copy2(DB,path)
            with patch.object(database,'DB',path):
                database.init_db()
                with database.connection() as c:
                    antes=c.execute('SELECT count(*) FROM monitoreo').fetchone()[0]
                    r=c.execute('SELECT * FROM clientes WHERE id_cliente="CLI001"').fetchone()
                    self.assertEqual(r['ubicacion_paneles'],'Sobre techumbre')
                    actualizar(c,'CLI001',{'perfil-dificultad_acceso':'Alta','perfil-calle':'Calle de prueba'})
                database.init_db()
                with database.connection() as c:
                    r=c.execute('SELECT * FROM clientes WHERE id_cliente="CLI001"').fetchone()
                    self.assertEqual(r['calle'],'Calle de prueba'); self.assertEqual(r['duracion_estimada_min'],duracion(5,'Alta'))
                    self.assertEqual(c.execute('SELECT count(*) FROM monitoreo').fetchone()[0],antes)
                    self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
