"""Fechas y cambio de año (campaña de enero): la fecha de operación, los
huecos de numeración por año, «Recoger sueltos», el cuadre sin el 4T y el
taco de diciembre con facturas de enero."""
from datetime import date

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from facturas_excel import validacion
from facturas_excel.app import C_ESTADO, C_FECHA, ICONO_ESTADO, VentanaPrincipal
from facturas_excel.modelo import Factura
from facturas_excel.validacion import (
    OK, REVISAR, aviso_fecha_operacion, validar,
)
from facturas_excel.ventana_ficha import fecha_operacion_propuesta

_app = QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def hoy_enero_2027(monkeypatch):
    monkeypatch.setattr(validacion, "_hoy", lambda: date(2027, 1, 20))


def _factura(**cambios):
    datos = dict(num_factura="F-1", fecha="10/11/2026", nombre="PROVEEDOR PRUEBA",
                 nif="B12345674", concepto="629", subclave="G22", base_iva=100.0,
                 pct_iva=21.0, cuota_iva=21.0, total_impreso=121.0,
                 documento_id="d1", verificacion="doble")
    datos.update(cambios)
    return Factura(**datos)


def _ventana(*facturas, tipo="gasto"):
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    for f in facturas:
        v._anadir_fila(b"", f, tipo, f.concepto, f.subclave, "", "b1")
    v._revalidar_todo()
    v.tabla.selectRow(0)
    return v


def _textos(v):
    return " ".join(l.text() for l in v.ficha.findChildren(QLabel))


# ------------------------------------------------- 1. fecha de operación
@pytest.mark.parametrize("fecha, operacion, dice", [
    ("05/01/2027", "28/12/2026", "otro año"),
    ("05/01/2027", "28/12/2025", "otro año"),
    ("02/10/2026", "30/09/2026", "otro trimestre"),
    ("10/11/2026", "12/11/2026", "posterior"),
    ("10/11/2026", "31/31/2026", "No se entiende"),
])
def test_fecha_de_operacion_dudosa_queda_en_ambar_con_las_dos_fechas(
        fecha, operacion, dice):
    r = validar(_factura(fecha=fecha, fecha_operacion=operacion))
    assert r.estado == REVISAR
    aviso = next(m for m in r.mensajes if "fecha de operación" in m)
    assert dice in aviso and fecha in aviso and operacion in aviso
    assert "fecha_operacion" in aviso.campos and "fecha" in aviso.campos


@pytest.mark.parametrize("operacion", [None, "", "10/11/2026", "02/10/2026"])
def test_fecha_de_operacion_normal_no_avisa(operacion):
    assert aviso_fecha_operacion("10/11/2026", operacion) == ""
    assert validar(_factura(fecha_operacion=operacion)).estado == OK


def test_la_ficha_ensena_la_fecha_de_operacion_y_deja_corregirla():
    v = _ventana(_factura(fecha="05/01/2027", fecha_operacion="28/12/2025"))
    assert v.tabla.item(0, C_ESTADO).text() == ICONO_ESTADO[REVISAR]
    # Sin columna propia: el aviso señala la celda «Fecha».
    assert "fecha de operación" in v.tabla.item(0, C_FECHA).toolTip()
    texto = _textos(v)
    assert "Fecha oper." in texto and "28/12/2025" in texto
    assert texto.count("es de otro año") == 1          # no dos veces
    v.ficha.editor_fecha_operacion.setText("3-1-2027")
    v.ficha.btn_fecha_operacion.click()
    f = v.filas[0].factura
    assert f.fecha_operacion == "03/01/2027"
    assert f.revision_corregida
    assert not any("fecha de operación" in str(m) for m in v.filas[0].mensajes)
    assert v.ficha.editor_fecha_operacion.text() == "03/01/2027"


def test_la_fecha_de_operacion_se_vacia_en_todas_las_lineas_de_la_factura():
    v = _ventana(_factura(fecha_operacion="28/12/2025", total_impreso=131.0),
                 _factura(fecha_operacion="28/12/2025", base_iva=100.0,
                          pct_iva=10.0, cuota_iva=10.0, total_impreso=131.0))
    v.ficha.btn_vaciar_fecha_operacion.click()
    assert [x.factura.fecha_operacion for x in v.filas] == [None, None]
    assert "(no tiene)" in _textos(v)
    assert not v.ficha.btn_vaciar_fecha_operacion.isEnabled()


def test_una_fecha_de_operacion_que_no_se_entiende_no_se_guarda():
    v = _ventana(_factura(fecha_operacion="09/11/2026"))
    v.ficha.editor_fecha_operacion.setText("mañana")
    v.ficha.btn_fecha_operacion.click()
    assert v.filas[0].factura.fecha_operacion == "09/11/2026"


@pytest.mark.parametrize("fecha, operacion, propuesta", [
    ("05/01/2027", "28/12/2025", "28/12/2026"),   # año mal leído
    ("12/03/2026", "10/03/2025", "10/03/2026"),   # se corrigió el año de Fecha
    ("05/01/2027", "28/12/2026", ""),             # ya es la que toca
    ("12/03/2026", "10/03/2026", ""),
    ("12/03/2026", None, ""),
])
def test_propuesta_de_anio_para_la_fecha_de_operacion(fecha, operacion, propuesta):
    assert fecha_operacion_propuesta(fecha, operacion) == propuesta


