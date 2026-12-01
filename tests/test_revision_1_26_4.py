"""Revisión de la 1.26.4: una prueba por cada fallo de la tabla arreglado.

Se mira lo que ve el asesor (qué filas se tocan, en qué orden sale el Excel,
qué dice el contador), no cómo lo hace el código. Datos de prueba: ni nombres
ni NIF reales.
"""

import os
import pickle

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QTableWidgetItem

import facturas_excel.app as modulo_app
from facturas_excel import clientes, historial, registro_facturas, ventana_aplifisa
from facturas_excel.app import (
    C_BASE, C_ESTADO, C_NUM, C_PCT_IRPF, ICONO_ESTADO, VentanaPrincipal,
)
from facturas_excel.banda_avisos import EXITO, fuera_del_lote
from facturas_excel.dialogo_cliente import DialogoCliente
from facturas_excel.dialogo_recargo import DialogoRecargo
from facturas_excel.dialogo_registro_facturas import DialogoRegistroFacturas
from facturas_excel.modelo import Factura
from facturas_excel.procesar import preparar_lote
from facturas_excel.validacion import REVISAR

_app = QApplication.instance() or QApplication([])

CLIENTE = "12345678Z"
SOCIEDAD = "A12345674"
PROVEEDOR = "B12345674"


def _factura(numero, base=100.0, **extra):
    datos = dict(num_factura=numero, fecha="03/09/2026",
                 nombre="PROVEEDOR PRUEBA SL", nif=PROVEEDOR, concepto="622",
                 subclave="G13", base_iva=base, pct_iva=21.0,
                 cuota_iva=round(base * .21, 2),
                 total_impreso=round(base * 1.21, 2), confianza_ia="alta",
                 verificacion="doble")
    datos.update(extra)
    return Factura(**datos)


def _ventana(facturas, cliente=CLIENTE, nombre="CLIENTE PRUEBA", tipo="gasto"):
    # Ya se le preguntó el régimen de IRPF: exportar no vuelve a preguntarlo.
    clientes.guardar_regimen_irpf(cliente, clientes.OTRO)
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    v._cliente_nif, v._cliente_nombre = cliente, nombre
    v._bloques = [{"nombre": "b1", "cliente": nombre, "nif": cliente}]
    for f in facturas:
        v._anadir_fila(b"", f, tipo, f.concepto, f.subclave, "", "b1")
    v._revalidar_todo()
    return v


def _preparar_exportacion(monkeypatch, tmp_path, escritos):
    """Exportar de verdad salvo el Excel: se apunta lo que saldría, en orden."""
    class Orden:
        def __init__(self, parent, **_k):
            pass

        def exec(self):
            return QDialog.Accepted

        def recordar(self):
            pass

        def orden(self):
            return ventana_aplifisa.ORDEN_PDF

    monkeypatch.setattr(ventana_aplifisa, "DialogoOrden", Orden)
    monkeypatch.setattr(modulo_app.archivo, "ruta_excel_consolidado",
                        lambda cliente, ejercicio, tipo: str(tmp_path / f"{tipo}.xlsx"))
    monkeypatch.setattr(modulo_app.archivo, "eliminar_excel_temporales",
                        lambda cliente, tipo: [])
    monkeypatch.setattr(ventana_aplifisa, "leer_config", lambda ruta: object())
    monkeypatch.setattr(ventana_aplifisa, "exportar_excel",
                        lambda facturas, config, ruta, **_k: escritos.append(
                            [f.num_factura for f in facturas]))
    monkeypatch.setattr(ventana_aplifisa, "verificar_excel", lambda *a, **_k: [])
    monkeypatch.setattr(ventana_aplifisa, "totales_del_excel",
                        lambda *a: {"base_iva": 0, "cuota_iva": 0})
    monkeypatch.setattr(modulo_app.QMessageBox, "information", lambda *a: None)


def _numeros(v):
    return [v.tabla.item(r, C_NUM).text() for r in range(v.tabla.rowCount())]


