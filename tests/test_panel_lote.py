"""Distribución 6 · «Panel del lote»: el lote de un vistazo a la izquierda.

El panel es otra vista de los desplegables de filtro: pulsar una entrada
hace lo mismo que elegirla en su desplegable (no filtra por su cuenta), se
mantiene al día en los dos sentidos y enseña cuántas líneas tiene cada
opción. Solo en esta distribución se quitan de la vista los desplegables;
las otras cinco quedan como estaban.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from facturas_excel import ajustes, distribucion
from facturas_excel.app import VentanaPrincipal
from facturas_excel.lote import CON_ERROR, POR_REVISAR
from facturas_excel.modelo import Factura
from facturas_excel.ventana_comun import TODOS_LOS_BLOQUES

_app = QApplication.instance() or QApplication([])
OTRAS = [d.clave for d in distribucion.DISTRIBUCIONES if d.clave != "panel_lote"]
DESPLEGABLES = ("combo_filtro_estado", "combo_filtro_motivo",
                "combo_filtro_mes", "combo_filtro_bloque")


@pytest.fixture
def guardado(monkeypatch):
    datos = {}
    leer = ajustes.leer
    monkeypatch.setattr(ajustes, "guardar",
                        lambda clave, valor: datos.__setitem__(clave, valor))
    monkeypatch.setattr(ajustes, "leer",
                        lambda clave, defecto=None: datos[clave] if clave in datos
                        else leer(clave, defecto))
    return datos


def _procesar(veces=4):
    for _ in range(veces):
        _app.processEvents()


def _factura(numero, **cambios):
    datos = dict(num_factura=numero, fecha="03/11/2026",
                 nombre="PROVEEDOR PRUEBA SL", nif="B12345674", concepto="622",
                 subclave="G13", base_iva=100.0, pct_iva=21.0, cuota_iva=21.0,
                 total_impreso=121.0, confianza_ia="alta", verificacion="doble")
    datos.update(cambios)
    return Factura(**datos)


def _ventana(ancho=1920, alto=1040, elegir=True):
    """Ocho gastos (dos tacos, tres meses; tres por revisar y uno con error)
    y dos ingresos."""
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    v._cliente_nif, v._cliente_nombre = "12345678Z", "CLIENTE PRUEBA"
    v._bloques = [{"nombre": nombre, "cliente": "CLIENTE PRUEBA",
                   "nif": "12345678Z", "tipo_declarado": "", "procesadas": []}
                  for nombre in ("Taco 1", "Taco 2")]
    for i in range(1, 9):
        extra = {}
        if i in (2, 5):
            extra = dict(confianza_ia="baja", verificacion="")
        if i == 3:
            extra = dict(total_impreso=999.0)
        if i == 7:
            extra = dict(nif="")
        f = _factura(f"F-{i}", base_iva=100.0 + i, cuota_iva=round((100 + i) * .21, 2),
                     fecha=f"0{i}/{10 + i % 3}/2026", **extra)
        if "total_impreso" not in extra:
            f.total_impreso = round(f.base_iva + f.cuota_iva, 2)
        v._anadir_fila(b"", f, "gasto", "622", "G13", "",
                       "Taco 1" if i <= 5 else "Taco 2")
    for i in (1, 2):
        v._anadir_fila(b"", _factura(f"V-{i}", nombre="UN COMPRADOR PRUEBA SL",
                                     nif="00000000T", concepto="705", subclave="",
                                     fecha=f"1{i}/11/2026"),
                       "venta", "705", "", "", "Taco 2")
    v._actualizar_combo_bloques()
    v._revalidar_todo()
    v._pintar_cliente()
    v.resize(ancho, alto)
    v.show()
    _procesar()
    if elegir:
        v._elegir_distribucion("panel_lote")
        _procesar()
    return v


def _visibles(v) -> list:
    return [r for r in range(v.tabla.rowCount()) if not v.tabla.isRowHidden(r)]


def _clic(v, clave, indice) -> None:
    """Un clic de ratón de verdad sobre esa entrada del panel."""
    arbol = v.panel_lote.arbol
    elemento = v.panel_lote.elemento(clave, indice)
    assert elemento is not None, (clave, indice)
    arbol.scrollToItem(elemento)
    _procesar()
    QTest.mouseClick(arbol.viewport(), Qt.LeftButton,
                     pos=arbol.visualItemRect(elemento).center())
    _procesar()


def test_esta_en_el_menu_y_no_es_la_de_por_defecto(guardado):
    v = _ventana(elegir=False)
    assert distribucion.POR_DEFECTO == "cuadre"
    assert v._distribucion.clave == "cuadre"
    accion = v.acciones_distribucion["panel_lote"]
    assert accion.text() == ("6 · Panel del lote — filtrar con un clic y ver "
                             "el lote de un vistazo")
    accion.trigger()
    _procesar()
    assert v._distribucion.clave == "panel_lote" and accion.isChecked()
    assert guardado["distribucion"] == "panel_lote"
    v.close()


def test_el_panel_a_la_izquierda_la_tabla_con_los_totales_y_la_factura(guardado):
    v = _ventana()
    assert [v.split_revision.widget(i) for i in range(3)] == [
        v.panel_lote, v.split_centro, v.factura_card]
    assert [v.split_centro.widget(i) for i in range(2)] == [
        v.tabla_card, v.totales_card]
    # De izquierda a derecha y, en el centro, la tabla encima de los totales.
    def x(pieza):
        return pieza.mapTo(v, pieza.rect().topLeft()).x()

    def y(pieza):
        return pieza.mapTo(v, pieza.rect().topLeft()).y()
    assert x(v.panel_lote) < x(v.tabla_card) < x(v.factura_card)
    assert x(v.tabla_card) == x(v.totales_card)
    assert y(v.tabla_card) < y(v.totales_card)
    # Columna estrecha; la tabla, entera (sin lista «con lo justo»).
    assert 220 <= v.panel_lote.width() <= 320, v.panel_lote.width()
    assert v.tabla_card.width() > 3 * v.panel_lote.width()
    assert not v._distribucion.tabla_compacta
    # Los totales a lo ancho, como el listado de Aplifisa (como la 4), y la
    # factura con la hoja arriba y lo leído debajo (como la 1).
    assert not v.tabla_su_suma.vertical and v.tabla_su_suma.isVisible()
    assert v.split_factura.orientation() == Qt.Vertical
    assert v.split_factura.widget(0) is v.visor_scroll
    assert y(v.visor_scroll) < y(v.ficha)
    v.close()


def test_el_panel_dice_de_quien_es_el_lote_y_cuantas_estan_listas(guardado):
    v = _ventana()
    panel = v.panel_lote
    # Lo mismo que la cinta.
    assert panel.lbl_cliente.text() == v.lbl_cliente.text()
    assert "CLIENTE PRUEBA" in panel.lbl_cliente.text()
    assert "12345678Z" in panel.lbl_cliente.text()
    assert panel.lbl_periodo.text() == f"Periodo: {v.combo_periodo.currentText()}"
    # Lo mismo que calcula la distribución 5.
    pendientes = sum(r.presentacion in (POR_REVISAR, CON_ERROR) for r in v.filas)
    assert pendientes
    assert panel.lbl_progreso.text() == v.lbl_progreso.text() \
        == f"{len(v.filas) - pendientes} de {len(v.filas)} listas"
    assert panel.lbl_faltan.text() == f"Faltan {pendientes}"
    assert (panel.barra.value(), panel.barra.maximum()) == (
        len(v.filas) - pendientes, len(v.filas))
    assert panel.lbl_detalle.text() == v.lbl_progreso_detalle.text()
    # Y sigue al día: una revisada más.
    fila = next(r for r, reg in enumerate(v.filas) if reg.presentacion == POR_REVISAR)
    v._seleccionar_fila(fila)
    v._marcar_revisada()
    _procesar()
    assert panel.lbl_faltan.text() == f"Faltan {pendientes - 1}"
    assert panel.barra.value() == len(v.filas) - pendientes + 1
    v.close()


def test_las_secciones_son_los_desplegables_con_su_recuento(guardado):
    v = _ventana()
    panel = v.panel_lote
    assert [clave for clave, _t, _o in panel._secciones] == [
        "estado", "motivo", "tipo", "mes", "bloque"]
    titulos = [panel.arbol.topLevelItem(i).text(0)
               for i in range(panel.arbol.topLevelItemCount())]
    assert titulos == ["ESTADO", "MOTIVO", "TIPO", "MES", "TACO / BLOQUE"]
    # Las mismas opciones, en el mismo orden.
    for clave, combo in (("estado", v.combo_filtro_estado),
                         ("mes", v.combo_filtro_mes),
                         ("bloque", v.combo_filtro_bloque)):
        assert [texto for texto, _n, _a in panel.entradas(clave)] == [
            combo.itemText(i) for i in range(combo.count())], clave
    assert [texto for texto, _n, _a in panel.entradas("tipo")] == [
        "Todos", "Gastos", "Ingresos"]
    # Los motivos, con el número en su columna: «3 · Motivo» → «Motivo», 3.
    motivos = panel.entradas("motivo")
    assert len(motivos) == v.combo_filtro_motivo.count() > 1
    for i, (texto, cuantas, _activa) in enumerate(motivos[1:], start=1):
        assert v.combo_filtro_motivo.itemText(i) == f"{cuantas} · {texto}"
    # Cada recuento es lo que se vería al pulsar la entrada (sin más filtro).
    for clave in ("estado", "motivo", "tipo", "mes", "bloque"):
        for indice, (texto, cuantas, _activa) in enumerate(panel.entradas(clave)):
            panel.pulsar(clave, indice)
            assert len(_visibles(v)) == cuantas, (clave, texto)
            v._limpiar_filtros()
    assert [n for _t, n, _a in panel.entradas("tipo")] == [10, 8, 2]
    assert [n for _t, n, _a in panel.entradas("bloque")] == [10, 5, 5]
    assert sum(n for _t, n, _a in panel.entradas("mes")[1:]) == 10
    # El número se ve en la segunda columna de su entrada.
    assert panel.elemento("tipo", 1).text(1) == "8"
    v.close()


@pytest.mark.parametrize("clave, indice", [
    ("estado", 1), ("estado", 2), ("estado", 3), ("motivo", 1), ("tipo", 1),
    ("tipo", 2), ("mes", 1), ("mes", 2), ("bloque", 1), ("bloque", 2)])
def test_pulsar_una_entrada_filtra_igual_que_su_desplegable(guardado, clave, indice):
    v = _ventana()
    combos = {"estado": v.combo_filtro_estado, "motivo": v.combo_filtro_motivo,
              "mes": v.combo_filtro_mes, "bloque": v.combo_filtro_bloque}
    # Con el desplegable (o con Todos/Gastos/Ingresos)…
    if clave == "tipo":
        list(v.botones_tipo.values())[indice].click()
    else:
        combos[clave].setCurrentIndex(indice)
    _procesar()
    esperado = _visibles(v)
    resumen = v.lbl_resultados.text()
    assert 0 < len(esperado) < v.tabla.rowCount()
    v._limpiar_filtros()
    _procesar()
    assert len(_visibles(v)) == v.tabla.rowCount()
    # …y con un clic en el panel: lo mismo, y el desplegable queda igual.
    _clic(v, clave, indice)
    assert _visibles(v) == esperado
    assert v.lbl_resultados.text() == resumen
    if clave == "tipo":
        assert list(v.botones_tipo.values())[indice].isChecked()
    else:
        assert combos[clave].currentIndex() == indice
    assert v._hay_filtro_activo()
    v.close()


def test_el_panel_no_filtra_por_su_cuenta(guardado):
    """Solo elige en el desplegable, que es quien filtra: con el desplegable
    mudo, el clic lo cambia pero en la tabla no pasa nada."""
    v = _ventana()
    v.combo_filtro_estado.blockSignals(True)
    _clic(v, "estado", 2)
    v.combo_filtro_estado.blockSignals(False)
    assert v.combo_filtro_estado.currentIndex() == 2
    assert len(_visibles(v)) == v.tabla.rowCount()
    v.close()


def test_el_panel_sigue_a_los_desplegables_y_marca_lo_elegido(guardado):
    v = _ventana()
    panel = v.panel_lote
    assert panel.activa("estado") == "Todas las facturas"
    assert panel.activa("tipo") == "Todos"
    assert panel.activa("bloque") == TODOS_LOS_BLOQUES
    assert not panel.btn_limpiar.isVisible()
    # Del desplegable al panel.
    v.combo_filtro_estado.setCurrentIndex(1)
    v.combo_filtro_bloque.setCurrentIndex(2)
    v.botones_tipo["gasto"].click()
    _procesar()
    assert panel.activa("estado") == "Solo por revisar"
    assert panel.activa("bloque") == "Taco 2"
    assert panel.activa("tipo") == "Gastos"
    assert panel.btn_limpiar.isVisible()
    # La elegida se ve marcada (negrita y fondo); las demás, no.
    marcada = panel.elemento("estado", 1)
    assert marcada.font(0).bold() and marcada.background(0).style() != Qt.NoBrush
    otra = panel.elemento("estado", 2)
    assert not otra.font(0).bold() and otra.background(0).style() == Qt.NoBrush
    # Del panel al desplegable, y acumulando como los desplegables.
    _clic(v, "mes", 1)
    assert v.combo_filtro_mes.currentIndex() == 1
    assert v.combo_filtro_estado.currentIndex() == 1
    assert panel.activa("mes") == v.combo_filtro_mes.currentText()
    # «Limpiar filtros», arriba del panel: lo quita todo en los dos sitios.
    panel.btn_limpiar.click()
    _procesar()
    assert not v._hay_filtro_activo()
    assert all(getattr(v, nombre).currentIndex() == 0 for nombre in DESPLEGABLES)
    assert v.botones_tipo["todos"].isChecked()
    assert panel.activa("estado") == "Todas las facturas"
    assert not panel.btn_limpiar.isVisible()
    assert len(_visibles(v)) == v.tabla.rowCount()
    v.close()


def test_los_recuentos_y_las_listas_siguen_al_lote(guardado):
    v = _ventana()
    panel = v.panel_lote
    por_revisar = panel.entradas("estado")[1][1]
    correctas = panel.entradas("estado")[3][1]
    fila = next(r for r, reg in enumerate(v.filas) if reg.presentacion == POR_REVISAR)
    v._seleccionar_fila(fila)
    v._marcar_revisada()
    _procesar()
    assert panel.entradas("estado")[1][1] == por_revisar - 1
    assert panel.entradas("estado")[3][1] == correctas + 1
    # Un taco nuevo sale en su sección; uno quitado, se va.
    v._bloques.append({"nombre": "Taco 3", "cliente": "CLIENTE PRUEBA",
                       "nif": "12345678Z", "tipo_declarado": "", "procesadas": []})
    v._anadir_fila(b"", _factura("F-99", fecha="20/12/2026"), "gasto", "622",
                   "G13", "", "Taco 3")
    v._actualizar_combo_bloques()
    v._revalidar_todo()
    _procesar()
    assert [t for t, _n, _a in panel.entradas("bloque")] == [
        TODOS_LOS_BLOQUES, "Taco 1", "Taco 2", "Taco 3"]
    assert panel.entradas("bloque")[3][1] == 1
    assert panel.entradas("tipo")[0][1] == 11
    _clic(v, "bloque", 3)
    assert len(_visibles(v)) == 1
    v._quitar_bloque()
    _procesar()
    assert [t for t, _n, _a in panel.entradas("bloque")] == [
        TODOS_LOS_BLOQUES, "Taco 1", "Taco 2"]
    assert panel.activa("bloque") == TODOS_LOS_BLOQUES
    v.close()


def test_los_desplegables_solo_se_quitan_de_la_vista_en_la_6(guardado):
    v = _ventana(elegir=False)
    for clave in OTRAS + ["panel_lote"] + OTRAS:
        v._elegir_distribucion(clave)
        _procesar()
        en_panel = clave == "panel_lote"
        for nombre in DESPLEGABLES:
            assert getattr(v, nombre).isVisible() != en_panel, (clave, nombre)
        assert v.caja_tipo.isVisible() != en_panel, clave
        assert v.panel_lote.isVisible() == en_panel, clave
        # El buscador y las acciones, siempre.
        for control in (v.txt_buscar, v.btn_siguiente, v.btn_revisada,
                        v.btn_quitar_bloque, v.btn_eliminar):
            assert control.isVisible(), clave
    v.close()


def test_el_filtro_se_conserva_al_entrar_y_al_salir(guardado):
    v = _ventana(elegir=False)
    v.combo_filtro_estado.setCurrentIndex(3)
    v.botones_tipo["gasto"].click()
    v.txt_buscar.setText("prueba")
    _procesar()
    antes = _visibles(v)
    assert 0 < len(antes) < v.tabla.rowCount()
    v._elegir_distribucion("panel_lote")
    _procesar()
    assert _visibles(v) == antes
    assert v.panel_lote.activa("estado") == "Solo correctas"
    assert v.panel_lote.activa("tipo") == "Gastos"
    assert v.panel_lote.btn_limpiar.isVisible()
    # En la 6, «Limpiar filtros» está arriba del panel (no dos veces).
    assert not v.btn_limpiar_filtros.isVisible()
    _clic(v, "bloque", 1)
    con_bloque = _visibles(v)
    assert con_bloque and set(con_bloque) <= set(antes)
    v._elegir_distribucion("columnas")
    _procesar()
    assert _visibles(v) == con_bloque
    assert v.combo_filtro_estado.isVisible()
    assert v.combo_filtro_estado.currentIndex() == 3
    assert v.combo_filtro_bloque.currentText() == "Taco 1"
    assert v.txt_buscar.text() == "prueba"
    assert v.btn_limpiar_filtros.isVisible()
    v.close()


def test_se_guarda_y_se_restaura_con_sus_divisores(guardado):
    v = _ventana()
    assert guardado["distribucion"] == "panel_lote"
    v.split_revision.setSizes([300, 1000, 580])
    v.split_revision.splitterMoved.emit(300, 1)
    v.split_centro.setSizes([500, 400])
    v.split_centro.splitterMoved.emit(500, 1)
    v.split_factura.setSizes([500, 400])
    v._guardar_divisores()
    revision, centro = v.split_revision.sizes(), v.split_centro.sizes()
    factura = v.split_factura.sizes()
    assert guardado["divisor_panel_lote_revision"] == revision
    assert guardado["divisor_panel_lote_centro"] == centro
    assert guardado["divisor_panel_lote_factura"] == factura
    # Mover el de los totales es cosa de esta distribución: la 4 no se entera.
    assert guardado.get("alto_totales_a_mano_panel_lote") is True
    assert not guardado.get("alto_totales_a_mano")
    # Al ir a otra y volver.
    v._elegir_distribucion("cuadre")
    _procesar()
    assert v.split_revision.count() == 2 and not v._alto_totales_a_mano
    v._elegir_distribucion("panel_lote")
    _procesar()
    for ahora, antes in ((v.split_revision.sizes(), revision),
                         (v.split_centro.sizes(), centro),
                         (v.split_factura.sizes(), factura)):
        assert all(abs(a - b) <= 3 for a, b in zip(ahora, antes)), (ahora, antes)
    v.close()
    # Y al abrir el programa otra vez.
    otra = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    otra.resize(1920, 1040)
    otra.show()
    _procesar()
    assert otra._distribucion.clave == "panel_lote"
    assert otra.acciones_distribucion["panel_lote"].isChecked()
    assert otra.split_revision.widget(0) is otra.panel_lote
    assert not otra.combo_filtro_estado.isVisible()
    # (sin facturas no hay banda de avisos y el alto es otro: en proporción)
    for ahora, antes in ((otra.split_revision.sizes(), revision),
                         (otra.split_centro.sizes(), centro)):
        assert all(abs(a / sum(ahora) - b / sum(antes)) < 0.01
                   for a, b in zip(ahora, antes)), (ahora, antes)
    # Doble clic en el asa: como venía.
    otra.split_revision.doble_clic.emit()
    _procesar()
    assert guardado.get("divisor_panel_lote_revision") != revision
    otra.close()


def test_las_otras_cinco_siguen_como_estaban(guardado):
    """Ni su colocación ni sus tamaños de partida cambian con la sexta."""
    esperado = {
        "columnas": (distribucion.COLUMNAS,
                     {"revision": [700, 480, 620], "factura": [520, 320]}),
        "sobre_hoja": (distribucion.COLUMNAS,
                       {"revision": [680, 500, 620], "factura": [520, 320]}),
        "tabla_arriba": (distribucion.TABLA_ARRIBA,
                         {"principal": [420, 480], "inferior": [1100, 620],
                          "factura": [440, 520]}),
        "cuadre": (distribucion.TOTALES_ABAJO,
                   {"revision": [900, 960], "factura": [480, 440]}),
        "una_a_una": (distribucion.COLUMNAS,
                      {"revision": [520, 760, 620], "factura": [520, 440]}),
    }
    assert [d.clave for d in distribucion.DISTRIBUCIONES] == [*esperado, "panel_lote"]
    for clave, (colocacion, tamanos) in esperado.items():
        d = distribucion.buscar(clave)
        assert (d.colocacion, d.tamanos, d.panel_lote) == (colocacion, tamanos, False)
    assert distribucion.buscar("no existe").clave == "cuadre"
    v = _ventana(elegir=False)
    for clave in ["panel_lote", *esperado]:
        v._elegir_distribucion(clave)
        _procesar()
    # Tras pasar por la 6, cada pieza vuelve a su sitio y el panel se va.
    for clave in esperado:
        v._elegir_distribucion("panel_lote")
        v._elegir_distribucion(clave)
        _procesar()
        assert v.panel_lote.parent() is None and v.split_centro.parent() is None
        assert v.split_centro.count() == 0
        for pieza in (v.tabla_card, v.factura_card, v.totales_card):
            assert pieza.isVisible(), (clave, pieza.objectName())
        assert v._divisor_en_uso("centro") is False
        assert [n for n, _s in v._divisores() if v._divisor_en_uso(n)] == {
            distribucion.COLUMNAS: ["revision", "factura"],
            distribucion.TABLA_ARRIBA: ["principal", "inferior", "factura"],
            distribucion.TOTALES_ABAJO: ["principal", "revision", "factura"],
        }[distribucion.buscar(clave).colocacion]
    v.close()
