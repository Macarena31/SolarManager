import unittest, tempfile, shutil
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import database
from config import DB
from services.gestion_recomendaciones import detectar, casos, guardar_decision


class Recomendaciones(unittest.TestCase):
    def test_reglas(self):
        m = pd.DataFrame(
            {
                "id_instalacion": ["X"] * 9,
                "fecha": pd.date_range("2026-01-01", periods=9),
                "energia_esperada_kwh": [10] * 9,
                "energia_observada_kwh": [8, 8, 8, 0, None, None, 8, 9, 8],
            }
        )
        a = detectar(m, 15, 3)
        self.assertEqual(
            set(a.tipo_alerta),
            {"Bajo rendimiento", "Interrupción de generación", "Sin comunicación"},
        )
        self.assertEqual(
            a.loc[a.tipo_alerta.eq("Bajo rendimiento"), "deteccion"].iloc[0],
            pd.Timestamp("2026-01-03"),
        )
        self.assertEqual(len(detectar(m, 25, 3)), 2)
        self.assertEqual(len(detectar(m, 15, 5)), 2)
        self.assertTrue(detectar(m.iloc[[0, 2, 6]], 15, 3).empty)

    def test_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "copy.db"
            shutil.copy2(DB, p)
            with patch.object(database, "DB", p):
                a = casos()
                aid = a.iloc[0].id_alerta
                self.assertEqual(set(a.id_alerta), set(casos("energia").id_alerta))
                with database.connection() as c:
                    n = c.execute("SELECT count(*) FROM agenda").fetchone()[0]
                    with self.assertRaises(ValueError):
                        guardar_decision(c, aid, "Descartada", "")
                    guardar_decision(c, aid, "Descartada", "Verificación de prueba")
                    self.assertEqual(
                        c.execute("SELECT count(*) FROM agenda").fetchone()[0], n
                    )
                    self.assertEqual(
                        c.execute(
                            "SELECT estado FROM alertas WHERE id_alerta=?", (aid,)
                        ).fetchone()[0],
                        "Activa",
                    )
                self.assertNotIn(aid, set(casos().id_alerta))
                self.assertIn(aid, set(casos(gestion="todas").id_alerta))
