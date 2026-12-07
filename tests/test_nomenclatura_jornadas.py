"""Pruebas sin SMTP ni modificaciones de la base operativa."""
import hashlib
import json
import sqlite3
import unittest
from datetime import date
from email.message import EmailMessage
from unittest.mock import patch
from database import connection
from services.nomenclatura_jornadas import (
    jornada_visible, opciones_jornadas, opciones_preferencias, preferencia_visible,
    evento_visible, respuesta_visible, valor_personal_visible,
)
from services.capacidad_jornadas import esquema, opciones_fecha, etiqueta_visita, evaluar_jornada, solicitar
from services.gestion_comunicaciones import preparar_esquema
from services.plantillas_correo_solar import plantilla
from services.confirmacion_visitas import plantilla_confirmacion
from services.gmail_operativo import esquema_gmail, _datos, interpretar, aplicar_respuesta


class Nomenclatura(unittest.TestCase):
    def test_etiquetas_y_valores(self):
        self.assertEqual(jornada_visible('Mañana'), 'Jornada AM')
        self.assertEqual(jornada_visible('Tarde', compacto=True), 'PM')
        self.assertEqual(jornada_visible('Remota'), 'Remota')
        self.assertEqual(jornada_visible('Día completo'), 'Día completo')
        self.assertEqual(opciones_jornadas(['Mañana','Tarde']), [
            {'label':'Jornada AM','value':'Mañana'}, {'label':'Jornada PM','value':'Tarde'}])
        self.assertEqual(jornada_visible('Tarde', inicio='15:00', fin='18:00'), 'Jornada PM · 15:00–18:00')

    def test_preferencias_y_edicion(self):
        v='Lunes a viernes · mañana'
        self.assertEqual(opciones_preferencias([v]), [{'label':'Lunes a viernes · Jornada AM','value':v}])
        self.assertEqual(preferencia_visible('A coordinar'), 'A coordinar')
        self.assertEqual(valor_personal_visible('name','Mañana'), 'Mañana')
        self.assertEqual(valor_personal_visible('perfil-disponibilidad_cliente',v), 'Lunes a viernes · Jornada AM')

    def test_historial_controlado(self):
        self.assertEqual(evento_visible('Agenda','Solicitud preparada','2026-12-10 · Mañana · Llamar mañana'), '2026-12-10 · Jornada AM · Llamar mañana')
        self.assertEqual(evento_visible('Agenda','Respuesta a solicitud','Aceptada: 2026-12-10 Tarde'), 'Aceptada: 2026-12-10 Jornada PM')
        self.assertEqual(evento_visible('Agenda','Visita reprogramada','Fecha anterior: Lunes 07/12/2026 · Mañana (08:30). Nueva fecha: Jueves 10/12/2026 · Tarde (14:00). Aceptación registrada.'), 'Fecha anterior: Lunes 07/12/2026 · Jornada AM (08:30). Nueva fecha: Jueves 10/12/2026 · Jornada PM (14:00). Aceptación registrada.')
        self.assertIn('Jornada AM / 90 min', evento_visible('Comunicación','Solicitud modificada','Anterior: 2026-12-10 / Mañana / 90 min / Prueba / Correo. Nueva: 2026-12-11 / Tarde / 90 min / Prueba / Correo.'))
        self.assertEqual(respuesta_visible('Visita VIS0053 confirmada para 10/12/2026, jornada de mañana.'), 'Visita VIS0053 confirmada para 10/12/2026, Jornada AM.')
        for cat,titulo in [('Cliente','Nota'), ('Agenda','Observación')]:
            self.assertEqual(evento_visible(cat,titulo,'Mañana llamar por la tarde.'),'Mañana llamar por la tarde.')
        self.assertEqual(respuesta_visible('Mañana llamar al cliente.'),'Mañana llamar al cliente.')

    def test_plantillas(self):
        token='a'*24
        asunto, texto, html=plantilla(nombre='Prueba', motivo='Mantención vencida', fecha='10/12/2026', jornada='Mañana',inicio='09:00',fin='12:30',token=token)
        self.assertIn(f'[SM-{token}]',asunto)
        for cuerpo in (texto,html):
            self.assertIn('Jornada AM, entre las 09:00 y las 12:30',cuerpo)
        self.assertIn('SM-RESP',html)
        _, texto, html=plantilla_confirmacion({'nombre_completo':'Prueba'}, {'fecha':'2026-12-10','jornada':'Tarde','motivo':'Prueba','visita':'VIS0053'}, '15:00','18:00')
        for cuerpo in (texto,html):
            self.assertIn('Jornada PM · 15:00–18:00',cuerpo)
        _, texto, html=plantilla(nombre='Prueba',motivo='Sin comunicación',remota=True,jornada='Remota')
        self.assertNotIn('Jornada AM',texto+html)

    def test_configuracion_y_respuesta_antigua(self):
        con=sqlite3.connect(':memory:'); con.row_factory=sqlite3.Row
        try:
            with connection() as origen: origen.backup(con)
            esquema(con); preparar_esquema(con); esquema_gmail(con)
            d=date(2026,12,10)
            cid=con.execute("SELECT id_cliente FROM clientes ORDER BY id_cliente LIMIT 1").fetchone()[0]
            con.execute("UPDATE clientes SET disponibilidad_cliente='Lunes a viernes · mañana',estado_cliente='Activo' WHERE id_cliente=?",(cid,))
            con.execute('DELETE FROM agenda WHERE fecha=?',(str(d),))
            con.execute('DELETE FROM jornada_bloqueos WHERE fecha=?',(str(d),))
            con.execute('INSERT OR REPLACE INTO jornada_config VALUES (?,?,?,?,?,?)',(d.weekday(),'Mañana',1,'09:00','12:30',3))
            self.assertEqual(opciones_fecha(con,d)[0],{'label':'Jornada AM · 09:00–12:30','value':'Mañana'})
            from database import get_client
            with patch('services.fechas._modo','demostración'), patch('services.fechas._fecha_operativa',date(2026,12,1)):
                self.assertFalse(evaluar_jornada(con,get_client(cid,con),d,'Tarde',60)[0])
                sid=solicitar(con,cid,d,'Mañana',60,'Prueba','Correo')
                r=con.execute('SELECT * FROM jornada_solicitudes WHERE id=?',(sid,)).fetchone()
                self.assertEqual(r['jornada'],'Mañana')
                _, firma=_datos(con,r)
                firma_previa=hashlib.sha256(json.dumps([cid,str(d),'Mañana',60,'Prueba','Correo',None,'09:00','12:30',[]],ensure_ascii=False).encode()).hexdigest()
                self.assertEqual(firma,firma_previa)
                token='b'*24; destino='prueba@gmail.com'
                con.execute('INSERT INTO gmail_envios VALUES (?,?,?,?,?,?,?,?,?)',(token,sid,destino,firma_previa,'Asunto original','<prueba>','Enviado',0,''))
                msg=EmailMessage(); msg['From']=destino; msg['Subject']=f'SM-RESP {token} SI'; msg.set_content('SI')
                info=interpretar(msg.as_bytes())
                self.assertTrue(aplicar_respuesta(con,info))
                self.assertFalse(aplicar_respuesta(con,info))
                r=con.execute('SELECT * FROM jornada_solicitudes WHERE id=?',(sid,)).fetchone()
                self.assertEqual(r['estado'],'Aceptada')
                self.assertEqual(con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?',(r['visita'],)).fetchone()[0],'Mañana')
                self.assertEqual(etiqueta_visita(r['visita'],'09:00',d,con=con),'Jornada AM · 09:00–12:30')
                self.assertEqual(etiqueta_visita('VIS9999','11:00',d,con=con),'11:00 (anterior)')
                self.assertIn('Jornada AM',con.execute('SELECT detalle FROM gmail_respuestas WHERE token=?',(token,)).fetchone()[0])
                self.assertIn('Jornada AM',con.execute('SELECT texto FROM gmail_confirmaciones WHERE sid=?',(sid,)).fetchone()[0])
        finally:
            con.close()
