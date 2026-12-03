"""Los PDF que va generando el escaneo: donde estan y que hacer con ellos.

Al escanear no siempre se sabe de quien son las facturas (el programa lo
averigua despues, por el NIF que se repite). Por eso un escaneo puede nacer
"sin identificar" y mudarse a la carpeta de su cliente en cuanto se sabe.

Nada se borra de verdad: lo que se quita va a una papelera dentro de la propia
carpeta de escaneos, por si acaso.
"""

from __future__ import annotations

import os
import re
import shutil
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional

from . import ajustes, identidad_archivo
from .escaner import carpeta_por_defecto, nombre_libre, sanear
from .rutas import escritorio

SIN_IDENTIFICAR = "Sin identificar"
PAPELERA = "_Papelera"


def carpeta_escaneos() -> str:
    ruta = ajustes.leer("carpeta_escaneos", carpeta_por_defecto())
    os.makedirs(ruta, exist_ok=True)
    return ruta


def ruta_provisional(carpeta_base: str, tipo: str,
                     dia: Optional[date] = None) -> str:
    """Sitio para un escaneo del que aun no se sabe el cliente."""
    tipo = "ingresos" if str(tipo).lower().startswith("i") else "gastos"
    dia = dia or date.today()
    return nombre_libre(os.path.join(carpeta_base, SIN_IDENTIFICAR),
                        f"Escaneo_{tipo}_{dia:%Y-%m-%d}")


def sin_identificar(ruta: str) -> bool:
    partes = os.path.normpath(ruta).split(os.sep)
    return SIN_IDENTIFICAR in partes


def mover_a_cliente(ruta: str, cliente: str, tipo: str = "gastos",
                    dia: Optional[date] = None,
                    ejercicio: Optional[int] = None, nif: str = "") -> str:
    """Muda el PDF a la carpeta del cliente con su nombre bueno.

    Devuelve la ruta nueva; si algo falla (el archivo esta abierto en otro
    programa, por ejemplo) devuelve la de antes: mover el archivo NUNCA debe
    costar el escaneo.
    """
    if not cliente or not os.path.exists(ruta):
        return ruta
    dia = dia or _fecha_de_archivo(ruta)
    ejercicio = int(ejercicio or dia.year)
    cliente_limpio = sanear(cliente)
    tipo_limpio = "ingresos" if str(tipo).lower().startswith("i") else "gastos"
    carpeta_final = carpeta_tipo_cliente(cliente, ejercicio, tipo,
                                          _base_de(ruta), nif=nif)
    if (os.path.normcase(os.path.dirname(os.path.abspath(ruta)))
            == os.path.normcase(os.path.abspath(carpeta_final))
            and os.path.basename(ruta).lower().startswith(
                f"{cliente_limpio}_{tipo_limpio}_{dia:%Y-%m-%d}".lower())):
        return ruta
    destino = nombre_libre(carpeta_final,
                            f"{cliente_limpio}_{tipo_limpio}_{dia:%Y-%m-%d}")
    if os.path.normcase(destino) == os.path.normcase(ruta):
        return ruta
    try:
        shutil.move(ruta, destino)
    except OSError:
        return ruta
    _limpiar_si_vacia(os.path.dirname(ruta))
    return destino


def carpeta_tipo_cliente(cliente: str, ejercicio: int, tipo: str,
                         carpeta_base: Optional[str] = None, nif: str = "") -> str:
    """Carpeta documental estable: Cliente/Ejercicio/Gastos|Ingresos."""
    base = carpeta_base or carpeta_escaneos()
    cliente_limpio = identidad_archivo.carpeta_cliente(
        base, cliente or "Cliente sin identificar", nif)
    carpeta_tipo = ("Ingresos" if str(tipo).lower().startswith(("i", "v"))
                    else "Gastos")
    carpeta_ejercicio = os.path.join(base, cliente_limpio, str(int(ejercicio)))
    # Cada ejercicio queda preparado para reunir toda la documentación.
    for nombre in ("Ingresos", "Gastos"):
        os.makedirs(os.path.join(carpeta_ejercicio, nombre), exist_ok=True)
    return os.path.join(carpeta_ejercicio, carpeta_tipo)


