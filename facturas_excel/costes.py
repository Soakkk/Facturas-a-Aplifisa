"""Que modelo de Gemini se esta usando y cuanto cuesta.

La API de Gemini NO deja consultar el saldo de la cuenta (eso solo se ve en la
consola de Google), asi que el gasto se lleva aqui: cada respuesta dice cuantos
tokens ha gastado y con que modelo, y se multiplica por la tarifa. Se acumula
por meses y se compara con el tope que ponga el usuario, para que nunca haya
una sorpresa a fin de mes.
"""

from __future__ import annotations

import os
from datetime import date
from typing import Dict, Optional, Tuple

from . import ajustes
from .rutas import dir_datos

# Tarifas de pago por uso, en DOLARES por millon de tokens (entrada, salida).
# Revisado el 2026-09-02 en https://ai.google.dev/gemini-api/docs/pricing
PRECIOS: Dict[str, Tuple[float, float]] = {
    "gemini-3.7-flash": (0.75, 3.75),
    "gemini-3.6-flash": (0.75, 3.75),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.30, 2.50),
    "gemini-3.1-pro": (2.00, 12.00),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
}
# Cambios de tarifa con fecha: {modelo: [(desde, (entrada, salida)), ...]}.
# 3.6/3.7 Flash estan en precio de lanzamiento hasta el 31/12/2026; desde el
# 1/1/2027 pasan a 1,50 / 7,50 (el doble), segun la misma pagina de Google en
# esa revision. Va con su fecha para que la campaña de enero no cuente el
# gasto a mitad de precio sin que nadie toque el programa.
PRECIOS_DESDE: Dict[str, list] = {
    "gemini-3.7-flash": [(date(2027, 1, 1), (1.50, 7.50))],
    "gemini-3.6-flash": [(date(2027, 1, 1), (1.50, 7.50))],
}
# gemini-3.8-flash no esta en la tabla a proposito: no se inventa su tarifa.
# Mientras no se escriba en Configuracion -> Modelos de lectura se estima con
# PRECIO_DESCONOCIDO y la barra lo indica con «(tarifa estimada)».
# Modelo que no esta en la tabla: se cobra como el Flash mas caro, a su
# tarifa de 2027. Mejor pasarse en la cuenta y que el aviso del tope salte
# pronto que quedarse corto y pillarse los dedos.
PRECIO_DESCONOCIDO = (1.50, 7.50)

EUROS_POR_DOLAR = 0.92     # aproximado; se puede afinar en ajustes.json
TOPE_POR_DEFECTO = 5.0     # euros al mes (el limite que tiene puesto en Google)

_FICHERO = "gasto.json"


def _ruta() -> str:
    return os.path.join(dir_datos(), _FICHERO)


def _normaliza(modelo: str) -> str:
    return str(modelo or "").lower().replace("models/", "").strip()


def tabla_de_precios(dia: Optional[date] = None) -> Dict[str, Tuple[float, float]]:
    """La tabla del programa tal como vale ese día (hoy, si no se dice)."""
    dia = dia or date.today()
    tabla = dict(PRECIOS)
    for modelo, cambios in PRECIOS_DESDE.items():
        for desde, precio in sorted(cambios):
            if dia >= desde:
                tabla[modelo] = precio
    return tabla


def precio_de(modelo: str,
              dia: Optional[date] = None) -> Tuple[Tuple[float, float], bool]:
    """(precio entrada, precio salida) y si es una tarifa conocida.

    Los nombres reales llevan cola ('gemini-3.7-flash-preview-11-2026'), asi
    que vale la clave mas larga que encaje por delante. `dia`: la fecha de la
    lectura (hay tarifas que cambian con el año).
    """
    nombre = _normaliza(modelo)
    tabla = tabla_de_precios(dia)
    # Tarifas escritas por el usuario (Configuracion -> Modelos de lectura):
    # mandan sobre la tabla, para no tener que esperar a una actualizacion
    # cuando Google publica o cambia un precio.
    propias = ajustes.leer("precios_modelos", {}) or {}
    if isinstance(propias, dict):
        for clave, valor in propias.items():
            try:
                entrada, salida = (float(v) for v in valor)
            except (TypeError, ValueError):
                continue
            clave = _normaliza(clave)
            if (entrada, salida) in _precios_de_antes(clave, dia):
                # Es la de la tabla de ANTES de un cambio con fecha (se
                # escribió cuando esa era la tarifa): no congela el precio,
                # vale la tabla de ese día. Una distinta sí manda.
                continue
            tabla[clave] = (entrada, salida)
    encajes = [k for k in tabla if nombre.startswith(k)]
    if not encajes:
        return PRECIO_DESCONOCIDO, False
    return tabla[max(encajes, key=len)], True


