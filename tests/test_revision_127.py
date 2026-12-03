"""Lo que dos revisiones a la contra encontraron en la 1.27.

Una prueba por arreglo: cada una falla sin el suyo. Lo grave primero (no
perder trabajo ni exportar mal sin enterarse). Datos de prueba: ni nombres
ni NIF reales.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox

import facturas_excel.app as modulo_app
from facturas_excel import ventana_aplifisa
from facturas_excel.app import C_CUENTA, C_GXX

import test_flujo_campana as campana
from test_flujo_campana import (
    CLIENTE, SOCIEDAD, _boton, _exportable, _exportado_y_archivado, _factura,
    _llega_otro_cliente, _ventana, _ventas)

_app = QApplication.instance() or QApplication([])


def _preguntas(monkeypatch, respuesta=QMessageBox.No):
    """Lo que se pregunta (título y texto), contestando siempre lo mismo."""
    vistas = []
    monkeypatch.setattr(
        modulo_app.QMessageBox, "question",
        lambda *a, **_k: vistas.append((a[1], a[2])) or respuesta)
    return vistas


def _pulsar(monkeypatch, texto, vistos=None):
    def pulsar(caja):
        if vistos is not None:
            vistos.append(caja.text() + "\n" + caja.informativeText())
        next(b for b in caja.buttons() if texto in b.text()).click()
    monkeypatch.setattr(QMessageBox, "exec", pulsar)


# =====================================================================
# F1. El lote no está «cerrado» si se tocó después de exportar
# =====================================================================
def test_una_linea_corregida_despues_de_exportar_ya_no_deja_el_lote_cerrado(
        monkeypatch):
    v = _exportado_y_archivado(monkeypatch)
    assert v._lote_cerrado()
    v.tabla.item(0, C_CUENTA).setText("628")
    v.tabla.item(0, C_GXX).setText("G16")
    # Sigue constando como exportada (su NIF, número y fecha no cambian)…
    assert all(f.exportada_aqui for f in v.filas)
    # …pero el Excel lleva la cuenta de antes: se pregunta, diciendo por qué.
    assert not v._lote_cerrado()
    vistas = _preguntas(monkeypatch)
    v._siguiente_cliente()
    assert [titulo for titulo, _ in vistas] == ["Vaciar todo"]
    assert "hay 1 línea cambiada después de exportar" in vistas[0][1]
    assert len(v.filas) == 2
    # Si se deja como salió en el Excel, vuelve a estar cerrado.
    v.tabla.item(0, C_CUENTA).setText("622")
    v.tabla.item(0, C_GXX).setText("G13")
    assert v._lote_cerrado()


def test_una_linea_quitada_sin_exportar_tampoco_deja_el_lote_cerrado(
        monkeypatch):
    from test_exportar_sin_parar import _ventana_con_taco
    v, _carpeta = _ventana_con_taco(monkeypatch, hojas=3)
    v.tabla.selectRow(2)
    v._eliminar_seleccion()
    v._exportar_todo()
    v._esperar_archivo()
    assert all(f.exportada_aqui for f in v.filas) and len(v.filas) == 2
    assert not v._lote_cerrado()
    vistas = _preguntas(monkeypatch)
    v._siguiente_cliente()
    assert "hay 1 línea quitada sin exportar" in vistas[0][1]
    assert len(v.filas) == 2


def test_empezar_lote_nuevo_no_quita_lo_anterior_si_se_toco_tras_exportar(
        monkeypatch):
    from facturas_excel.procesar import FacturaProcesada
    v = _exportado_y_archivado(monkeypatch)
    v._bloques[0]["procesadas"] = [
        (b"", FacturaProcesada("gasto", [f.factura], "622", "G13", "", 1))
        for f in v.filas]
    v.tabla.item(0, C_CUENTA).setText("628")
    v.tabla.item(0, C_GXX).setText("G16")
    _llega_otro_cliente(v)
    assert not v._otros_clientes_exportados(SOCIEDAD)
    assert "¿Facturas de otro cliente?" in v.banda.lbl.text()
    v._empezar_lote_con(SOCIEDAD)
    assert [b["nombre"] for b in v._bloques] == ["b1", "b2"]
    assert "1 línea cambiada después de exportar" in v.banda.lbl.text()


# =====================================================================
# F2. «Archivo al día» es de todo el lote, no de la última exportación
# =====================================================================
def test_el_archivo_al_dia_no_lo_arregla_una_exportacion_posterior(
        monkeypatch, tmp_path):
    v = _exportable(monkeypatch, tmp_path)
    resultados = [True, False, False]         # ¿hubo problemas al archivar?
    monkeypatch.setattr(
        v, "_archivar_exportacion",
        lambda exportadas, rutas, al_terminar=None: al_terminar(
            "\nArchivo.", resultados.pop(0)))
    v._exportar_todo()
    assert not v._archivo_al_dia
    # Otra factura más, exportada sola y esta vez bien archivada: lo de la
    # primera sigue sin archivar.
    v._anadir_fila(b"", _factura("F-9"), "gasto", "622", "G13", "", "b1")
    v._revalidar_todo()
    _pulsar(monkeypatch, "Exportar solo las nuevas")
    v._exportar_todo()
    assert all(f.exportada_aqui for f in v.filas)
    assert not v._archivo_al_dia and not v._lote_cerrado()
    # Si vuelve a salir el lote entero y se archiva bien, ya sí.
    _pulsar(monkeypatch, "Incluirlas todas otra vez")
    v._exportar_todo()
    assert v._archivo_al_dia and v._lote_cerrado()


def test_una_exportacion_que_falla_no_deja_el_lote_cerrado(monkeypatch):
    v = _exportado_y_archivado(monkeypatch)
    assert v._lote_cerrado()

    def falla(*_a, **_k):
        raise OSError("disco lleno")
    monkeypatch.setattr(ventana_aplifisa, "exportar_excel", falla)
    monkeypatch.setattr(modulo_app.QMessageBox, "critical", lambda *a: None)
    _pulsar(monkeypatch, "Incluirlas todas otra vez")
    v._exportar_todo()
    assert not v._archivo_al_dia and not v._lote_cerrado()


# =====================================================================
# F3. Un taco al revés hay que decidirlo antes de exportar
# =====================================================================
def test_exportar_un_taco_al_reves_pregunta_aunque_se_cerrara_su_aviso(
        monkeypatch, tmp_path):
    v = _exportable(monkeypatch, tmp_path, facturas=_ventas(5), tipo="venta",
                    declarado="gastos")
    v.banda.btn_cerrar.click()                # la X: no es decidirlo
    vistos = []
    _pulsar(monkeypatch, "No, revisar", vistos)
    v._exportar_todo()
    assert len(vistos) == 1
    assert ("El taco «b1» se escaneó como gastos y 5 de 5 salen como "
            "ingresos. ¿Es de ingresos?") in vistos[0]
    assert os.listdir(v.escritorio) == []     # no se ha exportado nada
    assert v._bloques[0]["tipo_declarado"] == "gastos"

    _pulsar(monkeypatch, "Sí, es de ingresos", vistos)
    v._exportar_todo()
    v._esperar_archivo()
    assert v._bloques[0]["tipo_declarado"] == "ingresos"
    assert len(vistos) == 2
    assert [n.split("_")[0] for n in os.listdir(v.escritorio)] == ["INGRESOS"]


def test_exportar_un_taco_ya_declarado_bien_no_pregunta(monkeypatch, tmp_path):
    v = _exportable(monkeypatch, tmp_path, facturas=_ventas(5), tipo="venta",
                    declarado="gastos")
    v.banda.btn_deshacer.click()              # «Sí, es de ingresos»
    v._exportar_todo()                        # sin preguntas (conftest)
    v._esperar_archivo()
    assert len(os.listdir(v.escritorio)) == 1


# =====================================================================
# F5. Las de otro año que se dejan fuera no se pierden de vista
# =====================================================================
def _diciembre_con_una_de_enero():
    facturas = [_factura(f"D-{i}", fecha=f"{10 + i}/12/2025") for i in range(4)]
    facturas.insert(2, _factura("E-1", fecha="04/01/2026",
                                nombre="PROVEEDOR DE ENERO SL"))
    return facturas


def test_las_de_otro_anio_se_recuperan_aunque_despues_se_elimine_otra_fila(
        monkeypatch, tmp_path):
    v = _exportable(monkeypatch, tmp_path, _diciembre_con_una_de_enero())
    assert not v.act_recuperar_otro_anio.isEnabled()
    v._dejar_fuera_otro_anio()
    assert v.act_recuperar_otro_anio.text() == "Recuperar las de otro año (1)"
    # Va con la sesión guardada.
    assert [x["dato"][1] for x in v._datos_sesion()["fuera_de_otro_anio"]] == [
        "E-1"]
    # Eliminar otra fila (y deshacerlo) pisaba el «Deshacer» de las de enero.
    v.tabla.selectRow(0)
    v._eliminar_seleccion()
    v._deshacer_borrado()
    assert [f.factura.num_factura for f in v.filas] == [
        "D-0", "D-1", "D-2", "D-3"]
    assert len(v._fuera_de_otro_anio) == 1
    v.act_recuperar_otro_anio.trigger()
    assert [f.factura.num_factura for f in v.filas] == [
        "D-0", "D-1", "E-1", "D-2", "D-3"]
    assert not any(f.factura.eliminada for f in v.filas)
    assert not v._fuera_de_otro_anio
    assert not v.act_recuperar_otro_anio.isEnabled()


def test_las_de_otro_anio_siguen_recuperables_al_volver_a_abrir_el_programa():
    from facturas_excel import sesion
    from facturas_excel.app import VentanaPrincipal
    v = _ventana(_diciembre_con_una_de_enero())
    v._bloques[0]["procesadas"] = []          # como lo deja la lectura
    v._dejar_fuera_otro_anio()
    sesion.guardar(v._datos_sesion())
    otra = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=True)
    assert [f.factura.num_factura for f in otra.filas] == [
        "D-0", "D-1", "D-2", "D-3"]
    assert otra.act_recuperar_otro_anio.isEnabled()
    assert "Quedan fuera 1 de 2026" in otra._texto_fuera_de_otro_anio()
    otra._recuperar_otro_anio()
    assert [f.factura.num_factura for f in otra.filas] == [
        "D-0", "D-1", "E-1", "D-2", "D-3"]
    assert not any(f.factura.eliminada for f in otra.filas)


def test_las_de_otro_anio_se_recuerdan_al_exportar_y_al_pasar_de_cliente(
        monkeypatch, tmp_path):
    v = _exportable(monkeypatch, tmp_path, _diciembre_con_una_de_enero())
    v._dejar_fuera_otro_anio()
    v.banda.btn_cerrar.click()                # el aviso con la lista se va
    monkeypatch.setattr(
        v, "_archivar_exportacion",
        lambda exportadas, rutas, al_terminar=None: al_terminar("", False))
    v._exportar_todo()
    lista = ("Quedan fuera 1 de 2026 para su trimestre: "
             "E-1 · PROVEEDOR DE ENERO SL · 04/01/2026")
    assert lista in v.banda.lbl.text()
    # Todo exportado y archivado, pero con una factura apartada: se pregunta.
    assert v._archivo_al_dia and not v._lote_cerrado()
    vistas = _preguntas(monkeypatch)
    _boton(v, "Siguiente cliente").click()
    assert lista in vistas[0][1] and len(v.filas) == 4
    _preguntas(monkeypatch, QMessageBox.Yes)
    v._siguiente_cliente()
    assert not v.filas and not v._fuera_de_otro_anio


# =====================================================================
# F13. «Empezar lote nuevo con…» reinicia lo mismo que «Vaciar todo»
# =====================================================================
def test_empezar_lote_nuevo_no_arrastra_lo_decidido_para_el_cliente_anterior(
        monkeypatch):
    from facturas_excel.procesar import FacturaProcesada
    v = _exportado_y_archivado(monkeypatch)
    v._bloques[0]["procesadas"] = [
        (b"", FacturaProcesada("gasto", [f.factura], "622", "G13", "", 1))
        for f in v.filas]
    _llega_otro_cliente(v)
    v._periodo_manual_valor = "1"
    v._ejercicio_elegido = 2026
    v._decisiones_conflicto_nif = {"x": "y"}
    v._cliente_elegido_lote = CLIENTE
    assert v._archivo_al_dia

    v._empezar_lote_con(SOCIEDAD)

    assert v._periodo_manual_valor == "auto"
    assert v._ejercicio_elegido is None
    assert v._decisiones_conflicto_nif == {} and v._cliente_elegido_lote == ""
    # Lo del cliente nuevo no está ni exportado ni archivado.
    assert not v._archivo_al_dia and not v._lote_cerrado()
    v.banda.btn_deshacer.click()              # y se puede deshacer entero
    assert v._periodo_manual_valor == "1" and v._ejercicio_elegido == 2026
    assert v._cliente_elegido_lote == CLIENTE and v._archivo_al_dia


def test_vaciar_todo_olvida_el_ejercicio_elegido_a_mano():
    v = _ventana([_factura("F-1")])
    v._ejercicio_elegido = 2026
    v._vaciar_todo(sin_preguntar=True)
    assert v._ejercicio_elegido is None


# =====================================================================
# F6. Fecha de operación: avisar solo de lo que hay que mirar
# =====================================================================
import pytest
from datetime import date

from facturas_excel import validacion
from facturas_excel.validacion import (
    aviso_fecha_operacion, fecha_operacion_de, normalizar_fecha_operacion)


@pytest.mark.parametrize("fecha, operacion, tipo, dice", [
    # Un gasto facturado unos días después, ya en el trimestre siguiente.
    ("02/10/2026", "30/09/2026", "gasto", ""),
    ("05/10/2026", "31/08/2026", "gasto", ""),            # 35 días
    ("20/11/2026", "30/09/2026", "gasto", "otro trimestre"),   # 51 días
    # En un ingreso manda el devengo: cualquier cambio de trimestre.
    ("02/10/2026", "30/09/2026", "venta", "otro trimestre"),
    ("02/10/2026", "30/09/2026", None, "otro trimestre"),
    # De otro año, siempre (el caso de enero).
    ("05/01/2027", "28/12/2026", "gasto", "otro año"),
    ("05/01/2027", "28/12/2026", "venta", "otro año"),
    # Posterior: solo si pasa de 5 días.
    ("10/11/2026", "12/11/2026", "gasto", ""),
    ("10/11/2026", "15/11/2026", "venta", ""),
    ("10/11/2026", "16/11/2026", "venta", "posterior"),
    ("28/09/2026", "02/10/2026", "gasto", ""),
])
def test_la_fecha_de_operacion_avisa_solo_de_lo_que_hay_que_mirar(
        fecha, operacion, tipo, dice):
    aviso = aviso_fecha_operacion(fecha, operacion, tipo)
    assert (dice in aviso) if dice else aviso == ""


def test_un_periodo_como_fecha_de_operacion_es_su_ultimo_dia():
    assert fecha_operacion_de("01/10/2026 - 31/10/2026") == date(2026, 10, 31)
    assert fecha_operacion_de("del 01/10/2026 al 31/10/2026") == date(2026, 10, 31)
    assert fecha_operacion_de("octubre 2026") == date(2026, 10, 31)
    assert fecha_operacion_de("Diciembre de 2026") == date(2026, 12, 31)
    assert fecha_operacion_de("febrero 2027") == date(2027, 2, 28)
    assert fecha_operacion_de("mañana") is None
    assert normalizar_fecha_operacion("01/10/2026 - 31/10/2026") == "31/10/2026"
    assert normalizar_fecha_operacion("mañana") == "mañana"
    # Ya no «no se entiende»: se compara con su último día.
    assert aviso_fecha_operacion(
        "10/11/2026", "01/10/2026 - 31/10/2026", "gasto") == ""
    assert "No se entiende" in aviso_fecha_operacion("10/11/2026", "mañana")


def test_el_periodo_leido_llega_a_la_factura_y_al_excel_como_un_dia():
    from facturas_excel.exportar import _valor_celda
    assert _valor_celda("fecha_operacion", "01/10/2026 - 31/10/2026",
                        "texto") == "31/10/2026"
    # La fecha de la factura no: ha de ser una fecha.
    assert validacion.fecha_de("01/10/2026 - 31/10/2026") is None


def test_en_la_tabla_un_gasto_facturado_dias_despues_no_queda_en_ambar(
        monkeypatch):
    monkeypatch.setattr(validacion, "_hoy", lambda: date(2027, 1, 20))
    gasto = _ventana([_factura("F-1", fecha="02/10/2026",
                               fecha_operacion="30/09/2026")])
    assert not any("fecha de operación" in str(m)
                   for m in gasto.filas[0].mensajes)
    venta = _ventana([_factura("V-1", fecha="02/10/2026", concepto="705",
                               subclave=None, fecha_operacion="30/09/2026")],
                     tipo="venta")
    assert any("otro trimestre" in str(m) for m in venta.filas[0].mensajes)


def test_el_prompt_pide_la_fecha_de_operacion_solo_si_viene_expresa():
    from facturas_excel.extraccion import _PROMPT
    assert 'rellena "fecha_operacion" SOLO si la factura indica' in _PROMPT
    assert "pon su ULTIMO dia" in _PROMPT


# =====================================================================
# F7. Recoger: la duda de los dos años, solo cuando la hay
# =====================================================================
class _Enero(date):
    @classmethod
    def today(cls):
        return cls(2027, 1, 20)


@pytest.mark.parametrize("texto, duda", [
    # Una fecha vieja suelta (el Registro Mercantil, el contrato, la póliza).
    ("Factura 123 Fecha 15/12/2026 Total 121,00. Inscrita en el Registro "
     "Mercantil el 12/03/2005, tomo 1", False),
    ("Fecha factura 03/12/2026. Lectura anterior 02/11/2026, lectura actual "
     "02/12/2026. Contrato de 14/06/2019", False),
    ("Fecha 03/01/2027 Periodo 01/12/2026 a 31/12/2026. Póliza vigente "
     "desde 01/01/2025", True),
    # Una referencia con pinta de fecha de dos cifras no cuenta.
    ("Fecha 10/12/2026 Ref. pedido 12-10-26 y 11-01-27", False),
    # Una sola del otro año entre muchas (menos de tres de cada diez).
    ("04/01/2027 " + " ".join(f"{d:02d}/12/2026" for d in range(1, 9)), False),
    # La duda de verdad: la factura de enero de un suministro de diciembre.
    ("Fecha: 04/01/2027 Suministro del 01/12/2026 al 31/12/2026", True),
    ("Fecha 04/01/2027 Entrega 30/12/2026", True),
])
def test_recoger_solo_duda_del_ejercicio_con_dos_anios_seguidos_y_recientes(
        monkeypatch, texto, duda):
    from facturas_excel import recoger
    monkeypatch.setattr(recoger, "date", _Enero)
    assert bool(recoger._duda_de_dos_anos(texto)) is duda
    if duda:
        assert "2026 y de 2027" in recoger._duda_de_dos_anos(texto)


# =====================================================================
# F8. Modelos de lectura: ningún aviso falso
# =====================================================================
from types import SimpleNamespace

from facturas_excel import modelos_gemini


def _google(*modelos):
    """Un cliente de Gemini de mentira: [(nombre, acciones o None)]."""
    lista = [SimpleNamespace(name=nombre, display_name=nombre,
                             supported_actions=acciones)
             for nombre, acciones in modelos]
    return SimpleNamespace(models=SimpleNamespace(list=lambda: iter(lista)))


_LEE = ["generateContent"]
_CONFIGURADOS = ["gemini-3.8-flash", "gemini-3.7-flash"]


@pytest.mark.parametrize("lista, faltan", [
    # La lista no trae las acciones de ninguno: no se filtra por ellas.
    ([("models/gemini-3.8-flash", None), ("models/gemini-3.7-flash", None)], []),
    # El mismo modelo con su coletilla de versión, con o sin «models/».
    ([("models/gemini-3.8-flash-001", _LEE), ("gemini-3.7-flash", _LEE)], []),
    ([("gemini-3.8-flash", _LEE), ("models/gemini-3.7", _LEE)], []),
    # Una lista rara (ni un Flash para leer): no se afirma nada.
    ([("models/texto-raro-1", _LEE)], []),
    ([("models/gemini-embedding-001", ["embedContent"])], []),
    # Y cuando falta de verdad, se dice.
    ([("models/gemini-4.0-flash", _LEE), ("models/gemini-3.7-flash", _LEE)],
     ["gemini-3.8-flash"]),
    ([("models/gemini-3.8-flash", ["bidiGenerateContent"]),
      ("models/gemini-3.7-flash", _LEE)], ["gemini-3.8-flash"]),
])
def test_no_se_avisa_de_un_modelo_que_si_esta(lista, faltan):
    r = modelos_gemini.comprobar("clave", _CONFIGURADOS, _google(*lista))
    assert r["faltan"] == faltan


def test_el_aviso_del_modelo_dice_lo_que_se_ha_visto_sin_dar_nada_por_roto():
    aviso = modelos_gemini.texto_aviso(["gemini-3.8-flash"], ["gemini-4.0-flash"])
    assert aviso == ("El modelo gemini-3.8-flash no aparece en la lista de "
                     "Google: compruébelo en Modelos de lectura (el más "
                     "reciente de la lista es gemini-4.0-flash).")
    assert "no se leerán" not in aviso


# =====================================================================
# F9. El diálogo de modelos no toca sus controles desde el otro hilo
# =====================================================================
def test_lo_elegido_se_lee_en_el_hilo_de_la_ventana(monkeypatch):
    import threading
    import time
    from facturas_excel.dialogo_modelos import DialogoModelos
    d = DialogoModelos()
    quien, de_verdad = [], d.elegidos

    def elegidos():
        quien.append(threading.current_thread() is threading.main_thread())
        return de_verdad()
    monkeypatch.setattr(d, "elegidos", elegidos)
    recibido = []
    monkeypatch.setattr(
        modelos_gemini, "comprobar",
        lambda clave, configurados: recibido.append(configurados) or {
            "faltan": [], "disponibles": ["gemini-3.8-flash"]})
    d.ver_disponibles("clave-falsa")
    limite = time.time() + 5
    while not recibido and time.time() < limite:
        _app.processEvents()
        time.sleep(0.01)
    d._hilo_modelos._hilo.join(5)
    _app.processEvents()
    assert quien == [True]
    assert recibido == [["gemini-3.8-flash", "gemini-3.7-flash"]]


# =====================================================================
# F11. «Gemini va despacio» solo si es verdad
# =====================================================================
def _resumen_lectura(hojas, repetidas, media=2.0):
    from facturas_excel import tiempos
    return {"hojas": hojas, "leidas": hojas, "total": hojas * media,
            "gemini_media": media,
            "reintentos": {c: 0 for c in tiempos.CLASES_REINTENTO} | {
                "503": repetidas}}


@pytest.mark.parametrize("hojas, repetidas, media, lo_dice", [
    (40, 1, 2.0, False),      # una repetida en cuarenta hojas: lo normal
    (40, 3, 2.0, False),      # menos de una de cada diez
    (40, 4, 2.0, True),
    (5, 1, 2.0, False),
    (5, 2, 2.0, True),
    (40, 0, 20.0, True),      # la media sí es lenta
])
def test_gemini_despacio_solo_con_media_lenta_o_bastantes_repetidas(
        hojas, repetidas, media, lo_dice):
    from facturas_excel import tiempos
    texto = tiempos.texto_estado([_resumen_lectura(hojas, repetidas, media)])
    assert ("Gemini está contestando despacio" in texto) is lo_dice


def test_el_json_que_ya_no_se_repite_no_cuenta_como_peticion_repetida(
        monkeypatch):
    from facturas_excel import extraccion
    monkeypatch.setattr(extraccion.genai, "Client", lambda **kw: None)
    extractor = extraccion.Extractor("clave-de-prueba", modelos=["gemini-uno"])
    extractor.client = SimpleNamespace(models=SimpleNamespace(
        generate_content=lambda **kw: SimpleNamespace(
            text="esto no es json", model_version="gemini-uno",
            usage_metadata=None, candidates=[])))
    with pytest.raises(extraccion.ErrorLectura):
        extractor._leer_con("gemini-uno", b"imagen", 1)
    assert extractor.reintentos == {"json": 2}        # tres peticiones


# =====================================================================
# F14. Los motivos del filtro: títulos fijos, sin cifras ni nombres
# =====================================================================
def test_los_motivos_nuevos_tienen_su_titulo():
    from facturas_excel import motivos
    assert motivos.titulos(
        "Faltan 2 facturas de PROVEEDOR PRUEBA SL: la numeración salta. "
        "¿Se han traspapelado?") == ("Hueco en la numeración",)
    assert motivos.titulos(
        "Rectifica a la factura F-22, que no está en este lote: la original "
        "no consta en el registro: compruebe que está registrada.") == (
            "Rectificativa",)
    assert motivos.titulos(
        "Sustituye a la factura A-1, que no está en este lote: la original "
        "no se registra.") == ("Sustituida por otra",)


@pytest.mark.parametrize("aviso", [
    "PROVEEDOR PRUEBA SL factura 2026-0012 no encaja con lo anterior",
    "Compruebe a JUAN PRUEBA",
    "El proveedor Talleres Prueba no está dado de alta",
    "Salta del F-12 al F-15",
    "Lleva 3 hojas de más",
])
def test_un_aviso_desconocido_con_cifras_o_nombres_va_a_otros_avisos(aviso):
    from facturas_excel import motivos
    assert motivos.titulos(aviso) == (motivos.OTROS,)
    # Y el que no trae nada de eso conserva su principio como título.
    assert motivos.titulos("Aviso raro del proveedor «UNO SL»: 12,50 de más") \
        == ("Aviso raro del proveedor",)


# =====================================================================
# F15. Panel «Campaña»: lo cambiado se ve y se deshace
# =====================================================================
from facturas_excel import clientes


def test_en_campana_el_ultimo_cambio_se_dice_y_se_puede_deshacer():
    from facturas_excel.dialogo_campana import C_IRPF, DialogoCampana
    campana._registro_de_prueba()
    clientes.guardar_regimen_irpf(CLIENTE, clientes.OTRO)
    d = DialogoCampana(hoy=date(2027, 1, 15))
    assert not d.btn_deshacer.isVisibleTo(d)
    irpf = d.tabla.cellWidget(0, C_IRPF)
    irpf.setCurrentIndex(irpf.findData(clientes.DIRECTA))
    assert d.lbl_cambio.text() == "Cambiado: ANA PRUEBA → Estimación directa"
    assert d.btn_deshacer.isVisibleTo(d)
    assert d.btn_deshacer.text() == "Deshacer el último"
    assert clientes.regimen_irpf(CLIENTE) == clientes.DIRECTA

    d.btn_deshacer.click()

    assert clientes.regimen_irpf(CLIENTE) == clientes.OTRO
    assert irpf.currentData() == clientes.OTRO
    assert d.lbl_cambio.text() == "Deshecho: ANA PRUEBA vuelve a «Módulos u otro»."
    assert not d.btn_deshacer.isVisibleTo(d)


def test_en_campana_la_rueda_del_raton_no_cambia_un_regimen():
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from facturas_excel.dialogo_campana import C_IVA, DialogoCampana
    campana._registro_de_prueba()
    d = DialogoCampana(hoy=date(2027, 1, 15))
    iva = d.tabla.cellWidget(0, C_IVA)
    antes = iva.currentIndex()
    for giro in (-120, 120):
        evento = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0),
                             QPoint(0, giro), Qt.NoButton, Qt.NoModifier,
                             Qt.NoScrollPhase, False)
        QApplication.sendEvent(iva, evento)
    assert iva.currentIndex() == antes and not d.cambiados


def test_en_campana_una_sociedad_con_recargo_guardado_ensena_lo_que_hay():
    from facturas_excel.dialogo_campana import (
        C_IVA, DialogoCampana, RECARGO_EN_SOCIEDAD)
    campana._registro_de_prueba()
    clientes.guardar_regimen_recargo(SOCIEDAD, clientes.TOTAL)
    d = DialogoCampana(hoy=date(2027, 1, 15))
    iva = d.tabla.cellWidget(2, C_IVA)
    # Antes salía «Normal (con desglose)» con «recargo» guardado debajo.
    assert iva.currentData() == clientes.regimen_recargo(SOCIEDAD) == clientes.TOTAL
    assert iva.currentText() == RECARGO_EN_SOCIEDAD
    assert "art. 148" in iva.toolTip()
    # A las demás sociedades sigue sin ofrecérseles.
    clientes.guardar_regimen_recargo(SOCIEDAD, clientes.DESGLOSE)
    otra = DialogoCampana(hoy=date(2027, 1, 15))
    assert otra.tabla.cellWidget(2, C_IVA).findData(clientes.TOTAL) < 0


# =====================================================================
# F16. El periodo del nombre del Excel dice los trimestres que lleva
# =====================================================================
def test_la_etiqueta_del_periodo_no_dice_trimestres_que_no_lleva():
    from facturas_excel import archivo
    from facturas_excel.recoger import _RE_EXCEL
    assert archivo.etiqueta_periodo(2026, [1, 4]) == "1T+4T-2026"   # no «2026»
    assert archivo.etiqueta_periodo(2026, [1, 3]) == "1T+3T-2026"   # no «1T-3T»
    assert archivo.etiqueta_periodo(2026, [4, 2, 1]) == "1T+2T+4T-2026"
    assert archivo.etiqueta_periodo(2026, [2, 3]) == "2T-3T-2026"
    assert archivo.etiqueta_periodo(2026, [1, 2, 3]) == "1T-3T-2026"
    assert archivo.etiqueta_periodo(2026, [1, 2, 3, 4]) == "2026"
    assert archivo.etiqueta_periodo(2026, [3]) == "3T-2026"
    # «Recoger sueltos» lo reconoce igual.
    for nombre in ("GASTOS_1T+4T-2026_TALLERES PRUEBA SL.xlsx",
                   "INGRESOS_1T+2T+4T-2026_TALLERES PRUEBA SL_2.xlsx",
                   "GASTOS_1T-3T-2026_TALLERES PRUEBA SL.xlsx"):
        assert _RE_EXCEL.match(nombre).group(2) == "TALLERES PRUEBA SL", nombre


# =====================================================================
# F17. «Poner» la cuenta al resto no pisa lo exportado ni lo puesto a mano
# =====================================================================
def test_poner_la_cuenta_al_resto_respeta_lo_exportado_y_lo_puesto_a_mano():
    from datetime import datetime
    from facturas_excel import registro_facturas
    facturas = [_factura(f"F-{i}") for i in range(1, 5)]
    # La F-3 ya salió hacia Aplifisa con su cuenta.
    registro_facturas.exportar(CLIENTE, {"gasto": [facturas[2]]},
                               {"gasto": "GASTOS.xlsx"}, "CLIENTE PRUEBA",
                               cuando=datetime(2026, 11, 20, 10, 0))
    v = _ventana(facturas)
    assert v.filas[2].ya_exportada
    # La F-2 tiene su cuenta puesta a mano.
    v.tabla.item(1, C_CUENTA).setText("629")
    v.tabla.item(1, C_GXX).setText("G22")
    v.banda.ocultar()

    v.tabla.item(0, C_CUENTA).setText("628")
    v.tabla.item(0, C_GXX).setText("G16")

    assert "tiene 1 línea(s) más en el lote con otra cuenta" in v.banda.lbl.text()
    assert ("2 no se tocan: ya exportadas o con la cuenta puesta a mano."
            in v.banda.lbl.text())
    v.banda.btn_deshacer.click()                      # «Poner»
    assert campana._cuentas(v) == [("628", "G16"), ("629", "G22"),
                                   ("622", "G13"), ("628", "G16")]
    assert "puesta en 1 línea(s) más" in v.banda.lbl.text()
    assert "2 no se tocan" in v.banda.lbl.text()


# =====================================================================
# F18. El ofrecimiento de la cuenta no tapa el aviso de la exportación
# =====================================================================
def test_ofrecer_la_cuenta_espera_a_que_se_cierre_el_aviso_de_exportar(
        monkeypatch, tmp_path):
    v = _exportable(monkeypatch, tmp_path)
    v._exportar_todo()
    v._esperar_archivo()
    aviso = v.banda.lbl.text()
    assert aviso.startswith("Exportación terminada") and v.banda.botones_extra
    # Llega otra factura del proveedor, sin exportar, y se cambia una cuenta.
    v._anadir_fila(b"", _factura("F-9"), "gasto", "622", "G13", "", "b1")
    v._revalidar_todo()
    v.tabla.item(0, C_CUENTA).setText("628")
    v.tabla.item(0, C_GXX).setText("G16")
    # El aviso de la exportación sigue ahí, con sus botones…
    assert v.banda.lbl.text() == aviso
    assert [b.text() for b in v.banda.botones_extra][-1] == "Siguiente cliente"
    # …y se dice abajo.
    assert "se le ofrecerá ponerles la 628 (G16)" in v.lbl_estado.text()
    # Al cerrarlo, se ofrece (y no para la que ya está exportada).
    v.banda.btn_cerrar.click()
    assert "tiene 1 línea(s) más en el lote con otra cuenta" in v.banda.lbl.text()
    assert "1 no se toca: ya exportada o con la cuenta puesta a mano." in (
        v.banda.lbl.text())
    assert v.banda.btn_deshacer.text() == "Poner"
    v.banda.btn_deshacer.click()
    assert campana._cuentas(v) == [("628", "G16"), ("622", "G13"),
                                   ("628", "G16")]


# =====================================================================
# F19. Tarifas y tope de gasto: lo que se dice es verdad
# =====================================================================
def test_una_tarifa_a_mano_igual_a_la_de_antes_del_cambio_no_congela_el_precio():
    from facturas_excel import ajustes, costes
    ajustes.guardar("precios_modelos", {"gemini-3.7-flash": [0.75, 3.75]})
    assert costes.precio_de("gemini-3.7-flash", date(2026, 12, 31)) == (
        (0.75, 3.75), True)
    # En 2027 vale la tabla con su subida, no lo escrito en 2026.
    assert costes.precio_de("gemini-3.7-flash", date(2027, 1, 15)) == (
        (1.50, 7.50), True)
    # Una tarifa distinta sí manda, antes y después.
    ajustes.guardar("precios_modelos", {"gemini-3.7-flash": [1.0, 5.0]})
    assert costes.precio_de("gemini-3.7-flash", date(2027, 1, 15)) == (
        (1.0, 5.0), True)


def test_el_aviso_del_tope_con_un_modelo_sin_tarifa_dice_que_es_estimacion():
    from facturas_excel import costes
    costes.guardar_tope(1.0)
    costes.registrar("gemini-3.8-flash", 1_000_000, 100_000)    # sin tarifa
    aviso = costes.aviso_tope()
    assert "superado el tope" in aviso
    assert "sin tarifa conocida" in aviso and "es una estimación" in aviso
    assert "el gasto real puede ser menor" in aviso
    # No se afirma lo que no es verdad: el tope del programa solo avisa.
    assert "fallarán" not in aviso
    assert "El programa sigue leyendo" in aviso


def test_el_aviso_del_tope_con_tarifa_conocida_no_habla_de_estimacion():
    from facturas_excel import costes
    costes.guardar_tope(1.0)
    costes.registrar("gemini-2.5-flash", 10_000_000, 100_000)
    aviso = costes.aviso_tope()
    assert "superado el tope" in aviso and "estimación" not in aviso
    assert "fallarán" not in aviso


# =====================================================================
# F20. lecturas.log lleva el nombre del fichero: que se sepa
# =====================================================================
def test_el_diagnostico_advierte_de_que_los_tiempos_llevan_nombres_de_fichero():
    from PySide6.QtWidgets import QLabel
    from facturas_excel import tiempos
    from facturas_excel.dialogo_pendientes import DialogoPendientes
    # El registro lleva el nombre del fichero, que puede ser el del cliente…
    assert "CLIENTE PRUEBA 4T.pdf" in tiempos.linea(
        tiempos.Cronometro("/x/CLIENTE PRUEBA 4T.pdf").resumen(0))
    # …así que ni la cabecera lo niega ni el diagnóstico lo calla.
    assert "Ningún dato de las facturas" not in tiempos.__doc__
    d = DialogoPendientes("1.27.0", al_arrancar=False)
    rotulos = [x.text() for x in d.findChildren(QLabel)]
    assert any("incluye nombres de fichero" in t for t in rotulos)
