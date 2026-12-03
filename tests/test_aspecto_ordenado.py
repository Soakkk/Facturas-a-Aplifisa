"""Filtros y acciones ordenados, sin nada cortado, y aspecto sobrio.

Se fija lo que se puede fijar sin depender de la letra de cada equipo: que
ningún control se sale de su panel ni se monta con el de al lado, que
«Limpiar filtros» solo sale cuando hay filtro, que cada panel tiene un único
botón principal y que el tema deja a Fusion dibujar los controles.

Todo lo de geometría se pasa también con «letra ancha»: en Windows (Segoe
UI) los textos ocupan más que con la letra de Linux, y el reparto tiene que
aguantarlo. Así se ve aquí sin esperar al CI de Windows.
"""

import os

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import QApplication, QComboBox, QStyleOptionButton

from facturas_excel import estilo
from facturas_excel.app import (
    ANCHO_MIN_BUSCADOR, VentanaPrincipal, _ancho_justo_desplegable,
)
from facturas_excel.banda_avisos import AVISO, EXITO
from facturas_excel.modelo import Factura
from facturas_excel.ventana_comun import TEXTO_TABLA_VACIA, BotonPrincipal

_app = QApplication.instance() or QApplication([])

ANCHOS = (1280, 1366, 1419, 1920, 2560)
DISTRIBUCIONES = ("columnas", "sobre_hoja", "tabla_arriba", "cuadre",
                  "una_a_una", "panel_lote")
# Cuánto más ocupa la «letra ancha» (la de Windows ronda un 10-15 % más).
LETRA_ANCHA = 14 / estilo.LETRA_PX


@pytest.fixture(params=[(False, False), (True, False), (False, True), (True, True)],
                ids=["sin_tema", "con_tema", "sin_tema_letra_ancha",
                     "con_tema_letra_ancha"])
def tema(request):
    """Con el tema del programa (como lo ve el usuario) y sin él; y cada
    uno, con la letra de este equipo y con una que ocupa más."""
    con_tema, ancha = request.param
    anterior, paleta, fuente = (_app.styleSheet(), QPalette(_app.palette()),
                                QFont(_app.font()))
    if con_tema:
        estilo.aplicar_tema(
            _app, round(estilo.LETRA_PX * (LETRA_ANCHA if ancha else 1)))
    elif ancha:
        grande = QFont(fuente)
        grande.setPointSizeF(fuente.pointSizeF() * LETRA_ANCHA)
        _app.setFont(grande)
    try:
        yield con_tema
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
@pytest.mark.parametrize("distribucion", DISTRIBUCIONES)
def test_filtros_y_acciones_dentro_del_panel_sin_cortar_ni_montarse(
        tema, ancho, distribucion):
    v = _ventana(ancho, distribucion=distribucion)
    # Con un filtro puesto, que es cuando más controles hay a la vista.
    v.txt_buscar.setText("prueba")
    _procesar()
    panel = v.caja_herramientas.rect()
    controles = _controles_de_las_filas(v)
    if distribucion == "panel_lote":
        # Los filtros se eligen en el panel: aquí, el buscador y las acciones.
        assert controles == [v.txt_buscar, v.btn_siguiente, v.btn_revisada,
                             v.btn_unir_hojas, v.btn_por_el_total,
                             v.btn_quitar_bloque, v.btn_eliminar]
        assert v.panel_lote.btn_limpiar.isVisible()
    else:
        assert v.btn_limpiar_filtros.isVisible()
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


@pytest.mark.parametrize("ancho", ANCHOS)
@pytest.mark.parametrize("distribucion", DISTRIBUCIONES)
def test_las_piezas_caben_en_la_ventana(tema, ancho, distribucion):
    """Ningún panel pide más ancho del que hay (si no, Qt los monta o los
    saca de la ventana). La 5 y la 6 son para pantallas anchas."""
    if distribucion in ("una_a_una", "panel_lote") and ancho < 1600:
        pytest.skip("distribución para pantallas anchas")
    v = _ventana(ancho, distribucion=distribucion)
    if v.width() < ancho:
        v.close()
        pytest.skip(f"la pantalla de esta máquina no llega a {ancho} de ancho")
    principal = v.split_principal
    from tests._minimos import desglose
    assert principal.minimumSizeHint().width() <= principal.width(), (
        f"{principal.minimumSizeHint().width()} > {principal.width()}\n"
        + desglose(principal))
    for pieza in (v.tabla_card, v.factura_card, v.totales_card):
        esquina = pieza.mapTo(v, pieza.rect().topLeft())
        assert esquina.x() >= 0 and esquina.x() + pieza.width() <= v.width()
    v.close()


