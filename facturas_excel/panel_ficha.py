"""Lo que ha leído la IA de la factura seleccionada, debajo de su hoja.

De un vistazo: qué se ha leído, qué está comprobado (✓) y qué hay que mirar
(!), agrupado como se lee una factura: identificación, importes y
contabilidad. El cuadre se enseña como una cuenta («100,00 + 21,00 = 121,00»)
y, si los dos modelos de lectura no coinciden, se ven los dos valores con un
botón para quedarse con cada uno.
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLayout, QLineEdit, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from .estilo import ACCENT, BORDER, DANGER, INK, MUTED, SUCCESS, WARNING

VERDE, AMBAR, ROJO = SUCCESS, WARNING, DANGER
# Con muchas líneas (una lectura de antes de la 1.26 que copió los artículos
# como líneas de IVA) cada clic maquetaba cientos de etiquetas: 15 s con 300.
# Se enseñan las primeras y el resto, resumido en una.
LINEAS_A_LA_VISTA = 12


def _eur(valor) -> str:
    if valor is None:
        return "—"
    texto = f"{float(valor):,.2f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(valor) -> str:
    if valor is None:
        return "—"
    v = float(valor)
    return (str(int(v)) if v.is_integer() else f"{v:g}".replace(".", ",")) + " %"


class PanelFicha(QScrollArea):
    """Se rellena con `mostrar(datos)`; emite lo que el usuario decide."""

    # (fila, índice de la discrepancia, qué lectura se queda: 1 o 2)
    discrepancia_resuelta = Signal(int, int, int)
    # (fila, fecha de operación escrita; "" para vaciarla)
    fecha_operacion_cambiada = Signal(int, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("panelFicha")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.botones_discrepancia: list[QPushButton] = []
        # La caja de una discrepancia de la doble lectura: en un portátil la
        # ficha es baja y sus botones quedarían fuera de la vista.
        self._caja_decision = None
        self.verticalScrollBar().rangeChanged.connect(
            lambda *_: self._ver_decision())
        self.vacio()

    def _ver_decision(self) -> None:
        """Baja hasta la caja de la discrepancia si no se ve entera."""
        caja = self._caja_decision
        if caja is not None and caja.height() > 0:
            self.ensureWidgetVisible(caja, 0, 0)

    # ------------------------------------------------------------ utilidades
    def _limpiar(self) -> None:
        """Contenido nuevo cada vez: el anterior lo destruye el QScrollArea.

        Vaciar el layout pieza a pieza dejaba los widgets viejos pintados
        encima hasta que Qt procesaba su borrado diferido.
        """
        self.botones_discrepancia = []
        self._caja_decision = None
        self.editor_fecha_operacion = None
        self.btn_fecha_operacion = None
        self.btn_vaciar_fecha_operacion = None
        self.btn_proponer_fecha_operacion = None
        self._contenido = QWidget()
        self._contenido.setObjectName("panelFichaContenido")
        self._capa = QVBoxLayout(self._contenido)
        self._capa.setContentsMargins(2, 4, 6, 4)
        self._capa.setSpacing(6)
        # Que cada línea ocupe lo que necesita y, si no cabe, aparezca la
        # barra de desplazamiento (en vez de aplastar el texto).
        self._capa.setSizeConstraint(QLayout.SetMinimumSize)
        self.setWidget(self._contenido)

    def _etiqueta(self, texto: str, estilo: str = "", rico: bool = False) -> QLabel:
        lbl = QLabel(texto)
        lbl.setWordWrap(True)
        lbl.setTextFormat(Qt.RichText if rico else Qt.PlainText)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        if estilo:
            lbl.setStyleSheet(estilo)
        return lbl

    def _seccion(self, titulo: str) -> None:
        lbl = self._etiqueta(
            titulo.upper(),
            f"color: {MUTED}; font-size: 10px; font-weight: 700; "
            f"letter-spacing: 1px; padding-top: 6px; "
            f"border-bottom: 1px solid {BORDER};")
        lbl.setObjectName("fichaSeccion")
        self._capa.addWidget(lbl)

    def _dato(self, nombre: str, valor: str, marcas: list) -> None:
        """Una línea «Nombre   valor   ✓/!» con los motivos debajo."""
        if marcas:
            color = ROJO if any(g == "error" for g, _ in marcas) else AMBAR
            simbolo = "✕" if color == ROJO else "!"
        else:
            color, simbolo = VERDE, "✓"
        fila = QHBoxLayout()
        fila.setSpacing(6)
        marca = self._etiqueta(
            simbolo, f"color: {color}; font-weight: 800; min-width: 14px;")
        fila.addWidget(marca)
        fila.addWidget(self._etiqueta(nombre, f"color: {MUTED}; min-width: 86px;"))
        fila.addWidget(self._etiqueta(
            valor or "(vacío)",
            f"color: {INK if valor else MUTED}; font-weight: 600;"), 1)
        self._capa.addLayout(fila)
        for _gravedad, texto in marcas:
            self._capa.addWidget(self._etiqueta(
                texto, f"color: {color}; padding-left: 20px; font-size: 11px;"))

    def _fecha_operacion(self, d: dict, marcas: list) -> None:
        """La fecha de operación, que va al Excel y no tiene columna en la
        tabla: aquí se ve, se corrige y se vacía."""
        fila = d["fila"]
        valor = d.get("fecha_operacion") or ""
        self._dato("Fecha oper.", valor or "(no tiene)", marcas)
        linea = QHBoxLayout()
        linea.setContentsMargins(20, 0, 0, 0)
        linea.setSpacing(4)
        editor = QLineEdit(valor)
        editor.setObjectName("fichaFechaOperacion")
        editor.setPlaceholderText("dd/mm/aaaa")
        editor.setMaximumWidth(96)
        editor.setToolTip("La fecha de operación sale en el Excel (columna "
                          "«Fecha Oper.»). Escríbala y pulse Intro, o vacíela "
                          "si la factura no la trae.")

        def cambiar():
            self.fecha_operacion_cambiada.emit(fila, editor.text().strip())

        editor.returnPressed.connect(cambiar)
        linea.addWidget(editor)
        estilo = (f"QPushButton {{ color: {ACCENT}; background: white; border: "
                  f"1px solid {ACCENT}; border-radius: 3px; padding: 1px 6px; "
                  f"font-size: 11px; }}")
        cambiar_btn = QPushButton("Cambiar")
        cambiar_btn.setStyleSheet(estilo)
        cambiar_btn.clicked.connect(cambiar)
        linea.addWidget(cambiar_btn)
        vaciar = QPushButton("Vaciar")
        vaciar.setStyleSheet(estilo)
        vaciar.setEnabled(bool(valor))
        vaciar.clicked.connect(
            lambda _c=False: self.fecha_operacion_cambiada.emit(fila, ""))
        linea.addWidget(vaciar)
        propuesta = d.get("fecha_operacion_propuesta") or ""
        if propuesta:
            # El año de la de operación no casa con el de la factura (un año
            # mal leído, o corregido a mano solo en «Fecha»): se propone.
            proponer = QPushButton(f"Poner {propuesta}")
            proponer.setStyleSheet(estilo)
            proponer.setToolTip("La misma fecha de operación con el año que "
                                "le toca según la fecha de la factura.")
            proponer.clicked.connect(
                lambda _c=False, p=propuesta:
                self.fecha_operacion_cambiada.emit(fila, p))
            linea.addWidget(proponer)
            self.btn_proponer_fecha_operacion = proponer
        linea.addStretch(1)
        self._capa.addLayout(linea)
        self.editor_fecha_operacion = editor
        self.btn_fecha_operacion = cambiar_btn
        self.btn_vaciar_fecha_operacion = vaciar

    def _resto_de_lineas(self, resto: list) -> None:
        """Las líneas que no se pintan, en una sola: cuántas, su base y sus
        avisos (cada uno una vez)."""
        if not resto:
            return
        base = sum(linea["base"] or 0 for linea in resto
                   if isinstance(linea.get("base"), (int, float)))
        marcas = list(dict.fromkeys(
            marca for linea in resto for marca in linea["marcas"]))
        self._dato("Más", f"y {len(resto)} líneas más (base {_eur(base)})",
                   marcas[:3])

    # --------------------------------------------------------------- mostrar
    def vacio(self, texto: str = "Seleccione una factura para ver su ficha.") -> None:
        self._limpiar()
        self._capa.addWidget(self._etiqueta(texto, f"color: {MUTED};"))
        self._capa.addStretch(1)

    def mostrar(self, d: dict) -> None:
        """`d` lo prepara la ventana (ver VentanaPrincipal._datos_ficha)."""
        self._limpiar()
        fila = d["fila"]
        texto_estado, color_estado, fondo_estado = d["estado"]
        cabecera = self._etiqueta(
            f"<span style='background:{fondo_estado}; color:{color_estado.name()};"
            f" font-weight:700; padding:2px 6px;'>&nbsp;{html.escape(texto_estado)}"
            f"&nbsp;</span>&nbsp; <b>{html.escape(d['titulo'])}</b>", rico=True)
        cabecera.setObjectName("fichaCabecera")
        self._capa.addWidget(cabecera)
        marcas = d["marcas"]

        # Primero lo que hay que decidir; después, los datos.
        if d["discrepancias"]:
            self._seccion("Las dos lecturas no coinciden")
        for indice, disc in enumerate(d["discrepancias"]):
            caja = QFrame()
            caja.setObjectName("fichaDiscrepancia")
            caja.setStyleSheet(
                f"QFrame#fichaDiscrepancia {{ background: #FBEFDC; border: 1px "
                f"solid {AMBAR}; border-radius: 4px; }} QLabel {{ border: none; "
                f"background: transparent; }}")
            capa = QVBoxLayout(caja)
            capa.setContentsMargins(8, 6, 8, 6)
            capa.setSpacing(4)
            capa.addWidget(self._etiqueta(
                f"<b>{html.escape(disc['etiqueta'])}</b> no coincide", rico=True))
            for lectura, clave in ((1, "valor_1"), (2, "valor_2")):
                modelo = disc.get(f"modelo_{lectura}") or f"Lectura {lectura}"
                linea = QHBoxLayout()
                en_hoja = (disc.get("en_hoja") or (None, None))[lectura - 1]
                pista = ("" if en_hoja is None else
                         f" <span style='color:{VERDE}'>· está en la hoja</span>"
                         if en_hoja else
                         f" <span style='color:{ROJO}'>· no aparece en la hoja</span>")
                linea.addWidget(self._etiqueta(
                    f"<span style='color:{MUTED}'>{html.escape(modelo)}:</span> "
                    f"<b>{html.escape(disc['textos'][lectura - 1])}</b>{pista}",
                    rico=True), 1)
                boton = QPushButton("Usar este" if lectura == 2 else "Es correcto")
                boton.setObjectName("fichaBoton")
                boton.setStyleSheet(
                    f"QPushButton#fichaBoton {{ color: {ACCENT}; background: white;"
                    f" border: 1px solid {ACCENT}; border-radius: 3px;"
                    f" padding: 2px 8px; font-weight: 600; }}")
                boton.setEnabled(lectura == 1 or disc.get("aplicable", True))
                if lectura == 2 and not disc.get("aplicable", True):
                    boton.setToolTip("Este dato no se puede copiar solo: "
                                     "corríjalo en la tabla.")
                boton.clicked.connect(
                    lambda _c=False, f=fila, i=indice, l=lectura:
                    self.discrepancia_resuelta.emit(f, i, l))
                self.botones_discrepancia.append(boton)
                linea.addWidget(boton)
                capa.addLayout(linea)
            self._capa.addWidget(caja)
            self._caja_decision = caja

        otros = d["otros_motivos"]
        if otros:
            vistos = d.get("avisos_vistos", False)
            self._seccion("Avisos ya vistos" if vistos else "Por revisar")
            for gravedad, texto in otros:
                color = MUTED if vistos else ROJO if gravedad == "error" else AMBAR
                self._capa.addWidget(self._etiqueta(
                    f"• {texto}", f"color: {color}; font-size: 11px;"))

        self._seccion("Identificación")
        self._dato(d["rol"], d["nombre"], marcas.get("nombre", []))
        self._dato("NIF", d["nif"], marcas.get("nif", []))
        self._dato("Nº factura", d["num"], marcas.get("num_factura", []))
        self._dato("Fecha", d["fecha"], marcas.get("fecha", []))
        if "fecha_operacion" in d:
            self._fecha_operacion(d, marcas.get("fecha_operacion", []))

        self._seccion("Importes")
        for linea in d["lineas"][:LINEAS_A_LA_VISTA]:
            partes = f"Base {_eur(linea['base'])} al {_pct(linea['pct'])} → " \
                     f"IVA {_eur(linea['cuota'])}"
            if linea.get("cuota_re") is not None:
                partes += f" · RE {_pct(linea.get('pct_re'))} {_eur(linea['cuota_re'])}"
            if linea.get("suplido"):
                partes = f"Suplido {_eur(linea['base'])} (sin IVA)"
            self._dato("Línea", partes, linea["marcas"])
        self._resto_de_lineas(d["lineas"][LINEAS_A_LA_VISTA:])
        if d.get("irpf") is not None:
            # Resta del total; en un abono ya viene en negativo.
            irpf = d["irpf"]
            texto = f"− {_eur(irpf)}" if irpf >= 0 else _eur(-irpf)
            self._dato("Retención", texto, marcas.get("cuota_irpf", []))
        cuenta = d["cuadre"]
        if cuenta:
            ok = cuenta["ok"]
            color = VERDE if ok else (AMBAR if cuenta["impreso"] is not None else ROJO)
            simbolo = "✓" if ok else "≠"
            self._capa.addWidget(self._etiqueta(
                f"<span style='color:{MUTED}'>Cuadre:</span> "
                f"{html.escape(cuenta['formula'])} = <b>{_eur(cuenta['calculado'])}</b>"
                f" &nbsp; <span style='color:{color}; font-weight:800'>{simbolo}</span>"
                f" &nbsp;Total impreso <b>{_eur(cuenta['impreso'])}</b>"
                + ("" if ok or cuenta["impreso"] is None else
                   f" <span style='color:{color}'>(diferencia "
                   f"{_eur(cuenta['calculado'] - cuenta['impreso'])})</span>"),
                f"background: #F5F8FC; border: 1px solid {BORDER}; padding: 5px;",
                rico=True))

        self._seccion("Contabilidad")
        self._dato("Tipo", d["tipo"], [])
        self._dato("Cuenta", d["cuenta"], marcas.get("concepto", []))

        self._seccion("Lectura de la IA")
        self._capa.addWidget(self._etiqueta(
            d["lectura"], f"color: {INK if d['doble'] else MUTED};"))

        self._capa.addStretch(1)
