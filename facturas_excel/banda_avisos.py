"""Avisos dentro de la ventana, con «Deshacer» cuando se puede.

Las ventanas emergentes interrumpen y obligan a pulsar «Aceptar» para cosas
que solo informan («3 líneas eliminadas», «Exportación terminada»). Esta banda
aparece encima de la tabla, no bloquea nada, se va sola al rato (salvo los
avisos que conviene leer con calma) y ofrece deshacer la última operación.
Las ventanas emergentes quedan para las decisiones de verdad.
"""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

INFO, EXITO, AVISO, ERROR = "info", "exito", "aviso", "error"

_ESTILOS = {
    INFO: ("#EAF3FC", "#326FA6", "#24384D"),
    EXITO: ("#E4F1EA", "#19724E", "#154B35"),
    AVISO: ("#FBEFDC", "#86500A", "#5C3907"),
    ERROR: ("#F8E1E1", "#B43737", "#6E1F1F"),
}


def fuera_del_lote(accion: Callable) -> Callable:
    """Marca un «Deshacer» que no toca el lote: devolver a su sitio los PDF
    de una recogida, volver a apuntar una exportación olvidada. «Vaciar
    todo» no lo quita (el aviso de una recogida se queda fijo, con lo que no
    se pudo mover)."""
    accion.fuera_del_lote = True
    return accion


class BandaAvisos(QFrame):
    # El aviso se ha ido porque la persona lo cerró o pulsó su botón, o por el
    # tiempo (no cuando el programa lo quita con `ocultar`). Lleva su texto.
    quitado = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("bandaAvisos")
        fila = QHBoxLayout(self)
        fila.setContentsMargins(12, 6, 8, 6)
        fila.setSpacing(10)
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        self.lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        fila.addWidget(self.lbl, 1)
        self.btn_deshacer = QPushButton("Deshacer")
        self.btn_deshacer.setObjectName("bandaDeshacer")
        self.btn_deshacer.clicked.connect(self._deshacer)
        fila.addWidget(self.btn_deshacer)
        self.btn_cerrar = QPushButton("✕")
        self.btn_cerrar.setObjectName("bandaCerrar")
        self.btn_cerrar.setToolTip("Cerrar el aviso")
        self.btn_cerrar.setFixedWidth(28)
        self.btn_cerrar.clicked.connect(self._quitar)
        fila.addWidget(self.btn_cerrar)
        self._accion_deshacer: Optional[Callable] = None
        self._del_lote = False
        # Botones de más de un aviso («Copiar ruta», «Abrir carpeta»): hacen
        # lo suyo sin quitar el aviso.
        self.botones_extra: list[QPushButton] = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._quitar)
        self.historial: list[str] = []      # para pruebas y diagnóstico
        self.hide()

    def mostrar(self, texto: str, tipo: str = INFO,
                deshacer: Optional[Callable] = None, segundos: int = 10,
                boton: str = "Deshacer", del_lote: bool = False,
                botones=None) -> None:
        """Enseña el aviso. `segundos=0` lo deja fijo hasta cerrarlo.

        `botones`: [(texto, acción)] de más, a la izquierda del principal.
        No quitan el aviso (la ruta del Excel se puede copiar y, después,
        abrir su carpeta).

        `boton` es el texto del botón de `deshacer`, que también vale para
        ofrecer otra acción («Seguir leyendo»). `del_lote`: habla del lote
        que hay cargado (su exportación, sus páginas sin leer) y se va con
        él al vaciarlo (ver `olvidar_deshacer`)."""
        fondo, borde, tinta = _ESTILOS.get(tipo, _ESTILOS[INFO])
        self.setStyleSheet(
            f"QFrame#bandaAvisos {{ background: {fondo}; border: 1px solid {borde};"
            f" border-left: 4px solid {borde}; border-radius: 4px; }}"
            f"QFrame#bandaAvisos QLabel {{ color: {tinta}; font-weight: 600;"
            f" background: transparent; border: none; }}"
            f"QPushButton#bandaDeshacer {{ color: {borde}; font-weight: 700;"
            f" background: white; border: 1px solid {borde}; padding: 3px 10px;"
            f" border-radius: 3px; }}"
            f"QPushButton#bandaCerrar {{ color: {tinta}; background: transparent;"
            f" border: none; }}")
        self.lbl.setText(texto)
        self.historial.append(texto)
        self._accion_deshacer = deshacer
        self._del_lote = bool(del_lote)
        self.btn_deshacer.setText(boton)
        self.btn_deshacer.setVisible(deshacer is not None)
        self._poner_botones_extra(botones or ())
        self.show()
        if segundos:
            self._timer.start(segundos * 1000)
        else:
            self._timer.stop()

    def _poner_botones_extra(self, botones) -> None:
        fila = self.layout()
        for viejo in self.botones_extra:
            fila.removeWidget(viejo)
            viejo.hide()
            viejo.deleteLater()
        self.botones_extra = []
        for texto, accion in botones:
            nuevo = QPushButton(texto)
            nuevo.setObjectName("bandaDeshacer")     # el mismo aspecto
            nuevo.clicked.connect(lambda _marcado=False, a=accion: a())
            fila.insertWidget(fila.indexOf(self.btn_deshacer), nuevo)
            self.botones_extra.append(nuevo)

    def ocultar(self) -> None:
        self._timer.stop()
        self._accion_deshacer = None
        self._del_lote = False
        self._poner_botones_extra(())      # y lo que retuvieran
        self.hide()

    def fijo(self) -> bool:
        """Si el aviso que se ve se queda hasta cerrarlo (`segundos=0`)."""
        return not self.isHidden() and not self._timer.isActive()

    def accion(self) -> Optional[Callable]:
        """Lo que hace el botón del aviso que se ve ahora (None si no hay)."""
        return self._accion_deshacer

    def olvidar_deshacer(self) -> None:
        """El «Deshacer» del aviso ya no vale (se ha vaciado el lote): se
        quita ese aviso, que además retenía todo lo que deshacía. Los que no
        deshacen nada del lote (ver `fuera_del_lote`) siguen valiendo y se
        quedan, como antes de vaciar.

        También se va el aviso sin botón que hablaba de ese lote (`del_lote`:
        «Exportación terminada…» se quedaba fijo, con el nombre y los Excel
        del cliente anterior, delante del lote siguiente). Los demás avisos
        sin botón (copias de seguridad, gasto de Gemini, bloques que no se
        pudieron leer) no son del lote vaciado y se quedan."""
        accion = self._accion_deshacer
        if accion is None:
            if self._del_lote:
                self.ocultar()
        elif not getattr(accion, "fuera_del_lote", False):
            self.ocultar()

    def _quitar(self) -> None:
        texto = self.lbl.text()
        self.ocultar()
        self.quitado.emit(texto)

    def _deshacer(self) -> None:
        texto = self.lbl.text()
        accion = self._accion_deshacer
        self.ocultar()
        if accion:
            accion()
        self.quitado.emit(texto)
