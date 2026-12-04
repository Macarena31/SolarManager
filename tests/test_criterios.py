import unittest
import pandas as pd
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch
import database
from config import DB
from services.gestion_recomendaciones import criterio_actual, aplicar_criterio, vista_previa, guardar_decision
from components.graficos import energy_fig, rendimiento_fig


class Criterios(unittest.TestCase):
    def test_aplicacion(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'copy.db'
            shutil.copy2(DB,db)
            with patch.object(database,'DB',db):
                old,new=vista_previa(40,7)
                before=database.read('alertas')
                monitoreo_antes=database.read('monitoreo')
                other=before[~before.tipo_alerta.eq('Bajo rendimiento')].reset_index(drop=True)
                if old:
                    aid=next(iter(old.values())).id_alerta
                    with database.connection() as con:
                        guardar_decision(con,aid,'En seguimiento','Prueba de conservación')
                self.assertEqual(aplicar_criterio(40,7),(len(new.keys()-old.keys()),len(old.keys()-new.keys())))
                self.assertEqual(criterio_actual(),(40,7))
                self.assertEqual(aplicar_criterio(40,7),(0,0))
                after=database.read('alertas')
                self.assertTrue(other.equals(after[~after.tipo_alerta.eq('Bajo rendimiento')].reset_index(drop=True)))
                if old:
                    self.assertIn(aid,set(database.read('gestion_alertas').id_alerta))
                pd.testing.assert_frame_equal(database.read('monitoreo'), monitoreo_antes)
                with database.connection() as con:
                    self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0],'ok')

    def test_graficos(self):
        iid=database.read('monitoreo').iloc[0].id_instalacion
        m=database.read_filtered('monitoreo',installation=iid)
        f=energy_fig(iid,data=m,perdida=20)
        self.assertIn('80',next(t.name for t in f.data if 'Umbral' in t.name))
        self.assertFalse(next(t for t in f.data if t.name=='Observada').connectgaps)
        r=rendimiento_fig(iid,m,20,3)
        self.assertEqual(len(r.data[0].x),len(m))
