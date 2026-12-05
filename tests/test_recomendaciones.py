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


class ColaOperativa(unittest.TestCase):
    def setUp(self):
        from services.prioridad_operativa import categoria_operativa, situacion
        self.clasificar = categoria_operativa
        self.situacion = situacion
        self.r = pd.Series(dict(id_alerta='ALT1', id_cliente='CLI1', estado='Activa',
                                gestion='Aprobada', estado_cliente='Activo', tipo_alerta='Mantención vencida', nota=''))
        self.agenda = pd.DataFrame(columns=['id_cliente','id_visita','fecha','hora','id_alerta','estado_temporal'])
        self.ctx = (self.agenda, [], {}, {})

    def test_pendiente_cancelada_y_preventiva_parcial(self):
        # Las visitas canceladas no están en el conjunto de reservas vigentes.
        self.assertEqual(self.clasificar(self.r, self.ctx), 'cola-pendientes')
        r=self.r.copy(); r['gestion']='En seguimiento'
        self.assertEqual(self.clasificar(r,self.ctx),'cola-pendientes')

    def test_confirmada_y_visita_pasada(self):
        ag = pd.DataFrame([dict(id_cliente='CLI1', id_visita='VIS1', fecha='2026-12-10', hora='08:30', id_alerta='ALT1', estado_temporal='Confirmada')])
        self.assertEqual(self.clasificar(self.r,(ag,[],{},{})),'cola-agendados')
        ag.loc[0,'estado_temporal']='Pendiente de registrar resultado'
        self.assertEqual(self.clasificar(self.r,(ag,[],{},{})),'cola-agendados')
        ag.loc[0,'id_alerta']='OTRA'
        self.assertEqual(self.clasificar(self.r,(ag,[],{},{})),'cola-pendientes')

    def test_solicitud_no_reserva(self):
        s=dict(id=1,cid='CLI1',estado='Pendiente',aid='ALT1',enviado=True)
        ctx=(self.agenda,[s],{}, {})
        self.assertEqual(self.clasificar(self.r,ctx),'cola-pendientes')
        self.assertEqual(self.situacion(pd.DataFrame([self.r]),ctx)['estado'],'Solicitud pendiente')

    def test_seguimiento_aun_sin_tres_dias(self):
        r=self.r.copy();r['tipo_alerta']='Bajo rendimiento';r['gestion']='En seguimiento'
        self.assertEqual(self.clasificar(r,self.ctx),'cola-seguimiento')
        r['estado']='No vigente'
        ctx=(self.agenda,[],{}, {'ALT1':dict(dias=1,texto='Falta seguimiento diario',mid='MANT1')})
        self.assertEqual(self.clasificar(r,ctx),'cola-seguimiento')
        self.assertIn('1/3',self.situacion(pd.DataFrame([r]),ctx)['antecedente'])
        ctx[3]['ALT1']['dias']=3
        self.assertEqual(self.clasificar(r,ctx),'cola-historial')
        r['estado_cliente']='Inactivo';ctx[3]['ALT1']['dias']=1
        self.assertEqual(self.clasificar(r,ctx),'cola-historial')

    def test_historial_sin_presumir_reparacion(self):
        from services.prioridad_operativa import estado_historico
        r=self.r.copy();r['gestion']='Descartada'
        self.assertEqual(self.clasificar(r,self.ctx),'cola-historial')
        self.assertIn('Descartada',estado_historico(r))
        r['gestion']='Atendida';self.assertIn('alerta técnica aún activa',estado_historico(r))
        r['gestion']='Pendiente';r['estado']='No vigente'
        self.assertEqual(self.clasificar(r,self.ctx),'cola-historial')
        self.assertIn('No vigente',estado_historico(r))

    def test_fuente_coordenadas_heredada(self):
        from services.clientes import referencia_coordenadas_existente, fuente_direccion
        origen='Photon / OpenStreetMap (número coincidente)'
        f={'comuna':'Quilpué','perfil-calle':'Calle A','perfil-numero_sintetico':'51','lat':-33.0,'lon':-71.4}
        f['alta-fuente-ubicacion']=referencia_coordenadas_existente(['Quilpué','Calle A','51'],-33.0,-71.4,origen)
        self.assertEqual(fuente_direccion(f),origen)
        self.assertEqual(fuente_direccion({**f,'lat':-33.1}),'Registro manual')
        self.assertEqual(fuente_direccion({**f,'perfil-numero_sintetico':'52'}),'Registro manual')

    def test_reprogramacion_trazable(self):
        import sqlite3
        from datetime import timedelta
        from services.capacidad_jornadas import capacidad, solicitar, responder, esquema
        from services.fechas import hoy, fecha_visible
        with database.connection() as source:
            con=sqlite3.connect(':memory:'); con.row_factory=sqlite3.Row; source.backup(con)
        try:
            esquema(con)
            cid=con.execute('SELECT id_cliente FROM clientes ORDER BY id_cliente LIMIT 1').fetchone()[0]
            con.execute("UPDATE clientes SET disponibilidad_cliente='A coordinar',estado_cliente='Activo' WHERE id_cliente=?",(cid,))
            con.execute("UPDATE jornada_solicitudes SET estado='Cancelada' WHERE cid=? AND estado='Pendiente'",(cid,))
            fechas=[]
            d=hoy()+timedelta(days=40)
            while len(fechas)<2:
                if d.weekday()<5 and capacidad(con,d,'Mañana')['factible'] and capacidad(con,d,'Mañana')['n']==0:
                    fechas.append(d)
                d+=timedelta(days=1)
            a,b=fechas
            sid=solicitar(con,cid,a,'Mañana',60,'Prueba','Correo')
            vid=responder(con,sid,'Aceptada')
            sid=solicitar(con,cid,b,'Mañana',60,'Prueba','Correo',anterior=vid)
            self.assertEqual(capacidad(con,a,'Mañana')['n'],1)
            self.assertEqual(capacidad(con,b,'Mañana')['n'],0)
            self.assertEqual(responder(con,sid,'Aceptada'),vid)
            ev=con.execute("SELECT detalle FROM bitacora WHERE titulo='Visita reprogramada' AND id_origen=?",(vid,)).fetchone()
            self.assertIn(fecha_visible(a),ev[0]);self.assertIn(fecha_visible(b),ev[0])
            self.assertEqual(capacidad(con,a,'Mañana')['n'],0)
            self.assertEqual(capacidad(con,b,'Mañana')['n'],1)
        finally: con.close()
