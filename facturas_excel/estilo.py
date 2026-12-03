"""Aspecto del programa: clásico y sobrio.

Lo pidió el usuario al ver el repaso de la 1.27.1 (tarjetas blancas, botones
planos de color): quería el de siempre, «más sobrio, con esos sombreados en
los botones». Así que el aspecto lo pone **Qt Fusion** tal cual, con su
paleta clásica (ventana gris claro, casillas y tablas blancas, selección en
azul lleno con letra blanca), y la hoja de estilo se queda en lo mínimo que
Fusion no da: los colores de estado, la banda de avisos y cuatro rótulos.

Regla para no estropearlo: **nada de reglas con borde, fondo o relleno sobre
QPushButton, QToolButton, QComboBox, QLineEdit, tablas, cabeceras ni barras
de desplazamiento**. En cuanto una regla así toca uno de esos controles, Qt
deja de dibujarlo con Fusion y lo pinta a medias con la hoja (de ahí salía
la sombra rara abajo a la derecha de los desplegables en Windows). En esos
controles, solo letra y color de texto.
"""

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QStyleFactory

# Paleta clásica de Fusion.
PAGE = "#EFEFEF"            # fondo de la ventana
CARD = "#FFFFFF"            # casillas, tablas
SOFT = "#F7F7F7"            # filas alternas
INK = "#202020"
MUTED = "#5D6B7A"
DIM = MUTED
BORDER = "#C4C4C4"
ACCENT = "#2F6FA8"
ACCENT_FAINT = "#E3EEF9"
SELECCION = "#308CC6"       # fila o entrada elegida: azul lleno, letra blanca
SUCCESS = "#19724E"
WARNING = "#86500A"
DANGER = "#B43737"
# Fondos suaves de estado: los mismos en la tabla, la ficha y los avisos.
SUCCESS_FAINT = "#E4F1EA"
WARNING_FAINT = "#FBEFDC"
DANGER_FAINT = "#F8E1E1"
DISABLED = "#9A9A9A"
# Barra de título de la suite (casa con la de Generador de avisos 1.6).
CHROME = "#1F3550"
CHROME_INK = "#E9F0F8"

# Escala de espaciados y alto común de los controles de una misma fila
# (botones, desplegables y buscador): se pone en el código, no en la hoja.
ESPACIO_1, ESPACIO_2, ESPACIO_3, ESPACIO_4 = 4, 8, 12, 16
ALTO_CONTROL = 26
# Dos pesos de letra: normal y, solo donde hace falta, seminegrita.
NORMAL, FUERTE = 400, 600

FUENTE_UI = '"Segoe UI", sans-serif'


def _banda(fondo: str, borde: str) -> str:
    """Un aviso: fondo suave, borde fino y barra a la izquierda."""
    return (f"background: {fondo}; border: 1px solid {borde}; "
            f"border-left: 4px solid {borde}; border-radius: 3px;")


# Tamaño de la letra. Las pruebas de geometría lo suben («letra ancha»)
# para ver en cualquier equipo lo que pasa con una letra que ocupa más,
# como la de Windows.
LETRA_PX = 12

