import unittest
import pandas as pd
from services.consulta_cartera import datos_cartera, filtrar_cartera, paginar


class ConsultaCartera(unittest.TestCase):
    def test_consulta(self):
        c = datos_cartera()
        self.assertEqual(c.id_cliente.nunique(),len(c))
        if c.empty:
            return
        r = c.iloc[0]
        self.assertEqual(len(filtrar_cartera(c,search=r.id_cliente)),1)
        self.assertTrue(filtrar_cartera(c,town=r.comuna).comuna.eq(r.comuna).all())
        self.assertTrue(filtrar_cartera(c,estado='Activo').estado_cliente.eq('Activo').all())
        power = filtrar_cartera(c,orden='potencia').potencia_mostrada.dropna()
        self.assertTrue(power.is_monotonic_increasing)
        rows,page,pages,start = paginar(c,999,10)
        self.assertEqual(page,pages)
        self.assertLessEqual(len(rows),10)
        self.assertEqual(start+len(rows),len(c))
        self.assertTrue(c.estado_tecnico.map(bool).all())

    def test_vacio(self):
        rows,page,pages,start = paginar(pd.DataFrame(),9,20)
        self.assertTrue(rows.empty)
        self.assertEqual((page,pages,start),(1,1,0))
