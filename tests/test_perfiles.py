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

    def test_alta_tecnica_y_monitoreo(self):
        from datetime import date, datetime, timedelta
        from services.clientes import add_client, catalogo_equipos, datos_cartera
        from services.generacion_energetica import ZONA
        from services.monitoreo_vivo import actualizar as tick, instalaciones
        from services.fechas import fecha_visible
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'alta.db'; shutil.copy2(DB,path)
            with patch.object(database,'DB',path):
                with database.connection() as c:
                    total=c.execute('SELECT count(*) FROM clientes').fetchone()[0]
                    cierre=date.fromisoformat(c.execute('SELECT max(fecha) FROM monitoreo').fetchone()[0])
                    dia=cierre+timedelta(days=1)
                    p, i=catalogo_equipos(c)
                    self.assertIn('P01',p); self.assertIn('I13',i)
                    f={'name':'Prueba sintética','comuna':'Quilpué','email':'prueba@example.invalid',
                       'phone':'','lat':-33.05,'lon':-71.45,'install-date':str(dia),
                       'perfil-calle':'Referencia sintética','perfil-numero_sintetico':'51',
                       'perfil-ubicacion_paneles':'Sobre techumbre','perfil-dificultad_acceso':'Media',
                       'perfil-disponibilidad_cliente':'Lunes a viernes · tarde','perfil-canal_preferido':'Correo',
                       'alta-panel':'P01','alta-inversor':'I13','panels':12,'alta-orientacion':'Norte','alta-inclinacion':30}
                    with patch('services.clientes.hoy',return_value=dia), patch('services.mantenimientos.hoy',return_value=dia):
                        for cambios in ({'alta-panel':'no-existe'}, {'panels':2.5}, {'lat':None}, {'alta-inclinacion':91}):
                            with self.assertRaises(ValueError): add_client(c,{**f,**cambios})
                        self.assertEqual(c.execute('SELECT count(*) FROM clientes').fetchone()[0],total)
                        cid=add_client(c,f)
                    r=c.execute('SELECT * FROM instalaciones JOIN clientes USING(id_instalacion) WHERE id_cliente=?',(cid,)).fetchone()
                    iid=r['id_instalacion']
                    self.assertAlmostEqual(r['potencia_dc_kwp'],6.6)
                    self.assertAlmostEqual(r['ratio_dc_ac'],1.32)
                    self.assertEqual(r['coef_temp_potencia'],p['P01']['coef_temp_potencia'])
                    self.assertEqual(r['eficiencia_eu_pct'],i['I13']['eficiencia_eu_pct'])
                    self.assertEqual(r['duracion_estimada_min'],105)
                    self.assertEqual(r['estado_cliente'],'Activo')
                    self.assertIsNone(r['n_strings'])
                    self.assertTrue(any(x['id_instalacion']==iid for x in instalaciones(c)))
                    self.assertEqual(c.execute('SELECT count(*) FROM monitoreo WHERE id_instalacion=?',(iid,)).fetchone()[0],0)
                    self.assertEqual(c.execute('SELECT count(*) FROM mantenimientos WHERE id_cliente=?',(cid,)).fetchone()[0],0)
                    self.assertEqual(c.execute('SELECT estado_preventivo FROM estado_mantenimiento WHERE id_cliente=?',(cid,)).fetchone()[0],'Al día')
                self.assertIn(cid,set(datos_cartera().id_cliente))
                # Tick real del emulador, sobre la copia y con hora controlada.
                tick(datetime(dia.year,dia.month,dia.day,13,0,tzinfo=ZONA))
                with database.connection() as c:
                    muestra=c.execute('SELECT * FROM telemetria_simulada WHERE id_instalacion=?',(iid,)).fetchone()
                    self.assertIsNotNone(muestra)
                    self.assertGreater(muestra['potencia_esperada_kw'],0)
                    self.assertEqual(c.execute('SELECT count(*) FROM monitoreo WHERE id_instalacion=?',(iid,)).fetchone()[0],0)
                siguiente=dia+timedelta(days=2)
                tick(datetime(siguiente.year,siguiente.month,siguiente.day,13,0,tzinfo=ZONA))
                with database.connection() as c:
                    dias=c.execute('SELECT fecha FROM monitoreo WHERE id_instalacion=? ORDER BY fecha',(iid,)).fetchall()
                    self.assertEqual([r[0] for r in dias],[str(dia+timedelta(days=1))])
                    self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(fecha_visible('2026-12-04'),'Viernes 04/12/2026')

    def test_geocodificacion_direcciones(self):
        from services.clientes import interpretar_direcciones, fuente_direccion
        import json
        def feature(tipo, numero=None, ciudad='Quilpué', pais='CL', coords=None):
            return {'properties': {'type':tipo, 'countrycode':pais, 'city':ciudad,
                    'street':'Calle Ejemplo' if tipo=='house' else None,
                    'name':'Calle Ejemplo', 'housenumber':numero},
                    'geometry':{'type':'Point','coordinates':coords or [-71.45,-33.05]}}
        datos={'features':[feature('street'), feature('house','51'), feature('house','52'),
                           feature('house','51','Villa Alemana'), feature('house','51',pais='AR'),
                           feature('house','51',coords=[999,-33]), feature('house','51')]}
        r=interpretar_direcciones(datos,'Quilpué','51')
        self.assertEqual(len(r),1) # misma ubicación exacta/aproximada deduplicada
        self.assertTrue(r[0]['exacta'])
        a=interpretar_direcciones({'features':[feature('street')]},'Quilpué','51')[0]
        self.assertFalse(a['exacta']); self.assertEqual(a['numero'],'51')
        f={'comuna':'Quilpué','perfil-calle':a['calle'],'perfil-numero_sintetico':'51',
           'lat':a['lat'],'lon':a['lon'],'alta-fuente-ubicacion':json.dumps(a)}
        self.assertIn('aproximación',fuente_direccion(f))
        self.assertEqual(fuente_direccion({**f,'perfil-numero_sintetico':'52'}),'Registro manual')
        self.assertEqual(fuente_direccion({**f,'lat':None}),'Registro manual')

    def test_busqueda_direccion_respaldo_y_error(self):
        from services.clientes import buscar_direcciones
        from unittest.mock import Mock
        import requests
        vacio=Mock(); vacio.json.return_value={'features':[]}
        calle=Mock(); calle.json.return_value={'features':[{'properties':{'countrycode':'CL','city':'Quilpué','type':'street','name':'Calle Ejemplo'},'geometry':{'type':'Point','coordinates':[-71.45,-33.05]}}]}
        with patch('requests.get',side_effect=[vacio,calle]) as get:
            resultado=buscar_direcciones('Quilpué','Calle Ejemplo','51')
            self.assertEqual(get.call_count,2)
            self.assertFalse(resultado[0]['exacta'])
            self.assertEqual(get.call_args_list[0].kwargs['params'],
                             {'q':'Calle Ejemplo 51, Quilpué, Chile','limit':5})
            self.assertEqual(get.call_args.kwargs['params'],
                             {'q':'Calle Ejemplo, Quilpué, Chile','limit':5})
            self.assertEqual(get.call_args.kwargs['headers']['User-Agent'],
                             'SolarManager-UV/1.0 (solar.manager.contacto@gmail.com)')
            self.assertEqual(get.call_args.kwargs['timeout'],15)
        with patch('requests.get',side_effect=requests.Timeout):
            with self.assertRaisesRegex(ValueError,'No se pudo consultar'):
                buscar_direcciones('Quilpué','Calle Ejemplo','51')
        with patch('requests.get') as get:
            with self.assertRaises(ValueError): buscar_direcciones('','',None)
            get.assert_not_called()

    def test_cambio_direccion_invalida_seleccion(self):
        from services.clientes import clave_direccion, transicion_direccion, seleccion_corresponde_direccion
        import json
        actual = clave_direccion('Viña del Mar', 'Av Libertad', '500')
        r = dict(comuna='Viña del Mar', calle='Avenida Libertad', numero='500',
                 lat=-33.0225238, lon=-71.5514379, exacta=False)
        modo, estado, _ = transicion_direccion(None, actual, 'buscar')
        self.assertEqual(modo, 'buscar')
        estado['resultados'] = [r]
        modo, elegido, dato = transicion_direccion(estado, actual, 'seleccionar', '0')
        self.assertEqual(modo, 'seleccionar')
        self.assertEqual(dato, r)
        canonica = clave_direccion(r['comuna'], r['calle'], r['numero'])
        self.assertEqual(elegido['direccion'], canonica)
        self.assertEqual(transicion_direccion(elegido, canonica, 'editar')[0], 'ignorar')
        for cambio in (['Quilpué', canonica[1], canonica[2]],
                       [canonica[0], '', canonica[2]],
                       [canonica[0], canonica[1], '501']):
            modo, limpio, dato = transicion_direccion(elegido, cambio, 'editar')
            self.assertEqual(modo, 'limpiar')
            self.assertEqual(limpio['resultados'], [])
            self.assertIsNone(dato)
            self.assertEqual(transicion_direccion(limpio, cambio, 'seleccionar', '0')[0], 'ignorar')
            self.assertEqual(transicion_direccion(elegido, cambio, 'seleccionar', '0')[0], 'limpiar')
        self.assertEqual(transicion_direccion(elegido, canonica, 'seleccionar', '-1')[0], 'ignorar')
        self.assertEqual(transicion_direccion(elegido, canonica, 'buscar')[1]['resultados'], [])
        f = {'comuna': r['comuna'], 'perfil-calle': r['calle'], 'perfil-numero_sintetico': r['numero'],
             'lat': r['lat'], 'lon': r['lon'], 'alta-fuente-ubicacion': json.dumps(r)}
        self.assertTrue(seleccion_corresponde_direccion(f))
        self.assertTrue(seleccion_corresponde_direccion({**f, 'lat': -33.02}))
        self.assertFalse(seleccion_corresponde_direccion({**f, 'perfil-numero_sintetico': '501'}))

    def test_conservar_coordenadas_direccion_editada(self):
        import json
        from services.clientes import (clave_direccion, referencia_coordenadas_manual,
                                      referencia_anterior, seleccion_corresponde_direccion,
                                      fuente_direccion, add_client)
        anterior = clave_direccion('Viña del Mar', 'Avenida Libertad', '500')
        actual = clave_direccion('Viña del Mar', 'Avenida Libertad', '600')
        lat, lon = -33.0225238, -71.5514379
        meta = json.dumps(dict(comuna=anterior[0], calle=anterior[1], numero=anterior[2],
                               lat=lat, lon=lon, exacta=True))
        estado = {'direccion': anterior, 'resultados': []}
        f = {'comuna': actual[0], 'perfil-calle': actual[1], 'perfil-numero_sintetico': actual[2],
             'lat': lat, 'lon': lon, 'name': 'Prueba', 'alta-fuente-ubicacion': meta}
        self.assertEqual(referencia_anterior(meta, estado, actual, lat, lon), meta)
        self.assertFalse(seleccion_corresponde_direccion(f))
        with database.connection() as c:
            with self.assertRaisesRegex(ValueError, 'verifica y conserva'):
                add_client(c, f)
        manual = referencia_coordenadas_manual(actual, lat, lon)
        f['alta-fuente-ubicacion'] = manual
        self.assertTrue(seleccion_corresponde_direccion(f))
        self.assertEqual(fuente_direccion(f), 'Registro manual')
        self.assertEqual(json.loads(manual)['lat'], lat)
        self.assertEqual(json.loads(manual)['lon'], lon)
        self.assertTrue(json.loads(referencia_anterior('', estado, actual, lat, lon))['manual'])
        self.assertEqual(referencia_anterior('', estado, actual, None, None), '')
        with self.assertRaises(ValueError):
            referencia_coordenadas_manual(actual, None, lon)

    def test_reemplazo_archivo_conserva_historial(self):
        from services.clientes import (reemplazar_ficha, archivar_ficha, editar_personal,
                                       impedimentos_archivo, ficha_para_alta, catalogo_equipos)
        from services.monitoreo_vivo import instalaciones
        from services.mantenimientos import sync_maintenance
        from services.fechas import hoy
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'archivo.db'; shutil.copy2(DB,path)
            with patch.object(database,'DB',path):
                database.init_db()
                with database.connection() as c:
                    cid=next(r[0] for r in c.execute("SELECT id_cliente FROM clientes WHERE estado_cliente='Activo' ORDER BY id_cliente") if not impedimentos_archivo(c,r[0]))
                    original=database.get_client(cid,c)
                    iid=original['id_instalacion']
                    i=dict(c.execute('SELECT * FROM instalaciones WHERE id_instalacion=?',(iid,)).fetchone())
                    # Guardar identidad de todas las filas históricas de energía y mantenciones.
                    historia=[tuple(r) for r in c.execute('SELECT * FROM monitoreo WHERE id_instalacion=?',(iid,))]
                    mant=[tuple(r) for r in c.execute('SELECT * FROM mantenimientos WHERE id_cliente=?',(cid,))]
                    sync_maintenance(c,cid)
                    due=c.execute('SELECT proxima_preventiva FROM estado_mantenimiento WHERE id_cliente=?',(cid,)).fetchone()[0]
                    total=c.execute('SELECT count(*) FROM clientes').fetchone()[0]
                    f={'name':original['nombre_completo'],'email':original['correo'],'phone':original['telefono'],
                       'comuna':original['comuna'],'lat':i['lat'],'lon':i['lon'],'install-date':str(hoy()),
                       'alta-panel':i['id_modelo_panel'],'alta-inversor':i['id_modelo_inversor'],
                       'panels':i['cantidad_paneles']+4,'alta-orientacion':i['orientacion'],
                       'alta-inclinacion':i['inclinacion_grados'],'alta-motivo':'Ampliación de instalación','alta-confirmar':'Sí'}
                    from services.perfiles import EDITABLES
                    f.update({'perfil-'+k: original[k] for k in EDITABLES if k!='estado_cliente'})
                    editar_personal(c,cid,{**f,'name':'Nombre corregido','perfil-calle':'NO cambiar','perfil-estado_cliente':'Inactivo'})
                    self.assertEqual(database.get_client(cid,c)['calle'],original['calle'])
                    self.assertEqual(database.get_client(cid,c)['estado_cliente'],'Activo')
                    with self.assertRaises(ValueError): reemplazar_ficha(c,cid,{**f,'alta-confirmar':'No'})
                    with self.assertRaises(ValueError): reemplazar_ficha(c,cid,{**f,'panels':0})
                    with patch('services.clientes.impedimentos_archivo',return_value=['Visita pendiente']):
                        with self.assertRaises(ValueError): reemplazar_ficha(c,cid,f)
                    with patch('services.clientes.archivar_ficha',side_effect=ValueError('Fallo simulado')):
                        with self.assertRaises(ValueError): reemplazar_ficha(c,cid,f)
                    self.assertEqual(c.execute('SELECT count(*) FROM clientes').fetchone()[0],total)
                    self.assertEqual(database.get_client(cid,c)['estado_cliente'],'Activo')
                    nuevo=reemplazar_ficha(c,cid,f)
                    new=database.get_client(nuevo,c); ni=new['id_instalacion']
                    self.assertEqual(new['ficha_anterior'],cid)
                    self.assertEqual(new['estado_cliente'],'Activo')
                    self.assertEqual(database.get_client(cid,c)['estado_cliente'],'Inactivo')
                    self.assertEqual(c.execute('SELECT cantidad_paneles FROM instalaciones WHERE id_instalacion=?',(ni,)).fetchone()[0],f['panels'])
                    self.assertEqual(c.execute('SELECT proxima_preventiva FROM estado_mantenimiento WHERE id_cliente=?',(nuevo,)).fetchone()[0],due)
                    self.assertEqual([tuple(r) for r in c.execute('SELECT * FROM monitoreo WHERE id_instalacion=?',(iid,))],historia)
                    self.assertEqual([tuple(r) for r in c.execute('SELECT * FROM mantenimientos WHERE id_cliente=?',(cid,))],mant)
                    self.assertEqual(c.execute('SELECT count(*) FROM monitoreo WHERE id_instalacion=?',(ni,)).fetchone()[0],0)
                    self.assertEqual(c.execute('SELECT count(*) FROM mantenimientos WHERE id_cliente=?',(nuevo,)).fetchone()[0],0)
                    self.assertNotIn(iid,{r['id_instalacion'] for r in instalaciones(c)})
                    self.assertIn(ni,{r['id_instalacion'] for r in instalaciones(c)})
                    self.assertEqual(c.execute("SELECT count(*) FROM alertas WHERE id_cliente=? AND estado='Activa'",(cid,)).fetchone()[0],0)
                    sync_maintenance(c,cid)
                    self.assertEqual(c.execute("SELECT count(*) FROM alertas WHERE id_cliente=? AND estado='Activa'",(cid,)).fetchone()[0],0)
                    with self.assertRaises(ValueError): reemplazar_ficha(c,cid,f)
                    with self.assertRaises(ValueError): editar_personal(c,cid,f)
                    self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(ficha_para_alta(nuevo)['cantidad_paneles'],f['panels'])
                with self.assertRaises(ValueError): ficha_para_alta(cid)


    def test_edicion_personal_confirmada_y_recuperacion(self):
        import sqlite3
        from services.clientes import (valores_personales, cambios_personales,
            editar_personal, recuperar_personal, leer_cambios_personales)
        with sqlite3.connect(":memory:") as con:
            con.row_factory = sqlite3.Row
            con.executescript("""
                CREATE TABLE clientes(id_cliente TEXT PRIMARY KEY, id_instalacion TEXT,
                    nombre_completo TEXT, correo TEXT, telefono TEXT, canal_preferido TEXT,
                    disponibilidad_cliente TEXT, estado_cliente TEXT, calle TEXT, duracion_estimada_min INT);
                CREATE TABLE bitacora(id_evento TEXT PRIMARY KEY, id_cliente TEXT, id_instalacion TEXT,
                    fecha TEXT, categoria TEXT, titulo TEXT, detalle TEXT, id_origen TEXT);
                INSERT INTO clientes VALUES ('CLI1','INST1','Andrés Ejemplo Silva','old@example.invalid',
                    '123','Correo','Lunes a viernes · tarde','Activo','Calle 1',135);
            """)
            base = valores_personales(database.get_client('CLI1', con))
            datos = {**base, 'name': 'Andrés Ejemplo'}
            self.assertEqual(list(cambios_personales(base, datos)), ['name'])
            self.assertFalse(cambios_personales(base, base))
            self.assertEqual(valores_personales(database.get_client('CLI1', con)), base)
            with self.assertRaises(ValueError):
                cambios_personales(base, {'name': ''})
            editar_personal(con, 'CLI1', {**datos, 'perfil-calle': 'NO modificar'}, base_esperada=base)
            evento = con.execute('SELECT * FROM bitacora').fetchone()
            self.assertEqual(leer_cambios_personales(evento['detalle'])['name']['antes'], base['name'])
            self.assertFalse(leer_cambios_personales('Evento antiguo sin valores'))
            with self.assertRaises(ValueError):
                editar_personal(con, 'CLI1', {'phone': '456'}, base_esperada=base)
            actual, borrador = recuperar_personal(con, 'CLI1', evento['id_evento'])
            self.assertEqual(borrador, base)
            self.assertEqual(actual, datos)
            self.assertEqual(valores_personales(database.get_client('CLI1', con)), datos)
            editar_personal(con, 'CLI1', borrador, base_esperada=actual)
            r = database.get_client('CLI1', con)
            self.assertEqual(valores_personales(r), base)
            self.assertEqual((r['calle'], r['duracion_estimada_min']), ('Calle 1', 135))
            con.execute("UPDATE clientes SET estado_cliente='Inactivo'")
            with self.assertRaises(ValueError):
                recuperar_personal(con, 'CLI1', evento['id_evento'])

    def test_busqueda_cliente_sin_tildes(self):
        import pandas as pd
        from components.cartera_clientes import opciones_busqueda
        from services.clientes import normalizar
        df = pd.DataFrame([
            {'nombre_completo': 'Andrea Pérez', 'id_cliente': 'CLI1', 'comuna': 'Quilpué', 'estado_cliente': 'Activo'},
            {'nombre_completo': 'Andrés Muñoz', 'id_cliente': 'CLI2', 'comuna': 'Quilpué', 'estado_cliente': 'Activo'},
            {'nombre_completo': 'Andrés Muñoz', 'id_cliente': 'CLI3', 'comuna': 'Quilpué', 'estado_cliente': 'Inactivo'},
        ])
        for q in ('andre', 'ANDRE', 'André'):
            opts = opciones_busqueda(df, 'Activo')
            self.assertEqual({o['value'] for o in opts if normalizar(q) in o['search']}, {'CLI1', 'CLI2'})
            self.assertTrue(any('Andrés Muñoz' in o['label'] for o in opts))
        self.assertEqual(len(opciones_busqueda(df, 'Inactivo')), 1)
        self.assertEqual(len(opciones_busqueda(df, 'Activo', 'Otra')), 0)