def _precios_de_antes(modelo: str, dia: Optional[date] = None) -> list:
    """Las tarifas de tabla que ese modelo YA NO tiene ese día (las de antes
    de cada cambio con fecha ya cumplido)."""
    dia = dia or date.today()
    cumplidos = [precio for desde, precio in sorted(PRECIOS_DESDE.get(modelo, []))
                 if dia >= desde]
    if not cumplidos or modelo not in PRECIOS:
        return []
    return [p for p in [PRECIOS[modelo], *cumplidos[:-1]] if p != cumplidos[-1]]


def euros_por_dolar() -> float:
    try:
        return float(ajustes.leer("euros_por_dolar", EUROS_POR_DOLAR))
    except (TypeError, ValueError):
        return EUROS_POR_DOLAR


def coste(modelo: str, tokens_entrada: int, tokens_salida: int,
          dia: Optional[date] = None) -> float:
    """Lo que cuesta en euros esa llamada (a la tarifa de ese día)."""
    (p_in, p_out), _ = precio_de(modelo, dia)
    dolares = (tokens_entrada or 0) / 1e6 * p_in + (tokens_salida or 0) / 1e6 * p_out
    return round(dolares * euros_por_dolar(), 6)


# ------------------------------------------------------------------ almacen
def _col():
    """El gasto por meses, en la base de datos local (antes gasto.json)."""
    from .almacen import Coleccion
    return Coleccion("gasto", dir_datos(), legado=_ruta(),
                     convertir=lambda antiguo: {
                         k: v for k, v in (antiguo.get("meses") or {}).items()
                         if isinstance(v, dict)})


def _leer() -> dict:
    return {"meses": _col().leer_todo()}


def mes(dia: Optional[date] = None) -> str:
    return f"{dia or date.today():%Y-%m}"


def registrar(modelo: str, tokens_entrada: int, tokens_salida: int,
              facturas: int = 1, dia: Optional[date] = None) -> float:
    """Anota el gasto del mes y devuelve lo que ha costado esa llamada."""
    importe = coste(modelo, tokens_entrada, tokens_salida, dia)
    estimado = not precio_de(modelo, dia)[1]

    def sumar(ficha):
        ficha = dict(ficha or {"facturas": 0, "tokens_entrada": 0,
                               "tokens_salida": 0, "coste": 0.0})
        ficha["facturas"] = ficha.get("facturas", 0) + facturas
        ficha["tokens_entrada"] = ficha.get("tokens_entrada", 0) + (tokens_entrada or 0)
        ficha["tokens_salida"] = ficha.get("tokens_salida", 0) + (tokens_salida or 0)
        ficha["coste"] = round(ficha.get("coste", 0.0) + importe, 6)
        if estimado:
            # De un modelo sin tarifa conocida: contado por lo alto.
            ficha["coste_estimado"] = round(
                ficha.get("coste_estimado", 0.0) + importe, 6)
        ficha["ultimo_modelo"] = _normaliza(modelo)
        return ficha
    try:
        # Leer y sumar en la misma transacción: las hojas se leen a la vez
        # en varios hilos y ninguna suma debe pisar a otra.
        _col().modificar(mes(dia), sumar)
    except Exception:
        pass  # no poder anotar el gasto no debe tumbar la app
    return importe


def gasto_del_mes(dia: Optional[date] = None) -> float:
    return round(_leer().get("meses", {}).get(mes(dia), {}).get("coste", 0.0), 6)


def facturas_del_mes(dia: Optional[date] = None) -> int:
    return int(_leer().get("meses", {}).get(mes(dia), {}).get("facturas", 0))


def estimado_del_mes(dia: Optional[date] = None) -> float:
    """La parte del gasto del mes que es de modelos sin tarifa conocida
    (contada por lo alto, con PRECIO_DESCONOCIDO)."""
    return round(_leer().get("meses", {}).get(mes(dia), {})
                 .get("coste_estimado", 0.0), 6)


def tope() -> float:
    try:
        return float(ajustes.leer("tope_mensual", TOPE_POR_DEFECTO))
    except (TypeError, ValueError):
        return TOPE_POR_DEFECTO


