"""Que la espera a Gemini se vea mientras se lee.

Un PDF pequeño tardó minutos sin que la pantalla dijera nada: una hoja que
Gemini no contesta espera 90 s, se repite en silencio y luego va al modelo de
respaldo; y cuando Google pide ir más despacio (429) todo se para hasta un
minuto, igual de callado. Ahora la barra de estado lo cuenta en llano.
Todo con relojes y clientes de mentira: aquí no se espera a nadie.
"""

import os
import threading
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from facturas_excel import extraccion, hilos, tiempos

_app = QApplication.instance() or QApplication([])


class Reloj:
    def __init__(self):
        self.ahora = 1000.0

    def __call__(self):
        return self.ahora


def _extractor(monkeypatch, generar, modelos=("gemini-uno",)):
    monkeypatch.setattr(extraccion.genai, "Client", lambda **kw: None)
    monkeypatch.setattr(extraccion.time, "sleep", lambda s: None)
    extractor = extraccion.Extractor("clave-de-prueba", modelos=list(modelos),
                                     modo_doble=extraccion.DOBLE_NO)
    extractor.client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generar))
    reloj = Reloj()
    extractor.espera = tiempos.Espera(reloj)
    return extractor, reloj


def _respuesta(texto='{"num_factura": "F-1"}'):
    return SimpleNamespace(text=texto, model_version="", usage_metadata=None,
                           candidates=[])


# ------------------------------------------------------------ el estado
def test_una_hoja_normal_no_dice_nada_y_una_lenta_si():
    reloj = Reloj()
    espera = tiempos.Espera(reloj)
    assert espera.texto() == ""
    ficha = espera.empieza(7)
    reloj.ahora += 5
    assert espera.texto() == ""                # 5 s: lo normal
    reloj.ahora += 30
    assert espera.texto() == ("Esperando a Gemini: la hoja 7 lleva 35 s "
                              "(lo normal son 2-5 s)…")
    reloj.ahora += 10
    assert "lleva 45 s" in espera.texto()      # se va actualizando
    espera.acaba(ficha)
    assert espera.texto() == ""                # contestó: se calla


def test_con_varias_hojas_lentas_se_dice_la_que_mas_lleva():
    reloj = Reloj()
    espera = tiempos.Espera(reloj)
    espera.empieza(3)
    reloj.ahora += 10
    espera.empieza(4)
    espera.empieza(4)                          # doble lectura: la misma hoja
    reloj.ahora += 25
    espera.empieza(5)                          # ésta acaba de salir
    assert espera.texto() == ("Esperando a Gemini: la hoja 3 lleva 35 s "
                              "(lo normal son 2-5 s)… Y 1 hoja más esperando.")


def test_la_pausa_que_pide_google_se_dice_y_va_bajando():
    reloj = Reloj()
    espera = tiempos.Espera(reloj)
    espera.pausa(20)
    assert espera.texto() == "Google pide ir más despacio: pausa de 20 s…"
    reloj.ahora += 12
    assert espera.texto() == "Google pide ir más despacio: pausa de 8 s…"
    reloj.ahora += 9
    assert espera.texto() == ""


# ------------------------------------------- lo que apunta la lectura
def test_mientras_gemini_no_contesta_la_hoja_esta_apuntada(monkeypatch):
    visto = []

    def contesta(**kw):
        reloj.ahora += 35                      # como si tardara 35 s
        visto.append(extractor.espera.texto())
        return _respuesta()
    extractor, reloj = _extractor(monkeypatch, contesta)
    datos, _modelo, _consumos = extractor._leer_con("gemini-uno", b"imagen", 7)
    assert datos == {"num_factura": "F-1"}
    assert visto == ["Esperando a Gemini: la hoja 7 lleva 35 s "
                     "(lo normal son 2-5 s)…"]
    assert extractor.espera.texto() == ""      # al contestar deja de decirse


def test_el_segundo_intento_y_el_modelo_de_respaldo_se_dicen(monkeypatch):
    visto = []

    def cuelga(**kw):
        visto.append((kw["model"], extractor.espera.texto()))
        raise TimeoutError("read timed out")
    extractor, _reloj = _extractor(monkeypatch, cuelga,
                                   modelos=("gemini-uno", "gemini-dos"))
    with pytest.raises(extraccion.ErrorLectura):
        extractor.extraer(b"imagen", "taco.pdf", 7)
    assert visto == [
        ("gemini-uno", ""),
        ("gemini-uno", "Gemini no contestó a la hoja 7: segundo intento "
                       "(lleva 0 s)…"),
        ("gemini-dos", "El modelo principal no leyó la hoja 7: probando con "
                       "el modelo de respaldo (lleva 0 s)…"),
        ("gemini-dos", "Gemini no contestó a la hoja 7: segundo intento con "
                       "el modelo de respaldo (lleva 0 s)…"),
    ]
    assert extractor.espera.texto() == ""      # nada se queda apuntado