def test_al_corregir_el_anio_de_la_fecha_se_propone_el_mismo_para_la_de_operacion():
    v = _ventana(_factura(fecha="12/11/2025", fecha_operacion="10/11/2025"))
    assert v.ficha.btn_proponer_fecha_operacion is None
    v.tabla.item(0, C_FECHA).setText("12/11/2026")
    v.tabla.selectRow(0)
    boton = v.ficha.btn_proponer_fecha_operacion
    assert boton is not None and "10/11/2026" in boton.text()
    boton.click()
    assert v.filas[0].factura.fecha_operacion == "10/11/2026"
    assert not any("fecha de operación" in str(m) for m in v.filas[0].mensajes)


# ------------------------------------------- 4. huecos de numeración por año
def _ventas(*pares):
    return [Factura(num_factura=n, fecha=f, nombre=f"COMPRADOR {i}",
                    nif="12345678Z") for i, (n, f) in enumerate(pares)]


def _huecos(facturas, **mas):
    return validacion.huecos_de_numeracion(
        facturas, ["venta"] * len(facturas), "CLIENTE PRUEBA", **mas)


def test_una_venta_de_enero_no_apaga_los_huecos_de_diciembre():
    facturas = _ventas(("2026/098", "20/12/2026"), ("2026/099", "22/12/2026"),
                       ("2026/101", "30/12/2026"), ("2027/001", "04/01/2027"))
    avisos = _huecos(facturas)
    assert len(avisos) == 1 and "2026/100" in avisos[0]


def test_numeracion_que_reinicia_en_enero_avisa_de_los_dos_anios():
    facturas = _ventas(("0098", "20/12/2026"), ("0099", "22/12/2026"),
                       ("0101", "30/12/2026"), ("0001", "04/01/2027"),
                       ("0002", "05/01/2027"), ("0004", "08/01/2027"))
    texto = " ".join(_huecos(facturas))
    assert "0100" in texto and "0003" in texto


def test_los_huecos_por_anio_no_repiten_ni_inventan():
    # La serie sigue de diciembre a enero: un solo aviso por hueco.
    facturas = _ventas(("95", "20/12/2026"), ("96", "22/12/2026"),
                       ("98", "30/12/2026"), ("99", "04/01/2027"),
                       ("100", "05/01/2027"), ("102", "08/01/2027"))
    avisos = _huecos(facturas)
    assert len(avisos) == 1 and "97" in avisos[0] and "101" in avisos[0]
    # La 97 está, fechada en enero: en diciembre no falta.
    facturas = _ventas(("95", "20/12/2026"), ("96", "22/12/2026"),
                       ("98", "30/12/2026"), ("97", "02/01/2027"))
    assert _huecos(facturas) == []
    # Sin cambio de año, como siempre.
    facturas = _ventas(("95", "20/12/2026"), ("96", "22/12/2026"),
                       ("98", "30/12/2026"))
    assert len(_huecos(facturas)) == 1


# ------------------------------------------------ 3. «Recoger sueltos»
class _Enero(date):
    @classmethod
    def today(cls):
        return cls(2027, 1, 20)


@pytest.fixture
def recoger_en_enero(monkeypatch):
    from facturas_excel import recoger
    monkeypatch.setattr(recoger, "date", _Enero)
    return recoger


def test_recoger_no_cuenta_las_fechas_posteriores_a_hoy(recoger_en_enero):
    recoger = recoger_en_enero
    # Factura de diciembre con dos vencimientos de este año, aún por llegar:
    # antes ganaba 2027 (dos fechas «de este año» contra una).
    texto = "Fecha: 28/12/2026  Vencimientos: 28/02/2027 y 28/03/2027"
    assert recoger._ejercicio_del_texto(texto) == 2026
    assert recoger._duda_de_dos_anos(texto) == ""
    assert recoger._ejercicio_del_texto("Fecha 31/02/2026") is None   # no existe


def test_recoger_deja_en_duda_el_documento_con_dos_anios(recoger_en_enero):
    recoger = recoger_en_enero
    conocidos = {"B12345674": "TALLERES PRUEBA SL"}
    texto = ("FACTURA F-1\nEmisor NIF: 12345678Z\nCliente: CIF B12345674\n"
             "Fecha: 04/01/2027\nSuministro del 01/12/2026 al 31/12/2026")
    c = recoger.Candidato(ruta="suelta.pdf")
    recoger.identificar_por_datos(
        c, recoger._nifs_del_texto(texto), recoger._ejercicio_del_texto(texto),
        conocidos, "NIF en el texto del PDF")
    assert c.listo and c.ejercicio == 2026          # lo de antes: sin avisar
    assert "2026 y de 2027" in recoger._duda_de_dos_anos(texto)


def test_recoger_un_pdf_con_dos_anios_no_queda_listo(recoger_en_enero, tmp_path,
                                                      monkeypatch):
    import fitz
    recoger = recoger_en_enero
    monkeypatch.setattr(recoger, "clientes_conocidos",
                        lambda _base: {"B12345674": "TALLERES PRUEBA SL"})
    lineas = ["FACTURA F-1", "Emisor NIF: 12345678Z", "Proveedor de ejemplo",
              "Cliente: CIF B12345674", "Fecha: 04/01/2027",
              "Suministro del 01/12/2026 al 31/12/2026", "TOTAL 121,00 EUR"]
    ruta = str(tmp_path / "suelta.pdf")
    with fitz.open() as doc:
        pagina = doc.new_page()
        for i, linea in enumerate(lineas):
            pagina.insert_text((72, 72 + 16 * i), linea, fontsize=11)
        doc.save(ruta)
    c = recoger.Candidato(ruta=ruta)
    recoger._analizar_pdf(c, {"B12345674": "TALLERES PRUEBA SL"})
    assert c.nif == "B12345674" and c.ejercicio
    assert not c.listo
    assert any("2026 y de 2027" in d for d in c.dudas)
