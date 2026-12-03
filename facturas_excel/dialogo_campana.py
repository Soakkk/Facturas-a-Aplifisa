"""Panel «Campaña»: de un vistazo, qué clientes tienen ya el trimestre fuera.

Una fila por cliente conocido, con lo que se ha exportado de gastos y de
ingresos del trimestre elegido (por defecto, el anterior al de hoy: el que se
presenta), y sus regímenes de IVA y de IRPF, que se pueden rellenar aquí de
una sentada en vez de esperar a que el programa los pregunte con cada uno.

Solo lee del registro de facturas; lo único que escribe son los regímenes,
con las mismas funciones que los diálogos de siempre (clientes.py).
"""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout,
)

from . import campana, clientes, registro_facturas
from .clientes import DESGLOSE, DIRECTA, EXENTO, OTRO, TOTAL
from .tabla_facturas import ComboSinRueda

COLUMNAS = ["Cliente", "NIF", "Gastos exportados", "Ingresos exportados",
            "IVA / recargo", "IRPF"]
C_CLIENTE, C_NIF, C_GASTOS, C_INGRESOS, C_IVA, C_IRPF = range(6)
SIN_CONTESTAR = "Sin contestar"
# Los mismos regímenes que pregunta el programa (dialogo_recargo, dialogo_irpf).
OPCIONES_IVA = [("", SIN_CONTESTAR), (DESGLOSE, "Normal (con desglose)"),
                (TOTAL, "Recargo de equivalencia"),
                (EXENTO, "Exento, sin deducir")]
OPCIONES_IRPF = [("", SIN_CONTESTAR), (DIRECTA, "Estimación directa"),
                 (OTRO, "Módulos u otro")]
# Una sociedad con «recargo» guardado (de una versión antigua, o por error):
# se enseña lo que hay, diciendo que no vale, en vez de pintar «Normal» sin
# que lo sea lo guardado.
RECARGO_EN_SOCIEDAD = "Recargo (guardado: no vale en una sociedad)"
GRIS = QColor("#8495A6")
PIE = ("«Exportado» quiere decir que el Excel salió de este programa, no que "
       "esté importado en Aplifisa: eso se comprueba con «Cuadrar». Se "
       "cuentan las facturas con fecha en el periodo elegido y se enseña el "
       "día de la última exportación.")


