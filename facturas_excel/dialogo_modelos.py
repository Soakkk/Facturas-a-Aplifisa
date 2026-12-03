"""Configuración de los modelos de lectura y de la doble lectura."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton, QRadioButton,
    QVBoxLayout,
)

from . import ajustes, costes
from .extraccion import (
    DOBLE_DUDOSAS, DOBLE_NO, DOBLE_SIEMPRE, MODELO_PRINCIPAL, MODELO_RESPALDO,
    MODELOS_CONOCIDOS, modelos_configurados, modo_doble_lectura,
)

TEXTOS_MODO = {
    DOBLE_SIEMPRE: ("Siempre (recomendado)",
                    "Cada hoja la leen los dos modelos y se comparan dato a "
                    "dato. Cuesta aproximadamente el doble."),
    DOBLE_DUDOSAS: ("Solo las dudosas",
                    "La segunda lectura solo se pide si la primera no cuadra, "
                    "trae un NIF inválido o su confianza no es alta."),
    DOBLE_NO: ("No",
               "Una sola lectura. Las facturas correctas quedan «Sin "
               "verificar»."),
}


def _dolares(valor: float) -> str:
    return f"{valor:.2f}".replace(".", ",")


class DialogoModelos(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modelos de lectura")
        self.setMinimumWidth(520)
        capa = QVBoxLayout(self)

        intro = QLabel(
            "Los modelos van fijados por su nombre: nunca se usa un alias "
            "«latest» que cambie solo de modelo y de precio. Si el principal "
            "deja de estar disponible, se lee con el de respaldo y se avisa.")
        intro.setWordWrap(True)
        capa.addWidget(intro)

        principal, *resto = modelos_configurados() + [""]
        formulario = QFormLayout()
        self.combo_principal = self._combo(principal or MODELO_PRINCIPAL)
        self.combo_respaldo = self._combo(resto[0] if resto else MODELO_RESPALDO)
        formulario.addRow("Modelo principal:", self.combo_principal)
        formulario.addRow("Respaldo y segunda lectura:", self.combo_respaldo)
        capa.addLayout(formulario)

        # Lo que Google ofrece ahora con la clave: se enseña y se deja
        # elegir en los dos desplegables; no se cambia nada solo.
        fila_disponibles = QHBoxLayout()
        self.btn_disponibles = QPushButton("Ver los modelos disponibles")
        self.btn_disponibles.setToolTip(
            "Pregunta a Google qué modelos Flash puede usar su clave para "
            "leer facturas y los pone en los desplegables, los más recientes "
            "primero. No cambia el que tiene elegido.")
        self.btn_disponibles.clicked.connect(lambda: self.ver_disponibles())
        fila_disponibles.addWidget(self.btn_disponibles)
        fila_disponibles.addStretch(1)
        capa.addLayout(fila_disponibles)
        self.lbl_disponibles = QLabel("")
        self.lbl_disponibles.setWordWrap(True)
        self.lbl_disponibles.setObjectName("textoSuave")
        self.lbl_disponibles.setVisible(False)
        capa.addWidget(self.lbl_disponibles)
        self._hilo_modelos = None

        grupo = QGroupBox("Doble lectura")
        capa_grupo = QVBoxLayout(grupo)
        self.botones_modo = QButtonGroup(self)
        actual = modo_doble_lectura()
        for modo, (titulo, ayuda) in TEXTOS_MODO.items():
            boton = QRadioButton(titulo)
            boton.setProperty("modo", modo)
            boton.setChecked(modo == actual)
            self.botones_modo.addButton(boton)
            capa_grupo.addWidget(boton)
            explicacion = QLabel(ayuda)
            explicacion.setWordWrap(True)
            explicacion.setObjectName("textoSuave")
            explicacion.setContentsMargins(22, 0, 0, 0)
            capa_grupo.addWidget(explicacion)
        capa.addWidget(grupo)

        self.chk_localizar = QCheckBox(
            "Señalar en el documento los datos de las facturas en ámbar o rojo")
        self.chk_localizar.setChecked(bool(ajustes.leer("localizar_dudosas", True)))
        self.chk_localizar.setToolTip(
            "Al terminar de leer, se pregunta a Gemini dónde está escrito cada "
            "dato de las facturas dudosas, para verlo con un recuadro. Es una "
            "consulta aparte, más corta que la lectura, y solo para esas.")
        capa.addWidget(self.chk_localizar)

        tarifas = QGroupBox("Tarifas (dólares por millón de tokens)")
        capa_tarifas = QFormLayout(tarifas)
        nota = QLabel(
            "Solo para calcular el gasto. Si un modelo no tiene tarifa, el "
            "gasto se estima por lo alto y la barra inferior lo indica con "
            "«(tarifa estimada)». Escriba aquí el precio que publique Google "
            "y mandará sobre la tabla del programa; deje 0 para usar la "
            "tabla.")
        nota.setWordWrap(True)
        capa_tarifas.addRow(nota)
        self.tarifas = {}
        propias = ajustes.leer("precios_modelos", {}) or {}
        tabla = costes.tabla_de_precios()
        # También los que estén puestos ahora, aunque el programa no los
        # conozca (uno nuevo escrito a mano): si no, no había dónde ponerle
        # precio y se quedaba para siempre en «tarifa estimada».
        for modelo in dict.fromkeys(MODELOS_CONOCIDOS + modelos_configurados()):
            entrada, salida = self._spin(), self._spin()
            valor = propias.get(modelo) if isinstance(propias, dict) else None
            if valor:
                entrada.setValue(float(valor[0]))
                salida.setValue(float(valor[1]))
            fila = QHBoxLayout()
            fila.addWidget(QLabel("entrada"))
            fila.addWidget(entrada)
            fila.addWidget(QLabel("salida"))
            fila.addWidget(salida)
            (_p, conocido) = costes.precio_de(modelo)
            de_tabla = tabla.get(modelo)
            pista = (f"En la tabla del programa hoy: {_dolares(de_tabla[0])} / "
                     f"{_dolares(de_tabla[1])}." if de_tabla else
                     "No está en la tabla del programa: se estima a "
                     f"{_dolares(costes.PRECIO_DESCONOCIDO[0])} / "
                     f"{_dolares(costes.PRECIO_DESCONOCIDO[1])}.")
            cambios = costes.PRECIOS_DESDE.get(modelo) or []
            for desde, (p_in, p_out) in cambios:
                pista += (f" Desde el {desde:%d/%m/%Y}: {_dolares(p_in)} / "
                          f"{_dolares(p_out)}.")
            for control in (entrada, salida):
                control.setToolTip(pista)
            capa_tarifas.addRow(f"{modelo}{'' if conocido else ' (sin tarifa)'}:",
                                fila)
            self.tarifas[modelo] = (entrada, salida)
        capa.addWidget(tarifas)

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        capa.addWidget(botones)
        # Los textos largos van en varias líneas: el alto, el que piden a
        # este ancho (si no, Qt los medía en una línea y salían cortados).
        ancho = max(self.minimumWidth(), self.sizeHint().width())
        self.resize(ancho, max(self.sizeHint().height(),
                               capa.totalHeightForWidth(ancho)))

    # ------------------------------------------- modelos disponibles
    def ver_disponibles(self, api_key=None) -> None:
        """Pide la lista a Google sin parar la ventana (hilo de fondo)."""
        from . import modelos_gemini
        if api_key is None:
            try:
                from .claves import leer_api_key
                api_key = leer_api_key()
            except Exception:
                api_key = ""
        if not api_key:
            self._decir_disponibles("Falta la API key de Gemini: póngala en "
                                    "Configuración → API key.")
            return
        self.btn_disponibles.setEnabled(False)
        self._decir_disponibles("Preguntando a Google…")
        # Lo elegido se lee AQUÍ, en el hilo de la ventana: desde el otro no
        # se toca ningún control de Qt.
        elegidos = self.elegidos()
        hilo = self._hilo_modelos = modelos_gemini.HiloModelos(
            api_key, lambda clave: modelos_gemini.comprobar(clave, elegidos))
        hilo.resultado.connect(self.poner_disponibles)
        hilo.error.connect(self._error_disponibles)
        hilo.start()

    def elegidos(self) -> list:
        """Lo que hay escrito ahora en los dos desplegables."""
        return [t for t in (self.combo_principal.currentText().strip(),
                            self.combo_respaldo.currentText().strip()) if t]

    def _decir_disponibles(self, texto: str) -> None:
        self.lbl_disponibles.setText(texto)
        self.lbl_disponibles.setVisible(bool(texto))

    def _error_disponibles(self, error: str) -> None:
        self.btn_disponibles.setEnabled(True)
        self._decir_disponibles(
            "No se ha podido preguntar a Google (¿hay conexión?): "
            f"{error}. No se ha cambiado nada.")

    def poner_disponibles(self, resultado: dict) -> None:
        """Rellena los desplegables con lo que hay, sin tocar lo elegido."""
        self.btn_disponibles.setEnabled(True)
        disponibles = list(resultado.get("disponibles") or [])
        faltan = list(resultado.get("faltan") or [])
        for combo in (self.combo_principal, self.combo_respaldo):
            elegido = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(disponibles or MODELOS_CONOCIDOS)
            combo.setCurrentText(elegido)        # el suyo, esté o no
            combo.blockSignals(False)
        if not disponibles:
            self._decir_disponibles(
                "Google no ha devuelto ningún modelo Flash para leer con esta "
                "clave. No se ha cambiado nada.")
            return
        texto = ("Disponibles con su clave (los más recientes primero): "
                 + ", ".join(disponibles[:8])
                 + ("…" if len(disponibles) > 8 else "") + ".")
        if faltan:
            texto = (f"⚠ {' y '.join(faltan)} no aparece"
                     f"{'n' if len(faltan) > 1 else ''} en la lista de Google: "
                     "compruébelo o elija otro en el desplegable. " + texto)
        else:
            texto += " Los que tiene elegidos siguen disponibles."
        self._decir_disponibles(texto)

    @staticmethod
    def _combo(valor: str) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)
        for modelo in MODELOS_CONOCIDOS:
            combo.addItem(modelo)
        combo.setCurrentText(valor)
        return combo

    @staticmethod
    def _spin() -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setDecimals(3)
        spin.setRange(0, 1000)
        spin.setSingleStep(0.05)
        return spin

    def modo(self) -> str:
        boton = self.botones_modo.checkedButton()
        return boton.property("modo") if boton else DOBLE_SIEMPRE

    def guardar(self) -> str:
        """Guarda lo elegido y devuelve un resumen para la banda de avisos."""
        principal = self.combo_principal.currentText().strip() or MODELO_PRINCIPAL
        respaldo = self.combo_respaldo.currentText().strip()
        if "latest" in principal:
            principal = MODELO_PRINCIPAL
        if "latest" in respaldo or respaldo == principal:
            respaldo = ""
        ajustes.guardar("modelo_principal", principal)
        ajustes.guardar("modelo_respaldo", respaldo)
        ajustes.guardar("doble_lectura", self.modo())
        ajustes.guardar("localizar_dudosas", self.chk_localizar.isChecked())
        precios = {m: [e.value(), s.value()] for m, (e, s) in self.tarifas.items()
                   if e.value() or s.value()}
        ajustes.guardar("precios_modelos", precios)
        return (f"Modelos guardados: {principal}"
                + (f" y {respaldo} de respaldo" if respaldo else " sin respaldo")
                + f". Doble lectura: {TEXTOS_MODO[self.modo()][0].lower()}.")
