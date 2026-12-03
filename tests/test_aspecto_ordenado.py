"""Repaso visual de la 1.28: filtros y acciones ordenados, sin nada cortado.

Se fija lo que se puede fijar sin depender de la letra de cada equipo: que
ningún control se sale de su panel ni se monta con el de al lado, que
«Limpiar filtros» solo sale cuando hay filtro, que cada panel tiene un único
botón de color lleno y que el tema dibuja enteros los desplegables.
"""

import os

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QApplication, QComboBox, QPushButton

from facturas_excel import estilo
from facturas_excel.app import (
    ANCHO_MIN_BUSCADOR, VentanaPrincipal, _ancho_justo_desplegable,
)
from facturas_excel.banda_avisos import AVISO, EXITO
from facturas_excel.modelo import Factura
from facturas_excel.ventana_comun import TEXTO_TABLA_VACIA

_app = QApplication.instance() or QApplication([])

ANCHOS = (1280, 1419, 1920, 2560)


@pytest.fixture(params=[False, True], ids=["sin_tema", "con_tema"])
def tema(request):
    """Con el tema del programa (como lo ve el usuario) y sin él."""
    if not request.param:
        yield False
        return
    anterior, paleta, fuente = _app.styleSheet(), _app.palette(), _app.font()
    estilo.aplicar_tema(_app)
    try:
        yield True
    finally:
        _app.setStyleSheet(anterior)
        _app.setPalette(paleta)
        _app.setFont(fuente)


def _procesar():
    for _ in range(4):
        _app.processEvents()


def _ventana(ancho, alto=849, facturas=6, distribucion="cuadre"):
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    for i in range(facturas):
        tipo = "venta" if i % 3 == 2 else "gasto"
        f = Factura(num_factura=f"F-{i}", nombre="PROVEEDOR PRUEBA SL",
                    nif="B12345674", fecha=f"0{i + 1}/11/2026", base_iva=100.0,
                    pct_iva=21.0, cuota_iva=21.0, total_impreso=121.0,
                    concepto="622", subclave="G13")
        v._anadir_fila(b"", f, tipo, "622", "G13", "", "Parte 1")
    v._revalidar_todo()
    v.resize(ancho, alto)
    v.show()
    _procesar()
    if distribucion != "cuadre":
        v._elegir_distribucion(distribucion)
        _procesar()
    return v


def _en_la_caja(v, control) -> QRect:
    return QRect(control.mapTo(v.caja_herramientas, control.rect().topLeft()),
                 control.size())


def _controles_de_las_filas(v):
    controles = [v.lbl_mostrar, v.combo_filtro_estado, v.combo_filtro_motivo,
                 v.combo_filtro_mes, v.combo_filtro_bloque, v.caja_tipo,
                 v.txt_buscar, v.btn_limpiar_filtros, v.btn_siguiente,
                 v.btn_revisada, v.btn_unir_hojas, v.btn_por_el_total,
                 v.btn_quitar_bloque, v.btn_eliminar]
    return [c for c in controles if c.isVisible()]


def _fila_de(v, control) -> int:
    return next(i for i, fila in enumerate(v.filas_herramientas)
                if fila.indexOf(control) >= 0)


@pytest.mark.parametrize("ancho", ANCHOS)
@pytest.mark.parametrize("distribucion", ["cuadre", "columnas", "tabla_arriba"])
def test_filtros_y_acciones_dentro_del_panel_sin_cortar_ni_montarse(
        tema, ancho, distribucion):
    v = _ventana(ancho, distribucion=distribucion)
    # Con un filtro puesto, que es cuando más controles hay a la vista.
    v.txt_buscar.setText("prueba")
    _procesar()
    assert v.btn_limpiar_filtros.isVisible()
    panel = v.caja_herramientas.rect()
    controles = _controles_de_las_filas(v)
    # Todos menos, si acaso, el embudo (un rótulo que se quita si no cabe).
    assert len(controles) in (13, 14) and v.combo_filtro_bloque in controles
    for control in controles:
        sitio = _en_la_caja(v, control)
        nombre = control.objectName() or type(control).__name__
        assert panel.contains(sitio), (nombre, sitio, panel)
        # Ni cortado: cada uno, al menos lo que pide su contenido.
        minimo = (_ancho_justo_desplegable(control) if isinstance(control, QComboBox)
                  else control.minimumSizeHint().width())
        minimo = min(minimo, control.maximumWidth())    # los de ancho fijo
        assert control.width() >= minimo, (nombre, control.width(), minimo)
    assert v.txt_buscar.width() >= ANCHO_MIN_BUSCADOR
    for i, uno in enumerate(controles):
        for otro in controles[i + 1:]:
            assert not _en_la_caja(v, uno).intersects(_en_la_caja(v, otro)), (
                uno.objectName(), otro.objectName())
    # Los filtros, encima de las acciones; el tipo y el buscador, juntos.
    assert _fila_de(v, v.combo_filtro_estado) == 0
    assert _fila_de(v, v.caja_tipo) <= _fila_de(v, v.txt_buscar) < _fila_de(
        v, v.btn_siguiente)
    assert _fila_de(v, v.btn_limpiar_filtros) == _fila_de(v, v.txt_buscar)
    v.close()


