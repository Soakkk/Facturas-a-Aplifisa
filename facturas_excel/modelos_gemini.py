"""Qué modelos de Gemini tiene disponibles la clave, preguntado a Google.

Los modelos de lectura van fijados por su nombre (nunca un alias «latest»), y
Google los retira con el tiempo. Cuando retira uno, las lecturas empiezan a
ir solo con el de respaldo, o a fallar, sin que se sepa por qué. Aquí se pide
la lista de modelos de la clave y se mira si los configurados siguen en ella.

No cambia nada solo: avisa (al arrancar, como mucho una vez al día) y, en
Configuración → Modelos de lectura, enseña los que hay para elegir.
"""

from __future__ import annotations

import re
import threading
from datetime import date
from typing import Callable, Iterable, List, Optional

from PySide6.QtCore import QObject, Signal

from . import ajustes

# Segundos que se espera a Google por la lista. Es una consulta corta: si no
# contesta, se deja para otro día y no pasa nada.
TIEMPO_LIMITE = 12
AJUSTE_FECHA = "modelos_comprobados_el"
# Lo que hace falta para leer una factura.
ACCION_LECTURA = "generateContent"
# Flash que no leen documentos (voz, imagen, tiempo real…) y los alias, que
# este programa no usa nunca.
_NO_SIRVEN = ("latest", "tts", "image", "audio", "live", "embedding",
              "robotics", "computer-use")


def _nombre(valor) -> str:
    return str(valor or "").replace("models/", "").strip().lower()


def listar(api_key: str, cliente=None, tiempo: int = TIEMPO_LIMITE) -> List[dict]:
    """[{"nombre", "titulo", "acciones"}] de los modelos de esa clave.

    Lanza lo que lance el SDK (sin red, clave mala): quien llama decide."""
    if cliente is None:
        from google import genai
        from google.genai import types
        cliente = genai.Client(
            api_key=api_key,
            # El SDK lo quiere en milisegundos.
            http_options=types.HttpOptions(timeout=tiempo * 1000))
    salida = []
    for modelo in cliente.models.list():
        nombre = _nombre(getattr(modelo, "name", ""))
        if nombre:
            salida.append({
                "nombre": nombre,
                "titulo": str(getattr(modelo, "display_name", "") or ""),
                "acciones": [str(a) for a in
                             (getattr(modelo, "supported_actions", None) or [])],
            })
    return salida


def _version(nombre: str) -> tuple:
    encaje = re.match(r"gemini-(\d+)(?:\.(\d+))?", nombre)
    return (int(encaje.group(1)), int(encaje.group(2) or 0)) if encaje else (0, 0)


def _leen(modelos: List[dict]) -> List[dict]:
    """Los que aceptan generateContent. Si la lista no trae las acciones de
    NINGÚN modelo (el SDK ha cambiado el nombre del campo, o Google ya no
    las manda), no se puede saber: no se descarta ninguno por eso."""
    if not any(m.get("acciones") for m in modelos):
        return list(modelos)
    return [m for m in modelos if ACCION_LECTURA in (m.get("acciones") or [])]


def _es_el_mismo(configurado: str, listado: str) -> bool:
    """Si es el mismo modelo con o sin su coletilla de versión
    («gemini-3.8-flash» y «gemini-3.8-flash-001»): Google lista unas veces
    uno y otras el otro, y los dos nombres valen para leer."""
    return (configurado == listado or listado.startswith(configurado + "-")
            or configurado.startswith(listado + "-"))


def flash_para_leer(modelos: Iterable[dict]) -> List[str]:
    """Los Flash que aceptan generateContent, los más recientes primero."""
    nombres = {m["nombre"] for m in _leen(list(modelos))
               if m["nombre"].startswith("gemini-") and "flash" in m["nombre"]
               and not any(x in m["nombre"] for x in _NO_SIRVEN)}
    # Dentro de la misma versión, el nombre corto (el estable) delante.
    return sorted(nombres, key=lambda n: (-_version(n)[0], -_version(n)[1],
                                          len(n), n))


def no_disponibles(configurados: Iterable[str], modelos: Iterable[dict]) -> List[str]:
    """Los modelos configurados que no aparecen en la lista de Google (o
    están pero no sirven para leer).

    Un aviso falso aquí asusta en plena campaña, así que ante la duda no se
    afirma nada: ni con la lista vacía, ni con una lista rara (sin un solo
    Flash para leer: no es la que se espera), ni si el configurado es el
    mismo modelo que uno listado con otra coletilla de versión."""
    modelos = list(modelos)
    if not modelos or not flash_para_leer(modelos):
        return []
    sirven = {m["nombre"] for m in _leen(modelos)}
    return [c for c in configurados
            if not any(_es_el_mismo(_nombre(c), n) for n in sirven)]


def comprobar(api_key: str, configurados: Optional[List[str]] = None,
              cliente=None) -> dict:
    """{"faltan": [...], "disponibles": [...]} con lo que dice Google ahora."""
    if configurados is None:
        from .extraccion import modelos_configurados
        configurados = modelos_configurados()
    modelos = listar(api_key, cliente)
    return {"faltan": no_disponibles(configurados, modelos),
            "disponibles": flash_para_leer(modelos)}


def toca_comprobar(hoy: Optional[date] = None) -> bool:
    """Como mucho una vez al día."""
    return str(ajustes.leer(AJUSTE_FECHA, "") or "") != f"{hoy or date.today():%Y-%m-%d}"


def marcar_comprobado(hoy: Optional[date] = None) -> None:
    ajustes.guardar(AJUSTE_FECHA, f"{hoy or date.today():%Y-%m-%d}")


def texto_aviso(faltan: List[str], disponibles: List[str]) -> str:
    """El aviso de la banda cuando un modelo configurado ya no está."""
    if not faltan:
        return ""
    uno = len(faltan) == 1
    # Prudente: que no aparezca en la lista no prueba que no lea (pasa con
    # modelos en vista previa). Se dice lo que se ha visto y dónde mirarlo.
    texto = (f"{'El modelo' if uno else 'Los modelos'} {' y '.join(faltan)} "
             f"no aparece{'' if uno else 'n'} en la lista de Google: "
             f"compruébelo{'' if uno else 's'} en Modelos de lectura")
    if disponibles:
        texto += f" (el más reciente de la lista es {disponibles[0]})"
    return texto + "."


class HiloModelos(QObject):
    """Pide la lista a Google en un hilo de fondo (daemon): no retrasa el
    arranque ni el cierre, y si falla (sin red, clave mala) solo lo dice."""
    resultado = Signal(object)      # {"faltan", "disponibles"}
    error = Signal(str)

    def __init__(self, api_key: str, comprobar_con: Optional[Callable] = None):
        super().__init__()
        self.api_key = api_key
        self._comprobar = comprobar_con or comprobar
        self._hilo = None

    def start(self) -> None:
        self._hilo = threading.Thread(target=self.run, daemon=True,
                                      name="modelos-gemini")
        self._hilo.start()

    def run(self) -> None:
        try:
            salida = self._comprobar(self.api_key)
        except Exception as e:  # sin red, clave mala, el SDK ha cambiado…
            try:
                self.error.emit(str(e)[:200])
            except RuntimeError:
                pass            # la ventana ya no existe
            return
        try:
            self.resultado.emit(salida)
        except RuntimeError:
            pass
