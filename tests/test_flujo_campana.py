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
