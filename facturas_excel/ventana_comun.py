"""Constantes y ayudas que comparten las piezas de la ventana principal."""

from __future__ import annotations

import os
import re
import sys

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import (
    QLabel, QPushButton, QSplitter, QSplitterHandle, QStyleOptionButton,
)

from facturas_excel.estilo import (
    ACCENT, DANGER, DANGER_FAINT, MUTED, SUCCESS, SUCCESS_FAINT, WARNING,
    WARNING_FAINT,
)
from facturas_excel.ficha_incidencias import TITULOS as TITULOS_ESTADO
from facturas_excel.resumen import porcentaje_iva
from facturas_excel.lote import (
    CON_ERROR, CORREGIDA, POR_REVISAR, REVISADA, SIN_VERIFICAR,
    TEXTO_PRESENTACION, VERIFICADA,
)
from facturas_excel.validacion import ERROR, OK, REVISAR


# Estados que se ven en la tabla. «Verificada» exige que las dos lecturas de
# la IA coincidan y que todos los controles pasen; con una sola lectura, aunque
# todo cuadre, la fila es «Sin verificar» (se puede exportar, pero se sabe que
# nadie la ha contrastado). El programa decide por el código (lote.py).
ICONO_ESTADO = {OK: TEXTO_PRESENTACION[VERIFICADA],
                REVISAR: TEXTO_PRESENTACION[POR_REVISAR],
                ERROR: TEXTO_PRESENTACION[CON_ERROR]}
ICONO_SIN_VERIFICAR = TEXTO_PRESENTACION[SIN_VERIFICAR]
ICONO_REVISADO = TEXTO_PRESENTACION[REVISADA]
ICONO_CORREGIDO = TEXTO_PRESENTACION[CORREGIDA]
COLOR_CORREGIDA = "#2F6F6B"
# (texto, color, fondo) de cada presentación.
ESTILO_PRESENTACION = {
    VERIFICADA: (QColor(SUCCESS), SUCCESS_FAINT),
    SIN_VERIFICAR: (QColor("#3F5F7F"), "#EEF2F7"),
    POR_REVISAR: (QColor(WARNING), WARNING_FAINT),
    CON_ERROR: (QColor(DANGER), DANGER_FAINT),
    REVISADA: (QColor(ACCENT), "#E6EFF8"),
    CORREGIDA: (QColor(COLOR_CORREGIDA), "#E2F1EF"),
}
COLOR_CONTADOR = {VERIFICADA: SUCCESS, SIN_VERIFICAR: "#3F5F7F",
                  REVISADA: ACCENT, CORREGIDA: COLOR_CORREGIDA,
                  POR_REVISAR: WARNING, CON_ERROR: DANGER}

_AVISO_EJERCICIOS_ANTIGUO = re.compile(
    r"\s*El PDF mezcla varios ejercicios; se ha archivado en el \d{4}, "
    r"que es el más frecuente\. Revise su ubicación\.", re.IGNORECASE)


def _sin_aviso_ejercicios_antiguo(aviso: str) -> str:
    """Quita el aviso global que antes se copiaba en todas las facturas."""
    return _AVISO_EJERCICIOS_ANTIGUO.sub("", str(aviso or "")).strip()

EXT_FACTURA = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}

# Columnas del resumen por bloque (punto de control antes de exportar). Las del
# IVA se calculan: una por cada tipo que haya en el lote, con el porcentaje en
# la cabecera ("IVA 21%") en vez de repetirlo dentro de cada celda.
COLS_RESUMEN_INICIO = ["Ámbito", "Tipo", "Facturas", "Líneas", "Base"]
COLS_RESUMEN_FIN = ["Recargo", "IRPF", "Suplidos", "Total factura"]
TODOS_LOS_BLOQUES = "Todos los bloques"