class DialogoCampana(QDialog):
    def __init__(self, parent=None, hoy: date | None = None):
        super().__init__(parent)
        self.setWindowTitle("Campaña: qué está exportado de cada cliente")
        self.resize(1040, 640)
        # Los clientes a los que se les ha cambiado un régimen aquí: la
        # ventana principal rehace el lote si el suyo es uno de ellos.
        self.cambiados: set[str] = set()
        capa = QVBoxLayout(self)

        filtros = QHBoxLayout()
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar un cliente por su nombre o NIF…")
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(self._filtrar)
        filtros.addWidget(self.buscar, 1)
        ejercicio, trimestre = campana.trimestre_anterior(hoy)
        filtros.addWidget(QLabel("Periodo:"))
        self.combo_trimestre = ComboSinRueda()
        for t in (1, 2, 3, 4):
            self.combo_trimestre.addItem(f"{t}T", t)
        self.combo_trimestre.addItem("Año entero", None)
        self.combo_trimestre.setCurrentIndex(trimestre - 1)
        filtros.addWidget(self.combo_trimestre)
        self.combo_ejercicio = ComboSinRueda()
        anios = sorted({ejercicio, (hoy or date.today()).year,
                        *registro_facturas.ejercicios()}, reverse=True)
        for anio in anios:
            self.combo_ejercicio.addItem(str(anio), anio)
        self.combo_ejercicio.setCurrentIndex(self.combo_ejercicio.findData(ejercicio))
        filtros.addWidget(self.combo_ejercicio)
        capa.addLayout(filtros)

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setAlternatingRowColors(True)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(C_CLIENTE, QHeaderView.Stretch)
        for columna in range(1, len(COLUMNAS)):
            cabecera.setSectionResizeMode(columna, QHeaderView.ResizeToContents)
        capa.addWidget(self.tabla, 1)

        self.lbl_resumen = QLabel()
        capa.addWidget(self.lbl_resumen)
        # Lo último que se ha cambiado, a la vista y con su «Deshacer»: un
        # desplegable tocado sin querer se guarda al momento, y entre 150
        # clientes no se sabría cuál ha sido.
        self._ultimo_cambio = None
        fila_cambio = QHBoxLayout()
        self.lbl_cambio = QLabel()
        self.lbl_cambio.setWordWrap(True)
        fila_cambio.addWidget(self.lbl_cambio, 1)
        self.btn_deshacer = QPushButton("Deshacer el último")
        self.btn_deshacer.setAutoDefault(False)
        self.btn_deshacer.clicked.connect(self._deshacer_ultimo)
        fila_cambio.addWidget(self.btn_deshacer)
        capa.addLayout(fila_cambio)
        self.lbl_cambio.setVisible(False)
        self.btn_deshacer.setVisible(False)
        pie = QLabel(PIE)
        pie.setObjectName("textoSuave")
        pie.setWordWrap(True)
        capa.addWidget(pie)
        botones = QDialogButtonBox(QDialogButtonBox.Close, parent=self)
        botones.button(QDialogButtonBox.Close).setText("Cerrar")
        botones.rejected.connect(self.reject)
        capa.addWidget(botones)

        self._poner_clientes()
        self.combo_trimestre.currentIndexChanged.connect(self._pintar_exportado)
        self.combo_ejercicio.currentIndexChanged.connect(self._pintar_exportado)
        self._pintar_exportado()
        self.buscar.setFocus()

    # ------------------------------------------------------------ filas
    def _poner_clientes(self) -> None:
        """Una fila por cliente, con sus regímenes (se hace una vez: al
        cambiar de periodo solo cambian las dos columnas de lo exportado)."""
        self.clientes = campana.clientes_conocidos()
        self.tabla.setRowCount(len(self.clientes))
        for fila, (nif, nombre) in enumerate(self.clientes):
            self.tabla.setItem(fila, C_CLIENTE, QTableWidgetItem(nombre or "(sin nombre)"))
            self.tabla.setItem(fila, C_NIF, QTableWidgetItem(nif))
            self.tabla.setItem(fila, C_GASTOS, QTableWidgetItem())
            self.tabla.setItem(fila, C_INGRESOS, QTableWidgetItem())
            sociedad = not clientes.puede_estar_en_recargo(nif)
            iva = clientes.regimen_recargo(nif)
            # A una sociedad no se le ofrece el recargo (art. 148 LIVA).
            opciones = [o for o in OPCIONES_IVA
                        if not (sociedad and o[0] == TOTAL)]
            if sociedad and iva == TOTAL:
                # Pero si es lo que tiene guardado, se enseña (antes salía
                # «Normal» con «recargo» guardado debajo).
                opciones.append((TOTAL, RECARGO_EN_SOCIEDAD))
            combo = self._combo(
                opciones, iva, lambda valor, anterior, combo, nif=nif,
                nombre=nombre: self._guardar("iva", nif, nombre, valor,
                                             anterior, combo))
            if sociedad and iva == TOTAL:
                combo.setToolTip(
                    "Tiene guardado «recargo de equivalencia», que una "
                    "sociedad no puede tener (art. 148 de la Ley del IVA): el "
                    "programa la trata como normal, con desglose. Elija su "
                    "régimen para dejarlo bien guardado.")
            self.tabla.setCellWidget(fila, C_IVA, combo)
            if clientes.puede_tributar_irpf(nif):
                self.tabla.setCellWidget(fila, C_IRPF, self._combo(
                    OPCIONES_IRPF, clientes.regimen_irpf(nif),
                    lambda valor, anterior, combo, nif=nif, nombre=nombre:
                    self._guardar("irpf", nif, nombre, valor, anterior, combo)))
            else:
                # Una sociedad no tributa por el IRPF: nada que elegir.
                celda = QTableWidgetItem("—")
                celda.setTextAlignment(Qt.AlignCenter)
                celda.setToolTip("Es una sociedad: tributa por el Impuesto "
                                 "sobre Sociedades; sus apuntes van como "
                                 "«Sólo IVA».")
                self.tabla.setItem(fila, C_IRPF, celda)

    @staticmethod
    def _combo(opciones, actual: str, al_cambiar) -> ComboSinRueda:
        combo = ComboSinRueda()
        for valor, texto in opciones:
            combo.addItem(texto, valor)
        combo.setCurrentIndex(max(0, combo.findData(actual or "")))
        combo.setProperty("valorAnterior", combo.currentData() or "")

        def cambiado(_i, c=combo):
            anterior = c.property("valorAnterior") or ""
            c.setProperty("valorAnterior", c.currentData() or "")
            al_cambiar(c.currentData() or "", anterior, c)
        combo.currentIndexChanged.connect(cambiado)
        return combo

    def _guardar(self, cual: str, nif: str, nombre: str, regimen: str,
                 anterior: str, combo, deshecho: bool = False) -> None:
        """Guarda el régimen elegido (`cual`: «iva» o «irpf») y lo dice."""
        if cual == "iva":
            clientes.guardar_regimen_recargo(nif, regimen)
        else:
            clientes.guardar_regimen_irpf(nif, regimen)
        self.cambiados.add(nif)
        self._pintar_resumen()
        quien = nombre or nif
        if deshecho:
            self._ultimo_cambio = None
            self.lbl_cambio.setText(
                f"Deshecho: {quien} vuelve a «{combo.currentText()}».")
        else:
            self._ultimo_cambio = (cual, nif, nombre, anterior, combo)
            self.lbl_cambio.setText(
                f"Cambiado: {quien} → {combo.currentText()}")
        self.lbl_cambio.setVisible(True)
        self.btn_deshacer.setVisible(not deshecho)

    def _deshacer_ultimo(self) -> None:
        """Deja el último régimen cambiado como estaba (también guardado)."""
        if not self._ultimo_cambio:
            return
        cual, nif, nombre, anterior, combo = self._ultimo_cambio
        indice = combo.findData(anterior)
        if indice < 0:
            return
        combo.blockSignals(True)
        combo.setCurrentIndex(indice)
        combo.setProperty("valorAnterior", anterior)
        combo.blockSignals(False)
        self._guardar(cual, nif, nombre, anterior, "", combo, deshecho=True)

    # ------------------------------------------------- lo exportado
    def _pintar_exportado(self) -> None:
        ejercicio = self.combo_ejercicio.currentData()
        trimestre = self.combo_trimestre.currentData()
        self._exportado = campana.exportado(ejercicio, trimestre)
        vacio = {"gasto": campana.Exportado(), "venta": campana.Exportado()}
        for fila, (nif, _nombre) in enumerate(self.clientes):
            de_el = self._exportado.get(nif, vacio)
            for columna, tipo in ((C_GASTOS, "gasto"), (C_INGRESOS, "venta")):
                celda = self.tabla.item(fila, columna)
                celda.setText(de_el[tipo].texto)
                celda.setTextAlignment(Qt.AlignCenter)
                if de_el[tipo].facturas:
                    celda.setData(Qt.ForegroundRole, self.palette().text())
                    celda.setToolTip(
                        f"{de_el[tipo].facturas} factura(s) de ese periodo han "
                        "salido en un Excel; la última exportación fue ese día.")
                else:
                    celda.setForeground(GRIS)
                    celda.setToolTip("No se ha exportado ninguna factura de "
                                     "ese periodo.")
        self._pintar_resumen()

    def _pintar_resumen(self) -> None:
        exportado = getattr(self, "_exportado", {})
        con_gastos = sum(1 for nif, _ in self.clientes
                         if exportado.get(nif) and exportado[nif]["gasto"].facturas)
        con_ingresos = sum(1 for nif, _ in self.clientes
                           if exportado.get(nif) and exportado[nif]["venta"].facturas)
        sin_nada = sum(1 for nif, _ in self.clientes
                       if not exportado.get(nif)
                       or not (exportado[nif]["gasto"].facturas
                               or exportado[nif]["venta"].facturas))
        # Por lo que dicen los desplegables (una sociedad no tiene el de
        # IRPF: no cuenta).
        sin_regimen = sum(
            1 for fila in range(self.tabla.rowCount())
            if any(combo is not None and not combo.currentData()
                   for combo in (self.tabla.cellWidget(fila, C_IVA),
                                 self.tabla.cellWidget(fila, C_IRPF))))
        self.lbl_resumen.setText(
            f"{len(self.clientes)} clientes · con gastos exportados: "
            f"{con_gastos} · con ingresos: {con_ingresos} · sin nada: "
            f"{sin_nada} · con algún régimen sin contestar: {sin_regimen}")

    def _filtrar(self) -> None:
        palabras = self.buscar.text().upper().split()
        for fila, (nif, nombre) in enumerate(self.clientes):
            texto = f"{nombre} {nif}".upper()
            self.tabla.setRowHidden(
                fila, not all(p in texto for p in palabras))