def copiar_a_cliente(ruta: str, cliente: str, tipo: str = "gastos",
                     ejercicio: Optional[int] = None, nif: str = "") -> str:
    """Copia un PDF externo al archivo documental sin tocar el original.

    Es el camino de los PDF creados con HP u otro programa. A diferencia de un
    escaneo provisional de la propia app, el archivo elegido por el usuario no
    se mueve ni se renombra en su ubicación de origen.
    """
    if not cliente or not os.path.isfile(ruta) or not ruta.lower().endswith(".pdf"):
        return ruta
    ejercicio = int(ejercicio or _fecha_de_archivo(ruta).year)
    carpeta = carpeta_tipo_cliente(cliente, ejercicio, tipo, nif=nif)
    if (os.path.normcase(os.path.dirname(os.path.abspath(ruta)))
            == os.path.normcase(os.path.abspath(carpeta))):
        return ruta
    existente = identidad_archivo.copia_existente(ruta, carpeta)
    if existente:
        return existente
    base = sanear(os.path.splitext(os.path.basename(ruta))[0])
    destino = nombre_libre(carpeta, base)
    try:
        shutil.copy2(ruta, destino)
        return destino
    except OSError:
        return ruta


def ruta_excel_consolidado(cliente: str, ejercicio: int, tipo: str,
                           carpeta_base: Optional[str] = None) -> str:
    """Ruta temporal del Excel final que se importa en Aplifisa.

    Los PDF son el archivo documental permanente. El Excel, en cambio, se deja
    directamente en el Escritorio para importarlo y borrarlo después.
    ``ejercicio`` se conserva en la firma por compatibilidad con llamadas de
    versiones anteriores, pero no forma parte del nombre solicitado.
    """
    carpeta = carpeta_base or escritorio()
    os.makedirs(carpeta, exist_ok=True)
    cliente_limpio = sanear(cliente or "Cliente")
    tipo_limpio = "ingresos" if str(tipo).lower().startswith(("i", "v")) else "gastos"
    return os.path.join(carpeta, f"{tipo_limpio.upper()}_{cliente_limpio}.xlsx")


def etiqueta_periodo(ejercicio: Optional[int], trimestres) -> str:
    """El periodo como va en el nombre del Excel: «4T-2026»; si son varios
    trimestres seguidos, el rango («1T-3T-2026»); si no son seguidos, los
    que son («1T+4T-2026»: antes salía el año, como si estuviera entero, o
    un rango con un trimestre que no llevaba). El año solo, con los cuatro
    (o sin ninguna fecha de la que sacarlos). "" si no se sabe el
    ejercicio."""
    if not ejercicio:
        return ""
    trimestres = sorted({int(t) for t in trimestres or () if t in (1, 2, 3, 4)})
    if not trimestres or len(trimestres) == 4:
        return str(ejercicio)
    if len(trimestres) == 1:
        return f"{trimestres[0]}T-{ejercicio}"
    if trimestres[-1] - trimestres[0] == len(trimestres) - 1:
        return f"{trimestres[0]}T-{trimestres[-1]}T-{ejercicio}"
    return "+".join(f"{t}T" for t in trimestres) + f"-{ejercicio}"


def excel_con_periodo(ruta: str, etiqueta: str) -> str:
    """«GASTOS_<cliente>.xlsx» → «GASTOS_4T-2026_<cliente>.xlsx».

    En campaña el Escritorio se llena de Excel de muchos clientes y de
    varios trimestres: con el periodo delante se ve cuál es cuál al
    importarlo, y el del 4T no se confunde con el del 3T del mismo cliente.
    «Recoger sueltos» reconoce los dos nombres (recoger._RE_EXCEL)."""
    carpeta, nombre = os.path.split(ruta)
    encaje = re.match(r"^(GASTOS|INGRESOS)_(.+)$", nombre)
    if not etiqueta or not encaje:
        return ruta
    return os.path.join(carpeta, f"{encaje.group(1)}_{etiqueta}_{encaje.group(2)}")


def excel_sin_pisar(ruta: str) -> str:
    """La ruta tal cual si está libre; si no, «_2», «_3»… (como los escaneos).

    Antes cada exportación del cliente usaba siempre el mismo nombre: con el
    Excel anterior aún en el Escritorio (abierto en Excel o en Aplifisa, o sin
    importar todavía) el nuevo no se podía guardar. Nunca se pisa el anterior.
    Recoger sueltos ya reconoce los nombres con «_N».
    """
    base, extension = os.path.splitext(ruta)
    candidata, numero = ruta, 2
    while os.path.exists(candidata):
        candidata = f"{base}_{numero}{extension}"
        numero += 1
    return candidata


