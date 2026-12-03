"""Cuánto tarda cada lectura, y en qué: lecturas.log junto a errores.log.

Un PDF pequeño que «tarda mucho» puede ser el programa (preparar la imagen de
cada hoja) o Gemini (que contesta despacio, pide esperar o no contesta y se
reintenta en silencio). Sin medirlo no se sabe. De cada bloque leído se apunta
una línea: el nombre del fichero, las hojas, el modelo que contestó, lo que se
tardó en preparar las imágenes, lo que tardó Gemini por hoja (mínimo, media y
máximo), los reintentos y el total. De lo que hay DENTRO de las facturas no
se apunta nada (ni importes, ni NIF, ni proveedores); el nombre del fichero
sí, y puede llevar el del cliente: quien mande este registro a alguien tiene
que saberlo (AVISO_NOMBRES, que el diagnóstico enseña a su lado).
"""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime
from typing import Iterable, List, Optional

FICHERO = "lecturas.log"
# Pequeño y rotado: al pasar de este tamaño el fichero pasa a lecturas.log.1
# (que pisa al anterior) y se empieza otro.
TAMANO_MAXIMO = 256 * 1024
# A partir de aquí de media, Gemini «está contestando despacio» (lo normal
# son de 2 a 8 segundos por hoja).
SEGUNDOS_LENTO = 15.0
# Por qué se repite una petición: Google pide esperar (429), está saturado
# (503), no contesta a tiempo o devuelve una respuesta que no se entiende.
CLASES_REINTENTO = ("429", "503", "timeout", "json")
# Lo que hay que saber antes de copiar o mandar lecturas.log.
AVISO_NOMBRES = "incluye nombres de fichero (pueden llevar el del cliente)"
# Mientras se lee: a partir de aquí esperando la respuesta de una hoja, la
# barra de estado lo dice (lo normal son de 2 a 5 segundos).
SEGUNDOS_AVISO_ESPERA = 20.0
# Por qué se está pidiendo otra vez una hoja (ver Espera.empieza).
SEGUNDO_INTENTO = "segundo intento"
SATURADO = "saturado"


class Espera:
    """Lo que se está esperando a Gemini AHORA, para decirlo en la barra.

    Sin esto, una hoja que Gemini no contesta eran minutos con la pantalla
    quieta (90 s, otro intento, el modelo de respaldo…), y una pausa que pide
    Google (429), hasta un minuto igual de callado. Los hilos que leen apuntan
    aquí cada petición que sale y cada pausa; la ventana lo consulta con un
    reloj (`texto`). Es solo para enseñar: nada de la lectura depende de esto.
    """

    def __init__(self, reloj=time.monotonic):
        self._reloj = reloj
        self._cerrojo = threading.Lock()
        self._pendientes: dict = {}   # ficha -> (inicio, hoja, motivo, respaldo)
        self._ficha = 0
        self._pausa_hasta = 0.0

    def empieza(self, hoja: int, motivo: str = "", respaldo: bool = False) -> int:
        """Sale una petición por esa hoja. `motivo`: por qué se repite (si se
        repite); `respaldo`: si va al modelo de respaldo porque el principal
        no la leyó. Devuelve la ficha con la que se dice que ha acabado."""
        with self._cerrojo:
            self._ficha += 1
            self._pendientes[self._ficha] = (
                self._reloj(), int(hoja or 0), str(motivo or ""), bool(respaldo))
            return self._ficha

    def acaba(self, ficha: int) -> None:
        with self._cerrojo:
            self._pendientes.pop(ficha, None)

    def pausa(self, segundos: float) -> None:
        """Google pide ir más despacio: todas las hojas esperan esto."""
        with self._cerrojo:
            self._pausa_hasta = max(self._pausa_hasta,
                                    self._reloj() + max(0.0, float(segundos)))

    def texto(self) -> str:
        """Lo que hay que decir ahora en la barra; «» si todo va normal."""
        with self._cerrojo:
            ahora = self._reloj()
            pausa = self._pausa_hasta - ahora
            pendientes = sorted(self._pendientes.values())
        if pausa >= 1:
            return f"Google pide ir más despacio: pausa de {pausa:.0f} s…"
        # Lo que hay que contar: lo que se está repitiendo y lo que tarda.
        raras = [p for p in pendientes
                 if p[2] or p[3] or ahora - p[0] >= SEGUNDOS_AVISO_ESPERA]
        if not raras:
            return ""
        inicio, hoja, motivo, respaldo = raras[0]      # la que más lleva
        lleva = f"{max(0.0, ahora - inicio):.0f} s"
        la_hoja = f"la hoja {hoja}" if hoja else "una hoja"
        if motivo == SATURADO:
            texto = (f"Gemini está saturado: se vuelve a pedir {la_hoja}"
                     + (" al modelo de respaldo" if respaldo else "")
                     + f" (lleva {lleva})…")
        elif motivo == SEGUNDO_INTENTO:
            texto = (f"Gemini no contestó a {la_hoja}: segundo intento"
                     + (" con el modelo de respaldo" if respaldo else "")
                     + f" (lleva {lleva})…")
        elif respaldo:
            texto = (f"El modelo principal no leyó {la_hoja}: probando con el "
                     f"modelo de respaldo (lleva {lleva})…")
        else:
            texto = (f"Esperando a Gemini: {la_hoja} lleva {lleva} "
                     "(lo normal son 2-5 s)…")
        otras = len({p[1] for p in raras} - {hoja})
        if otras:
            texto += f" Y {otras} hoja{'s' if otras > 1 else ''} más esperando."
        return texto