def test_con_sitio_los_filtros_van_en_una_sola_fila_y_en_su_orden(tema):
    v = _ventana(2560, 1380)
    orden = [v.lbl_mostrar, v.combo_filtro_estado, v.combo_filtro_motivo,
             v.combo_filtro_mes, v.combo_filtro_bloque, v.caja_tipo, v.txt_buscar]
    assert {_fila_de(v, c) for c in orden} == {0}
    posiciones = [_en_la_caja(v, c).x() for c in orden]
    assert posiciones == sorted(posiciones)
    # Las acciones, en la fila siguiente: las del flujo a la izquierda y las
    # que quitan, juntas a la derecha.
    acciones = [v.btn_siguiente, v.btn_revisada, v.btn_unir_hojas,
                v.btn_por_el_total, v.btn_quitar_bloque, v.btn_eliminar]
    assert {_fila_de(v, b) for b in acciones} == {1}
    xs = [_en_la_caja(v, b).x() for b in acciones]
    assert xs == sorted(xs)
    hueco = xs[4] - _en_la_caja(v, v.btn_por_el_total).right()
    assert hueco > 40                       # separadas del resto
    assert _en_la_caja(v, v.btn_eliminar).right() >= v.caja_herramientas.width() - 2
    # Todos con su nombre, y todos los controles de las dos filas igual de altos.
    assert [b.text() for b in acciones] == [
        "Siguiente incidencia", "Marcar revisada", "Unir hojas", "Por el total",
        "Quitar bloque", "Eliminar"]
    if tema:
        altos = {c.height() for c in orden[1:5] + [v.txt_buscar] + acciones
                 + list(v.botones_tipo.values())}
        assert altos == {estilo.ALTO_CONTROL}
    v.close()


@pytest.mark.parametrize("ancho", ANCHOS)
def test_ningun_desplegable_se_queda_solo_en_una_fila(tema, ancho):
    v = _ventana(ancho)
    desplegables = (v.combo_filtro_estado, v.combo_filtro_motivo,
                    v.combo_filtro_mes, v.combo_filtro_bloque)
    por_fila = {}
    for combo in desplegables:
        por_fila.setdefault(_fila_de(v, combo), []).append(combo)
    assert all(len(grupo) >= 2 for grupo in por_fila.values()), por_fila
    v.close()


def test_si_no_caben_baja_el_grupo_entero_de_tipo_y_buscador():
    v = _ventana(1280, 720)
    # Los cuatro desplegables no se separan del primero salvo por falta de
    # sitio real, y el tipo va siempre en la misma fila que el buscador.
    assert _fila_de(v, v.caja_tipo) == _fila_de(v, v.txt_buscar)
    if _fila_de(v, v.caja_tipo) > 0:
        ultimo_desplegable = max(_fila_de(v, c) for c in (
            v.combo_filtro_estado, v.combo_filtro_motivo, v.combo_filtro_mes,
            v.combo_filtro_bloque))
        assert _fila_de(v, v.caja_tipo) == ultimo_desplegable + 1
    v.close()


def test_limpiar_filtros_solo_aparece_con_filtro_y_no_mueve_nada():
    v = _ventana(1419)
    assert not v._hay_filtro_activo()
    assert not v.btn_limpiar_filtros.isVisible()
    antes = {c: _en_la_caja(v, c).topLeft() for c in _controles_de_las_filas(v)}
    for poner, quitar in (
            (lambda: v.txt_buscar.setText("prueba"), v.txt_buscar.clear),
            (lambda: v.combo_filtro_estado.setCurrentIndex(3),
             lambda: v.combo_filtro_estado.setCurrentIndex(0)),
            (v.botones_tipo["gasto"].click, v.botones_tipo["todos"].click)):
        poner()
        _procesar()
        assert v.btn_limpiar_filtros.isVisible()
        # Nada cambia de sitio al aparecer (solo se encoge el buscador).
        assert {c: _en_la_caja(v, c).topLeft() for c in antes} == antes
        quitar()
        _procesar()
        assert not v.btn_limpiar_filtros.isVisible()
    v.txt_buscar.setText("prueba")
    v.botones_tipo["venta"].click()
    _procesar()
    v.btn_limpiar_filtros.click()
    _procesar()
    assert v.txt_buscar.text() == "" and v.botones_tipo["todos"].isChecked()
    assert not v.btn_limpiar_filtros.isVisible()
    v.close()