def eliminar_excel_temporales(cliente: str, tipo: str,
                              carpeta_base: Optional[str] = None) -> List[str]:
    """Elimina solo los Excel ``parte_N_de_M`` del cliente y tipo indicados.

    La selección es deliberadamente estricta: no toca otros libros del
    Escritorio, ni el consolidado, ni documentos de otro cliente.
    """
    carpeta = carpeta_base or escritorio()
    if not os.path.isdir(carpeta):
        return []
    cliente_limpio = sanear(cliente or "Cliente")
    tipo_limpio = "ingresos" if str(tipo).lower().startswith(("i", "v")) else "gastos"
    extremos = (
        f"{cliente_limpio}_{tipo_limpio}",
        f"{tipo_limpio}_{cliente_limpio}",
    )
    patrones = [re.compile(
        rf"^{re.escape(base)}_parte_\d+_de_\d+\.xlsx$", re.IGNORECASE)
        for base in extremos]
    eliminados = []
    try:
        entradas = list(os.scandir(carpeta))
    except OSError:
        return []
    for entrada in entradas:
        if not entrada.is_file() or not any(p.match(entrada.name) for p in patrones):
            continue
        try:
            os.remove(entrada.path)
            eliminados.append(entrada.path)
        except OSError:
            pass
    return eliminados


def _base_de(ruta: str) -> str:
    """Carpeta de escaneos a la que pertenece un PDF.

    Lo normal es que este dentro de la carpeta configurada; si el usuario lo ha
    movido a otro sitio, se usa la carpeta de su carpeta (esta en la de un
    cliente).
    """
    base = carpeta_escaneos()
    ruta_abs = os.path.normcase(os.path.abspath(ruta))
    if ruta_abs.startswith(os.path.normcase(os.path.abspath(base)) + os.sep):
        return base
    return os.path.dirname(os.path.dirname(ruta))


def _fecha_de_archivo(ruta: str) -> date:
    """La fecha que lleva el propio nombre (es la del escaneo); si no la lleva,
    la del archivo. Asi renombrar o mover un PDF no le cambia la fecha."""
    encaje = re.search(r"(\d{4})-(\d{2})-(\d{2})", os.path.basename(ruta))
    if encaje:
        try:
            return date(*(int(g) for g in encaje.groups()))
        except ValueError:
            pass
    try:
        return datetime.fromtimestamp(os.path.getmtime(ruta)).date()
    except OSError:
        return date.today()


def _limpiar_si_vacia(carpeta: str) -> None:
    """Recoge hacia arriba las carpetas vacías hasta la raíz configurada."""
    limite = os.path.normcase(os.path.abspath(carpeta_escaneos()))
    try:
        actual = os.path.abspath(carpeta)
        while (os.path.normcase(actual) != limite
               and os.path.normcase(actual).startswith(limite + os.sep)
               and os.path.isdir(actual) and not os.listdir(actual)):
            os.rmdir(actual)
            actual = os.path.dirname(actual)
    except OSError:
        pass


@dataclass
class Escaneo:
    ruta: str
    cliente: str
    nombre: str
    fecha: date
    tamano: int          # bytes
    ejercicio: Optional[int] = None
    tipo: str = ""
    nif: str = ""
    carpeta_cliente: str = ""

    @property
    def tamano_texto(self) -> str:
        mb = self.tamano / (1024 * 1024)
        if mb >= 1:
            return f"{mb:.1f} MB".replace(".", ",")
        return f"{max(1, round(self.tamano / 1024))} KB"


def listar(carpeta_base: Optional[str] = None) -> List[Escaneo]:
    """Todos los PDF escaneados, del mas nuevo al mas viejo. La papelera no."""
    base = carpeta_base or carpeta_escaneos()
    indice = {f["carpeta"]: (nif, f["nombre"])
              for nif, f in identidad_archivo.leer(base).items()}
    encontrados: List[Escaneo] = []
    for raiz, carpetas, archivos in os.walk(base):
        # El expediente es un resumen generado, no un escaneo más.
        carpetas[:] = [c for c in carpetas if c not in (
            PAPELERA, identidad_archivo.DUPLICADOS, identidad_archivo.HISTORIAL)
            and not c.startswith(("Expediente ", "."))]
        for archivo in archivos:
            if not archivo.lower().endswith(".pdf"):
                continue
            ruta = os.path.join(raiz, archivo)
            relativo = os.path.relpath(raiz, base)
            partes = [] if relativo == "." else relativo.split(os.sep)
            cliente = partes[0] if partes else "—"
            ejercicio = (int(partes[1]) if len(partes) >= 2
                         and partes[1].isdigit() else None)
            tipo = (partes[2].lower() if len(partes) >= 3
                    and partes[2].lower() in {"gastos", "ingresos"}
                    else _tipo_de_nombre(ruta))
            try:
                tamano = os.path.getsize(ruta)
            except OSError:
                continue
            nif, nombre_cliente = indice.get(cliente, ("", cliente))
            encontrados.append(Escaneo(
                ruta=ruta,
                cliente=nombre_cliente if os.path.normcase(raiz) != os.path.normcase(base) else "—",
                nombre=archivo,
                fecha=_fecha_de_archivo(ruta),
                tamano=tamano,
                ejercicio=ejercicio,
                tipo=tipo, nif=nif, carpeta_cliente=cliente))
    return sorted(encontrados, key=lambda e: (e.fecha, e.nombre), reverse=True)


