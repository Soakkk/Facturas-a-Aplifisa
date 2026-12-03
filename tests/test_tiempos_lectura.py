"""Cuánto tarda cada lectura y en qué: lecturas.log, la barra de estado y
Ayuda → Diagnóstico. Y que un 503 no espere después del último intento."""
import os
import threading
from types import SimpleNamespace

import fitz
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from facturas_excel import extraccion, hilos, tiempos
from facturas_excel.extraccion import DatosFactura

_app = QApplication.instance() or QApplication([])


def _resumen(**cambios):
    datos = {"fichero": "taco.pdf", "hojas": 25, "modelo": "gemini-3.8-flash",
             "preparar": 3.2, "gemini_min": 1.2, "gemini_media": 1.8,
             "gemini_max": 4.0, "leidas": 25, "sin_leer": 0,
             "reintentos": {c: 0 for c in tiempos.CLASES_REINTENTO}, "total": 48.0}
    datos.update(cambios)
    return datos


def test_el_cronometro_resume_minimo_media_y_maximo():
    crono = tiempos.Cronometro(os.path.join("carpeta", "taco de diciembre.pdf"))
    for segundos in (0.5, 0.7):
        crono.preparada(segundos)
    for segundos in (1.0, 2.0, 6.0):
        crono.leida(segundos, "gemini-3.8-flash")
    r = crono.resumen(3, {"429": 2, "json": 1})
    assert r["fichero"] == "taco de diciembre.pdf"        # sin la carpeta
    assert (r["gemini_min"], r["gemini_media"], r["gemini_max"]) == (1.0, 3.0, 6.0)
    assert r["preparar"] == 1.2 and r["hojas"] == 3
    assert r["modelo"] == "gemini-3.8-flash"
    assert r["reintentos"] == {"429": 2, "503": 0, "timeout": 0, "json": 1}


def test_la_barra_dice_hojas_segundos_y_lo_de_gemini():
    assert tiempos.texto_estado([_resumen()]) == \
        "25 hojas en 48 s (Gemini 1,8 s/hoja)."
    assert tiempos.texto_estado([]) == ""
    # Dos bloques de la misma cola: se suman.
    dos = tiempos.texto_estado([_resumen(), _resumen(hojas=5, leidas=5, total=12.0,
                                                     gemini_media=3.0)])
    assert dos == "30 hojas en 60 s (Gemini 2,0 s/hoja)."


def test_si_gemini_va_lento_o_hay_reintentos_se_dice_en_llano():
    lento = tiempos.texto_estado([_resumen(hojas=3, leidas=3, gemini_media=62.0,
                                           total=95.0)])
    assert "Gemini está contestando despacio" in lento and "no es el programa" in lento
    assert "62 s por hoja" in lento
    con_reintentos = tiempos.texto_estado([_resumen(
        reintentos={"429": 0, "503": 1, "timeout": 1, "json": 0})])
    assert "2 peticiones repetidas" in con_reintentos
    assert "no es el programa" in con_reintentos


def test_lecturas_log_se_escribe_sin_datos_de_facturas_y_se_rota(monkeypatch):
    tiempos.apuntar(_resumen(reintentos={"429": 1, "503": 0, "timeout": 2, "json": 0}))
    with open(tiempos.ruta(), encoding="utf-8") as fh:
        texto = fh.read()
    assert os.path.basename(tiempos.ruta()) == "lecturas.log"
    assert ("taco.pdf · 25 hojas · modelo gemini-3.8-flash · imagen 3,2 s · "
            "Gemini por hoja mín 1,2 s / media 1,8 s / máx 4,0 s · "
            "reintentos 429×1 503×0 timeout×2 json×0 · total 48 s") in texto
    assert tiempos.ultimas(5) == texto.strip()
    # Pequeño y rotado.
    monkeypatch.setattr(tiempos, "TAMANO_MAXIMO", 10)
    tiempos.apuntar(_resumen(fichero="otro.pdf"))
    assert os.path.isfile(tiempos.ruta() + ".1")
    assert "otro.pdf" in tiempos.ultimas() and "taco.pdf" not in tiempos.ultimas()


def test_apuntar_nunca_lanza(monkeypatch):
    monkeypatch.setattr(tiempos, "ruta", lambda: os.path.join("no", "existe", "x.log"))
    tiempos.apuntar(_resumen())
    assert tiempos.ultimas() == ""


# ------------------------------------------------- el Worker mide el bloque
def _taco(ruta, paginas):
    documento = fitz.open()
    for numero in range(1, paginas + 1):
        documento.new_page(width=300, height=420).insert_text(
            (30, 60), f"FACTURA DE PRUEBA {numero}", fontsize=9)
    documento.save(str(ruta))
    documento.close()
    return str(ruta)