def guardar_tope(euros: float) -> None:
    ajustes.guardar("tope_mensual", round(float(euros), 2))


def porcentaje_gastado() -> float:
    limite = tope()
    return 0.0 if limite <= 0 else round(gasto_del_mes() / limite * 100, 1)


def _eur(v: float) -> str:
    """Importes pequeños: se enseñan con los decimales que hagan falta para
    que no salga siempre '0,00 €' (un lote entero cuesta centimos)."""
    if v and abs(v) < 0.01:
        return f"{v:.4f}".replace(".", ",") + " €"
    return f"{v:.2f}".replace(".", ",") + " €"


def resumen(modelo: str = "", coste_lote: float = 0.0) -> str:
    """La linea que ve el usuario: modelo, coste del lote y gasto del mes."""
    partes = []
    if modelo:
        (_, _), conocido = precio_de(modelo)
        partes.append(f"Modelo: {_normaliza(modelo)}"
                      + ("" if conocido else " (tarifa estimada)"))
    if coste_lote:
        partes.append(f"este lote {_eur(coste_lote)}")
    partes.append(f"mes: {_eur(gasto_del_mes())} de {_eur(tope())}")
    return "  ·  ".join(partes)


def aviso_tope() -> str:
    """Aviso cuando el gasto del mes se acerca al tope (vacio si va sobrado)."""
    pct = porcentaje_gastado()
    # Lo que se dice tiene que ser verdad: este tope solo avisa (el programa
    # sigue leyendo), y con un modelo sin tarifa conocida la cuenta va por
    # lo alto, así que puede no haberse llegado.
    estimado = estimado_del_mes()
    por_lo_alto = (
        f" De eso, {_eur(estimado)} son de un modelo sin tarifa conocida, "
        "contados por lo alto: es una estimación y el gasto real puede ser "
        "menor (escriba su tarifa en Configuración → Modelos de lectura)."
        if estimado else "")
    if pct >= 100:
        return (f"Según la cuenta del programa ha superado el tope de gasto "
                f"del mes ({_eur(tope())}): lleva {_eur(gasto_del_mes())}."
                + por_lo_alto + " El programa sigue leyendo: este tope solo "
                "avisa. Lo que de verdad lleva gastado, y el límite que tenga "
                "puesto allí, se ven en la consola de Google.")
    if pct >= 80:
        return (f"Lleva gastado el {pct:.0f} % del tope del mes "
                f"({_eur(gasto_del_mes())} de {_eur(tope())})." + por_lo_alto)
    return ""


# ------------------------------------------------- cuanto ocupa una factura
# Gemini cobra las imagenes por "baldosas": una imagen pequeña (menos de 384 px
# de lado) son 258 tokens, y si no, se parte en cuadros de 768x768 y cada uno
# cuenta 258. Por eso mandar la pagina a mas puntos por pulgada multiplica el
# gasto, mientras que el color o el tamaño del PDF no cambian nada.
TOKENS_BALDOSA = 258
LADO_BALDOSA = 768
LADO_MINIMO = 384

A4_PULGADAS = (8.27, 11.69)
SALIDA_POR_FACTURA = 400      # tokens de respuesta, medidos con facturas reales


def tokens_imagen(ancho: int, alto: int) -> int:
    if ancho <= LADO_MINIMO and alto <= LADO_MINIMO:
        return TOKENS_BALDOSA
    columnas = -(-ancho // LADO_BALDOSA)      # division redondeando hacia arriba
    filas = -(-alto // LADO_BALDOSA)
    return columnas * filas * TOKENS_BALDOSA


def tokens_de_pagina(ppp: int) -> int:
    """Tokens de una factura A4 mandada a Gemini a esos puntos por pulgada."""
    return tokens_imagen(int(A4_PULGADAS[0] * ppp), int(A4_PULGADAS[1] * ppp))


def coste_por_factura(ppp: int, modelo: str = "") -> float:
    """Lo que cuesta leer UNA factura a esa calidad, con el ultimo modelo que
    haya contestado (o el mas caro de los Flash si aun no se sabe)."""
    modelo = modelo or ultimo_modelo()
    return coste(modelo, tokens_de_pagina(ppp), SALIDA_POR_FACTURA)


def ultimo_modelo() -> str:
    """El modelo que contesto la ultima vez (para estimar con lo que se paga)."""
    meses = _leer().get("meses", {})
    for clave in sorted(meses, reverse=True):
        modelo = meses[clave].get("ultimo_modelo")
        if modelo:
            return modelo
    return ""