def test_un_unico_boton_primario_por_panel():
    v = _ventana(1419)
    primarios = ("primario", "accionPrincipal")

    def llenos(panel):
        return [b for b in panel.findChildren(QPushButton)
                if b.objectName() in primarios and b.isVisible()]
    assert llenos(v.tabla_card) == [v.btn_siguiente]
    assert llenos(v.factura_card) == [v.btn_correcta_siguiente]
    assert llenos(v.totales_card) == []
    # Dar por revisada, con el mismo nivel a los dos lados.
    assert (v.btn_revisada.objectName() == v.btn_revisada_factura.objectName()
            == "accionDestacada")
    # Las que quitan: sobrias (el rojo, en el icono y al pasar el ratón).
    assert v.btn_quitar_bloque.objectName() == v.btn_eliminar.objectName() \
        == "accionPeligrosa"
    # Y arriba, la única de color lleno es «Exportar a Aplifisa».
    assert v.btn_gastos.objectName() == "cintaPrimaria"
    assert [b for b in v._botones_grandes
            if b.objectName() == "cintaPrimaria"] == [v.btn_gastos]
    v.close()


def test_sin_facturas_la_tabla_dice_por_donde_empezar_y_no_hay_barra():
    v = _ventana(1419, facturas=0)
    assert v.tabla.lbl_vacia.isVisible()
    assert v.tabla.lbl_vacia.text() == TEXTO_TABLA_VACIA
    assert "Abra un PDF o escanee para empezar" in TEXTO_TABLA_VACIA
    assert v.tabla.lbl_vacia.geometry() == v.tabla.viewport().rect()
    assert v.tabla.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
    assert not v.tabla.horizontalScrollBar().isVisible()
    # Nada que revisar ni quitar: las acciones, apagadas.
    for boton in (v.btn_siguiente, v.btn_revisada, v.btn_unir_hojas,
                  v.btn_por_el_total, v.btn_quitar_bloque, v.btn_eliminar,
                  v.btn_correcta_siguiente):
        assert not boton.isEnabled()
    # Ningún texto se repite entre la tabla, la hoja y lo leído.
    textos = [v.tabla.lbl_vacia.text(), v.lbl_origen.text(), v.lbl_img.text()]
    assert len(set(textos)) == 3
    assert "Suelte aquí" not in " ".join(textos)

    f = Factura(num_factura="F-1", nombre="PROVEEDOR PRUEBA SL", nif="B12345674",
                fecha="03/11/2026", base_iva=100.0, pct_iva=21.0, cuota_iva=21.0,
                total_impreso=121.0, concepto="622", subclave="G13")
    v._anadir_fila(b"", f, "gasto", "622", "G13", "", "Parte 1")
    v._revalidar_todo()
    _procesar()
    assert not v.tabla.lbl_vacia.isVisible()
    assert v.tabla.horizontalScrollBarPolicy() == Qt.ScrollBarAsNeeded
    assert v.btn_siguiente.isEnabled() and v.btn_eliminar.isEnabled()
    assert v.btn_correcta_siguiente.isEnabled()
    v.tabla.selectRow(0)
    v._eliminar_seleccion()
    _procesar()
    assert v.tabla.rowCount() == 0 and v.tabla.lbl_vacia.isVisible()
    assert not v.btn_siguiente.isEnabled()
    v.close()


def test_el_tema_dibuja_enteros_los_desplegables():
    qss = estilo.QSS
    # Borde y radio propios, la zona de la flecha sin borde y flecha propia:
    # a medias, Qt mezclaba el marco del sistema (la sombra abajo-derecha).
    assert "QComboBox::drop-down" in qss and "QComboBox::down-arrow" in qss
    zona = qss.split("QComboBox::drop-down", 1)[1].split("}}" if "}}" in qss else "}", 1)[0]
    assert "border: none" in zona
    ruta = estilo._recurso("chevron-down.svg")
    assert os.path.isfile(ruta) and "\\" not in ruta
    assert f'url("{ruta}")' in qss
    # Una sola altura para botones, casillas y desplegables.
    assert qss.count(f"min-height: {estilo.ALTO_CONTROL - 2}px") >= 2
    assert (estilo.ESPACIO_1, estilo.ESPACIO_2, estilo.ESPACIO_3,
            estilo.ESPACIO_4) == (4, 8, 12, 16)
    # Solo dos pesos de letra en toda la hoja.
    import re
    assert set(re.findall(r"font-weight: (\d+)", qss)) == {"400", "600"}


def test_el_aviso_toma_su_color_del_tema_por_tipo():
    v = _ventana(1419, facturas=1)
    v._avisar("Exportación terminada.", EXITO, segundos=0)
    assert v.banda.property("tipo") == EXITO and v.banda.styleSheet() == ""
    v._avisar("Mire esto.", AVISO, segundos=0)
    assert v.banda.property("tipo") == AVISO
    for tipo in ("exito", "aviso", "error"):
        assert f'QFrame#bandaAvisos[tipo="{tipo}"]' in estilo.QSS
    v.close()


def test_el_asa_del_divisor_no_se_ensancha_con_el_tema(tema):
    v = _ventana(1419)
    for _nombre, divisor in v._divisores():
        if divisor.count() > 1 and divisor.isVisible():
            asa = divisor.handle(1)
            grueso = asa.width() if divisor.orientation() == Qt.Horizontal \
                else asa.height()
            assert grueso <= 10, (_nombre, grueso)
    v.close()
