"""«El lote de un vistazo»: la columna izquierda de la distribución 6.

Arriba, de quién es el lote y cuántas facturas están listas; debajo, los
filtros de la tabla (estado, motivo, tipo, mes y bloque) como listas que se
pulsan, cada entrada con cuántas líneas tiene.

El panel **no filtra nada**: es otra vista de los desplegables de la tabla.
La ventana le dice qué hay (`poner_secciones`) y, al pulsar una entrada, el
panel solo avisa (`elegido`); la ventana elige entonces esa misma opción en
su desplegable, que es quien filtra, y vuelve a pintar el panel.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QProgressBar,
    QSizePolicy, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from .estilo import ALTO_CONTROL, DISABLED, MUTED, SELECCION
from .ventana_comun import BotonJusto, EtiquetaRecortada, ruta_recurso

ANCHO_MINIMO = 220
# La opción «todas» de una sección, cuando es la elegida: marcada, pero sin
# el azul de un filtro puesto.
FONDO_SIN_FILTRO = "#DCDCDC"
_ROL_ENTRADA = Qt.UserRole + 1
ALTO_SECCION, ALTO_ENTRADA = 28, 22


@dataclass(frozen=True)
class Opcion:
    """Una entrada de una sección: la misma opción de su desplegable."""
    texto: str
    recuento: int | None = None
    activa: bool = False
    # La que no filtra («Todas las facturas», «Todos los meses»…).
    por_defecto: bool = False


class PanelLote(QFrame):
    # (clave de la sección, posición de la opción en su desplegable)
    elegido = Signal(str, int)
    limpiar = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("tarjeta")
        self.setMinimumWidth(ANCHO_MINIMO)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(12, 10, 4, 10)
        capa.setSpacing(4)
        self.capa_titulo = QHBoxLayout()
        self.lbl_titulo = QLabel("El lote de un vistazo")
        self.lbl_titulo.setObjectName("tituloSeccion")
        self.capa_titulo.addWidget(self.lbl_titulo, 1)
        capa.addLayout(self.capa_titulo)

        self.lbl_cliente = EtiquetaRecortada("", minimo=80)
        self.lbl_cliente.setObjectName("etiquetaFuerte")
        capa.addWidget(self.lbl_cliente)
        self.lbl_periodo = EtiquetaRecortada("", minimo=80)
        self.lbl_periodo.setObjectName("textoSuave")
        capa.addWidget(self.lbl_periodo)
        capa.addSpacing(6)

        fila_progreso = QHBoxLayout()
        self.lbl_progreso = QLabel("Sin facturas")
        fila_progreso.addWidget(self.lbl_progreso, 1)
        self.lbl_faltan = QLabel()
        self.lbl_faltan.setObjectName("faltanLote")
        fila_progreso.addWidget(self.lbl_faltan)
        capa.addLayout(fila_progreso)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(12)
        self.barra.setToolTip(
            "Listas: verificadas, sin verificar, revisadas o corregidas. "
            "Faltan: las que están por revisar o con error.")
        capa.addWidget(self.barra)
        self.lbl_detalle = QLabel()
        self.lbl_detalle.setWordWrap(True)
        self.lbl_detalle.setTextFormat(Qt.RichText)
        # Que no ensanche el panel: si no cabe en una línea, usa dos.
        self.lbl_detalle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_detalle.setMinimumWidth(1)
        capa.addWidget(self.lbl_detalle)
        capa.addSpacing(6)

        fila_filtros = QHBoxLayout()
        self.lbl_filtros = QLabel("Filtrar la tabla")
        self.lbl_filtros.setToolTip(
            "Pulse una entrada para ver solo esas facturas en la tabla: es lo "
            "mismo que elegirla en su desplegable. El número es cuántas "
            "líneas tiene en todo el lote.")
        fila_filtros.addWidget(self.lbl_filtros, 1)
        self.btn_limpiar = BotonJusto("Limpiar filtros")
        self.btn_limpiar.setIcon(QIcon(ruta_recurso("filter-x.svg")))
        self.btn_limpiar.setToolTip(
            "Quita todos los filtros y la búsqueda: se ve el lote entero.")
        self.btn_limpiar.setFixedHeight(ALTO_CONTROL)
        self.btn_limpiar.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_limpiar.clicked.connect(self.limpiar)
        # Su sitio se guarda aunque no se vea: al filtrar no se mueve nada.
        politica = self.btn_limpiar.sizePolicy()
        politica.setRetainSizeWhenHidden(True)
        self.btn_limpiar.setSizePolicy(politica)
        self.btn_limpiar.setVisible(False)
        fila_filtros.addWidget(self.btn_limpiar)
        capa.addLayout(fila_filtros)

        self.arbol = QTreeWidget()
        self.arbol.setColumnCount(2)
        self.arbol.setHeaderHidden(True)
        self.arbol.setRootIsDecorated(False)
        self.arbol.setItemsExpandable(False)
        self.arbol.setIndentation(10)
        self.arbol.setSelectionMode(QAbstractItemView.NoSelection)
        self.arbol.setFocusPolicy(Qt.NoFocus)
        self.arbol.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.arbol.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.arbol.setTextElideMode(Qt.ElideRight)
        cabecera = self.arbol.header()
        cabecera.setStretchLastSection(False)
        cabecera.setMinimumSectionSize(24)
        cabecera.setSectionResizeMode(0, QHeaderView.Stretch)
        cabecera.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.arbol.itemClicked.connect(self._pulsada)
        capa.addWidget(self.arbol, 1)
        self._secciones = None

    # ------------------------------------------------------------ cabecera
    def poner_cliente(self, cliente: str, periodo: str) -> None:
        if self.lbl_cliente.text() != cliente:
            self.lbl_cliente.setText(cliente)
        if self.lbl_periodo.text() != periodo:
            self.lbl_periodo.setText(periodo)

    def poner_progreso(self, titulo: str, faltan: str, todas: bool, hechas: int,
                       total: int, detalle: str) -> None:
        self.lbl_progreso.setText(titulo)
        self.lbl_faltan.setText(faltan)
        if self.lbl_faltan.property("todas") != todas:
            self.lbl_faltan.setProperty("todas", todas)
            self.lbl_faltan.style().unpolish(self.lbl_faltan)
            self.lbl_faltan.style().polish(self.lbl_faltan)
        self.barra.setRange(0, max(total, 1))
        self.barra.setValue(hechas)
        self.lbl_detalle.setText(detalle)

    def poner_filtro(self, hay: bool) -> None:
        """«Limpiar filtros», solo cuando hay algo filtrado."""
        if self.btn_limpiar.isHidden() == hay:
            self.btn_limpiar.setVisible(hay)

    # ------------------------------------------------------------ secciones
    def poner_secciones(self, secciones) -> None:
        """`secciones`: [(clave, título, [Opcion, …])], en el orden en que
        se ven. Solo se repinta si algo ha cambiado."""
        secciones = [(clave, titulo, tuple(opciones))
                     for clave, titulo, opciones in secciones]
        if secciones == self._secciones:
            return
        self._secciones = secciones
        barra = self.arbol.verticalScrollBar()
        donde = barra.value()
        self.arbol.clear()
        blanco, gris = QBrush(QColor("#FFFFFF")), QBrush(QColor(MUTED))
        apagado = QBrush(QColor(DISABLED))
        for clave, titulo, opciones in secciones:
            cabeza = QTreeWidgetItem([titulo.upper(), ""])
            cabeza.setFlags(Qt.ItemIsEnabled)
            fuente = cabeza.font(0)
            fuente.setBold(True)
            fuente.setPointSizeF(max(6.0, fuente.pointSizeF() - 1))
            cabeza.setFont(0, fuente)
            cabeza.setForeground(0, gris)
            cabeza.setSizeHint(0, QSize(0, ALTO_SECCION))
            self.arbol.addTopLevelItem(cabeza)
            cabeza.setFirstColumnSpanned(True)
            for indice, opcion in enumerate(opciones):
                cuenta = "" if opcion.recuento is None else str(opcion.recuento)
                entrada = QTreeWidgetItem([opcion.texto, cuenta])
                entrada.setFlags(Qt.ItemIsEnabled)
                entrada.setData(0, _ROL_ENTRADA, (clave, indice))
                entrada.setSizeHint(0, QSize(0, ALTO_ENTRADA))
                entrada.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                entrada.setToolTip(0, opcion.texto)
                entrada.setToolTip(1, opcion.texto)
                if opcion.activa:
                    negrita = entrada.font(0)
                    negrita.setBold(True)
                    fondo = QBrush(QColor(FONDO_SIN_FILTRO if opcion.por_defecto
                                          else SELECCION))
                    for columna in (0, 1):
                        entrada.setFont(columna, negrita)
                        entrada.setBackground(columna, fondo)
                        if not opcion.por_defecto:
                            entrada.setForeground(columna, blanco)
                elif opcion.recuento == 0:
                    for columna in (0, 1):
                        entrada.setForeground(columna, apagado)
                else:
                    entrada.setForeground(1, gris)
                cabeza.addChild(entrada)
            cabeza.setExpanded(True)
        barra.setValue(min(donde, barra.maximum()))

    def _pulsada(self, entrada, _columna=0) -> None:
        dato = entrada.data(0, _ROL_ENTRADA)
        if dato:
            self.elegido.emit(dato[0], dato[1])

    # ---------------------------------------------- para la ventana y pruebas
    def entradas(self, clave: str) -> list:
        """Las entradas de una sección: [(texto, recuento, activa)]."""
        for c, _titulo, opciones in self._secciones or ():
            if c == clave:
                return [(o.texto, o.recuento, o.activa) for o in opciones]
        return []

    def activa(self, clave: str) -> str:
        """El texto de la entrada marcada en esa sección."""
        return next((texto for texto, _n, activa in self.entradas(clave)
                     if activa), "")

    def elemento(self, clave: str, indice: int):
        """El elemento del árbol de esa entrada (para pulsarlo)."""
        for i in range(self.arbol.topLevelItemCount()):
            cabeza = self.arbol.topLevelItem(i)
            for j in range(cabeza.childCount()):
                if tuple(cabeza.child(j).data(0, _ROL_ENTRADA)) == (clave, indice):
                    return cabeza.child(j)
        return None

    def pulsar(self, clave: str, indice: int) -> None:
        """Como un clic del ratón en esa entrada."""
        self._pulsada(self.elemento(clave, indice))