def test_con_sitio_los_filtros_van_en_una_sola_fila_y_en_su_orden(tema):
    v = _ventana(2560, 1380)
    desplegables = [v.lbl_mostrar, v.combo_filtro_estado, v.combo_filtro_motivo,
                    v.combo_filtro_mes, v.combo_filtro_bloque]
    cola = [v.caja_tipo, v.txt_buscar]
    orden = desplegables + cola
    # En una fila; y si la letra de este equipo no lo deja, en dos enteras
    # y en su orden: los desplegables arriba y el tipo con el buscador
    # debajo (nunca un control suelto).
    filas = [_fila_de(v, c) for c in orden]
    assert filas in ([0] * 7, [0] * 5 + [1] * 2), filas
    for grupo in ((orden,) if filas[-1] == 0 else (desplegables, cola)):
        posiciones = [_en_la_caja(v, c).x() for c in grupo]
        assert posiciones == sorted(posiciones)
    # Las acciones, en la fila siguiente: las del flujo a la izquierda y las
    # que quitan, juntas a la derecha.
    acciones = [v.btn_siguiente, v.btn_revisada, v.btn_unir_hojas,
                v.btn_por_el_total, v.btn_quitar_bloque, v.btn_eliminar]
    assert {_fila_de(v, b) for b in acciones} == {filas[-1] + 1}
    xs = [_en_la_caja(v, b).x() for b in acciones]
    assert xs == sorted(xs)
    hueco = xs[4] - _en_la_caja(v, v.btn_por_el_total).right()
    assert hueco > 40                       # separadas del resto
    assert _en_la_caja(v, v.btn_eliminar).right() >= v.caja_herramientas.width() - 2
    # Todos con su nombre, y todos los controles de las dos filas igual de altos.
    assert [b.text() for b in acciones] == [
        "Siguiente incidencia", "Marcar revisada", "Unir hojas", "Por el total",
        "Quitar bloque", "Eliminar"]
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


@pytest.mark.parametrize("ancho", ANCHOS)
def test_si_no_caben_baja_el_grupo_entero_de_tipo_y_buscador(tema, ancho):
    v = _ventana(ancho, 720)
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


def test_un_unico_boton_principal_por_panel_y_sin_color_lleno():
    v = _ventana(1419)

    def principales(panel):
        return [b for b in panel.findChildren(BotonPrincipal) if b.isVisible()]
    assert principales(v.tabla_card) == [v.btn_siguiente]
    assert principales(v.factura_card) == [v.btn_correcta_siguiente]
    assert principales(v.totales_card) == []
    # Se dibuja como el «botón por defecto» clásico (borde azul de Fusion),
    # sin pasar a ser el que se pulsa con Intro.
    opcion = QStyleOptionButton()
    v.btn_siguiente.initStyleOption(opcion)
    assert opcion.features & QStyleOptionButton.ButtonFeature.DefaultButton
    assert not v.btn_siguiente.isDefault() and not v.btn_siguiente.autoDefault()
    # Las que quitan, con su nombre de siempre y apartadas (ver arriba).
    assert v.btn_quitar_bloque.objectName() == v.btn_eliminar.objectName() \
        == "accionPeligrosa"
    # «Exportar a Aplifisa»: un botón más de la cinta (sin bloque de color),
    # apagado mientras no hay nada que exportar.
    assert v.btn_gastos in v._botones_grandes
    assert type(v.btn_gastos) is type(v.btn_cargar)
    assert v.btn_gastos.autoRaise() and v.btn_gastos.styleSheet() == ""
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


def test_el_tema_deja_a_fusion_dibujar_los_controles():
    """Aspecto sobrio: Fusion con su paleta clásica y una hoja mínima. Una
    regla de borde, fondo o relleno sobre un botón, un desplegable, una
    casilla o una tabla hace que Qt deje de dibujarlo con Fusion (de ahí
    salía la sombra abajo a la derecha de los desplegables)."""
    import re
    qss = estilo.QSS
    for control in ("QComboBox", "QLineEdit", "QToolButton", "QTableWidget",
                    "QTableView", "QHeaderView", "QScrollBar", "QMenu",
                    "QGroupBox", "QSplitter", "QProgressBar", "QToolTip"):
        assert control not in qss, control
    # Sobre los botones, solo la letra del principal.
    reglas = re.findall(r"([^{}]*QPushButton[^{}]*)\{([^{}]*)\}", qss)
    assert reglas
    for _selector, cuerpo in reglas:
        propiedades = {p.split(":")[0].strip() for p in cuerpo.split(";") if p.strip()}
        assert propiedades <= {"font-weight", "color"}, cuerpo
    assert "url(" not in qss
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert not os.path.exists(os.path.join(raiz, "assets", "chevron-down.svg"))
    # Paleta clásica: ventana gris claro, casillas blancas y la selección
    # en azul lleno con letra blanca.
    paleta = estilo.paleta_clasica()
    rol = QPalette.ColorRole
    assert paleta.color(rol.Window).name().upper() == "#EFEFEF"
    assert paleta.color(rol.Base).name().upper() == "#FFFFFF"
    assert paleta.color(rol.HighlightedText).name().upper() == "#FFFFFF"
    assert paleta.color(rol.Highlight).name().upper() == estilo.SELECCION
    # Solo dos pesos de letra además de la negrita de los rótulos pequeños.
    assert set(re.findall(r"font-weight: (\d+)", qss)) <= {"400", "600", "700"}
    assert (estilo.ESPACIO_1, estilo.ESPACIO_2, estilo.ESPACIO_3,
            estilo.ESPACIO_4) == (4, 8, 12, 16)


def test_la_fila_elegida_va_en_azul_lleno_y_las_filas_son_compactas(tema):
    from facturas_excel.tabla_facturas import ALTO_FILA
    v = _ventana(1419)
    assert ALTO_FILA <= 30
    assert {v.tabla.rowHeight(r) for r in range(v.tabla.rowCount())} == {ALTO_FILA}
    assert v.tabla.styleSheet() == ""
    if tema:
        paleta = v.tabla.palette()
        assert paleta.color(QPalette.ColorRole.Highlight).name().upper() \
            == estilo.SELECCION
        assert paleta.color(QPalette.ColorRole.HighlightedText).name() == "#ffffff"
    v.close()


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