_QSS = f"""
QWidget {{ font-family: {FUENTE_UI}; font-size: @LETRA@px; }}

/* ---- Rótulos (solo letra y color) ---- */
QLabel#tituloSeccion, QLabel#tituloSubseccion {{ color: {INK}; }}
QLabel#fichaSeccion {{
    color: {MUTED}; font-size: 10px; font-weight: 700; letter-spacing: 1px;
    padding-top: 6px;
}}
QLabel#tituloMesa {{ font-size: 20px; }}
QLabel#contadorLote, QLabel#textoSuave {{ color: {MUTED}; }}
QLabel#etiquetaFuerte {{ font-weight: {FUERTE}; }}
QLabel#avisoRecargo {{ color: {WARNING}; font-weight: {FUERTE}; }}
QLabel#estadoVacio {{ color: {MUTED}; font-size: 13px; }}
QLabel#visor {{ color: {MUTED}; }}
QLabel#lecturaResumen {{ padding: 2px 2px {ESPACIO_1}px 2px; }}
QLabel#faltanLote {{ color: {WARNING}; font-weight: {FUERTE}; }}
QLabel#faltanLote[todas="true"] {{ color: {SUCCESS}; }}

/* ---- El botón principal de cada panel: el «botón por defecto» clásico
        (Fusion le pone el borde azul; aquí, solo la letra) ---- */
QPushButton#primario, QPushButton#accionPrincipal {{ font-weight: {FUERTE}; }}

/* ---- Avisos: fondo suave, borde y barra a la izquierda ---- */
QFrame#bandaAvisos {{ {_banda(ACCENT_FAINT, ACCENT)} }}
QFrame#bandaAvisos[tipo="exito"] {{ {_banda(SUCCESS_FAINT, SUCCESS)} }}
QFrame#bandaAvisos[tipo="aviso"] {{ {_banda(WARNING_FAINT, WARNING)} }}
QFrame#bandaAvisos[tipo="error"] {{ {_banda(DANGER_FAINT, DANGER)} }}
QFrame#bandaAvisos QLabel {{
    color: {INK}; font-weight: {FUERTE}; background: transparent; border: none;
}}
QFrame#alerta {{ {_banda(WARNING_FAINT, WARNING)} }}
QFrame#alerta QLabel {{ background: transparent; border: none; }}
QLabel#alertaTitulo {{ color: {WARNING}; font-weight: {FUERTE}; }}
QLabel#alertaTexto {{ color: {INK}; }}
QFrame#fichaDiscrepancia {{
    background: {WARNING_FAINT}; border: 1px solid {WARNING}; border-radius: 3px;
}}
QFrame#fichaDiscrepancia QLabel {{ border: none; background: transparent; }}

/* ---- La ficha de incidencias que sale junto a una fila ---- */
QFrame#ficha {{ background: {CARD}; border: 1px solid {BORDER}; }}
QLabel#fichaTitulo {{ color: white; font-weight: {FUERTE}; padding: 7px 12px; }}
QLabel#fichaLinea {{ color: {INK}; }}
QLabel#fichaPie {{ color: {MUTED}; font-size: 11px; }}
"""


def hoja_de_estilo(letra_px: int = LETRA_PX) -> str:
    return _QSS.replace("@LETRA@", str(int(letra_px)))


QSS = hoja_de_estilo()


def paleta_clasica() -> QPalette:
    """La de Fusion, la misma en cualquier Windows (claro u oscuro)."""
    fusion = QStyleFactory.create("Fusion")
    paleta = fusion.standardPalette() if fusion is not None else QPalette()
    rol, grupo = QPalette.ColorRole, QPalette.ColorGroup
    for nombre, color in (
            (rol.Window, PAGE), (rol.Button, PAGE), (rol.Base, CARD),
            (rol.AlternateBase, SOFT), (rol.WindowText, INK), (rol.Text, INK),
            (rol.ButtonText, INK), (rol.ToolTipBase, "#FFFFDC"),
            (rol.ToolTipText, INK), (rol.Highlight, SELECCION),
            (rol.HighlightedText, "#FFFFFF"), (rol.PlaceholderText, "#808080")):
        for g in (grupo.Active, grupo.Inactive):
            paleta.setColor(g, nombre, QColor(color))
    # Apagado: texto gris, y la selección también gris.
    for nombre in (rol.WindowText, rol.Text, rol.ButtonText):
        paleta.setColor(grupo.Disabled, nombre, QColor(DISABLED))
    paleta.setColor(grupo.Disabled, rol.Window, QColor(PAGE))
    paleta.setColor(grupo.Disabled, rol.Button, QColor(PAGE))
    paleta.setColor(grupo.Disabled, rol.Base, QColor(PAGE))
    paleta.setColor(grupo.Disabled, rol.Highlight, QColor("#919191"))
    paleta.setColor(grupo.Disabled, rol.HighlightedText, QColor("#FFFFFF"))
    return paleta


def aplicar_tema(app, letra_px: int = LETRA_PX):
    app.setStyle("Fusion")
    familias = set(QFontDatabase.families())
    if "Segoe UI" in familias:
        app.setFont(QFont("Segoe UI", 9))
    app.setPalette(paleta_clasica())
    app.setStyleSheet(hoja_de_estilo(letra_px))