# =====================================================================
# 1. Limpiar los colores de una celda no pasa None a Qt
# =====================================================================
def test_repintar_una_fila_no_llama_a_setdata_con_none(monkeypatch):
    # PySide6 6.12 le resta una referencia a None en cada llamada: tras unos
    # miles, «Fatal Python error: none_dealloc» y el programa se cerraba.
    v = _ventana([_factura("F-1", total_impreso=999.0)])   # no cuadra: en color
    assert v.tabla.item(0, C_ESTADO).text() != ICONO_ESTADO["ok"]
    assert any(v.tabla.item(0, c).data(modulo_app.Qt.BackgroundRole) is not None
               for c in range(v.tabla.columnCount())
               if c != C_ESTADO and v.tabla.item(0, c) is not None)
    con_none = []
    original = QTableWidgetItem.setData

    def espia(self, rol, valor):
        if valor is None:
            con_none.append(rol)
        return original(self, rol, valor)
    monkeypatch.setattr(QTableWidgetItem, "setData", espia)
    v.filas[0].factura.total_impreso = 121.0              # corregido: sin color
    v._revalidar_todo()
    assert not con_none
    assert v.tabla.item(0, C_ESTADO).text() == ICONO_ESTADO["ok"]
    for columna in range(v.tabla.columnCount()):
        item = v.tabla.item(0, columna)
        if item is not None and columna != C_ESTADO:
            assert item.data(modulo_app.Qt.BackgroundRole) is None, columna


# =====================================================================
# 2a. Con filtro o búsqueda, la selección no alcanza a las filas ocultas
# =====================================================================
def _con_busqueda():
    v = _ventana([
        _factura("F-1", nombre="TALLERES DE PRUEBA SL"),
        _factura("F-2", nombre="SUMINISTROS DE PRUEBA SA", nif=SOCIEDAD),
        _factura("F-3", nombre="TALLERES DE PRUEBA SL"),
    ])
    v.txt_buscar.setText("talleres")
    _app.processEvents()
    assert [v.tabla.isRowHidden(r) for r in range(3)] == [False, True, False]
    v.tabla.selectAll()                       # Ctrl+A: también la oculta
    assert len(v.tabla.selectionModel().selectedRows()) == 3
    return v


def test_la_seleccion_no_incluye_las_filas_ocultas_por_la_busqueda():
    v = _con_busqueda()
    assert v._filas_seleccionadas() == [0, 2]


def test_eliminar_con_busqueda_no_borra_las_filas_ocultas():
    v = _con_busqueda()
    v._eliminar_seleccion()
    v.txt_buscar.clear()
    _app.processEvents()
    assert _numeros(v) == ["F-2"]


# =====================================================================
# 2b. «En el orden del PDF escaneado» no depende de cómo esté la tabla
# =====================================================================
def _datos(numero, base):
    return dict(emisor_nombre="PROVEEDOR PRUEBA SL", emisor_nif=PROVEEDOR,
                receptor_nombre="CLIENTE PRUEBA", receptor_nif=CLIENTE,
                num_factura=numero, fecha="03/09/2026",
                lineas_iva=[{"base": base, "tipo_iva": 21.0,
                             "cuota_iva": round(base * .21, 2)}],
                total=round(base * 1.21, 2), cuenta_gasto="622",
                subclave_gxx="G13", confianza="alta")


def test_el_excel_en_orden_del_pdf_sale_por_hoja_aunque_se_ordene_la_tabla(
        monkeypatch, tmp_path):
    escritos = []
    _preparar_exportacion(monkeypatch, tmp_path, escritos)
    monkeypatch.setattr(DialogoCliente, "exec", lambda self: 0)
    clientes.guardar_regimen_irpf(CLIENTE, clientes.OTRO)
    # Hoja 1 → C-1 (300 €), hoja 2 → A-2 (100 €), hoja 3 → B-3 (200 €).
    crudos = [(b"", "taco.pdf", pagina, _datos(numero, base))
              for pagina, (numero, base) in enumerate(
                  (("C-1", 300.0), ("A-2", 100.0), ("B-3", 200.0)), start=1)]
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    v._rutas_actuales = ["taco.pdf"]
    v._on_terminado(preparar_lote(crudos, "CLIENTE PRUEBA", CLIENTE),
                    "CLIENTE PRUEBA", CLIENTE, crudos)
    assert _numeros(v) == ["C-1", "A-2", "B-3"]
    v._ordenar_tabla_por(C_BASE)
    assert _numeros(v) == ["A-2", "B-3", "C-1"]
    # Lo leído por un solo modelo queda en ámbar: revisado, para exportar.
    v.tabla.selectAll()
    v._marcar_revisada()
    v._exportar_todo()
    assert escritos == [["C-1", "A-2", "B-3"]]


