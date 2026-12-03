"""¿Siguen en Google los modelos de lectura? Con un cliente falso: aquí no
se pregunta nada a Google."""
import threading
from datetime import date
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from facturas_excel import ajustes, modelos_gemini
from facturas_excel.dialogo_modelos import DialogoModelos

_app = QApplication.instance() or QApplication([])


def _modelo(nombre, acciones=("generateContent", "countTokens")):
    return SimpleNamespace(name=f"models/{nombre}", display_name=nombre.title(),
                           supported_actions=list(acciones))


def _cliente(*modelos):
    return SimpleNamespace(models=SimpleNamespace(list=lambda: iter(modelos)))


LISTA = (_modelo("gemini-2.5-flash"), _modelo("gemini-3.7-flash"),
         _modelo("gemini-4.0-flash"), _modelo("gemini-4.0-flash-lite"),
         _modelo("gemini-4.0-pro"), _modelo("gemini-flash-latest"),
         _modelo("gemini-4.0-flash-preview-tts"),
         _modelo("gemini-4.0-flash-image"),
         _modelo("gemini-embedding-001", ("embedContent",)),
         _modelo("gemini-3.9-flash", ("bidiGenerateContent",)))


def test_se_listan_los_flash_que_leen_los_mas_recientes_primero():
    modelos = modelos_gemini.listar("clave", _cliente(*LISTA))
    assert modelos[0] == {"nombre": "gemini-2.5-flash", "titulo": "Gemini-2.5-Flash",
                          "acciones": ["generateContent", "countTokens"]}
    # Ni alias, ni voz, ni imagen, ni los que no aceptan generateContent.
    assert modelos_gemini.flash_para_leer(modelos) == [
        "gemini-4.0-flash", "gemini-4.0-flash-lite", "gemini-3.7-flash",
        "gemini-2.5-flash"]


def test_se_dice_que_modelo_configurado_ya_no_esta():
    r = modelos_gemini.comprobar("clave", ["gemini-3.8-flash", "gemini-3.7-flash"],
                                 _cliente(*LISTA))
    assert r["faltan"] == ["gemini-3.8-flash"]
    assert r["disponibles"][0] == "gemini-4.0-flash"
    aviso = modelos_gemini.texto_aviso(r["faltan"], r["disponibles"])
    assert "gemini-3.8-flash" in aviso and "Modelos de lectura" in aviso
    assert "gemini-4.0-flash" in aviso
    # El que está pero no sirve para leer también falta.
    assert modelos_gemini.no_disponibles(
        ["gemini-3.9-flash"], modelos_gemini.listar("c", _cliente(*LISTA))) == [
        "gemini-3.9-flash"]


def test_si_estan_todos_o_google_no_devuelve_nada_no_se_avisa():
    r = modelos_gemini.comprobar("clave", ["gemini-4.0-flash", "gemini-3.7-flash"],
                                 _cliente(*LISTA))
    assert r["faltan"] == [] and modelos_gemini.texto_aviso([], r["disponibles"]) == ""
    vacio = modelos_gemini.comprobar("clave", ["gemini-3.8-flash"], _cliente())
    assert vacio == {"faltan": [], "disponibles": []}


def test_como_mucho_una_vez_al_dia():
    hoy = date(2027, 1, 12)
    assert modelos_gemini.toca_comprobar(hoy)
    modelos_gemini.marcar_comprobado(hoy)
    assert ajustes.leer(modelos_gemini.AJUSTE_FECHA) == "2027-01-12"
    assert not modelos_gemini.toca_comprobar(hoy)
    assert modelos_gemini.toca_comprobar(date(2027, 1, 13))


def _esperar(hilo):
    hilo._hilo.join(5)
    _app.processEvents()
    _app.processEvents()


def test_el_hilo_no_rompe_nada_si_google_falla():
    def sin_red(_clave):
        raise OSError("sin conexión")
    recibido, errores = [], []
    hilo = modelos_gemini.HiloModelos("clave", sin_red)
    hilo.resultado.connect(recibido.append)
    hilo.error.connect(errores.append)
    hilo.start()
    _esperar(hilo)
    assert hilo._hilo.daemon and not recibido and errores == ["sin conexión"]


@pytest.fixture
def ventana(monkeypatch):
    from facturas_excel import ventana_lectura
    from facturas_excel.app import VentanaPrincipal
    monkeypatch.setattr(ventana_lectura, "leer_api_key", lambda: "clave-falsa")
    return VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)


