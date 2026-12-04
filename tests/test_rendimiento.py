import unittest
from unittest.mock import patch
from pandas.testing import assert_frame_equal
from database import read, read_filtered, connection
from services.clientes import cartera
from components.graficos import energy_fig
from recursos_locales import configurar_mapa
import folium


class Rendimiento(unittest.TestCase):
    def test_consulta_individual(self):
        m = read("monitoreo")
        iid = m.iloc[0].id_instalacion
        assert_frame_equal(
            read_filtered("monitoreo", installation=iid).reset_index(drop=True),
            m[m.id_instalacion.eq(iid)].reset_index(drop=True),
        )
        fig = energy_fig(iid)
        self.assertEqual(len(fig.data[0].x), len(m[m.id_instalacion.eq(iid)]))
        self.assertFalse(fig.data[1].connectgaps)
        with connection() as con:
            plan = con.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM monitoreo WHERE id_instalacion=?",
                (iid,),
            ).fetchall()
            self.assertTrue(any("ix_mon" in row[3] for row in plan))

    def test_cartera_individual(self):
        full = cartera()
        for cid in full.id_cliente:
            expected = full[full.id_cliente.eq(cid)].reset_index(drop=True)
            actual = cartera(cid).reset_index(drop=True)

            actual = actual.astype(object).where(actual.notna(), None)
            expected = expected.astype(object).where(expected.notna(), None)

            assert_frame_equal(actual, expected, check_dtype=False)
        with patch("services.clientes.read_filtered", wraps=read_filtered) as spy:
            cartera(full.iloc[0].id_cliente, include_loss=False)
            self.assertFalse(
                any(call.args[0] == "monitoreo" for call in spy.call_args_list)
            )

    def test_recursos_mapa(self):
        m = configurar_mapa(folium.Map())
        folium.CircleMarker([0, 0], popup="Prueba").add_to(m)
        html = m.get_root().render()
        self.assertIn("L.circleMarker", html)
        self.assertIn("leaflet", html.lower())
        self.assertIn("jquery", html.lower())
        self.assertNotIn("awesome-markers", html)
        self.assertNotIn("bootstrap.bundle", html)


if __name__ == "__main__":
    unittest.main()
