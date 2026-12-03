"""Sistema visual unificado de Facturas a Aplifisa.

Todo el aspecto sale de aquí (`aplicar_tema`), con pocas piezas:

- una escala de espaciados (4 · 8 · 12 · 16);
- un radio de esquina y un alto de control (botones, desplegables y
  casillas de texto miden lo mismo: se alinean solos en una fila);
- dos pesos de letra (normal y seminegrita);
- una paleta corta: texto, texto secundario, borde, fondos, primario y los
  tres de estado (verde, ámbar y rojo) con su fondo suave.

Los desplegables van dibujados enteros por la hoja de estilo (borde, radio,
zona de la flecha sin borde y flecha propia): a medias, Qt mezclaba el marco
del sistema con el nuestro y salía una sombra abajo a la derecha.
"""

import os
import sys

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

PAGE = "#F5F8FC"
CARD = "#FFFFFF"
SOFT = "#FAFCFE"
HEAD = "#F5F8FC"
BAR = "#FFFFFF"
INK = "#24384D"
MUTED = "#5D7084"
DIM = "#5D7084"
BORDER = "#DCE5F0"
ACCENT = "#326FA6"
ACCENT_HOVER = "#285E90"
ACCENT_FAINT = "#EAF3FC"
SUCCESS = "#19724E"
SUCCESS_HOVER = "#145E40"
WARNING = "#86500A"
DANGER = "#B43737"
# Fondos suaves de estado: los mismos en la tabla, la ficha y los avisos.
SUCCESS_FAINT = "#E4F1EA"
WARNING_FAINT = "#FBEFDC"
DANGER_FAINT = "#F8E1E1"
DISABLED = "#A3B1C0"
# Barra de título de la suite (casa con la de Generador de avisos 1.6).
CHROME = "#1F3550"
CHROME_INK = "#E9F0F8"
HOVER = "#EAF1F8"

# Escala de espaciados, radio y alto de los controles.
ESPACIO_1, ESPACIO_2, ESPACIO_3, ESPACIO_4 = 4, 8, 12, 16
RADIO = 6
ALTO_CONTROL = 30
# Dos pesos de letra.
NORMAL, FUERTE = 400, 600

# La referencia usa una sola familia sans-serif en toda la interfaz.
FUENTE_UI = '"Segoe UI Variable", "Segoe UI", sans-serif'


def _recurso(nombre: str) -> str:
    """Ruta de un icono para la hoja de estilo (con «/» también en Windows)."""
    base = getattr(sys, "_MEIPASS",
                   os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "assets", nombre).replace("\\", "/")


_ALTO = ALTO_CONTROL - 2          # sin el borde de 1 px de arriba y abajo