def test_al_arrancar_se_avisa_en_la_banda_con_boton(ventana, monkeypatch):
    llamadas = []

    def comprobar(clave, *_a, **_k):
        llamadas.append((clave, threading.current_thread().name))
        return {"faltan": ["gemini-3.8-flash"], "disponibles": ["gemini-4.0-flash"]}
    monkeypatch.setattr(modelos_gemini, "comprobar", comprobar)
    ventana._comprobar_modelos_al_arrancar()
    _esperar(ventana._hilo_modelos)
    assert llamadas == [("clave-falsa", "modelos-gemini")]     # fuera de la ventana
    assert "gemini-3.8-flash" in ventana.banda.lbl.text()
    assert ventana.banda.btn_deshacer.text() == "Modelos de lectura…"
    assert ventana.banda.fijo()
    # El botón abre Configuración → Modelos de lectura.
    abiertos = []
    monkeypatch.setattr(type(ventana), "_configurar_modelos",
                        lambda self: abiertos.append(1))
    ventana.banda.btn_deshacer.click()
    assert abiertos == [1]
    # Hoy ya no se vuelve a preguntar.
    assert not modelos_gemini.toca_comprobar()
    ventana._comprobar_modelos_al_arrancar()
    assert len(llamadas) == 1


def test_al_arrancar_sin_red_no_se_avisa_ni_se_da_por_comprobado(ventana, monkeypatch):
    def sin_red(*_a, **_k):
        raise OSError("sin conexión")
    monkeypatch.setattr(modelos_gemini, "comprobar", sin_red)
    antes = list(ventana.banda.historial)
    ventana._comprobar_modelos_al_arrancar()
    _esperar(ventana._hilo_modelos)
    assert ventana.banda.historial == antes
    assert modelos_gemini.toca_comprobar()         # se intentará otra vez


def test_con_todo_disponible_no_se_dice_nada(ventana, monkeypatch):
    monkeypatch.setattr(modelos_gemini, "comprobar", lambda *_a, **_k: {
        "faltan": [], "disponibles": ["gemini-3.8-flash"]})
    antes = list(ventana.banda.historial)
    ventana._comprobar_modelos_al_arrancar()
    _esperar(ventana._hilo_modelos)
    assert ventana.banda.historial == antes and not modelos_gemini.toca_comprobar()


def test_sin_clave_no_se_pregunta(monkeypatch):
    from facturas_excel import ventana_lectura
    from facturas_excel.app import VentanaPrincipal
    monkeypatch.setattr(ventana_lectura, "leer_api_key", lambda: None)
    monkeypatch.setattr(modelos_gemini, "comprobar", lambda *_a, **_k: 1 / 0)
    v = VentanaPrincipal(comprobar_updates=False, restaurar_sesion=False)
    v._comprobar_modelos_al_arrancar()
    assert getattr(v, "_hilo_modelos", None) is None


def test_el_dialogo_rellena_los_desplegables_sin_cambiar_lo_elegido(monkeypatch):
    de_verdad = modelos_gemini.comprobar
    monkeypatch.setattr(modelos_gemini, "comprobar", lambda clave, configurados: (
        de_verdad(clave, configurados, _cliente(*LISTA))))
    d = DialogoModelos()
    assert not d.lbl_disponibles.isVisibleTo(d)
    d.ver_disponibles("clave-falsa")
    _esperar(d._hilo_modelos)
    opciones = [d.combo_principal.itemText(i)
                for i in range(d.combo_principal.count())]
    assert opciones == ["gemini-4.0-flash", "gemini-4.0-flash-lite",
                        "gemini-3.7-flash", "gemini-2.5-flash"]
    # No se cambia nada solo: sigue el que estaba, aunque ya no exista.
    assert d.combo_principal.currentText() == "gemini-3.8-flash"
    assert d.combo_respaldo.currentText() == "gemini-3.7-flash"
    texto = d.lbl_disponibles.text()
    assert "gemini-3.8-flash no aparece en la lista de Google" in texto
    assert "gemini-4.0-flash" in texto and d.btn_disponibles.isEnabled()


def test_el_dialogo_dice_si_no_se_pudo_preguntar():
    d = DialogoModelos()
    d.ver_disponibles("")
    assert "Falta la API key" in d.lbl_disponibles.text()
    d._error_disponibles("sin conexión")
    assert "No se ha cambiado nada" in d.lbl_disponibles.text()
    assert d.combo_principal.currentText() == "gemini-3.8-flash"
