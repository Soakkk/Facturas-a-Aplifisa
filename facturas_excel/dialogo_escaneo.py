"""Lo poco que hay que decir antes de escanear.

El cliente no se pregunta: el PDF nace en "Sin identificar" y se muda solo a
la carpeta del cliente en cuanto el programa lo averigua por el NIF que se
repite en las facturas. (Hasta la 1.26.4 había un campo «Cliente» que no se
usaba para nada: el PDF se guardaba igual sin identificar.)

El tipo es SOLO para archivar y nombrar: cada factura la sigue clasificando el
programa por el NIF (una venta colada en un taco de gastos se detecta igual).

La calidad (color y ppp) se elige aqui porque cambia de un taco a otro: unas
facturas amarillentas de gasolinera piden mas que un albaran limpio. OJO: esto
NO cambia lo que cuesta Gemini (eso es «Calidad de lectura», en Configuracion);
esto cambia lo que tarda el escaner y lo que ocupa el PDF.
"""

from __future__ import annotations

import os
from typing import List, Tuple

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
    QSpinBox, QVBoxLayout,
)

from . import ajustes
from .escaner import DPI_POR_DEFECTO, carpeta_por_defecto

# (etiqueta, valor). El orden va de lo mas rapido a lo mas fiel.
COLORES = [
    ("Blanco y negro — NO sirve para tiques ni letra fina", "bn"),
    ("Escala de grises — recomendado para facturas", "grises"),
    ("Color", "color"),
]
# En blanco y negro cada punto sale blanco o negro: lo gris claro (la letra
# de un tique de papel térmico, una letra fina o desvaída) se queda en blanco
# o comido, y ya no hay forma de leerlo. Se avisa al elegirlo.
AVISO_BN = ("Ojo: en blanco y negro los tiques y la letra fina o clara se "
            "pierden (salen en blanco o comidos) y no se pueden leer. Para "
            "facturas, mejor «Escala de grises».")
CALIDADES = [
    ("75 ppp — muy rápido, solo si la letra es grande", 75),
    ("150 ppp — rápido", 150),
    ("200 ppp — recomendado", 200),
    ("300 ppp — lento, para letra muy pequeña o borrosa", 300),
]