def _ayuda_estado(estado, mensajes) -> str:
    """El globo del semaforo, con titulo y un punto por cada problema."""
    titulo, color = TITULOS_ESTADO.get(estado, TITULOS_ESTADO[REVISAR])
    if not mensajes:
        return f"<b style='color:{color}'>{titulo}</b>"
    puntos = "".join(f"<div style='margin-top:3px'>•&nbsp;{m}</div>"
                     for m in mensajes)
    return (f"<div style='max-width:420px'>"
            f"<b style='color:{color}'>{titulo}</b>{puntos}</div>")


def _cabeceras_resumen(tipos_iva) -> list:
    """Las columnas del resumen, con una de IVA por cada tipo que haya."""
    if tipos_iva:
        columnas_iva = [f"IVA {porcentaje_iva(p)}%" for p in tipos_iva]
    else:
        columnas_iva = ["IVA"]
    return [*COLS_RESUMEN_INICIO, *columnas_iva, *COLS_RESUMEN_FIN]


class EtiquetaCliente(QLabel):
    """«NOMBRE  ·  NIF» en una línea: si no cabe, se recorta el nombre con
    «…» y el NIF se ve siempre entero. El texto completo va en el globo.

    `text()` sigue devolviendo el texto entero (lo usan otras partes)."""

    SEPARADOR = "  ·  "

    def minimumSizeHint(self) -> QSize:
        alto = super().minimumSizeHint().height()
        return QSize(min(super().sizeHint().width(), 140), alto)

    def _visible(self, ancho: int) -> str:
        medida = self.fontMetrics()
        texto = self.text()
        if medida.horizontalAdvance(texto) <= ancho:
            return texto
        nombre, sep, nif = texto.rpartition(self.SEPARADOR)
        if not sep:
            return medida.elidedText(texto, Qt.ElideRight, ancho)
        cola = sep + nif
        resto = max(0, ancho - medida.horizontalAdvance(cola))
        return medida.elidedText(nombre, Qt.ElideRight, resto) + cola

    def paintEvent(self, evento):
        pintor = QPainter(self)
        pintor.setPen(self.palette().color(QPalette.WindowText))
        area = self.contentsRect()
        pintor.drawText(area, Qt.AlignLeft | Qt.AlignVCenter,
                        self._visible(area.width()))
        pintor.end()


class EtiquetaRecortada(QLabel):
    """Una línea que, si no cabe, se recorta con «…» (nunca se corta a
    secas). Entonces el texto entero va en el globo.

    `text()` sigue devolviendo el texto entero."""

    def __init__(self, texto: str = "", parent=None, minimo: int = 80,
                 alineacion=Qt.AlignLeft):
        super().__init__(texto, parent)
        self._minimo = minimo
        self._alineacion = alineacion

    def minimumSizeHint(self) -> QSize:
        alto = super().minimumSizeHint().height()
        return QSize(min(super().sizeHint().width(), self._minimo), alto)

    def setText(self, texto: str) -> None:
        super().setText(texto)
        self._poner_globo()

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._poner_globo()

    def _visible(self, ancho: int) -> str:
        return self.fontMetrics().elidedText(self.text(), Qt.ElideRight, ancho)

    def _poner_globo(self) -> None:
        recortada = self._visible(self.contentsRect().width()) != self.text()
        globo = self.text() if recortada else ""
        if self.toolTip() != globo:
            self.setToolTip(globo)

    def paintEvent(self, evento):
        pintor = QPainter(self)
        pintor.setPen(self.palette().color(QPalette.WindowText))
        area = self.contentsRect()
        pintor.drawText(area, self._alineacion | Qt.AlignVCenter,
                        self._visible(area.width()))
        pintor.end()


def ruta_recurso(nombre):
    base = getattr(
        sys, "_MEIPASS",
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "assets", nombre)


