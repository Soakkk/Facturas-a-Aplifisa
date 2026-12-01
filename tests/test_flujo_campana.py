"""Campaña de enero: muchos clientes seguidos y tacos grandes.

Una prueba por cada ayuda al flujo (cuenta del proveedor en bloque, filtro
por motivo, taco declarado al revés, «Siguiente cliente», nombre del Excel,
panel de campaña y menús). Se mira lo que ve el asesor. Datos de prueba: ni
nombres ni NIF reales.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from facturas_excel import clientes
from facturas_excel.app import C_CUENTA, C_GXX, VentanaPrincipal
from facturas_excel.modelo import Factura

_app = QApplication.instance() or QApplication([])

CLIENTE = "12345678Z"
SOCIEDAD = "A12345674"
PROVEEDOR = "B12345674"


def _factura(numero, base=100.0, **extra):
    datos = dict(num_factura=numero, fecha="03/11/2026",
                 nombre="PROVEEDOR PRUEBA SL", nif=PROVEEDOR, concepto="622",
                 subclave="G13", base_iva=base, pct_iva=21.0,
                 cuota_iva=round(base * .21, 2),
                 total_impreso=round(base * 1.21, 2), confianza_ia="alta",
                 verificacion="doble")
    datos.update(extra)
    return Factura(**datos)


def _ventana(facturas, cliente=CLIENTE, nombre="CLIENTE PRUEBA", tipo="gasto",
             declarado=""):
    # Ya se le preguntó el régimen de IRPF: exportar no vuelve a preguntarlo.
    clientes.guardar_regimen_irpf(cliente, clientes.OTRO)
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    v._cliente_nif, v._cliente_nombre = cliente, nombre
    v._bloques = [{"nombre": "b1", "cliente": nombre, "nif": cliente,
                   "tipo_declarado": declarado}]
    for f in facturas:
        v._anadir_fila(b"", f, tipo, f.concepto, f.subclave, "", "b1")
    v._revalidar_todo()
    return v


def _cuentas(v):
    return [(v.tabla.item(r, C_CUENTA).text(), v.tabla.item(r, C_GXX).text())
            for r in range(v.tabla.rowCount())]


# =====================================================================
# 1. La cuenta puesta a mano se ofrece para el resto del proveedor
# =====================================================================
def _con_cuenta_cambiada():
    v = _ventana([
        _factura("F-1"), _factura("F-2"), _factura("F-3"),
        _factura("F-4", nombre="OTRO PROVEEDOR SA", nif=SOCIEDAD),
    ])
    v.tabla.item(0, C_CUENTA).setText("628")
    v.tabla.item(0, C_GXX).setText("G16")
    return v


def test_al_cambiar_la_cuenta_se_ofrece_para_las_otras_del_proveedor():
    v = _con_cuenta_cambiada()
    # No se hace solo: las demás siguen como estaban hasta que se pulsa.
    assert _cuentas(v)[1:] == [("622", "G13")] * 3
    assert not v.banda.isHidden()
    assert "2 línea(s) más" in v.banda.lbl.text()
    assert "628 (G16)" in v.banda.lbl.text()
    assert v.banda.btn_deshacer.text() == "Poner"

    v.banda.btn_deshacer.click()

    # Solo las de ese NIF; la del otro proveedor no se toca.
    assert _cuentas(v) == [("628", "G16")] * 3 + [("622", "G13")]
    assert [f.factura.concepto for f in v.filas] == ["628", "628", "628", "622"]
    assert "puesta en 2 línea(s)" in v.banda.lbl.text()
    assert v.banda.btn_deshacer.text() == "Deshacer"

    v.banda.btn_deshacer.click()
    assert _cuentas(v) == [("628", "G16")] + [("622", "G13")] * 3
    assert [f.factura.subclave for f in v.filas] == ["G16", "G13", "G13", "G13"]


def test_sin_mas_facturas_del_proveedor_no_se_ofrece_nada():
    v = _ventana([_factura("F-1"),
                  _factura("F-2", nombre="OTRO PROVEEDOR SA", nif=SOCIEDAD)])
    v.tabla.item(0, C_CUENTA).setText("628")
    v.tabla.item(0, C_GXX).setText("G16")
    assert v.banda.isHidden() or "Poner" != v.banda.btn_deshacer.text()


# =====================================================================
# 2. Filtro por motivo: los avisos iguales, juntos y con su recuento
# =====================================================================
def test_el_motivo_no_depende_de_los_importes_ni_de_los_nombres():
    from facturas_excel import motivos
    uno = motivos.titulos("El total no cuadra: factura pone 45,20, "
                          "base+cuota+suplidos−retención = 42,59")
    otro = motivos.titulos("El total no cuadra: factura pone 9,00, "
                           "base+cuota+suplidos−retención = 8,00")
    assert uno == otro == ("El total no cuadra",)
    # Un aviso guardado puede traer varios seguidos.
    assert motivos.titulos(
        "Rol emisor/destinatario dudoso: revisa si es gasto o venta. "
        "Cuenta 629 puesta por descarte: no se ha podido determinar el "
        "concepto. Elija la cuenta correcta.") == (
            "Gasto o ingreso dudoso", "Cuenta propuesta por el programa")
    # Y uno que no está en la lista se junta por su principio, sin cifras.
    assert (motivos.titulos("Aviso raro del proveedor «UNO SL»: 12,50 de más")
            == motivos.titulos("Aviso raro del proveedor «DOS SA»: 3,10 de más"))


def _con_motivos():
    v = _ventana([
        _factura("T-1", sin_nif_destinatario=True),
        _factura("T-2", sin_nif_destinatario=True, total_impreso=500.0),
        _factura("T-3", sin_nif_destinatario=True),
        _factura("F-4", total_impreso=999.0),
        _factura("F-5"),
    ])
    return v


def _opciones_motivo(v):
    combo = v.combo_filtro_motivo
    return [combo.itemText(i) for i in range(combo.count())]


def test_el_filtro_por_motivo_lista_los_avisos_con_su_recuento():
    v = _con_motivos()
    assert _opciones_motivo(v) == [
        "Todos los motivos", "3 · Sin NIF del cliente (art. 97)",
        "2 · El total no cuadra"]


def test_el_filtro_por_motivo_deja_ver_y_confirmar_solo_esas():
    v = _con_motivos()
    v.combo_filtro_motivo.setCurrentIndex(1)
    assert [v.tabla.isRowHidden(r) for r in range(5)] == [
        False, False, False, True, True]
    assert v._hay_filtro_activo()
    v.tabla.selectAll()                       # Ctrl+A
    v._marcar_revisada()
    # Las tres del motivo quedan revisadas; la del total que no cuadra, no.
    assert [f.factura.revision_confirmada for f in v.filas] == [
        True, True, True, False, False]
    # El filtro sigue puesto, con lo que queda: nada.
    assert v.combo_filtro_motivo.currentData() == "Sin NIF del cliente (art. 97)"
    assert v.combo_filtro_motivo.currentText().startswith("0 · ")
    assert all(v.tabla.isRowHidden(r) for r in range(5))
    v._limpiar_filtros()
    assert not any(v.tabla.isRowHidden(r) for r in range(5))
    assert _opciones_motivo(v) == ["Todos los motivos", "1 · El total no cuadra"]