# =====================================================================
# 2c. Lo exportado desde este lote no queda en ámbar ni pendiente
# =====================================================================
def test_tras_exportar_el_lote_queda_exportado_y_no_pendiente(
        monkeypatch, tmp_path):
    escritos = []
    _preparar_exportacion(monkeypatch, tmp_path, escritos)
    v = _ventana([_factura("F-1"), _factura("F-2")])
    assert v.lbl_faltan.text() == "✓ Todas listas"
    v._exportar_todo()
    assert escritos == [["F-1", "F-2"]]
    for r in range(2):
        assert v.tabla.item(r, C_ESTADO).text() == ICONO_ESTADO["ok"]
        ayuda = v.tabla.item(r, C_ESTADO).toolTip()
        assert "YA EXPORTADA" not in ayuda
        assert "Exportada a Aplifisa desde este lote" in ayuda
        assert v.filas[r].ya_exportada           # el registro lo sabe
    assert v.lbl_faltan.text() == "✓ Exportadas"
    assert v.lbl_progreso.text() == "2 de 2 exportadas"

    # Volver a exportar sigue preguntando (y dice que salieron de este lote).
    textos = []

    def cancelar(caja):
        textos.append(caja.text())
    monkeypatch.setattr(QMessageBox, "exec", cancelar)
    escritos.clear()
    v._exportar_todo()
    assert not escritos
    assert len(textos) == 1 and "ya salieron hacia Aplifisa" in textos[0]
    assert "otro lote" not in textos[0]


def test_al_reabrir_la_sesion_lo_exportado_aqui_sigue_sin_aviso(
        monkeypatch, tmp_path):
    escritos = []
    _preparar_exportacion(monkeypatch, tmp_path, escritos)
    v = _ventana([_factura("F-1"), _factura("F-2")])
    v._exportar_todo()
    # La sesión guarda las facturas tal cual (pickle) y las devuelve al abrir.
    guardadas = pickle.loads(pickle.dumps([fila.factura for fila in v.filas]))
    otra = _ventana(guardadas)
    assert [otra.tabla.item(r, C_ESTADO).text() for r in range(2)] == \
        [ICONO_ESTADO["ok"]] * 2
    assert otra.lbl_progreso.text() == "2 de 2 exportadas"


def test_la_misma_factura_en_otro_lote_se_sigue_avisando(monkeypatch, tmp_path):
    escritos = []
    _preparar_exportacion(monkeypatch, tmp_path, escritos)
    _ventana([_factura("F-1")])._exportar_todo()
    otra = _ventana([_factura("F-1"), _factura("F-2")])   # leída otra vez
    assert otra.tabla.item(0, C_ESTADO).text() == ICONO_ESTADO[REVISAR]
    assert "YA EXPORTADA" in otra.tabla.item(0, C_ESTADO).toolTip()
    assert otra.lbl_faltan.text() == "Faltan 1"


def test_exportada_despues_desde_otro_lote_vuelve_a_avisarse(
        monkeypatch, tmp_path):
    escritos = []
    _preparar_exportacion(monkeypatch, tmp_path, escritos)
    v = _ventana([_factura("F-1")])
    v._exportar_todo()
    assert historial.de_este_lote(v.filas[0].factura, v.filas[0].ya_exportada)
    # Otro lote la exporta más tarde: la de este ya no es la apuntada.
    from datetime import datetime, timedelta
    historial.registrar(CLIENTE, {"gasto": [_factura("F-1")]},
                        {"gasto": "GASTOS_2.xlsx"}, "CLIENTE PRUEBA",
                        cuando=datetime.now() + timedelta(minutes=5))
    v._revalidar_todo()
    assert "YA EXPORTADA" in v.tabla.item(0, C_ESTADO).toolTip()


# =====================================================================
# 2d. Una sociedad «transportista» no tiene retención de IRPF que avisar
# =====================================================================
def _ventas_de(cliente, nombre):
    v = _ventana([_factura("V-1", concepto="705", subclave="I01",
                           nombre="CLIENTE DE LA FACTURA SL")],
                 cliente=cliente, nombre=nombre, tipo="venta")
    return " ".join(str(m) for m in v.filas[0].mensajes), v


def test_ventas_de_una_sociedad_de_transportes_sin_aviso_de_irpf():
    mensajes, v = _ventas_de(SOCIEDAD, "TRANSPORTES DE PRUEBA SA")
    assert "TRANSPORTISTA" not in mensajes
    assert "SIN IRPF" not in v.tabla.item(0, C_PCT_IRPF).toolTip()


def test_ventas_de_un_transportista_persona_fisica_siguen_con_su_aviso():
    mensajes, _v = _ventas_de(CLIENTE, "TRANSPORTES PERSONA DE PRUEBA")
    assert "INGRESO DE TRANSPORTISTA SIN IRPF" in mensajes


# =====================================================================
# 2e. «Vaciar todo» se lleva el aviso fijo del lote anterior
# =====================================================================
def _vaciar(v, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.Yes))
    v._vaciar_todo()
    assert v.tabla.rowCount() == 0