def rutas_factura_de_mime(mime):
    """Rutas locales compatibles contenidas en un arrastre."""
    if not mime.hasUrls():
        return []
    rutas = []
    for url in mime.urls():
        if not url.isLocalFile():
            continue
        ruta = url.toLocalFile()
        if os.path.splitext(ruta)[1].lower() in EXT_FACTURA:
            rutas.append(ruta)
    return rutas


# Sin facturas: cada sitio dice una cosa distinta (antes la misma frase
# salía dos veces en el panel de la factura).
TEXTO_TABLA_VACIA = ("Abra un PDF o escanee para empezar\n"
                     "Botones «Abrir PDF» y «Escanear», arriba a la izquierda")
TEXTO_SIN_DOCUMENTO = "Sin documento"
TEXTO_VISOR_VACIO = ("Aquí se verá la hoja de cada factura\n"
                     "También puede arrastrar aquí un PDF o imágenes")

class BotonJusto(QPushButton):
    """Un botón tan ancho como su texto y su icono. Fusion no deja ninguno
    con texto por debajo de 80 px, y en las filas de filtros y acciones
    («Todos», «Gastos», «Total»…) ese sitio hace falta para que quepan."""

    MARGEN = 12

    def sizeHint(self) -> QSize:
        tam = super().sizeHint()
        if not self.text():
            return tam
        justo = (self.fontMetrics().horizontalAdvance(self.text())
                 + 2 * self.MARGEN)
        if not self.icon().isNull():
            justo += self.iconSize().width() + 4
        tam.setWidth(min(tam.width(), justo))
        return tam

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()


class BotonPrincipal(BotonJusto):
    """El botón principal de un panel, dibujado como el «botón por defecto»
    clásico (Fusion le pone el borde azul fino). Solo el dibujo: no pasa a
    ser el botón que se pulsa con Intro."""

    def initStyleOption(self, opcion):
        super().initStyleOption(opcion)
        opcion.features |= QStyleOptionButton.ButtonFeature.DefaultButton


AYUDA_DIVISOR = ("Arrastre para dar más sitio a un lado o al otro (se recuerda). "
                 "Doble clic: volver al reparto de esta distribución.")


class _Asa(QSplitterHandle):
    """El asa de un divisor, con sus puntos: que se vea que se arrastra."""

    def __init__(self, orientacion, divisor):
        super().__init__(orientacion, divisor)
        self.setToolTip(AYUDA_DIVISOR)
        self.setAttribute(Qt.WA_Hover, True)

    def paintEvent(self, evento):
        # Una barra corta en el centro (más viva con el ratón encima). Se
        # pinta aquí y no con márgenes en la hoja de estilo: aquellos
        # ensanchaban el asa hasta parecer un panel gris.
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.Antialiasing)
        pintor.setPen(Qt.NoPen)
        pintor.setBrush(QColor(ACCENT if self.underMouse() else "#B4B4B4"))
        centro = self.rect().center()
        largo, grueso = 36, 4
        if self.orientation() == Qt.Horizontal:
            largo = min(largo, max(8, self.height() - 8))
            pintor.drawRoundedRect(centro.x() - grueso // 2 + 1,
                                   centro.y() - largo // 2, grueso, largo, 2, 2)
        else:
            largo = min(largo, max(8, self.width() - 8))
            pintor.drawRoundedRect(centro.x() - largo // 2,
                                   centro.y() - grueso // 2 + 1, largo, grueso, 2, 2)
        pintor.end()

    def mouseDoubleClickEvent(self, evento):
        if evento.button() == Qt.LeftButton:
            self.splitter().doble_clic.emit()
            evento.accept()
            return
        super().mouseDoubleClickEvent(evento)


class Divisor(QSplitter):
    """QSplitter con asas visibles; doble clic en una: `doble_clic`."""

    doble_clic = Signal()

    def __init__(self, orientacion, parent=None):
        super().__init__(orientacion, parent)
        self.setChildrenCollapsible(False)
        self.setHandleWidth(8)

    def createHandle(self):
        return _Asa(self.orientation(), self)