def a_papelera(ruta: str) -> str:
    """Quita un escaneo de en medio SIN borrarlo: se queda en _Papelera."""
    base = carpeta_escaneos()
    papelera = os.path.join(base, PAPELERA)
    os.makedirs(papelera, exist_ok=True)
    destino = os.path.join(papelera, os.path.basename(ruta))
    n = 2
    while os.path.exists(destino):
        raiz, ext = os.path.splitext(os.path.basename(ruta))
        destino = os.path.join(papelera, f"{raiz}_{n}{ext}")
        n += 1
    shutil.move(ruta, destino)
    _limpiar_si_vacia(os.path.dirname(ruta))
    return destino


def renombrar_cliente(ruta: str, cliente: str, nif: str = "") -> str:
    """Corrige a mano de quien es un escaneo (se movio mal o se tecleo mal)."""
    return mover_a_cliente(ruta, sanear(cliente), _tipo_de_nombre(ruta),
                           ejercicio=_ejercicio_de_ruta(ruta), nif=nif)


def _ejercicio_de_ruta(ruta: str) -> Optional[int]:
    """Ejercicio ya presente en una ruta Cliente/Ejercicio/Tipo."""
    for parte in reversed(os.path.normpath(ruta).split(os.sep)[:-1]):
        if len(parte) == 4 and parte.isdigit():
            valor = int(parte)
            if 1900 <= valor <= 2200:
                return valor
    return None


def _tipo_de_nombre(ruta: str) -> str:
    carpeta = os.path.basename(os.path.dirname(ruta)).lower()
    if carpeta in {"gastos", "ingresos"}:
        return carpeta
    return "ingresos" if "_ingresos_" in os.path.basename(ruta).lower() else "gastos"


def comprimir_ejercicio(carpeta_base: str, cliente: str, ejercicio: int) -> str:
    """Crea un ZIP con Ingresos y Gastos para adjuntarlo después en Aplifisa."""
    # El nombre de carpeta puede incluir un NIF después de los 60 caracteres
    # que admite sanear; no truncarlo al preparar el ZIP.
    identidad_archivo.dentro(carpeta_base, cliente)
    ejercicio = int(ejercicio)
    carpeta_cliente = os.path.join(carpeta_base, cliente)
    origen = os.path.join(carpeta_cliente, str(ejercicio))
    if not os.path.isdir(origen):
        raise ValueError(f"No existe el ejercicio {ejercicio} de {cliente}.")
    pdfs = []
    for tipo in ("Ingresos", "Gastos"):
        carpeta_tipo = os.path.join(origen, tipo)
        if not os.path.isdir(carpeta_tipo):
            continue
        pdfs.extend(os.path.join(carpeta_tipo, nombre)
                    for nombre in sorted(os.listdir(carpeta_tipo))
                    if nombre.lower().endswith(".pdf"))
    if not pdfs:
        raise ValueError("Ese ejercicio no contiene ningún PDF.")

    base_nombre = f"Documentacion_{ejercicio}"
    destino = os.path.join(carpeta_cliente, base_nombre + ".zip")
    numero = 2
    while os.path.exists(destino):
        destino = os.path.join(carpeta_cliente, f"{base_nombre}_{numero}.zip")
        numero += 1
    temporal = destino + ".tmp"
    try:
        with zipfile.ZipFile(temporal, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=6) as comprimido:
            comprimido.writestr("Ingresos/", "")
            comprimido.writestr("Gastos/", "")
            for pdf in pdfs:
                comprimido.write(pdf, os.path.relpath(pdf, origen))
        os.replace(temporal, destino)
    except Exception:
        try:
            if os.path.exists(temporal):
                os.remove(temporal)
        except OSError:
            pass
        raise
    return destino


def abrir(ruta: str) -> None:
    """Abre el PDF (o su carpeta) con lo que tenga puesto Windows."""
    try:
        os.startfile(ruta)  # noqa: solo Windows, que es donde corre esto
    except (OSError, AttributeError):
        pass
