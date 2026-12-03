"""Campaña de enero: muchos clientes seguidos y tacos grandes.

Una prueba por cada ayuda al flujo (cuenta del proveedor en bloque, filtro
por motivo, taco declarado al revés, «Siguiente cliente», nombre del Excel,
panel de campaña y menús). Se mira lo que ve el asesor. Datos de prueba: ni
nombres ni NIF reales.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from facturas_excel import clientes
from facturas_excel.app import C_CUENTA, C_GXX, VentanaPrincipal
from facturas_excel.modelo import Factura

_app = QApplication.instance() or QApplication([])

CLIENTE = "12345678Z"
SOCIEDAD = "A12345674"
PROVEEDOR = "B12345674"


def _factura(numero, base=100.0, **extra):
    datos = dict(num_factura=numero, fecha="03/11/2026",
                 nombre="PROVEEDOR PRUEBA SL", nif=PROVEEDOR, concepto="622",
                 subclave="G13", base_iva=base, pct_iva=21.0,
                 cuota_iva=round(base * .21, 2),
                 total_impreso=round(base * 1.21, 2), confianza_ia="alta",
                 verificacion="doble")
    datos.update(extra)
    return Factura(**datos)


def _ventana(facturas, cliente=CLIENTE, nombre="CLIENTE PRUEBA", tipo="gasto",
             declarado=""):
    # Ya se le preguntó el régimen de IRPF: exportar no vuelve a preguntarlo.
    clientes.guardar_regimen_irpf(cliente, clientes.OTRO)
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    v._cliente_nif, v._cliente_nombre = cliente, nombre
    v._bloques = [{"nombre": "b1", "cliente": nombre, "nif": cliente,
                   "tipo_declarado": declarado}]
    for f in facturas:
        v._anadir_fila(b"", f, tipo, f.concepto, f.subclave, "", "b1")
    v._revalidar_todo()
    return v


def _cuentas(v):
    return [(v.tabla.item(r, C_CUENTA).text(), v.tabla.item(r, C_GXX).text())
            for r in range(v.tabla.rowCount())]


# =====================================================================
# 1. La cuenta puesta a mano se ofrece para el resto del proveedor
# =====================================================================
def _con_cuenta_cambiada():
    v = _ventana([
        _factura("F-1"), _factura("F-2"), _factura("F-3"),
        _factura("F-4", nombre="OTRO PROVEEDOR SA", nif=SOCIEDAD),
    ])
    v.tabla.item(0, C_CUENTA).setText("628")
    v.tabla.item(0, C_GXX).setText("G16")
    return v


def test_al_cambiar_la_cuenta_se_ofrece_para_las_otras_del_proveedor():
    v = _con_cuenta_cambiada()
    # No se hace solo: las demás siguen como estaban hasta que se pulsa.
    assert _cuentas(v)[1:] == [("622", "G13")] * 3
    assert not v.banda.isHidden()
    assert "2 línea(s) más" in v.banda.lbl.text()
    assert "628 (G16)" in v.banda.lbl.text()
    assert v.banda.btn_deshacer.text() == "Poner"

    v.banda.btn_deshacer.click()

    # Solo las de ese NIF; la del otro proveedor no se toca.
    assert _cuentas(v) == [("628", "G16")] * 3 + [("622", "G13")]
    assert [f.factura.concepto for f in v.filas] == ["628", "628", "628", "622"]
    assert "puesta en 2 línea(s)" in v.banda.lbl.text()
    assert v.banda.btn_deshacer.text() == "Deshacer"

    v.banda.btn_deshacer.click()
    assert _cuentas(v) == [("628", "G16")] + [("622", "G13")] * 3
    assert [f.factura.subclave for f in v.filas] == ["G16", "G13", "G13", "G13"]


def test_sin_mas_facturas_del_proveedor_no_se_ofrece_nada():
    v = _ventana([_factura("F-1"),
                  _factura("F-2", nombre="OTRO PROVEEDOR SA", nif=SOCIEDAD)])
    v.tabla.item(0, C_CUENTA).setText("628")
    v.tabla.item(0, C_GXX).setText("G16")
    assert v.banda.isHidden() or "Poner" != v.banda.btn_deshacer.text()


# =====================================================================
# 2. Filtro por motivo: los avisos iguales, juntos y con su recuento
# =====================================================================
def test_el_motivo_no_depende_de_los_importes_ni_de_los_nombres():
    from facturas_excel import motivos
    uno = motivos.titulos("El total no cuadra: factura pone 45,20, "
                          "base+cuota+suplidos−retención = 42,59")
    otro = motivos.titulos("El total no cuadra: factura pone 9,00, "
                           "base+cuota+suplidos−retención = 8,00")
    assert uno == otro == ("El total no cuadra",)
    # Un aviso guardado puede traer varios seguidos.
    assert motivos.titulos(
        "Rol emisor/destinatario dudoso: revisa si es gasto o venta. "
        "Cuenta 629 puesta por descarte: no se ha podido determinar el "
        "concepto. Elija la cuenta correcta.") == (
            "Gasto o ingreso dudoso", "Cuenta propuesta por el programa")
    # Y uno que no está en la lista se junta por su principio, sin cifras.
    assert (motivos.titulos("Aviso raro del proveedor «UNO SL»: 12,50 de más")
            == motivos.titulos("Aviso raro del proveedor «DOS SA»: 3,10 de más"))


def _con_motivos():
    v = _ventana([
        _factura("T-1", sin_nif_destinatario=True),
        _factura("T-2", sin_nif_destinatario=True, total_impreso=500.0),
        _factura("T-3", sin_nif_destinatario=True),
        _factura("F-4", total_impreso=999.0),
        _factura("F-5"),
    ])
    return v


def _opciones_motivo(v):
    combo = v.combo_filtro_motivo
    return [combo.itemText(i) for i in range(combo.count())]


def test_el_filtro_por_motivo_lista_los_avisos_con_su_recuento():
    v = _con_motivos()
    assert _opciones_motivo(v) == [
        "Todos los motivos", "3 · Sin NIF del cliente (art. 97)",
        "2 · El total no cuadra"]


def test_el_filtro_por_motivo_deja_ver_y_confirmar_solo_esas():
    v = _con_motivos()
    v.combo_filtro_motivo.setCurrentIndex(1)
    assert [v.tabla.isRowHidden(r) for r in range(5)] == [
        False, False, False, True, True]
    assert v._hay_filtro_activo()
    v.tabla.selectAll()                       # Ctrl+A
    v._marcar_revisada()
    # Las que solo tienen ese aviso quedan revisadas. La T-2, que además no
    # cuadra, no: se confirmaría sin haber mirado su otro aviso.
    assert [f.factura.revision_confirmada for f in v.filas] == [
        True, False, True, False, False]
    assert v.banda.lbl.text() == (
        "2 revisadas; 1 tiene además otros avisos y se ha dejado: "
        "mírela aparte.")
    # El filtro sigue puesto, con lo que queda: esa.
    assert v.combo_filtro_motivo.currentData() == "Sin NIF del cliente (art. 97)"
    assert v.combo_filtro_motivo.currentText().startswith("1 · ")
    assert [v.tabla.isRowHidden(r) for r in range(5)] == [
        True, False, True, True, True]
    # Una sola, con sus avisos delante, se marca como siempre.
    v.tabla.selectRow(1)
    v._marcar_revisada()
    assert v.filas[1].factura.revision_confirmada
    assert v.combo_filtro_motivo.currentText().startswith("0 · ")
    v._limpiar_filtros()
    assert not any(v.tabla.isRowHidden(r) for r in range(5))
    assert _opciones_motivo(v) == ["Todos los motivos", "1 · El total no cuadra"]


def test_por_el_total_con_filtro_por_motivo_deja_las_que_tienen_mas_avisos():
    from facturas_excel.procesar import FacturaProcesada
    v = _con_motivos()
    leidas = [f.factura for f in v.filas]
    v._bloques[0]["procesadas"] = [
        (b"", FacturaProcesada("gasto", [f], "622", "G13", "", 1))
        for f in leidas]
    v.combo_filtro_motivo.setCurrentIndex(1)
    v.tabla.selectAll()
    v._alternar_por_el_total()
    assert [bool(f.no_deducible) for f in leidas] == [
        True, False, True, False, False]
    assert "1 tiene además otros avisos y se ha dejado" in v.banda.lbl.text()


# =====================================================================
# 3. Un taco declarado al revés: un aviso, no uno por línea
# =====================================================================
def _ventas(n):
    return [_factura(f"V-{i}", nombre="CLIENTE DEL CLIENTE SL", concepto="705",
                     subclave=None) for i in range(1, n + 1)]


def test_un_taco_declarado_al_reves_da_un_solo_aviso_con_su_boton():
    v = _ventana(_ventas(5), tipo="venta", declarado="gastos")
    # Ninguna línea en ámbar por eso: se dice una vez, en la banda.
    assert not any("taco" in str(m) for f in v.filas for m in f.mensajes)
    assert not v.banda.isHidden()
    assert "parece de INGRESOS" in v.banda.lbl.text()
    assert "5 de sus 5" in v.banda.lbl.text()
    assert v.banda.btn_deshacer.text() == "Sí, es de ingresos"

    v.banda.btn_deshacer.click()

    assert v._bloques[0]["tipo_declarado"] == "ingresos"
    assert not any("taco" in str(m) for f in v.filas for m in f.mensajes)
    assert v.banda.btn_deshacer.text() == "Deshacer"
    v.banda.btn_deshacer.click()
    assert v._bloques[0]["tipo_declarado"] == "gastos"
    # Ya se le dijo: no vuelve a salir en cada revisión del lote.
    v.banda.ocultar()
    v._revalidar_todo()
    assert v.banda.isHidden()


def test_en_un_taco_al_reves_se_senala_la_factura_que_no_va_con_las_demas():
    v = _ventana(_ventas(5), tipo="venta", declarado="gastos")
    v._anadir_fila(b"", _factura("G-1"), "gasto", "622", "G13", "", "b1")
    v._revalidar_todo()
    assert "parece de INGRESOS" in v.banda.lbl.text()
    avisos = [[str(m) for m in f.mensajes if "taco" in str(m)] for f in v.filas]
    assert avisos[:5] == [[]] * 5
    assert "Casi todo su taco sale como ingresos" in avisos[5][0]


def test_una_venta_colada_en_un_taco_de_gastos_sigue_con_su_aviso():
    v = _ventana([_factura(f"G-{i}") for i in range(1, 6)], declarado="gastos")
    v._anadir_fila(b"", _ventas(1)[0], "venta", "705", None, "", "b1")
    v._revalidar_todo()
    assert v.banda.isHidden()
    assert any("Dijo que este taco era de GASTOS" in str(m)
               for m in v.filas[5].mensajes)


def test_el_aviso_del_taco_al_reves_espera_si_la_banda_esta_ocupada():
    v = _ventana(_ventas(5), tipo="venta", declarado="gastos")
    v._avisar("Otro aviso que hay que leer.", segundos=0)   # lo tapa
    v._revalidar_todo()
    assert v.banda.lbl.text() == "Otro aviso que hay que leer."
    v.banda.btn_cerrar.click()
    # Al cerrarlo vuelve el del taco, que nadie había cerrado.
    assert "parece de INGRESOS" in v.banda.lbl.text()
    v.banda.btn_cerrar.click()
    v._revalidar_todo()
    assert v.banda.isHidden()


def test_escanear_propone_siempre_gastos_sin_alternar():
    from facturas_excel.dialogo_escaneo import DialogoEscaneo
    v = _ventana([_factura("G-1")])
    assert v._tipo_del_siguiente_taco() == "gastos"       # nada escaneado
    # Dos tacos de gastos seguidos son lo corriente: no se propone
    # «ingresos» por haber escaneado antes uno de gastos.
    v._bloques[0]["tipo_declarado"] = "gastos"
    assert v._tipo_del_siguiente_taco() == "gastos"
    v._bloques.append({"nombre": "b2", "cliente": "CLIENTE PRUEBA",
                       "nif": CLIENTE, "tipo_declarado": "ingresos",
                       "procesadas": []})
    assert v._tipo_del_siguiente_taco() == "gastos"
    d = DialogoEscaneo([("hp-1", "HP LaserJet")], [], tipo="ingresos")
    assert d.valores()["tipo"] == "ingresos"


def test_el_dialogo_de_escanear_ya_no_pide_un_cliente_que_no_se_usaba():
    from PySide6.QtWidgets import QLabel
    from facturas_excel.dialogo_escaneo import DialogoEscaneo
    d = DialogoEscaneo([("hp-1", "HP LaserJet")], ["CLIENTE PRUEBA"])
    assert not hasattr(d, "combo_cliente")
    rotulos = [x.text() for x in d.findChildren(QLabel)]
    assert "Cliente:" not in rotulos
    assert not any("CLIENTE_tipo_fecha" in t for t in rotulos)
    assert d.valores()["tipo"] == "gastos"


# =====================================================================
# 4. «Siguiente cliente» y el aviso de la exportación
# =====================================================================
from PySide6.QtWidgets import QDialog, QMessageBox

import facturas_excel.app as modulo_app
from facturas_excel import ventana_aplifisa


class _Orden:
    def __init__(self, parent, **_k):
        pass

    def exec(self):
        return QDialog.Accepted

    def recordar(self):
        pass

    def orden(self):
        return ventana_aplifisa.ORDEN_PDF


def _exportable(monkeypatch, tmp_path, facturas=None, **k):
    """Exportación de verdad (Excel real) a un Escritorio de mentira."""
    v = _ventana(facturas or [_factura("F-1"), _factura("F-2")], **k)
    monkeypatch.setattr(ventana_aplifisa, "DialogoOrden", _Orden)
    escritorio = tmp_path / "escritorio"
    escritorio.mkdir()
    monkeypatch.setattr(
        modulo_app.archivo, "ruta_excel_consolidado",
        lambda cliente, ejercicio, tipo: str(
            escritorio / f"{'GASTOS' if tipo == 'gasto' else 'INGRESOS'}_{cliente}.xlsx"))
    v.escritorio = str(escritorio)
    return v


def _boton(v, texto):
    return next(b for b in v.banda.botones_extra if b.text() == texto)


def test_el_aviso_de_exportar_es_corto_y_trae_sus_botones(monkeypatch, tmp_path):
    v = _exportable(monkeypatch, tmp_path)
    abiertas = []
    monkeypatch.setattr(modulo_app.archivo, "abrir", abiertas.append)
    v._exportar_todo()
    v._esperar_archivo()
    texto = v.banda.lbl.text()
    assert texto.startswith("Exportación terminada y comprobada: «GASTOS_")
    assert "2 línea(s)" in texto and "Falta importarlo en Aplifisa" in texto
    # Sin la parrafada de antes.
    assert "línea por línea" not in texto and "Excel parciales" not in texto
    assert [b.text() for b in v.banda.botones_extra] == [
        "Copiar ruta", "Abrir carpeta", "Siguiente cliente"]

    _boton(v, "Copiar ruta").click()
    ruta = QApplication.clipboard().text()
    assert ruta.endswith(".xlsx") and os.path.exists(ruta)
    assert os.path.dirname(ruta) == v.escritorio
    assert not v.banda.isHidden()             # el aviso sigue ahí
    _boton(v, "Abrir carpeta").click()
    assert abiertas == [v.escritorio]


def _exportado_y_archivado(monkeypatch):
    """Un taco escaneado de verdad, exportado y con su archivo al día."""
    from test_exportar_sin_parar import _ventana_con_taco
    v, _carpeta = _ventana_con_taco(monkeypatch)
    v._exportar_todo()
    v._esperar_archivo()
    assert "guardadas en su propio PDF" in v.banda.lbl.text()
    return v


def test_siguiente_cliente_no_pregunta_con_todo_exportado_y_archivado(
        monkeypatch):
    v = _exportado_y_archivado(monkeypatch)
    assert v._lote_cerrado()
    # Ninguna pregunta prevista: si saliera, la prueba fallaría (conftest).
    _boton(v, "Siguiente cliente").click()
    assert not v.filas and not v._bloques
    assert v._cliente_nif == ""
    assert "Listo para el siguiente cliente" in v.banda.lbl.text()
    assert not v.banda.botones_extra


def test_siguiente_cliente_pregunta_si_el_archivo_no_quedo_al_dia(
        monkeypatch, tmp_path):
    # Sin el PDF original, las facturas no tienen su PDF propio: se pregunta.
    v = _exportable(monkeypatch, tmp_path)
    v._exportar_todo()
    v._esperar_archivo()
    assert all(f.exportada_aqui for f in v.filas) and not v._lote_cerrado()
    preguntas = []
    monkeypatch.setattr(modulo_app.QMessageBox, "question",
                        lambda *a: preguntas.append(a[1]) or QMessageBox.No)
    v._siguiente_cliente()
    assert preguntas == ["Vaciar todo"] and len(v.filas) == 2


def test_siguiente_cliente_pregunta_si_queda_algo_sin_exportar(monkeypatch):
    v = _exportado_y_archivado(monkeypatch)
    v._anadir_fila(b"", _factura("F-9"), "gasto", "622", "G13", "", "b1")
    v._revalidar_todo()
    assert not v._lote_cerrado()
    preguntas = []
    monkeypatch.setattr(modulo_app.QMessageBox, "question",
                        lambda *a: preguntas.append(a[1]) or QMessageBox.No)
    v._siguiente_cliente()
    assert preguntas == ["Vaciar todo"]
    assert len(v.filas) == 3                  # dijo que no: sigue todo


def test_sin_exportar_vaciar_todo_pregunta_como_siempre(monkeypatch):
    v = _ventana([_factura("F-1")])
    preguntas = []
    monkeypatch.setattr(modulo_app.QMessageBox, "question",
                        lambda *a: preguntas.append(a[1]) or QMessageBox.No)
    v.btn_vaciar.click()                      # el clic trae su argumento
    v._siguiente_cliente()
    assert preguntas == ["Vaciar todo", "Vaciar todo"] and len(v.filas) == 1


def _llega_otro_cliente(v):
    """Un bloque de otro cliente, como lo deja la lectura."""
    from facturas_excel.procesar import FacturaProcesada
    otra = _factura("Z-1", nombre="PROVEEDOR DEL OTRO SL", nif=CLIENTE)
    v._bloques.append({
        "nombre": "b2", "cliente": "SEGUNDO CLIENTE SL", "nif": SOCIEDAD,
        "tipo_declarado": "", "original": "", "crudos": [],
        "procesadas": [(b"", FacturaProcesada(
            "gasto", [otra], "622", "G13", "", 1))]})
    v._avisar_si_otro_cliente("SEGUNDO CLIENTE SL", SOCIEDAD)
    v._cliente_nif, v._cliente_nombre = SOCIEDAD, "SEGUNDO CLIENTE SL"


def test_un_bloque_de_otro_cliente_con_lo_anterior_exportado_ofrece_lote_nuevo(
        monkeypatch):
    from facturas_excel.procesar import FacturaProcesada
    v = _exportado_y_archivado(monkeypatch)
    # Las líneas, también en su bloque (como las deja la lectura).
    v._bloques[0]["procesadas"] = [
        (b"", FacturaProcesada("gasto", [f.factura], "622", "G13", "", 1))
        for f in v.filas]
    _llega_otro_cliente(v)
    assert "ya está exportado" in v.banda.lbl.text()
    assert v.banda.btn_deshacer.text() == (
        "Empezar lote nuevo con SEGUNDO CLIENTE SL")

    v.banda.btn_deshacer.click()

    assert [b["nombre"] for b in v._bloques] == ["b2"]
    assert [f.factura.num_factura for f in v.filas] == ["Z-1"]
    assert v._cliente_nif == SOCIEDAD
    assert "SEGUNDO CLIENTE SL" in v.lbl_cliente.text()
    # Y se puede deshacer: vuelven los bloques del anterior.
    v.banda.btn_deshacer.click()
    assert [b["nombre"] for b in v._bloques] == ["b1", "b2"]


def test_un_bloque_de_otro_cliente_sin_exportar_lo_anterior_avisa_como_antes():
    v = _ventana([_factura("F-1")])
    _llega_otro_cliente(v)
    assert "¿Facturas de otro cliente?" in v.banda.lbl.text()
    assert v.banda.btn_deshacer.isHidden()


# =====================================================================
# 5. El Excel lleva el periodo en el nombre
# =====================================================================
def test_el_nombre_del_excel_lleva_el_trimestre(monkeypatch, tmp_path):
    v = _exportable(monkeypatch, tmp_path)             # facturas de noviembre
    v._exportar_todo()
    v._esperar_archivo()
    assert os.listdir(v.escritorio) == ["GASTOS_4T-2026_CLIENTE PRUEBA.xlsx"]
    assert "«GASTOS_4T-2026_CLIENTE PRUEBA.xlsx»" in v.banda.lbl.text()


def test_el_nombre_del_excel_con_varios_trimestres_lleva_el_rango(
        monkeypatch, tmp_path):
    v = _exportable(monkeypatch, tmp_path, [
        _factura("F-1", fecha="10/01/2026"), _factura("F-2", fecha="10/05/2026"),
        _factura("F-3", fecha="10/08/2026")])
    v._exportar_todo()
    v._esperar_archivo()
    assert os.listdir(v.escritorio) == ["GASTOS_1T-3T-2026_CLIENTE PRUEBA.xlsx"]


def test_la_etiqueta_del_periodo():
    from facturas_excel import archivo
    assert archivo.etiqueta_periodo(2026, [4]) == "4T-2026"
    assert archivo.etiqueta_periodo(2026, [2, 3, 2]) == "2T-3T-2026"
    assert archivo.etiqueta_periodo(2026, [1, 2, 3, 4]) == "2026"
    assert archivo.etiqueta_periodo(2026, []) == "2026"
    assert archivo.etiqueta_periodo(None, [1]) == ""
    # Solo se toca el nombre de un Excel para Aplifisa; sin periodo, igual.
    assert archivo.excel_con_periodo(
        os.path.join("x", "GASTOS_CLIENTE.xlsx"), "4T-2026") == os.path.join(
            "x", "GASTOS_4T-2026_CLIENTE.xlsx")
    assert archivo.excel_con_periodo("INGRESOS_CLIENTE.xlsx", "") == (
        "INGRESOS_CLIENTE.xlsx")
    assert archivo.excel_con_periodo("otro.xlsx", "4T-2026") == "otro.xlsx"


def test_recoger_reconoce_el_excel_con_periodo_y_el_de_antes():
    from facturas_excel.recoger import _RE_EXCEL
    for nombre, tipo, cliente in (
            ("GASTOS_TALLERES PRUEBA SL.xlsx", "GASTOS", "TALLERES PRUEBA SL"),
            ("GASTOS_TALLERES PRUEBA SL_2.xlsx", "GASTOS", "TALLERES PRUEBA SL"),
            ("GASTOS_4T-2026_TALLERES PRUEBA SL.xlsx", "GASTOS",
             "TALLERES PRUEBA SL"),
            ("INGRESOS_1T-3T-2026_TALLERES PRUEBA SL_3.xlsx", "INGRESOS",
             "TALLERES PRUEBA SL"),
            ("ingresos_2026_TALLERES PRUEBA SL.xlsx", "ingresos",
             "TALLERES PRUEBA SL")):
        encaje = _RE_EXCEL.match(nombre)
        assert encaje and encaje.groups() == (tipo, cliente), nombre


# =====================================================================
# 6. Panel «Campaña»
# =====================================================================
from datetime import date, datetime


def _registro_de_prueba():
    """Tres clientes: uno con gastos e ingresos del 4T, otro con gastos del
    3T y una sociedad sin nada."""
    from facturas_excel import registro_facturas
    clientes.marcar_cliente(CLIENTE, "ANA PRUEBA")
    clientes.marcar_cliente("00000000T", "BLAS PRUEBA")
    clientes.marcar_cliente(SOCIEDAD, "SOCIEDAD PRUEBA SA")
    registro_facturas.exportar(
        CLIENTE, {"gasto": [_factura("G-1"), _factura("G-2")],
                  "venta": [_factura("V-1", nombre="UN COMPRADOR SL")]},
        {"gasto": "GASTOS.xlsx", "venta": "INGRESOS.xlsx"}, "ANA PRUEBA",
        cuando=datetime(2027, 1, 12, 10, 0))
    registro_facturas.exportar(
        "00000000T", {"gasto": [_factura("G-9", fecha="20/08/2026")]},
        {"gasto": "GASTOS_B.xlsx"}, "BLAS PRUEBA",
        cuando=datetime(2026, 10, 5, 9, 0))


def test_el_trimestre_de_la_campana_es_el_anterior_al_de_hoy():
    from facturas_excel import campana
    assert campana.trimestre_anterior(date(2027, 1, 15)) == (2026, 4)
    assert campana.trimestre_anterior(date(2026, 12, 1)) == (2026, 3)
    assert campana.trimestre_anterior(date(2026, 4, 2)) == (2026, 1)


def test_lo_exportado_por_cliente_y_trimestre():
    from facturas_excel import campana
    _registro_de_prueba()
    cuarto = campana.exportado(2026, 4)
    assert cuarto[CLIENTE]["gasto"].texto == "2 · 12/01/2027"
    assert cuarto[CLIENTE]["venta"].texto == "1 · 12/01/2027"
    assert "00000000T" not in cuarto                      # lo suyo es del 3T
    assert campana.exportado(2026, 3)["00000000T"]["gasto"].facturas == 1
    assert campana.exportado(2026, None)["00000000T"]["gasto"].facturas == 1
    assert campana.Exportado().texto == "sin nada"
    assert [nif for nif, _ in campana.clientes_conocidos()] == [
        CLIENTE, "00000000T", SOCIEDAD]


def _celdas(d, columna):
    return [d.tabla.item(r, columna).text() for r in range(d.tabla.rowCount())]


def test_el_panel_de_campana_ensena_lo_exportado_de_cada_cliente():
    from facturas_excel.dialogo_campana import (
        C_CLIENTE, C_GASTOS, C_INGRESOS, C_IRPF, DialogoCampana, GRIS, PIE)
    _registro_de_prueba()
    d = DialogoCampana(hoy=date(2027, 1, 15))
    # Por defecto, el trimestre que se presenta: el 4T de 2026.
    assert (d.combo_trimestre.currentData(), d.combo_ejercicio.currentData()) == (4, 2026)
    assert _celdas(d, C_CLIENTE) == ["ANA PRUEBA", "BLAS PRUEBA", "SOCIEDAD PRUEBA SA"]
    assert _celdas(d, C_GASTOS) == ["2 · 12/01/2027", "sin nada", "sin nada"]
    assert _celdas(d, C_INGRESOS) == ["1 · 12/01/2027", "sin nada", "sin nada"]
    assert d.tabla.item(1, C_GASTOS).foreground().color() == GRIS
    assert d.tabla.item(0, C_GASTOS).foreground().color() != GRIS
    # La sociedad no tiene régimen de IRPF que elegir.
    assert d.tabla.item(2, C_IRPF).text() == "—"
    assert d.tabla.cellWidget(2, C_IRPF) is None
    assert "no que esté importado en Aplifisa" in PIE
    assert "sin nada: 2" in d.lbl_resumen.text()

    d.combo_trimestre.setCurrentIndex(d.combo_trimestre.findData(3))
    assert _celdas(d, C_GASTOS) == ["sin nada", "1 · 05/10/2026", "sin nada"]

    d.buscar.setText("blas")
    assert [d.tabla.isRowHidden(r) for r in range(3)] == [True, False, True]


def test_en_el_panel_de_campana_se_rellenan_los_regimenes():
    from facturas_excel.dialogo_campana import C_IRPF, C_IVA, DialogoCampana
    _registro_de_prueba()
    d = DialogoCampana(hoy=date(2027, 1, 15))
    assert "sin contestar: 3" in d.lbl_resumen.text()
    irpf = d.tabla.cellWidget(0, C_IRPF)
    assert irpf.currentText() == "Sin contestar"
    irpf.setCurrentIndex(irpf.findData(clientes.DIRECTA))
    iva = d.tabla.cellWidget(0, C_IVA)
    iva.setCurrentIndex(iva.findData(clientes.TOTAL))
    assert clientes.regimen_irpf(CLIENTE) == clientes.DIRECTA
    assert clientes.regimen_recargo(CLIENTE) == clientes.TOTAL
    assert clientes.nombre_guardado(CLIENTE) == "ANA PRUEBA"   # no se toca
    assert d.cambiados == {CLIENTE}
    assert "sin contestar: 2" in d.lbl_resumen.text()
    # A una sociedad no se le ofrece el recargo de equivalencia.
    iva_sociedad = d.tabla.cellWidget(2, C_IVA)
    assert iva_sociedad.findData(clientes.TOTAL) < 0
    # Y al volver a abrir, está lo guardado.
    otra = DialogoCampana(hoy=date(2027, 1, 15))
    assert otra.tabla.cellWidget(0, C_IRPF).currentData() == clientes.DIRECTA
    assert otra.tabla.cellWidget(0, C_IVA).currentData() == clientes.TOTAL


def test_la_campana_se_abre_desde_el_menu_y_rehace_el_lote_si_cambia_su_cliente(
        monkeypatch):
    import facturas_excel.dialogo_campana as modulo
    from facturas_excel.procesar import FacturaProcesada
    v = _ventana([_factura("F-1", base_requiv=100.0, pct_requiv=5.2,
                           cuota_requiv=5.2, total_impreso=126.2)])
    # La línea, también en su bloque (como la deja la lectura).
    v._bloques[0]["procesadas"] = [
        (b"", FacturaProcesada("gasto", [v.filas[0].factura], "622", "G13", "", 1))]

    def como_si_lo_cambiara(self):
        clientes.guardar_regimen_recargo(CLIENTE, clientes.TOTAL)
        self.cambiados.add(CLIENTE)
        return 0
    monkeypatch.setattr(modulo.DialogoCampana, "exec", como_si_lo_cambiara)
    accion = next(a for menu in v.menuBar().actions()
                  for a in menu.menu().actions() if "Campaña" in a.text())
    assert not v._por_el_total()
    accion.trigger()
    assert v._por_el_total()


# =====================================================================
# 7. Menús ordenados y «Ingresos» en vez de «Ventas»
# =====================================================================
def _menus(v):
    return {m.text(): [a.text().split("\t")[0] for a in m.menu().actions()
                       if not a.isSeparator()]
            for m in v.menuBar().actions()}


def test_los_menus_van_por_orden_de_trabajo():
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    menus = _menus(v)
    assert list(menus) == ["Lote", "Documentos", "Cliente", "Comprobar", "Ver",
                           "Configuración", "Ayuda"]
    # Exportar y vaciar están también en un menú, con su atajo a la vista.
    assert menus["Lote"] == ["Abrir PDF o imágenes…", "Escanear facturas",
                             "Exportar a Aplifisa", "Recuperar las de otro año",
                             "Siguiente cliente",
                             "Vaciar todo…"]
    atajos = {a.text().split("\t")[0]: a.text().split("\t")[-1]
              for a in v.menuBar().actions()[0].menu().actions()
              if "\t" in a.text()}
    assert atajos["Exportar a Aplifisa"] == "Ctrl+G"
    assert atajos["Vaciar todo…"] == "Ctrl+Shift+Supr"
    # Lo del cliente, junto al cliente; Configuración, para lo general.
    assert menus["Cliente"][:3] == [
        "Cambiar el cliente del lote…", "Régimen de IVA de este cliente…",
        "Régimen de IRPF de este cliente…"]
    assert not any("cliente" in t.lower() for t in menus["Configuración"])
    # Lo que era de desarrollo no está a la vista del asesor.
    assert not any("Gemini" in t and "revisión" in t.lower()
                   for textos in menus.values() for t in textos)
    # Y los grupos, separados.
    for nombre in ("Lote", "Documentos", "Cliente", "Configuración", "Ayuda"):
        menu = next(m.menu() for m in v.menuBar().actions() if m.text() == nombre)
        assert any(a.isSeparator() for a in menu.actions()), nombre


def test_exportar_y_vaciar_funcionan_desde_el_menu(monkeypatch):
    v = _ventana([_factura("F-1")])
    lote = v.menuBar().actions()[0].menu()
    acciones = {a.text().split("\t")[0]: a for a in lote.actions()}
    # Exportar, como su botón: apagado si no se puede.
    v.btn_gastos.setEnabled(False)
    lote.aboutToShow.emit()
    assert not acciones["Exportar a Aplifisa"].isEnabled()
    v.btn_gastos.setEnabled(True)
    lote.aboutToShow.emit()
    assert acciones["Exportar a Aplifisa"].isEnabled()
    llamadas = []
    monkeypatch.setattr(modulo_app.QMessageBox, "question",
                        lambda *a: llamadas.append(a[1]) or QMessageBox.Yes)
    acciones["Vaciar todo…"].trigger()
    assert llamadas == ["Vaciar todo"] and not v.filas


def test_la_barra_de_estado_dice_ingresos_y_no_ventas():
    v = _ventana([_factura("F-1")])
    assert "Ingresos: 0" in v.lbl_estado.text()
    assert "Ventas" not in v.lbl_estado.text()


# =====================================================================
# 8. Un tique sin el NIF del cliente no lleva dos avisos para lo mismo
# =====================================================================
ROL = "Rol emisor/destinatario dudoso: revisa si es gasto o ingreso."


def _tique(declarado, **extra):
    v = _ventana([_factura("T-1", sin_nif_destinatario=True, **extra)],
                 declarado=declarado)
    v.filas[0].aviso = ROL
    v._revalidar_todo()
    return v, [str(m) for m in v.filas[0].mensajes]


def test_un_tique_de_un_taco_de_gastos_solo_lleva_el_aviso_del_articulo_97():
    v, mensajes = _tique("gastos")
    assert not any("Rol emisor" in m for m in mensajes)
    assert sum("no trae el NIF del cliente" in m for m in mensajes) == 1
    assert _opciones_motivo(v) == [
        "Todos los motivos", "1 · Sin NIF del cliente (art. 97)"]
    assert v.filas[0].aviso == ROL            # lo guardado no se toca


def test_sin_taco_declarado_la_duda_del_rol_se_sigue_diciendo():
    for declarado in ("", "ingresos"):
        _v, mensajes = _tique(declarado)
        assert any("Rol emisor" in m for m in mensajes), declarado


def test_si_el_emisor_pudiera_ser_el_cliente_la_duda_se_sigue_diciendo():
    _v, mensajes = _tique("gastos", nombre="CLIENTE PRUEBA")
    assert any("Rol emisor" in m for m in mensajes)
    _v, mensajes = _tique("gastos", nif=CLIENTE)
    assert any("Rol emisor" in m for m in mensajes)


def test_el_resto_del_aviso_guardado_se_conserva():
    v = _ventana([_factura("T-1", sin_nif_destinatario=True)], declarado="gastos")
    v.filas[0].aviso = ROL.replace("ingreso", "venta") + (
        " Cuenta 622 propuesta por palabras clave: compruebe el concepto.")
    v._revalidar_todo()
    mensajes = [str(m) for m in v.filas[0].mensajes]
    assert not any("Rol emisor" in m for m in mensajes)
    assert ("Cuenta 622 propuesta por palabras clave: compruebe el concepto."
            in mensajes)


def test_la_cuenta_se_ofrece_aunque_no_se_haya_podido_recordar(monkeypatch):
    # Ofrecerla para el lote no depende de que se guarde para el proveedor.
    monkeypatch.setattr(modulo_app, "recordar_cuenta_proveedor",
                        lambda *a, **k: False)
    v = _ventana([_factura("F-1"), _factura("F-2")])
    v.tabla.item(0, C_CUENTA).setText("628")
    # A medias (la 628 sin su subclave) todavía no se ofrece.
    assert v.banda.isHidden() or v.banda.btn_deshacer.text() != "Poner"
    v.tabla.item(0, C_GXX).setText("G16")
    assert v.banda.btn_deshacer.text() == "Poner"
    assert "1 línea(s) más" in v.banda.lbl.text()
