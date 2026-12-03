"""El motivo de cada aviso, en dos o tres palabras, para revisarlos juntos.

En un taco grande los avisos se repiten: cuarenta tiques sin el NIF del
cliente, veinte comidas… Cada aviso lleva sus importes, fechas y nombres, así
que por el texto entero no se pueden juntar. Aquí se le pone a cada uno un
título corto y estable, que es por lo que filtra «Todos los motivos».

Sin Qt: se prueba sin abrir ventanas.
"""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from typing import Iterable, List, Tuple

# (lo que trae el aviso, en minúsculas → su título). Por orden: lo más
# concreto, antes. Un aviso guardado puede traer varios seguidos.
_TITULOS: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("no trae el nif del cliente",), "Sin NIF del cliente (art. 97)"),
    (("restauración u hostelería",), "Restauración: IVA no deducible"),
    (("regalos o atenciones",), "Regalos: IVA no deducible"),
    (("alimentos, bebidas o tabaco",), "Alimentos, bebidas o tabaco"),
    (("joyas o alhajas",), "Joyas: IVA no deducible"),
    (("espectáculos o servicios recreativos",), "Espectáculos: IVA no deducible"),
    (("inversión del sujeto pasivo",), "Inversión del sujeto pasivo"),
    (("otro país de la ue", "intracomunitari"), "Intracomunitaria"),
    (("importación:", "exportación exenta"), "Importación o exportación"),
    (("posiblemente ya exportada", "ya exportada"), "Ya exportada"),
    (("factura duplicada",), "Duplicada en el lote"),
    (("fuera del trimestre",), "Fuera del trimestre"),
    (("año distinto",), "Año distinto al del lote"),
    (("la numeración salta",), "Hueco en la numeración"),
    (("rectifica a la factura",), "Rectificativa"),
    (("sustituye a la factura", "sustituida", "sustitución"),
     "Sustituida por otra"),
    (("hoja no leída",), "Hoja no leída"),
    (("ingreso leído al revés",), "Ingreso leído al revés"),
    (("dijo que este taco era de", "es la única factura de su bloque",
      "rol emisor/destinatario dudoso", "confirma si es venta o gasto", "confirma si es ingreso o gasto"),
     "Gasto o ingreso dudoso"),
    (("transportista",), "IRPF de transportista"),
    (("el total no cuadra",), "El total no cuadra"),
    (("el signo no cuadra",), "Signo de los importes (¿abono?)"),
    (("cuota iva descuadra", "la cuota de iva (", "falta la cuota de iva"),
     "Cuota de IVA"),
    (("recargo",), "Recargo de equivalencia"),
    (("irpf", "retención"), "Retención de IRPF"),
    (("doble lectura", "las dos lecturas"), "Las dos lecturas no coinciden"),
    (("confianza de lectura",), "Lectura poco fiable"),
    (("propuesta por palabras clave", "puesta por descarte",
      "en otro cliente"), "Cuenta propuesta por el programa"),
    (("necesita subclave", "no existe en aplifisa",
      "no está en la lista de conceptos", "no corresponde a gasto",
      "no corresponde a ingreso"), "Cuenta o subclave"),
    (("este nif también está a nombre de", "nif distintos para este mismo nombre"),
     "Un NIF con dos nombres"),
    (("nif puesto de memoria", "nif copiado de otra factura",
      "nif puesto a mano"), "NIF puesto por el programa"),
    (("falta el nif",), "Falta el NIF"),
    (("nif/cif dudoso",), "NIF dudoso"),
    (("nif con prefijo es", "nif extranjero"), "NIF extranjero o con «ES»"),
    (("no una factura", "ningún tipo conocido"), "No parece una factura"),
    (("«copia» o «duplicado»",), "Copia o duplicado"),
    (("rectificativa",), "Rectificativa"),
    (("importes en ",), "Otra moneda"),
    (("fecha",), "Fecha"),
    (("carácter que no se ve", "traía un carácter"), "Nombre con una letra rota"),
    (("escritos a mano",), "Importes escritos a mano"),
    (("unión inferida de páginas",), "Varias hojas unidas"),
    (("lectura de gemini traía datos",), "Lectura arreglada por el programa"),
    (("tipo de iva", "el iva del"), "Tipo de IVA"),
    (("(obligatorio)", "falta la base", "falta el total", "importe imposible"),
     "Falta un dato"),
)
OTROS = "Otros avisos"
_LARGO = 42


def _titulo_generico(texto: str) -> str:
    """Un aviso que no está en la lista: su principio, sin cifras ni nombres
    (lo que va entre comillas o paréntesis), para que los iguales se junten."""
    limpio = re.sub(r"«[^»]*»|\([^)]*\)", "", texto)
    limpio = " ".join(re.split(r"[:.;]", limpio, maxsplit=1)[0].split())
    # El título se ve en el desplegable y junta avisos: no puede llevar ni
    # una cifra (un nº de factura, un importe) ni un nombre propio (una
    # palabra en mayúsculas, o con mayúscula inicial que no sea la primera).
    # Ante la duda, al cajón de «Otros avisos».
    palabras = limpio.split()
    if not palabras or re.search(r"\d", limpio) or any(
            re.search(r"[A-ZÁÉÍÓÚÑÜ]", p[1:] if i == 0 else p)
            for i, p in enumerate(palabras)):
        return OTROS
    if len(limpio) > _LARGO:
        limpio = limpio[:_LARGO].rsplit(" ", 1)[0] + "…"
    return limpio or OTROS


@lru_cache(maxsize=4096)
def titulos(texto: str) -> Tuple[str, ...]:
    """Los motivos (títulos cortos) que trae el texto de un aviso."""
    bajo = (texto or "").lower()
    if not bajo.strip():
        return ()
    encontrados = [titulo for claves, titulo in _TITULOS
                   if any(clave in bajo for clave in claves)]
    # «Fecha», «Recargo» y «Retención» son cajones: si el aviso ya tiene un
    # motivo más concreto, no se repite ahí.
    concretos = [t for t in encontrados
                 if t not in ("Fecha", "Recargo de equivalencia",
                              "Retención de IRPF")]
    return tuple(concretos or encontrados[:1] or [_titulo_generico(texto)])


def de_mensajes(mensajes: Iterable, ignorar: Iterable[str] = ()) -> Tuple[str, ...]:
    """Los motivos de una línea, sin repetir, a partir de sus avisos."""
    fuera = set(ignorar)
    vistos: List[str] = []
    for mensaje in mensajes or ():
        texto = str(mensaje)
        if texto in fuera:
            continue
        for titulo in titulos(texto):
            if titulo not in vistos:
                vistos.append(titulo)
    return tuple(vistos)


def recuento(por_linea: Iterable[Iterable[str]]) -> List[Tuple[str, int]]:
    """[(motivo, nº de líneas)], del que más tiene al que menos."""
    cuenta = Counter(t for motivos in por_linea for t in set(motivos))
    return sorted(cuenta.items(), key=lambda par: (-par[1], par[0]))