class Cronometro:
    """Los tiempos de un bloque. Lo usan a la vez los hilos que leen."""

    def __init__(self, fichero: str = ""):
        self.fichero = os.path.basename(str(fichero or ""))
        self._cerrojo = threading.Lock()
        self._inicio = time.monotonic()
        self._preparar: List[float] = []
        self._gemini: List[float] = []
        self._modelos: dict = {}

    def preparada(self, segundos: float) -> None:
        with self._cerrojo:
            self._preparar.append(max(0.0, segundos))

    def leida(self, segundos: float, modelo: str = "") -> None:
        with self._cerrojo:
            self._gemini.append(max(0.0, segundos))
            if modelo:
                self._modelos[modelo] = self._modelos.get(modelo, 0) + 1

    def resumen(self, hojas: int, reintentos: Optional[dict] = None,
                sin_leer: int = 0) -> dict:
        with self._cerrojo:
            gemini = list(self._gemini)
            preparar = sum(self._preparar)
            modelo = (max(self._modelos, key=self._modelos.get)
                      if self._modelos else "")
        reintentos = reintentos or {}
        return {
            "fichero": self.fichero, "hojas": int(hojas), "modelo": modelo,
            "preparar": round(preparar, 1),
            "gemini_min": round(min(gemini), 1) if gemini else 0.0,
            "gemini_media": round(sum(gemini) / len(gemini), 1) if gemini else 0.0,
            "gemini_max": round(max(gemini), 1) if gemini else 0.0,
            "leidas": len(gemini), "sin_leer": int(sin_leer),
            "reintentos": {c: int(reintentos.get(c, 0)) for c in CLASES_REINTENTO},
            "total": round(time.monotonic() - self._inicio, 1),
        }


def _seg(valor: float) -> str:
    """Segundos como se dicen: «48 s», «1,8 s»."""
    valor = float(valor or 0)
    return (f"{valor:.0f}" if valor >= 10 else f"{valor:.1f}".replace(".", ",")) + " s"


def _reintentos(resumen: dict) -> int:
    return sum((resumen.get("reintentos") or {}).values())


def linea(resumen: dict) -> str:
    """La línea de lecturas.log de un bloque."""
    r = resumen.get("reintentos") or {}
    return (f"{resumen.get('fichero') or '(sin nombre)'} · "
            f"{resumen.get('hojas', 0)} hojas"
            + (f" ({resumen['sin_leer']} sin leer)" if resumen.get("sin_leer") else "")
            + f" · modelo {resumen.get('modelo') or '?'}"
            f" · imagen {_seg(resumen.get('preparar'))}"
            f" · Gemini por hoja mín {_seg(resumen.get('gemini_min'))}"
            f" / media {_seg(resumen.get('gemini_media'))}"
            f" / máx {_seg(resumen.get('gemini_max'))}"
            " · reintentos " + " ".join(f"{c}×{r.get(c, 0)}" for c in CLASES_REINTENTO)
            + f" · total {_seg(resumen.get('total'))}")


def ruta() -> str:
    from .rutas import dir_datos
    return os.path.join(dir_datos(), FICHERO)


def apuntar(resumen: dict) -> None:
    """Añade el bloque a lecturas.log. Nunca lanza: medir no debe estorbar."""
    try:
        from . import __version__
        destino = ruta()
        try:
            if os.path.getsize(destino) > TAMANO_MAXIMO:
                os.replace(destino, destino + ".1")
        except OSError:
            pass
        with open(destino, "a", encoding="utf-8", errors="replace") as fh:
            fh.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] v{__version__} "
                     f"{linea(resumen)}\n")
    except Exception:
        pass


def ultimas(cuantas: int = 30) -> str:
    """Las últimas líneas apuntadas (para Ayuda → Diagnóstico)."""
    try:
        with open(ruta(), encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-cuantas:]).strip()
    except OSError:
        return ""


def texto_estado(resumenes: Iterable[dict]) -> str:
    """Lo que se dice en la barra al acabar: «25 hojas en 48 s (Gemini 1,8
    s/hoja)» y, si Gemini ha ido lento o ha habido que repetir peticiones,
    que la espera no es del programa."""
    resumenes = [r for r in resumenes if r and r.get("hojas")]
    if not resumenes:
        return ""
    hojas = sum(r["hojas"] for r in resumenes)
    leidas = sum(r.get("leidas", 0) for r in resumenes)
    total = sum(r.get("total", 0.0) for r in resumenes)
    media = (sum(r.get("gemini_media", 0.0) * r.get("leidas", 0)
                 for r in resumenes) / leidas) if leidas else 0.0
    texto = (f"{hojas} hoja{'s' if hojas != 1 else ''} en {_seg(total)}"
             + (f" (Gemini {_seg(media)}/hoja)" if leidas else "") + ".")
    repetidas = sum(_reintentos(r) for r in resumenes)
    # Una petición repetida en un taco de cuarenta hojas es lo normal: solo
    # se dice si la media es lenta o se han repetido bastantes (dos como
    # poco, y una de cada diez hojas).
    muchas = repetidas >= max(2, hojas // 10)
    if media >= SEGUNDOS_LENTO or muchas:
        motivos = []
        if media >= SEGUNDOS_LENTO:
            motivos.append(f"{_seg(media)} por hoja")
        if repetidas:
            motivos.append(f"{repetidas} petici{'ones repetidas' if repetidas > 1 else 'ón repetida'}")
        texto += (" Gemini está contestando despacio (" + ", ".join(motivos)
                  + "): no es el programa.")
    return texto