def test_el_worker_apunta_los_tiempos_del_bloque(tmp_path, monkeypatch):
    class ExtractorFalso:
        def __init__(self, api_key):
            self.cancelado = threading.Event()
            self.reintentos = {"503": 2}

        def extraer(self, img, origen, pagina):
            if pagina == 2:
                raise RuntimeError("503 UNAVAILABLE")
            return DatosFactura(crudo={"lineas_iva": [{}], "receptor_nif": "12345678Z"},
                                pagina=pagina, modelo="gemini-falso",
                                consumos=[("gemini-falso", 1, 1)])

    monkeypatch.setattr(hilos, "Extractor", ExtractorFalso)
    monkeypatch.setattr(hilos, "hilos_lectura", lambda: 1)
    monkeypatch.setattr(hilos.costes, "registrar", lambda *a, **k: 0.0)
    w = hilos.Worker([_taco(tmp_path / "taco.pdf", 3)], "clave")
    entregado = []
    w.terminado.connect(lambda *a: entregado.append(a),
                        Qt.ConnectionType.DirectConnection)
    w.run()
    assert entregado
    r = w.tiempos
    assert (r["fichero"], r["hojas"], r["leidas"], r["sin_leer"]) == (
        "taco.pdf", 3, 3, 1)             # la que falló también esperó a Gemini
    assert r["modelo"] == "gemini-falso" and r["reintentos"]["503"] == 2
    assert "taco.pdf · 3 hojas (1 sin leer)" in tiempos.ultimas()


def test_la_ventana_dice_los_tiempos_al_acabar_la_cola():
    from facturas_excel.app import VentanaPrincipal
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    assert v._texto_tiempos_cola() == ""
    v._guardar_tiempos(SimpleNamespace(tiempos=_resumen()))
    v._guardar_tiempos(SimpleNamespace(tiempos=None))      # un bloque cancelado
    assert v._texto_tiempos_cola() == " 25 hojas en 48 s (Gemini 1,8 s/hoja)."
    assert v._texto_tiempos_cola() == ""                   # se dice una vez


def test_el_diagnostico_ensena_las_ultimas_lecturas():
    from facturas_excel.dialogo_pendientes import DialogoPendientes
    tiempos.apuntar(_resumen())
    d = DialogoPendientes("9.9.9")
    assert "taco.pdf · 25 hojas" in d.visor_tiempos.toPlainText()
    assert d.visor_tiempos.isReadOnly()


# ---------------------------------------------- reintentos del extractor
def _extractor(monkeypatch, generar):
    monkeypatch.setattr(extraccion.genai, "Client", lambda **kw: None)
    extractor = extraccion.Extractor("clave-de-prueba", modelos=["gemini-uno"])
    extractor.client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generar))
    return extractor


def test_un_503_no_espera_despues_del_ultimo_intento(monkeypatch):
    esperas = []
    monkeypatch.setattr(extraccion.time, "sleep", esperas.append)

    def caido(**kw):
        raise RuntimeError("503 UNAVAILABLE")
    extractor = _extractor(monkeypatch, caido)
    with pytest.raises(RuntimeError):
        extractor._llamar("gemini-uno", b"imagen")
    assert esperas == [2, 4]                 # antes, además, 6 s para nada
    assert extractor.reintentos == {"503": 2}       # las que se repitieron


def test_se_cuentan_los_reintentos_por_tiempo_y_por_json(monkeypatch):
    def cuelga(**kw):
        raise TimeoutError("read timed out")
    extractor = _extractor(monkeypatch, cuelga)
    with pytest.raises(extraccion.TiempoAgotado):
        extractor._llamar("gemini-uno", b"imagen")
    assert extractor.reintentos == {"timeout": 1}

    respuestas = iter(["esto no es json", '{"num_factura": "F-1"}'])
    extractor = _extractor(monkeypatch, lambda **kw: SimpleNamespace(
        text=next(respuestas), model_version="gemini-uno", usage_metadata=None,
        candidates=[]))
    datos, _modelo, _consumos = extractor._leer_con("gemini-uno", b"imagen", 1)
    assert datos == {"num_factura": "F-1"} and extractor.reintentos == {"json": 1}


def test_se_cuentan_las_esperas_que_pide_google(monkeypatch):
    monkeypatch.setattr(extraccion, "_segundos_de_espera", lambda e, vez: 0)
    veces = []

    def saturado(**kw):
        veces.append(1)
        if len(veces) < 3:
            raise RuntimeError("429 RESOURCE_EXHAUSTED: too many requests")
        return SimpleNamespace(text="{}")
    extractor = _extractor(monkeypatch, saturado)
    extractor._llamar("gemini-uno", b"imagen")
    assert extractor.reintentos == {"429": 2}