def test_el_429_apunta_la_pausa_y_el_503_la_repeticion(monkeypatch):
    monkeypatch.setattr(extraccion, "_segundos_de_espera", lambda e, vez: 20)
    visto = []
    fallos = iter([RuntimeError("429 RESOURCE_EXHAUSTED: too many requests"),
                   RuntimeError("503 UNAVAILABLE")])

    def generar(**kw):
        visto.append(extractor.espera.texto())
        fallo = next(fallos, None)
        if fallo:
            raise fallo
        return _respuesta()
    extractor, reloj = _extractor(monkeypatch, generar)
    # La pausa de verdad no se espera aquí: el reloj de mentira la da por pasada.
    monkeypatch.setattr(extractor, "_esperar_pausa",
                        lambda: setattr(reloj, "ahora", reloj.ahora + 30)
                        if extractor.espera.texto() else None)
    pausas = []
    pausa = extractor.espera.pausa
    monkeypatch.setattr(extractor.espera, "pausa",
                        lambda s: (pausa(s), pausas.append(extractor.espera.texto())))
    extractor._leer_con("gemini-uno", b"imagen", 7)
    assert pausas == ["Google pide ir más despacio: pausa de 20 s…"]
    assert visto == ["", "", "Gemini está saturado: se vuelve a pedir la hoja 7 "
                             "(lleva 0 s)…"]


def test_un_estado_roto_no_estropea_la_lectura(monkeypatch):
    class Rota:
        def __getattr__(self, nombre):
            raise RuntimeError("esto no puede tumbar la lectura")
    extractor, _reloj = _extractor(monkeypatch, lambda **kw: _respuesta())
    extractor.espera = Rota()
    extractor._de_este_hilo = None
    leido = extractor.extraer(b"imagen", "taco.pdf", 1)
    assert leido.crudo.get("num_factura") == "F-1"


def test_el_worker_da_su_estado_al_extractor(tmp_path, monkeypatch):
    import fitz
    documento = fitz.open()
    documento.new_page(width=300, height=420).insert_text(
        (30, 60), "FACTURA DE PRUEBA", fontsize=9)
    documento.save(str(tmp_path / "taco.pdf"))
    documento.close()
    creados = []

    class ExtractorFalso:
        def __init__(self, api_key):
            self.cancelado = threading.Event()
            self.reintentos = {}
            creados.append(self)

        def extraer(self, img, origen, pagina):
            return extraccion.DatosFactura(
                crudo={"lineas_iva": [{}], "receptor_nif": "12345678Z"},
                pagina=pagina, modelo="gemini-falso",
                consumos=[("gemini-falso", 1, 1)])

    monkeypatch.setattr(hilos, "Extractor", ExtractorFalso)
    monkeypatch.setattr(hilos.costes, "registrar", lambda *a, **k: 0.0)
    monkeypatch.setattr(hilos.tiempos, "apuntar", lambda resumen: None)
    w = hilos.Worker([str(tmp_path / "taco.pdf")], "clave")
    assert isinstance(w.espera, tiempos.Espera)
    w.run()
    assert creados and creados[0].espera is w.espera


# ------------------------------------------------------------ la ventana
def _ventana_leyendo():
    from facturas_excel.app import VentanaPrincipal
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    reloj = Reloj()
    v.worker = SimpleNamespace(espera=tiempos.Espera(reloj))
    v._elemento_cola_actual = {"rutas": [], "etiqueta": "taco.pdf"}
    v._cola_total = 1
    return v, reloj


def test_la_barra_dice_la_espera_y_la_quita_cuando_contesta():
    v, reloj = _ventana_leyendo()
    v._on_progreso(6, 10)
    assert v.lbl_estado.text() == "Cola 1/1 · páginas 6/10"
    ficha = v.worker.espera.empieza(7)
    reloj.ahora += 35
    v._decir_espera()                          # lo que hace el reloj cada segundo
    assert v.lbl_estado.text() == (
        "Cola 1/1 · páginas 6/10 · Esperando a Gemini: la hoja 7 lleva 35 s "
        "(lo normal son 2-5 s)…")
    reloj.ahora += 5
    v._decir_espera()
    assert v.lbl_estado.text().count("Esperando a Gemini") == 1   # no se apila
    assert "lleva 40 s" in v.lbl_estado.text()
    v._on_progreso(7, 10)                      # otra hoja acaba: sigue dicho
    assert v.lbl_estado.text().startswith("Cola 1/1 · páginas 7/10 · Esperando")
    v.worker.espera.acaba(ficha)
    v._decir_espera()
    assert v.lbl_estado.text() == "Cola 1/1 · páginas 7/10"


def test_la_barra_no_pisa_lo_que_se_diga_despues():
    v, reloj = _ventana_leyendo()
    v._on_progreso(1, 2)
    v.worker.espera.pausa(20)
    v._decir_espera()
    assert v.lbl_estado.text().endswith(
        "Google pide ir más despacio: pausa de 20 s…")
    v.lbl_estado.setText("Otra cosa que ha dicho el programa.")
    reloj.ahora += 60
    v._decir_espera()
    assert v.lbl_estado.text() == "Otra cosa que ha dicho el programa."


def test_el_reloj_de_la_barra_se_para_al_acabar_y_nunca_lanza():
    v, _reloj = _ventana_leyendo()
    v._vigilar_espera()
    assert v._reloj_espera.isActive()
    v._elemento_cola_actual = None             # ya no se lee nada
    v._decir_espera()
    assert not v._reloj_espera.isActive()
    v._elemento_cola_actual = {"rutas": []}
    v.worker = SimpleNamespace(espera=SimpleNamespace(texto=lambda: 1 / 0))
    v._decir_espera()                          # un estado roto no tumba nada