class DialogoEscaneo(QDialog):
    def __init__(self, escaneres: List[Tuple[str, str]], clientes: List[str],
                 parent=None, tipo: str = "gastos"):
        """`tipo`: el que se propone («gastos» o «ingresos»). `clientes` ya
        no se usa (se conserva por quien llame con él)."""
        super().__init__(parent)
        self.setWindowTitle("Escanear facturas")
        self.setMinimumWidth(470)
        raiz = QVBoxLayout(self)

        formulario = QFormLayout()
        self.combo_escaner = QComboBox()
        for device_id, nombre in escaneres:
            self.combo_escaner.addItem(nombre, device_id)
        i = self.combo_escaner.findData(ajustes.leer("escaner_id", ""))
        if i >= 0:
            self.combo_escaner.setCurrentIndex(i)
        formulario.addRow("Escáner:", self.combo_escaner)

        self.combo_tipo = QComboBox()
        self.combo_tipo.addItem("Gastos", "gastos")
        self.combo_tipo.addItem("Ingresos", "ingresos")
        self._elegir(self.combo_tipo, tipo)
        self.combo_tipo.setToolTip(
            "Lo que trae el taco. Tras un taco de gastos se proponen los "
            "ingresos del mismo cliente (y al revés). Cada factura la "
            "clasifica el programa por el NIF: si el taco no es de lo que "
            "dice aquí, se avisa.")
        formulario.addRow("Tipo:", self.combo_tipo)

        self.combo_color = QComboBox()
        for etiqueta, valor in COLORES:
            self.combo_color.addItem(etiqueta, valor)
        self._elegir(self.combo_color, ajustes.leer("escaneo_color", "grises"))
        self.combo_color.setToolTip(
            "En escala de grises se escanea antes y el PDF pesa un tercio.\n"
            "El color solo hace falta si necesita ver sellos o marcas de color.\n"
            "Blanco y negro solo para letra grande y bien negra: los tiques\n"
            "y la letra fina se pierden.")
        formulario.addRow("Color:", self.combo_color)
        self.aviso_bn = QLabel(AVISO_BN)
        self.aviso_bn.setObjectName("alertaTitulo")
        self.aviso_bn.setWordWrap(True)
        formulario.addRow("", self.aviso_bn)
        self.combo_color.currentIndexChanged.connect(self._avisar_bn)
        self._avisar_bn()

        self.combo_calidad = QComboBox()
        for etiqueta, valor in CALIDADES:
            self.combo_calidad.addItem(etiqueta, valor)
        self._elegir(self.combo_calidad,
                     int(ajustes.leer("escaneo_dpi", DPI_POR_DEFECTO)))
        self.combo_calidad.setToolTip(
            "Más ppp = el escáner tarda más y el PDF pesa más.\n"
            "No cambia lo que cuesta leer las facturas con Gemini.")
        formulario.addRow("Calidad:", self.combo_calidad)

        self.spin_hojas = QSpinBox()
        self.spin_hojas.setRange(0, 500)
        self.spin_hojas.setSpecialValueText("no las he contado")
        self.spin_hojas.setValue(0)
        self.spin_hojas.setToolTip(
            "Si dice cuántas hojas pone, el programa avisa si salen menos:\n"
            "el alimentador arrastra a veces dos hojas pegadas y esa factura\n"
            "no se registraría (no da ningún error, simplemente no está).")
        formulario.addRow("Hojas que pone:", self.spin_hojas)

        self.chk_alimentador = QCheckBox("Usar el alimentador (taco de hojas)")
        self.chk_alimentador.setChecked(ajustes.leer("escaneo_alimentador", True))
        formulario.addRow("", self.chk_alimentador)
        self.chk_duplex = QCheckBox("Escanear las dos caras")
        self.chk_duplex.setChecked(ajustes.leer("escaneo_duplex", False))
        formulario.addRow("", self.chk_duplex)
        raiz.addLayout(formulario)

        carpeta = ajustes.leer("carpeta_escaneos", carpeta_por_defecto())
        aviso = QLabel(
            f"El cliente no hay que decirlo: el programa lo averigua por el "
            f"NIF de las facturas. El PDF entra solo en el lote y se guarda en "
            f"{os.path.join(carpeta, '<CLIENTE>', '<EJERCICIO>', '<Gastos o Ingresos>')}"
            f". Si no se sabe de quién es, queda en «Sin identificar».")
        aviso.setObjectName("textoSuave")
        aviso.setWordWrap(True)
        raiz.addWidget(aviso)

        botones = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=self)
        botones.button(QDialogButtonBox.Ok).setText("Escanear")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        raiz.addWidget(botones)

    def _avisar_bn(self, *_indice) -> None:
        """El aviso del blanco y negro, solo mientras esté elegido."""
        self.aviso_bn.setVisible(self.combo_color.currentData() == "bn")

    @staticmethod
    def _elegir(combo: QComboBox, valor) -> None:
        i = combo.findData(valor)
        if i >= 0:
            combo.setCurrentIndex(i)

    def valores(self) -> dict:
        return {
            "device_id": self.combo_escaner.currentData() or "",
            # Ya no se pregunta (el programa lo averigua); la clave sigue.
            "cliente": "",
            "tipo": self.combo_tipo.currentData(),
            "alimentador": self.chk_alimentador.isChecked(),
            "duplex": self.chk_duplex.isChecked(),
            "modo_color": self.combo_color.currentData(),
            "hojas": self.spin_hojas.value(),
            "dpi": self.combo_calidad.currentData(),
            "carpeta": ajustes.leer("carpeta_escaneos", carpeta_por_defecto()),
        }

    def recordar(self) -> None:
        """Lo elegido se queda puesto para el siguiente escaneo."""
        v = self.valores()
        for clave, valor in (("escaner_id", v["device_id"]),
                             ("escaneo_alimentador", v["alimentador"]),
                             ("escaneo_duplex", v["duplex"]),
                             ("escaneo_color", v["modo_color"]),
                             ("escaneo_dpi", v["dpi"])):
            ajustes.guardar(clave, valor)