QSS = f"""
QWidget {{ color: {INK}; font-family: {FUENTE_UI}; font-size: 12px; }}
QMainWindow, QDialog, QMessageBox, QFileDialog {{ background: {PAGE}; }}

/* ---- Menús ---- */
QMenuBar {{
    background: {BAR}; color: {MUTED}; border: none;
    padding: 0 {ESPACIO_2}px; min-height: 28px;
}}
QMenuBar::item {{ padding: 6px 10px; border-radius: {RADIO}px; font-weight: {FUERTE}; }}
QMenuBar::item:selected {{ background: {ACCENT_FAINT}; color: {ACCENT}; }}
QMenu {{ background: {CARD}; border: 1px solid {BORDER}; padding: {ESPACIO_1}px; }}
QMenu::item {{ padding: 7px 24px 7px 10px; border-radius: {RADIO}px; }}
QMenu::item:selected {{ background: {ACCENT_FAINT}; color: {ACCENT}; }}
QMenu::item:disabled {{ color: {DISABLED}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: {ESPACIO_1}px {ESPACIO_2}px; }}

/* ---- Tarjetas y títulos ---- */
QFrame#tarjeta {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: {RADIO}px; }}
QLabel#tituloSeccion {{ color: {CHROME}; font-size: 13px; font-weight: {FUERTE}; }}
QLabel#tituloSubseccion {{ color: {CHROME}; font-size: 12px; font-weight: {FUERTE}; }}
QLabel#fichaSeccion {{
    color: {MUTED}; font-size: 11px; font-weight: {FUERTE};
    padding-top: 6px; padding-bottom: 2px; border-bottom: 1px solid {BORDER};
}}
QLabel#tituloMesa {{ color: {INK}; font-size: 20px; font-weight: {FUERTE}; }}
QLabel#contadorLote {{ color: {MUTED}; }}
QLabel#textoSuave {{ color: {MUTED}; }}
QLabel#cliente {{ color: {INK}; font-size: 13px; font-weight: {FUERTE}; }}
QLabel#etiquetaFuerte {{ font-weight: {FUERTE}; }}
QLabel#avisoRecargo {{ color: {WARNING}; font-weight: {FUERTE}; }}
QLabel#estadoVacio {{ color: {MUTED}; font-size: 13px; background: transparent; }}

/* ---- Cinta de herramientas: grupos separados por una línea ---- */
QWidget#barraRapida, QFrame#filaBarraEstrecha {{
    background: {BAR}; border: none; border-bottom: 1px solid {BORDER};
}}
QFrame#separadorCinta {{
    background: {BORDER}; border: none; min-width: 1px; max-width: 1px;
    margin: {ESPACIO_2}px 0;
}}
QToolButton#cintaGrande, QToolButton#cintaPrimaria {{
    padding: 3px 6px 2px 6px;
    border: 1px solid transparent; border-radius: {RADIO}px; background: transparent;
    color: {INK}; font-size: 12px;
}}
QToolButton#cintaGrande[soloIcono="true"] {{ padding: 3px 5px; }}
QToolButton#cintaGrande:hover {{ border-color: #CFDDEC; background: {HOVER}; }}
QToolButton#cintaGrande:pressed {{ background: #D8E6F4; }}
QToolButton#cintaGrande:disabled {{ color: {DISABLED}; }}
/* «Exportar a Aplifisa»: la acción final, la única de color lleno arriba. */
QToolButton#cintaPrimaria {{
    color: white; background: {SUCCESS}; border-color: {SUCCESS};
    font-weight: {FUERTE}; padding: 3px 14px 2px 14px;
}}
QToolButton#cintaPrimaria:hover {{ background: {SUCCESS_HOVER}; border-color: {SUCCESS_HOVER}; }}
QToolButton#cintaPrimaria:disabled {{
    color: {DISABLED}; background: {SOFT}; border-color: {BORDER};
}}
QFrame#cajaCliente {{ background: transparent; border: none; }}

/* ---- Botones: un alto, un radio, tres niveles ---- */
QPushButton {{
    background: {CARD}; color: {INK}; border: 1px solid {BORDER};
    border-radius: {RADIO}px; padding: 0 {ESPACIO_3}px; min-height: {_ALTO}px;
    font-weight: {NORMAL}; font-family: {FUENTE_UI}; font-size: 12px;
}}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT}; background: {ACCENT_FAINT}; }}
QPushButton:pressed {{ background: #DCEAF8; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ background: {SOFT}; color: {DISABLED}; border-color: {BORDER}; }}
/* Nivel 1 (uno por panel): color lleno. */
QPushButton#primario, QPushButton#accionPrincipal {{
    background: {ACCENT}; color: white; border-color: {ACCENT}; font-weight: {FUERTE};
}}
QPushButton#primario:hover, QPushButton#accionPrincipal:hover {{
    background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; color: white;
}}
QPushButton#primario:disabled, QPushButton#accionPrincipal:disabled {{
    background: {SOFT}; color: {DISABLED}; border-color: {BORDER};
}}
/* Nivel 2: destacado sin llenar (dar por revisada). */
QPushButton#accionDestacada {{
    color: {ACCENT}; border-color: #A9C4DE; font-weight: {FUERTE};
}}
QPushButton#accionDestacada:hover {{ border-color: {ACCENT}; background: {ACCENT_FAINT}; }}
QPushButton#accionDestacada:disabled {{ color: {DISABLED}; border-color: {BORDER}; }}
QPushButton#exito {{ background: {SUCCESS}; color: white; border-color: {SUCCESS}; font-weight: {FUERTE}; }}
QPushButton#exito:hover {{ background: {SUCCESS_HOVER}; color: white; }}
/* Las que borran: sobrias; el rojo, en el icono y al pasar el ratón. */
QPushButton#peligro, QPushButton#accionPeligrosa {{ color: {INK}; }}
QPushButton#peligro:hover, QPushButton#accionPeligrosa:hover {{
    color: {DANGER}; border-color: {DANGER}; background: {DANGER_FAINT};
}}
QPushButton#compacto:disabled {{ background: {CARD}; color: {INK}; border-color: {BORDER}; }}
QPushButton#paso {{ border-color: transparent; background: transparent; }}
QPushButton#paso:checked {{ background: {ACCENT_FAINT}; color: {ACCENT}; border-color: {ACCENT}; }}
QPushButton#enlace {{
    border: none; background: transparent; color: {ACCENT}; padding: 0 {ESPACIO_2}px;
}}
QPushButton#enlace:hover {{ background: {ACCENT_FAINT}; }}
/* Todos / Gastos / Ingresos: un solo control de tres partes. */
QPushButton#filtroTipo {{
    padding: 0 10px; border-radius: 0; border-left: none; color: {MUTED};
}}
QPushButton#filtroTipo[posicion="primero"] {{
    border-left: 1px solid {BORDER};
    border-top-left-radius: {RADIO}px; border-bottom-left-radius: {RADIO}px;
}}
QPushButton#filtroTipo[posicion="ultimo"] {{
    border-top-right-radius: {RADIO}px; border-bottom-right-radius: {RADIO}px;
}}
QPushButton#filtroTipo:hover {{ border-color: {BORDER}; color: {ACCENT}; }}
QPushButton#filtroTipo:checked {{
    background: {ACCENT_FAINT}; color: {ACCENT}; font-weight: {FUERTE};
}}
QPushButton#botonIcono {{ min-width: 28px; max-width: 28px; padding: 0; }}
QPushButton#botonVisor {{
    min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px;
    padding: 0; border: none; background: transparent; color: {ACCENT};
}}
QPushButton#botonVisor:hover {{ background: {ACCENT_FAINT}; border: none; }}
QPushButton#botonSenalar {{
    min-height: 28px; max-height: 28px; padding: 0 {ESPACIO_2}px; border: none;
    background: transparent; color: {ACCENT}; font-weight: {FUERTE};
}}
QPushButton#botonSenalar:hover {{ background: {ACCENT_FAINT}; border: none; }}
/* Botones pequeños dentro de la ficha de la factura. */
QPushButton#fichaBoton {{
    color: {ACCENT}; background: {CARD}; border: 1px solid #A9C4DE;
    border-radius: {ESPACIO_1}px; padding: 0 {ESPACIO_2}px; min-height: 20px;
    font-weight: {FUERTE};
}}
QPushButton#fichaBoton:hover {{ border-color: {ACCENT}; background: {ACCENT_FAINT}; }}
QPushButton#fichaBoton:disabled {{ color: {DISABLED}; border-color: {BORDER}; }}
QToolButton#plegarSeccion {{
    color: {MUTED}; font-size: 12px; font-weight: {FUERTE}; border: none;
    padding: 1px 2px; background: transparent;
}}
QToolButton#plegarSeccion:hover {{ color: {ACCENT}; }}

/* ---- Casillas de texto y desplegables (dibujados enteros) ---- */
QLineEdit, QComboBox {{
    background: {CARD}; color: {INK}; border: 1px solid {BORDER};
    border-radius: {RADIO}px; padding: 0 {ESPACIO_2}px; min-height: {_ALTO}px;
    font-family: {FUENTE_UI};
    selection-background-color: {ACCENT}; selection-color: white;
}}
QLineEdit:hover, QComboBox:hover {{ border-color: #B9CBDF; }}
QLineEdit:focus, QComboBox:focus, QComboBox:on {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QComboBox:disabled {{
    background: {SOFT}; color: {DISABLED}; border-color: {BORDER};
}}
QComboBox {{ padding: 0 {ESPACIO_1}px 0 {ESPACIO_2}px; }}
QComboBox::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right;
    width: 22px; border: none; background: transparent;
}}
QComboBox::down-arrow {{
    image: url("{_recurso('chevron-down.svg')}"); width: 12px; height: 12px;
}}
QComboBox::down-arrow:disabled {{ image: none; }}
QComboBox QAbstractItemView {{
    background: {CARD}; color: {INK}; border: 1px solid {BORDER};
    padding: 2px; outline: 0;
    selection-background-color: {ACCENT_FAINT}; selection-color: {ACCENT};
}}
QLineEdit#suSuma {{ padding: 2px 6px; min-height: 0; }}
QLineEdit#fichaFechaOperacion {{ min-height: 20px; border-radius: {ESPACIO_1}px; padding: 0 6px; }}
QTextEdit, QPlainTextEdit, QListWidget, QTreeWidget {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: {RADIO}px;
    selection-background-color: {ACCENT_FAINT}; selection-color: {INK};
}}
QGroupBox {{
    border: 1px solid {BORDER}; border-radius: {RADIO}px; background: {CARD};
    margin-top: 10px; padding: {ESPACIO_3}px {ESPACIO_2}px {ESPACIO_2}px {ESPACIO_2}px;
    font-weight: {FUERTE};
}}
QGroupBox::title {{
    subcontrol-origin: margin; subcontrol-position: top left;
    left: {ESPACIO_2}px; padding: 0 {ESPACIO_1}px; color: {CHROME};
}}
QGroupBox QLabel, QGroupBox QRadioButton, QGroupBox QCheckBox {{ font-weight: {NORMAL}; }}

/* ---- Tablas ---- */
QTableWidget {{
    background: {CARD}; alternate-background-color: {SOFT};
    border: none; border-radius: {ESPACIO_1}px; gridline-color: {BORDER};
    selection-background-color: {ACCENT_FAINT}; selection-color: {INK};
    font-family: {FUENTE_UI}; font-size: 12px;
}}
QDialog QTableWidget {{ border: 1px solid {BORDER}; }}
QHeaderView {{ background: {HEAD}; border: none; }}
QHeaderView::section {{
    background: {HEAD}; color: {DIM}; border: none;
    border-bottom: 1px solid {BORDER};
    padding: {ESPACIO_2}px {ESPACIO_1}px; font-weight: {FUERTE}; font-size: 12px;
}}
QTableCornerButton::section {{ background: {HEAD}; border: none; }}
QTableWidget QComboBox {{
    border: none; border-radius: {ESPACIO_1}px; padding: 0 2px 0 5px;
    min-height: 0; background: transparent;
}}
QTableWidget QLineEdit {{ min-height: 0; border-radius: 0; padding: 0 3px; }}

/* ---- Divisores (el asa la pinta ventana_comun._Asa) ---- */
QSplitter::handle {{ background: transparent; }}

/* ---- Avisos ---- */
QFrame#alerta {{ background: {WARNING_FAINT}; border: 1px solid #EBCB94; border-radius: {RADIO}px; }}
QLabel#alertaTitulo {{ color: {WARNING}; font-weight: {FUERTE}; }}
QLabel#alertaTexto {{ color: {INK}; }}
QFrame#bandaAvisos {{
    background: {ACCENT_FAINT}; border: 1px solid #A9C4DE; border-radius: {RADIO}px;
}}
QFrame#bandaAvisos QLabel {{ color: {INK}; background: transparent; border: none; }}
QFrame#bandaAvisos[tipo="exito"] {{ background: {SUCCESS_FAINT}; border-color: #A9D3BD; }}
QFrame#bandaAvisos[tipo="aviso"] {{ background: {WARNING_FAINT}; border-color: #EBCB94; }}
QFrame#bandaAvisos[tipo="error"] {{ background: {DANGER_FAINT}; border-color: #E5A9A9; }}
QPushButton#bandaDeshacer {{ min-height: 24px; padding: 0 10px; font-weight: {FUERTE}; }}
QPushButton#bandaCerrar {{
    min-height: 24px; padding: 0; border: none; background: transparent; color: {MUTED};
}}
QPushButton#bandaCerrar:hover {{ color: {INK}; background: rgba(0, 0, 0, 18); }}
QFrame#fichaDiscrepancia {{
    background: {WARNING_FAINT}; border: 1px solid #EBCB94; border-radius: {RADIO}px;
}}
QFrame#fichaDiscrepancia QLabel {{ border: none; background: transparent; }}

/* ---- Pie: estado a la izquierda, contadores a la derecha ---- */
QFrame#barraEstado {{ background: {CARD}; border: none; border-top: 1px solid {BORDER}; }}
QLabel#contadores {{ font-size: 12px; }}
QStatusBar {{ background: {CARD}; color: {MUTED}; border-top: 1px solid {BORDER}; }}

QScrollArea#panelFicha, QWidget#panelFichaContenido {{ background: {CARD}; }}
QLabel#lecturaResumen {{ padding: 2px 2px {ESPACIO_1}px 2px; }}
QLabel#visor {{ background: {PAGE}; color: {MUTED}; border: none; font-size: 13px; }}
QScrollArea#visorScroll {{ background: {PAGE}; border: none; border-radius: {RADIO}px; }}

QProgressBar {{
    background: #E8EDF4; border: none; border-radius: 2px;
    min-height: 8px; max-height: 8px; text-align: center; color: transparent;
}}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}
QProgressBar#barraProgresoLote::chunk {{ background: {SUCCESS}; }}
QLabel#faltanLote {{ color: {WARNING}; font-weight: {FUERTE}; }}
QLabel#faltanLote[todas="true"] {{ color: {SUCCESS}; }}
QFrame#progresoLote {{ border: none; border-bottom: 1px solid {BORDER}; }}
QToolTip {{
    background: {CARD}; color: {INK}; border: 1px solid {BORDER};
    border-left: 3px solid {ACCENT}; padding: {ESPACIO_2}px 10px;
}}

QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #B4BCC6; border-radius: 3px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: #858B94; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #B4BCC6; border-radius: 3px; min-width: 36px; }}
QScrollBar::handle:horizontal:hover {{ background: #858B94; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QFrame#ficha {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: {RADIO}px; }}
QLabel#fichaTitulo {{
    color: white; font-weight: {FUERTE}; padding: 9px 14px;
    border-top-left-radius: {RADIO}px; border-top-right-radius: {RADIO}px;
}}
QLabel#fichaLinea {{ color: {INK}; }}
QLabel#fichaPie {{ color: {MUTED}; font-size: 11px; }}
"""


def aplicar_tema(app):
    app.setStyle("Fusion")
    familias = set(QFontDatabase.families())
    familia = ("Segoe UI Variable" if "Segoe UI Variable" in familias
               else "Segoe UI")
    app.setFont(QFont(familia, 10))
    paleta = app.palette()
    rol = QPalette.ColorRole
    paleta.setColor(rol.Window, QColor(PAGE))
    paleta.setColor(rol.WindowText, QColor(INK))
    paleta.setColor(rol.Base, QColor(CARD))
    paleta.setColor(rol.AlternateBase, QColor(SOFT))
    paleta.setColor(rol.Text, QColor(INK))
    paleta.setColor(rol.Button, QColor(CARD))
    paleta.setColor(rol.ButtonText, QColor(INK))
    paleta.setColor(rol.Highlight, QColor(ACCENT))
    paleta.setColor(rol.HighlightedText, QColor("#FFFFFF"))
    paleta.setColor(rol.PlaceholderText, QColor(MUTED))
    app.setPalette(paleta)
    app.setStyleSheet(QSS)