def test_vaciar_todo_quita_el_aviso_de_la_exportacion_anterior(
        monkeypatch, tmp_path):
    escritos = []
    _preparar_exportacion(monkeypatch, tmp_path, escritos)
    v = _ventana([_factura("F-1")])
    v._exportar_todo()
    v._esperar_archivo()
    assert not v.banda.isHidden() and v.banda.fijo()
    assert "Exportación terminada" in v.banda.lbl.text()
    _vaciar(v, monkeypatch)
    assert v.banda.isHidden()


def test_vaciar_todo_deja_los_avisos_que_no_son_del_lote(monkeypatch):
    v = _ventana([_factura("F-1")])
    # Uno fijo que no habla del lote (la copia de seguridad, el gasto…).
    v._avisar("No se pudo hacer la copia de seguridad de hoy.", EXITO, segundos=0)
    _vaciar(v, monkeypatch)
    assert not v.banda.isHidden()

    # Y el que deshace algo de fuera del lote (una recogida de PDF).
    v = _ventana([_factura("F-1")])
    v._avisar("Recogidos 3 PDF.", EXITO, segundos=0,
              deshacer=fuera_del_lote(lambda: None))
    _vaciar(v, monkeypatch)
    assert not v.banda.isHidden()


# =====================================================================
# 2f. El «Registro» dice cuándo no enseña todo
# =====================================================================
def test_el_registro_avisa_cuando_corta_la_lista(monkeypatch):
    historial.registrar(CLIENTE, {"gasto": [_factura(f"F-{n}") for n in range(1, 6)]},
                        {"gasto": "GASTOS.xlsx"}, "CLIENTE PRUEBA")
    dialogo = DialogoRegistroFacturas()
    assert dialogo.tabla.rowCount() == 5
    assert "Se muestran" not in dialogo.resumen.text()

    monkeypatch.setattr(registro_facturas, "LIMITE_CONSULTA", 3)
    dialogo.actualizar()
    assert dialogo.tabla.rowCount() == 3
    assert "Se muestran 3 de 5: acote la búsqueda" in dialogo.resumen.text()
    # Justo en el tope, sin más detrás: no hay nada que avisar.
    monkeypatch.setattr(registro_facturas, "LIMITE_CONSULTA", 5)
    dialogo.actualizar()
    assert "Se muestran" not in dialogo.resumen.text()
    # Lo que se cuenta es lo que casa con la búsqueda.
    assert registro_facturas.contar("F-2") == 1
    assert registro_facturas.contar("", 2025) == 0


# =====================================================================
# 2g. Cancelar la pregunta del recargo no decide nada para siempre
# =====================================================================
def _datos_con_recargo(numero):
    datos = _datos(numero, 100.0)
    datos.update(base_requiv=100.0, pct_requiv=5.2, cuota_requiv=5.2,
                 total=126.2, cuenta_gasto="600", subclave_gxx="G01")
    return datos


def test_cancelar_la_pregunta_del_recargo_no_guarda_el_regimen(monkeypatch):
    preguntas = []

    def cancelar(self):
        preguntas.append(1)
        return 0
    monkeypatch.setattr(DialogoRecargo, "exec", cancelar)
    monkeypatch.setattr(DialogoCliente, "exec", lambda self: 0)

    def leer(v, numero):
        crudos = [(b"", f"{numero}.pdf", 1, _datos_con_recargo(numero))]
        v._rutas_actuales = [f"{numero}.pdf"]
        v._on_terminado(preparar_lote(crudos, "TIENDA DE PRUEBA", CLIENTE),
                        "TIENDA DE PRUEBA", CLIENTE, crudos)

    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    leer(v, "R-1")
    assert preguntas == [1]
    assert clientes.regimen_recargo(CLIENTE) == ""        # nada guardado
    assert v.combo_recargo.currentData() == clientes.DESGLOSE   # este lote
    assert not v._por_el_total()
    # Otro bloque del mismo lote no repite la pregunta recién cancelada…
    leer(v, "R-2")
    assert preguntas == [1]
    # …pero el lote siguiente sí: sigue sin saberse.
    _vaciar(v, monkeypatch)
    leer(v, "R-3")
    assert preguntas == [1, 1]
    assert clientes.regimen_recargo(CLIENTE) == ""


# =====================================================================
# 2h. Menús y arranque
# =====================================================================
def test_el_examen_de_precision_esta_una_sola_vez_en_los_menus():
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    textos = [accion.text() for menu in v.menuBar().actions()
              for accion in menu.menu().actions()]
    assert textos.count("Examen de precisión de la lectura…") == 1


def test_los_duplicados_son_un_diccionario_desde_el_arranque():
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    assert v._duplicados == {} and isinstance(v._duplicados, dict)
