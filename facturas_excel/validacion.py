"""Controles de calidad de una factura antes de exportar.

Idea central: NO fiarse de lo que "lee" la IA; comprobarlo con las propias
cuentas de la factura. Un digito mal leido casi siempre rompe alguna cuenta.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Dict, List, Optional

from .modelo import Factura
from .texto import tiene_invisibles

# Estados (semaforo)
OK = "ok"            # verde: todo cuadra
REVISAR = "revisar"  # ambar: falta un dato o hay algo dudoso
ERROR = "error"      # rojo: una cuenta no cuadra

TOLERANCIA = 0.02  # euros de margen por redondeos

# Un importe de una factura de verdad no llega a mil millones de euros: más
# es una lectura desbocada (cifras repetidas, 1e300). Y un NaN o un infinito
# (el JSON los admite) no se puede sumar, pintar ni exportar: con uno solo se
# paraba la cola y el lote no se podía recuperar (fuzzing, 09/10/2026).
IMPORTE_MAXIMO = 1e9
CAMPOS_IMPORTE_IMPOSIBLE = {
    "base_iva": "la base", "pct_iva": "el % de IVA", "cuota_iva": "la cuota de IVA",
    "base_irpf": "la base de la retención", "pct_irpf": "el % de retención",
    "cuota_irpf": "la retención", "base_requiv": "la base del recargo",
    "pct_requiv": "el % del recargo", "cuota_requiv": "el recargo",
    "total_impreso": "el total", "suplidos": "los suplidos"}


def importe_posible(valor) -> bool:
    """Si un número puede ser un importe (o un tipo) de una factura."""
    try:
        return math.isfinite(valor) and abs(valor) <= IMPORTE_MAXIMO
    except (TypeError, OverflowError):
        return False


# El recargo de equivalencia va SIEMPRE emparejado con su tipo de IVA: es el
# regimen quien lo fija, no el proveedor (confirmado por el usuario 2026-09-02).
# Ley del IVA, art. 161: 5,2 % con el IVA al 21, 1,4 % al 10 y 0,5 % al 4; el
# tabaco, que va al 21, lleva el 1,75 %. Los tipos temporales de 2022-2024
# llevaron el suyo: 0,62 % al 5, 0,26 % al 2 y 1 % al 7,5.
RECARGO_DE_IVA = {21.0: (5.2, 1.75), 10.0: (1.4,), 7.5: (1.0,), 5.0: (0.62,),
                  4.0: (0.5,), 2.0: (0.26,)}


# Tipos de IVA que existen o han existido recientemente en España: los
# generales (21, 10, 4), los temporales de 2021-2024 (0, 5, 2 y 7,5 en luz,
# gas y alimentos) y la exención (0). Un 22 % o un 12 % solo sale de una mala
# lectura, aunque la cuota cuadre con él.
TIPOS_IVA_VALIDOS = {0.0, 2.0, 4.0, 5.0, 7.5, 10.0, 21.0}

# Los temporales, solo en su época (según el devengo: la fecha de operación
# si la hay, si no la de la factura; art. 75): un 5 % en una factura de 2026
# es un tipo mal leído. El 5 %: luz desde julio de 2022 y gas desde octubre,
# hasta 2023; aceites de semillas y pastas, de 2023 a septiembre de 2024. El
# 2 % y el 7,5 % (alimentos), de octubre a diciembre de 2024.
VIGENCIA_IVA = {
    5.0: (date(2022, 7, 1), date(2024, 9, 30),
          "entre julio de 2022 y septiembre de 2024 (luz y gas hasta 2023; "
          "aceites y pastas)"),
    2.0: (date(2024, 10, 1), date(2024, 12, 31),
          "de octubre a diciembre de 2024 (algunos alimentos)"),
    7.5: (date(2024, 10, 1), date(2024, 12, 31),
          "de octubre a diciembre de 2024 (algunos alimentos)"),
}

# Retenciones que existen o han existido (un requerimiento puede traer
# facturas de cualquier año): actividades agrícolas y módulos (1, 2),
# profesionales (7, 9, 15, 18, 19, 21), alquileres y capital (19, 19,5, 20,
# 21), no residentes (24) y consejeros (35). Un 1,5 % es una mala lectura.
TIPOS_IRPF = {1.0, 2.0, 7.0, 9.0, 15.0, 18.0, 19.0, 19.5, 20.0, 21.0, 24.0,
              35.0}


class Incidencia(str):
    """Un aviso de la validación con el dato al que se refiere.

    Sigue siendo un texto (todo lo que ya trabaja con mensajes funciona igual),
    pero lleva además los campos afectados y su gravedad. Así la pantalla
    colorea la celda culpable sin tener que adivinarlo leyendo la frase.
    """

    def __new__(cls, texto: str, campos=(), gravedad: str = "revisar"):
        obj = super().__new__(cls, texto)
        obj.campos = tuple(campos)
        obj.gravedad = gravedad
        return obj

    def __reduce__(self):
        return (Incidencia, (str(self), self.campos, self.gravedad))


@dataclass
class Resultado:
    estado: str
    mensajes: List[str]


def _hoy() -> date:
    return date.today()


def fecha_de(fecha: str) -> Optional[date]:
    """Fecha de la factura. None si no se entiende lo leido.

    La validación básica solo comprueba que la fecha exista. El periodo fiscal
    esperado del lote se controla aparte en la interfaz.
    """
    try:
        return _fecha_recordada(fecha)
    except TypeError:                     # algo que no se puede recordar
        return _fecha_de(fecha)


def _fecha_de(fecha) -> Optional[date]:
    if not fecha:
        return None
    texto = str(fecha).strip()
    for formato in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    return None


# Cada revisión del lote pregunta la fecha de cada línea unas diez veces, y
# con 800 líneas se notaba: lo que ya se entendió no se vuelve a descifrar.
_fecha_recordada = lru_cache(maxsize=8192)(_fecha_de)


_UNA_FECHA = re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{4}-\d{1,2}-\d{1,2}")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre")
_MES_Y_ANIO = re.compile(
    r"^(?:mes\s+de\s+)?(" + "|".join(_MESES) + r"|setiembre)\s+(?:de\s+|del\s+)?"
    r"(\d{4})$", re.IGNORECASE)


def fecha_operacion_de(texto) -> Optional[date]:
    """La fecha de operación, también cuando lo leído es un periodo: su
    último día («01/10/2026 - 31/10/2026», «octubre 2026» → 31/10/2026).

    Una factura de suministros o de un servicio continuado trae el periodo
    facturado; a la columna «Fecha Oper.» va un día, y el del devengo de
    una operación de tracto sucesivo no es anterior al fin del periodo.
    Solo para la fecha de OPERACIÓN: la de la factura ha de ser una fecha."""
    dia = fecha_de(texto)
    if dia or not texto:
        return dia
    limpio = " ".join(str(texto).split())
    varias = [fecha_de(x) for x in _UNA_FECHA.findall(limpio)]
    if len(varias) >= 2 and all(varias):
        return max(varias)
    mes = _MES_Y_ANIO.match(limpio)
    if mes:
        nombre = mes.group(1).lower().replace("setiembre", "septiembre")
        numero, anio = _MESES.index(nombre) + 1, int(mes.group(2))
        try:
            siguiente = date(anio + numero // 12, numero % 12 + 1, 1)
        except ValueError:
            return None
        return siguiente - timedelta(days=1)
    return None


def normalizar_fecha_operacion(texto):
    """Como normalizar_fecha, pero un periodo se queda en su último día."""
    dia = fecha_operacion_de(texto) if texto else None
    return dia.strftime("%d/%m/%Y") if dia else texto


def normalizar_fecha(fecha):
    """La fecha como la quiere Aplifisa (dd/mm/aaaa). Si no se entiende, tal
    cual (la validación ya dice que está mal)."""
    dia = fecha_de(fecha) if fecha else None
    return dia.strftime("%d/%m/%Y") if dia else fecha


_TABLA_DNI = "TRWAGMYFPDXBNJZSQVHLCKE"
# Prefijos de NIF-IVA de la Unión Europea (el de Grecia es EL).
PREFIJOS_UE = {
    "AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "FI", "FR",
    "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT",
    "RO", "SE", "SI", "SK", "XI",
}


def _limpiar_nif(nif) -> str:
    return str(nif or "").strip().upper().replace("-", "").replace(" ", "") \
        .replace(".", "")


def validar_nif(nif: str) -> bool:
    """Valida DNI, NIE, NIF K/L/M y CIF españoles por su dígito de control.

    En los CIF el tipo de entidad decide si el control es letra o número: una
    S.L. (B) o una S.A. (A) terminan SIEMPRE en número, y un organismo público
    (P, Q, S) o una entidad extranjera (N, W) SIEMPRE en letra. Admitir
    cualquiera de las dos formas daba por buenos CIF mal leídos.
    """
    nif = _limpiar_nif(nif)
    # Solo cifras y letras normales: «１２３４５６７８Z» (ancho completo) o
    # «١٢٣٤٥٦٧٨Z» (árabes) pasaban isdigit() e int() y salían en verde, con
    # esas cifras en el Excel. Las de la lectura ya llegan normalizadas (NFKC).
    if len(nif) != 9 or not nif.isascii():
        return False

    # NIE: X/Y/Z -> 0/1/2
    if nif[0] in "XYZ":
        nif = str("XYZ".index(nif[0])) + nif[1:]

    # DNI / NIE
    if nif[:8].isdigit() and nif[8].isalpha():
        return _TABLA_DNI[int(nif[:8]) % 23] == nif[8]

    # NIF de personas físicas sin DNI: K (menores), L (no residentes), M
    # (extranjeros sin NIE). La letra se calcula con los 7 dígitos.
    if nif[0] in "KLM" and nif[1:8].isdigit() and nif[8].isalpha():
        return _TABLA_DNI[int(nif[1:8]) % 23] == nif[8]

    # CIF: letra inicial + 7 digitos + control
    if nif[0] in "ABCDEFGHJNPQRSUVW":
        digitos = nif[1:8]
        if not digitos.isdigit():
            return False
        suma_par = sum(int(digitos[i]) for i in (1, 3, 5))
        suma_impar = 0
        for i in (0, 2, 4, 6):
            d = int(digitos[i]) * 2
            suma_impar += d if d < 10 else d - 9
        control = (10 - (suma_par + suma_impar) % 10) % 10
        c = nif[8]
        letra = "JABCDEFGHI"[control]
        if nif[0] in "NPQRSW":
            return c == letra
        if nif[0] in "ABEH":
            return c == str(control)
        return c == str(control) or c == letra

    return False


def quitar_prefijo_es(nif):
    """El NIF español sin el «ES» del NIF-IVA delante: ESB12345674 →
    B12345674, ES12345678Z → 12345678Z, ESX1234567L → X1234567L.

    Hay facturas que imprimen así el NIF del proveedor o del cliente. Para
    Aplifisa son dos cuentas distintas: con «ES» no reconoce al proveedor de
    siempre, crea otra y puede dejarla como intracomunitaria (el Ámbito lo
    lleva la cuenta del proveedor, no el Excel). Por eso TODO lo que
    normaliza un NIF en el programa pasa por aquí: el NIF con «ES» y el mismo
    sin él son siempre el mismo (pedido por el usuario en la 1.26.2).

    Solo se quita si lo que queda es un NIF español válido, y nunca a uno que
    ya lo es por sí mismo. Lo demás se devuelve tal cual: el NIF-IVA de otro
    país de la UE (DE…, IE…) o un «ES» seguido de algo que no pasa el control
    siguen avisando en ámbar. Lo quitado sale limpio (mayúsculas, sin
    puntos, espacios ni guiones), como lo dejan los que normalizan un NIF.
    """
    if not isinstance(nif, str):
        return nif
    limpio = _limpiar_nif(nif)
    if limpio[:2] != "ES" or validar_nif(limpio) or not validar_nif(limpio[2:]):
        return nif
    # Limpio también por delante: un tabulador o un salto entre el «ES» y
    # el NIF quedaba al principio, y como el control no mira los blancos de
    # los extremos, «\tB12345674» salía en verde y así se recordaba.
    return _limpiar_nif(limpio[2:])


def clasificar_nif(nif) -> str:
    """Qué clase de identificador es, para avisar con el motivo exacto.

    - "valido": NIF español correcto.
    - "es_prefijo": NIF español correcto con el prefijo ES del NIF-IVA.
    - "ue": NIF-IVA de otro país de la UE (no se puede comprobar su control).
    - "invalido": ni una cosa ni otra (casi siempre, un dígito mal leído).
    """
    limpio = _limpiar_nif(nif)
    if validar_nif(limpio):
        return "valido"
    if limpio.startswith("ES") and validar_nif(limpio[2:]):
        return "es_prefijo"
    if len(limpio) >= 6 and limpio[:2] in PREFIJOS_UE \
            and limpio[2:].isalnum() and any(c.isdigit() for c in limpio[2:]):
        return "ue"
    return "invalido"


def marcar_revisar_concepto(f: Factura, marcar_revisar) -> None:
    """Comprueba el concepto contra el catalogo REAL de Aplifisa.

    El registro tiene que quedar con la cuenta que toca: si la cuenta no existe
    alli, o la pareja cuenta+subclave no es una de las suyas, al importar se
    queda a revisar (o entra en un concepto que no es).
    """
    from .conceptos import descripcion_de, es_valido, subclaves_de

    cuenta = str(f.concepto or "").strip()
    gxx = (f.subclave or "").strip().upper()
    if not es_valido(cuenta):
        marcar_revisar(f"La cuenta {cuenta} no está en la lista de conceptos "
                       f"de Aplifisa: compruébela")
        return
    posibles = subclaves_de(cuenta)
    if not gxx:
        if len(posibles) == 1:
            return          # solo hay una: la pone Aplifisa sola
        opciones = ", ".join(f"{g} {d.lower()}" for g, d in posibles)
        marcar_revisar(f"La cuenta {cuenta} necesita subclave. Opciones: "
                       f"{opciones}")
    elif not es_valido(cuenta, gxx):
        opciones = ", ".join(g for g, _ in posibles)
        marcar_revisar(f"{cuenta} ({gxx}) no existe en Aplifisa. "
                       f"Subclaves de la {cuenta}: {opciones}")
    else:
        # Todo correcto: se deja el nombre del concepto a la vista.
        f.descripcion_concepto = descripcion_de(cuenta, gxx)


def _margen_redondeo(base) -> float:
    """Hasta dónde puede apartarse la cuota de base×% por redondear línea a
    línea: 5 céntimos, o una diezmilésima de la base si es mayor."""
    return max(0.05, abs(base or 0) * 0.0001)


def _cuota_esperada(f: Factura, base, pct, cuota, redondeo) -> tuple:
    """(cuota esperada, de dónde sale) para comparar con la cuota: base×%, o,
    si la fila suma líneas juntadas al leer, lo que suman sus cuotas cuando
    cada una cuadra sola (base×% más el redondeo de cada línea, que se apuntó
    al leer: procesar.apuntar_juntadas), la que más se acerque. Así cuadra
    la cuota cobrada de 30 albaranes tecleada en la fila juntada. (La cuota
    leída de una fila juntada se comprueba línea a línea: _lineas_leidas.)"""
    esperada = round(base * pct / 100.0, 2)
    n = getattr(f, "lineas_juntadas", 1)
    if not isinstance(n, int) or n < 2 or not redondeo:
        return esperada, "base×%"
    por_lineas = round(esperada + (-redondeo if base < 0 else redondeo), 6)
    if abs(cuota - por_lineas) < abs(cuota - esperada):
        return por_lineas, f"base×% sumado en sus {n} líneas juntadas"
    return esperada, "base×%"


def _lineas_leidas(f: Factura, base, cuota, columna: int):
    """[(base, cuota)] de cada línea leída que suma una fila juntada (cuota
    de IVA: `columna` 1; recargo: 2), mientras la fila siga siendo su suma.
    None si no lo es (una persona ha escrito la cuota o ha tecleado otra
    base), si es una fila normal o si no se guardaron (una sesión de antes)."""
    lineas = getattr(f, "lineas_leidas", None)
    a_mano = getattr(f, "iva_a_mano" if columna == 1 else "requiv_a_mano", False)
    if not lineas or a_mano or base is None or cuota is None:
        return None
    pares = [(linea[0], linea[columna]) for linea in lineas]
    for leido, valor in ((math.fsum(b for b, _ in pares if b is not None), base),
                         (math.fsum(c for _, c in pares if c is not None), cuota)):
        if abs(leido - valor) > 0.005 + 1e-9:     # lo que se ve en la tabla
            return None
    return pares


def _margen_de_la_fila(f: Factura, base, pct) -> float:
    """El margen ámbar de la cuota de la fila: el redondeo por líneas de su
    base. Si suma líneas juntadas que se conocen (y la base es la suya), no
    más de lo que puede apartar de base×% el redondeo de esas líneas,
    agrupadas como sea: con 40 líneas de 500 € al 21 % (cuotas justas), nada,
    y 1 € de más en la cuota escrita no es «redondeo»."""
    margen = _margen_redondeo(base)
    lineas = getattr(f, "lineas_leidas", None)
    bases = [linea[0] for linea in lineas or () if linea[0] is not None]
    if not bases or abs(math.fsum(bases) - base) > 0.005 + 1e-9:
        return margen
    redondeo = math.fsum(abs(b * pct / 100.0 - round(b * pct / 100.0, 2))
                         for b in bases)
    return min(margen, redondeo + 0.005 + 1e-9)


def _cada_linea_juntada(pares, pct, cuota, iva, marcar_revisar,
                        marcar_error) -> None:
    """Lo que decía la 1.25 de cada línea juntada, cuando iba en su fila (con
    el tipo de la fila: si se corrige, vale para todas). Así la fila no tapa
    una línea en rojo porque otra la compense o porque se aparte menos que
    el margen de la suma, ni la pone en rojo por sumar las del redondeo."""
    sin_base, sin_cuota, mal, redondeo = [], [], [], []
    for base, leida in pares:
        if base is None:
            sin_base.append(leida)
        elif leida is None:
            sin_cuota.append(base)
        else:
            calculada = round(base * pct / 100.0, 2)
            diferencia = abs(leida - calculada)
            if diferencia > TOLERANCIA and (
                    not iva or diferencia > _margen_redondeo(base)):
                mal.append((base, leida, calculada))
            elif diferencia > TOLERANCIA:
                redondeo.append(base)
    n = len(pares)
    de = f"de las {n} líneas juntadas en esta fila"
    if iva:
        if sin_base:
            marcar_error(f"Falta la base imponible en {len(sin_base)} {de}: "
                         "compruébelas con el documento.", "base_iva")
        if sin_cuota:
            marcar_error(f"Falta la cuota de IVA en {len(sin_cuota)} {de} (la "
                         f"de base {sin_cuota[0]}): compruébelas con el "
                         "documento.", "cuota_iva")
        if mal:
            marcar_error(f"Cuota IVA descuadra en {len(mal)} {de}: la de base "
                         f"{mal[0][0]} lleva {mal[0][1]} pero base×% = "
                         f"{mal[0][2]}", "cuota_iva", "base_iva", "pct_iva")
        if redondeo:
            marcar_revisar(
                f"La cuota de IVA ({cuota}) suma {n} líneas juntadas, y en "
                f"{len(redondeo)} de ellas se aparta unos céntimos de base×%: "
                "suele ser el redondeo por líneas. Compruébela.", "cuota_iva")
        return
    if sin_base or sin_cuota:
        marcar_error(f"Recargo de equivalencia incompleto en "
                     f"{len(sin_base) + len(sin_cuota)} {de}: compruébelas con "
                     "el documento.", "base_requiv", "pct_requiv", "cuota_requiv")
    if mal:
        marcar_error(f"Cuota del recargo descuadra en {len(mal)} {de}: la de "
                     f"base {mal[0][0]} lleva {mal[0][1]} pero base×% = "
                     f"{mal[0][2]}", "cuota_requiv")


def trimestre_de(dia: date) -> int:
    return (dia.month - 1) // 3 + 1


# Un gasto: la factura llega unas semanas después de la entrega (el albarán
# del 28 de septiembre facturado el 2 de octubre) y el IVA se deduce cuando
# se recibe la factura (art. 99 de la Ley del IVA): eso no es para avisar.
DIAS_GASTO_ANTERIOR = 45
# La operación unos días después de la factura (se factura al pedir, se
# entrega a los pocos días) tampoco.
DIAS_POSTERIOR = 5


def aviso_fecha_operacion(fecha, fecha_operacion, tipo: str | None = None) -> str:
    """Por qué hay que mirar la fecha de operación, o "" si no hay motivo.

    La fecha de operación sale al Excel (columna «Fecha Oper.») y hasta la
    1.26.4 no se veía en ningún sitio: un año mal leído (28/12/2025 en una
    factura de enero de 2027) llegaba a Aplifisa sin que nadie lo viera.
    Puede ser verdad (la factura de enero de una entrega de diciembre): por
    eso es un aviso para comprobar, no un error.

    Se avisa de menos que en la primera 1.27, que marcaba casi todas las de
    suministros (un aviso que sale siempre se deja de leer):
      - de otro año: siempre;
      - de otro trimestre: en un INGRESO siempre (manda el devengo, art. 75);
        en un GASTO solo si es más de 45 días anterior a la factura;
      - posterior a la factura: solo si pasa de 5 días.
    `tipo`: "gasto" o "venta"; sin saberlo, como un ingreso (lo estricto).
    """
    if not fecha_operacion:
        return ""
    operacion = fecha_operacion_de(fecha_operacion)
    dia = fecha_de(fecha) if fecha else None
    arreglo = ("Compruebe las dos con el documento; la de operación se "
               "corrige o se vacía en la ficha de la factura.")
    if operacion is None:
        return (f"No se entiende la fecha de operación «{fecha_operacion}» "
                f"(la de la factura es {fecha}). {arreglo}")
    if dia is None or operacion == dia:
        return ""
    if operacion.year != dia.year:
        que = "es de otro año que"
    elif trimestre_de(operacion) != trimestre_de(dia) and (
            tipo != "gasto"
            or (dia - operacion).days > DIAS_GASTO_ANTERIOR):
        que = "es de otro trimestre que"
    elif (operacion - dia).days > DIAS_POSTERIOR:
        que = "es posterior a"
    else:
        return ""
    return (f"La fecha de operación ({fecha_operacion}) {que} la de la "
            f"factura ({fecha}). {arreglo}")


def porcentaje(v) -> str:
    """21, 10, 5,2... como se escribe, sin ceros de sobra."""
    v = float(v)
    return str(int(v)) if v.is_integer() else f"{v:g}".replace(".", ",")


def validar(f: Factura, tipo: str | None = None) -> Resultado:
    """`tipo`: "gasto" o "venta", si se sabe (solo cambia de qué se avisa en
    la fecha de operación)."""
    msgs: List[str] = []
    estado = OK

    def marcar_revisar(m, *campos):
        nonlocal estado
        msgs.append(Incidencia(m, campos, REVISAR))
        if estado == OK:
            estado = REVISAR

    def marcar_error(m, *campos):
        nonlocal estado
        msgs.append(Incidencia(m, campos, ERROR))
        estado = ERROR

    # Campos obligatorios en Aplifisa: Justificante/Fra.Proveedor, Fecha,
    # Concepto y Nombre. Si falta alguno, el registro da error al importar.
    dia = fecha_de(f.fecha) if f.fecha else None
    if not f.fecha:
        marcar_error("Falta la fecha (obligatorio)", "fecha")
    elif dia is None:
        # Fecha ilegible: Aplifisa la rechazaria y ademas delata una mala
        # lectura de la factura entera.
        marcar_error(f"No se entiende la fecha «{f.fecha}»: "
                     f"debe ser dd/mm/aaaa", "fecha")
    else:
        hoy = _hoy()
        if dia > hoy:
            # Una factura no puede estar fechada en el futuro: es un año o un
            # mes mal leido (2026 -> 2028, 03 -> 08).
            marcar_error(f"Fecha futura: {f.fecha} es posterior a hoy. "
                         "Casi seguro que el año o el mes están mal leídos",
                         "fecha")
        # Una fecha antigua NO se marca: en un requerimiento las facturas
        # son de cualquier año y todas valen (criterio del usuario).
        motivo = aviso_fecha_operacion(
            f.fecha, f.fecha_operacion,
            getattr(f, "tipo_revision", None) or tipo)
        if motivo:
            # Va a la columna «Fecha Oper.» del Excel y no tiene columna en
            # la tabla: se ve y se corrige (o se vacía) en la ficha.
            marcar_revisar(motivo, "fecha_operacion", "fecha")
    if not f.num_factura:
        marcar_error("Falta el nº de factura (obligatorio)", "num_factura")
    if not f.nombre:
        marcar_error("Falta el nombre (obligatorio)", "nombre")
    elif tiene_invisibles(f.nombre):
        # Suele ser una letra con tilde que llegó mal («JOS?» por «JOSÉ»): al
        # exportar se quita el carácter y el nombre quedaría sin esa letra.
        from .texto import visible
        marcar_revisar(f"El nombre «{visible(f.nombre)}» trae un carácter que "
                       "no se ve (·), casi siempre una letra con tilde mal "
                       "leída. Escríbalo bien: el programa lo recordará para "
                       "las próximas.", "nombre")
    if not f.concepto:
        marcar_error("Falta el concepto (obligatorio)", "concepto")
    else:
        marcar_revisar_concepto(
            f, lambda m: marcar_revisar(m, "concepto", "subclave"))

    # NIF: sin NIF o que no valida -> revisar (puede ser OCR o NIF extranjero),
    # no bloquea, pero avisa para que se compruebe con el motivo exacto.
    if not f.nif:
        marcar_revisar("Falta el NIF", "nif")
    else:
        clase = clasificar_nif(f.nif)
        if clase == "es_prefijo":
            marcar_revisar(f"NIF con prefijo ES de operador intracomunitario "
                           f"({f.nif}): en Aplifisa se registra sin «ES»",
                           "nif")
        elif clase == "ue":
            marcar_revisar(f"NIF extranjero de la UE ({f.nif}): su dígito de "
                           "control no se puede comprobar. Revise la factura "
                           "(posible operación intracomunitaria)", "nif")
        elif clase == "invalido":
            marcar_revisar(f"NIF/CIF dudoso (no pasa el digito de control): "
                           f"{f.nif}", "nif")

    # Un importe imposible (de una sesión de antes de la 1.26: ahora no se
    # deja entrar) no puede salir en verde: con NaN ninguna cuenta descuadra.
    for campo, nombre in CAMPOS_IMPORTE_IMPOSIBLE.items():
        valor = getattr(f, campo, None)
        if isinstance(valor, (int, float)) and not isinstance(valor, bool) \
                and not importe_posible(valor):
            # Un entero de miles de cifras ni se puede escribir con repr().
            leido = f"{valor:.6g}" if isinstance(valor, float) else "un número enorme"
            marcar_error(f"Importe imposible en {nombre} ({leido}): escriba el "
                         "de la factura.", campo)

    # Verde significa que están presentes todos los importes necesarios para
    # el flujo rutinario. Antes, al faltar todos, no se ejecutaba ninguna
    # comprobación aritmética y la fila podía parecer correcta.
    if f.base_iva is None:
        marcar_error("Falta la base imponible", "base_iva")
    if f.total_impreso is None:
        marcar_error("Falta el total de la factura", "total_impreso")
    if not f.es_suplido and not f.iva_incluido_en_base:
        if f.pct_iva is None:
            marcar_error("Falta el tipo de IVA", "pct_iva")
        if f.cuota_iva is None:
            marcar_error("Falta la cuota de IVA", "cuota_iva")

    # Un tipo que no existe en España delata una mala lectura aunque la cuota
    # cuadre con él (la IA puede leer mal el tipo Y calcular la cuota).
    if f.pct_iva is not None and round(abs(float(f.pct_iva)), 2) \
            not in TIPOS_IVA_VALIDOS:
        marcar_error(f"Tipo de IVA {porcentaje(abs(f.pct_iva))}% no existe en "
                     "España (21, 10, 5, 4, 2 o 0): revise el tipo leído",
                     "pct_iva")
    elif f.pct_iva is not None and dia is not None:
        vigencia = VIGENCIA_IVA.get(round(abs(float(f.pct_iva)), 2))
        devengo = (fecha_operacion_de(f.fecha_operacion)
                   if f.fecha_operacion else None) \
            or dia
        if vigencia and not vigencia[0] <= devengo <= vigencia[1]:
            marcar_revisar(f"El IVA del {porcentaje(abs(f.pct_iva))}% solo se "
                           f"aplicó {vigencia[2]}, y la operación es del "
                           f"{devengo:%d/%m/%Y}: revise el tipo leído.",
                           "pct_iva")

    # Doble lectura: cada dato en el que los dos modelos no coinciden se
    # revisa con los dos valores a la vista. No se elige ninguno en silencio.
    for d in getattr(f, "discrepancias", ()) or ():
        campo = d.get("campo_factura") or ""
        marcar_revisar(d.get("texto") or f"Doble lectura: {d.get('etiqueta')} "
                       "no coincide", *((campo,) if campo else ()))

    confianza = str(f.confianza_ia or "").strip().lower()
    if confianza in {"media", "baja"}:
        marcar_revisar(
            f"Confianza de lectura {confianza}: compare los datos con el PDF")
    motivo = str(f.tratamiento_manual or "").strip()
    if motivo:
        # Ya no se aparta de la exportación (eso dejaba facturas sin
        # registrar): se mira en ámbar y sale con «Marcar revisada».
        marcar_revisar(texto_motivo_revision(motivo, f))

    # Aritmetica del IVA: cuota = base * % / 100
    if f.base_iva is not None and f.pct_iva is not None:
        leidas = _lineas_leidas(f, f.base_iva, f.cuota_iva, 1)
        esperada, de = (None, "") if f.cuota_iva is None or leidas else \
            _cuota_esperada(f, f.base_iva, f.pct_iva, f.cuota_iva,
                            getattr(f, "redondeo_lineas_iva", 0.0))
        if f.cuota_iva is None:
            marcar_revisar("Falta la cuota de IVA", "cuota_iva")
        elif leidas:
            _cada_linea_juntada(leidas, f.pct_iva, f.cuota_iva, True,
                                marcar_revisar, marcar_error)
        elif abs(f.cuota_iva - esperada) > TOLERANCIA and abs(
                f.cuota_iva - esperada) <= _margen_de_la_fila(f, f.base_iva,
                                                               f.pct_iva):
            # Una factura grande que redondea el IVA línea a línea se aparta
            # unos céntimos de base×%: es la cuota impresa, no un error (antes
            # quedaba en rojo sin salida y había que teclear otra cuota).
            marcar_revisar(
                f"La cuota de IVA ({f.cuota_iva}) difiere en "
                f"{abs(f.cuota_iva - esperada):.2f} € de {de} ({esperada}): "
                "suele ser el redondeo por líneas. Compruébela.", "cuota_iva")
        elif abs(f.cuota_iva - esperada) > TOLERANCIA:
            marcar_error(
                f"Cuota IVA descuadra: {f.cuota_iva} pero {de} = {esperada}",
                "cuota_iva", "base_iva", "pct_iva")

    # Si aparece parte de un impuesto, tienen que estar sus tres piezas. Un
    # dato parcial no se puede interpretar de forma segura como cero.
    irpf = (f.base_irpf, f.pct_irpf, f.cuota_irpf)
    if any(v is not None for v in irpf) and not all(v is not None for v in irpf):
        marcar_error("IRPF incompleto: faltan base, porcentaje o cuota",
                     "base_irpf", "pct_irpf", "cuota_irpf")
    recargo = (f.base_requiv, f.pct_requiv, f.cuota_requiv)
    if any(v is not None for v in recargo) and not all(v is not None for v in recargo):
        marcar_error("Recargo de equivalencia incompleto",
                     "base_requiv", "pct_requiv", "cuota_requiv")

    # Recargo de equivalencia: su tipo lo fija el del IVA, y la cuota sale de
    # la base. Un recargo mal leido no descuadra siempre el total (son céntimos),
    # asi que hay que comprobarlo aparte.
    if f.pct_requiv is not None and f.pct_iva is not None:
        validos = RECARGO_DE_IVA.get(round(float(f.pct_iva), 2))
        if validos and all(abs(f.pct_requiv - v) > 0.01 for v in validos):
            esperado = f"{porcentaje(validos[0])}%" + "".join(
                f" (o {porcentaje(v)}% en el tabaco)" for v in validos[1:])
            marcar_revisar(
                f"El recargo del {porcentaje(f.pct_iva)}% de IVA es "
                f"{esperado}, no {porcentaje(f.pct_requiv)}%",
                "pct_requiv")
    if f.base_requiv is not None and f.pct_requiv is not None:
        if f.cuota_requiv is None:
            marcar_revisar("Falta la cuota del recargo de equivalencia",
                           "cuota_requiv")
        elif leidas := _lineas_leidas(f, f.base_requiv, f.cuota_requiv, 2):
            _cada_linea_juntada(leidas, f.pct_requiv, f.cuota_requiv, False,
                                marcar_revisar, marcar_error)
        else:
            esperada, de = _cuota_esperada(
                f, f.base_requiv, f.pct_requiv, f.cuota_requiv,
                getattr(f, "redondeo_lineas_requiv", 0.0))
            if abs(f.cuota_requiv - esperada) > TOLERANCIA:
                marcar_error(
                    f"Cuota del recargo descuadra: {f.cuota_requiv} pero "
                    f"{de} = {esperada}", "cuota_requiv")

    # Aritmetica del IRPF
    if f.base_irpf is not None and f.pct_irpf is not None and f.cuota_irpf is not None:
        esperada = round(f.base_irpf * f.pct_irpf / 100.0, 2)
        if abs(f.cuota_irpf - esperada) > TOLERANCIA:
            marcar_error(
                f"Cuota IRPF descuadra: {f.cuota_irpf} pero base×% = {esperada}",
                "cuota_irpf")
    if f.pct_irpf and round(abs(float(f.pct_irpf)), 2) not in TIPOS_IRPF:
        marcar_revisar(f"Retención del {porcentaje(abs(f.pct_irpf))}%: no es un "
                       "tipo de retención (1, 2, 7, 15, 19, 24…): revise el "
                       "tipo leído.", "pct_irpf")
    # La retención va sobre la misma base que el IVA (la del profesional, el
    # alquiler…). Con varias líneas o por el total no se puede comparar.
    if (f.cuota_irpf and f.base_irpf is not None and f.base_iva is not None
            and f.lineas_factura == 1 and not f.iva_incluido_en_base
            and not f.es_suplido
            and abs(abs(f.base_irpf) - abs(f.base_iva)) > TOLERANCIA):
        marcar_revisar(f"La base de la retención ({f.base_irpf}) no es la base "
                       f"imponible ({f.base_iva}): compruébela.", "base_irpf")

    # Cuadre con el total impreso: si no cuadra puede haber suplidos, retencion
    # o financiacion (ej. moviles a plazos) que no son base imponible -> revisar,
    # no bloquea (la base y la cuota pueden ser correctas para el impuesto).
    # Solo tiene sentido si la fila ES la factura entera: con varios tipos de IVA
    # cada fila es un trozo y nunca cuadraria sola (el cuadre lo hace construir).
    if f.total_impreso is not None and f.base_iva is not None and f.lineas_factura == 1:
        # Abono leido a medias: los proveedores que ponen el signo detras
        # ("15,51-" = -15,51) despistan y se pierde el menos por el camino.
        # Registrar un abono en positivo COBRA lo que habia que devolver.
        if (f.total_impreso < 0) != (f.base_iva < 0):
            marcar_error(
                f"El signo no cuadra: el total es {f.total_impreso} y la base "
                f"{f.base_iva}. ¿Es un abono/devolución? En un abono TODOS los "
                f"importes van en negativo.", "total_impreso", "base_iva"
            )
        calculado = cuadre_de(f)
        if abs(calculado - f.total_impreso) > TOLERANCIA:
            marcar_revisar(
                f"El total no cuadra: factura pone {f.total_impreso}, "
                f"base+cuota+suplidos−retención = {calculado} "
                f"(¿falta algún suplido/retención/financiación?)",
                "total_impreso"
            )

    return Resultado(estado=estado, mensajes=msgs)


def texto_motivo_revision(motivo: str, f: Optional[Factura] = None) -> str:
    """El aviso ámbar de una factura que antes se apartaba como «manual»."""
    if motivo.startswith("Sustituida"):
        return (f"{motivo}: si es la factura anterior, elimínela del lote "
                "(botón Eliminar); si no lo es, pulse «Marcar revisada».")
    if motivo == "Factura con suplido":
        return ("Factura con suplido: el suplido va como otra línea sin IVA. "
                "Compruébelo con el documento y pulse «Marcar revisada».")
    if motivo == "Bien de inversión":
        if f is not None and str(f.concepto or "").strip() == "200":
            return ("Posible bien de inversión: va a la 200 (se amortiza, y su "
                    "IVA va en las casillas de bienes de inversión del 303). Si "
                    "es un gasto corriente, ponga su cuenta; si no, pulse "
                    "«Marcar revisada».")
        return ("Posible bien de inversión: compruebe la cuenta con el "
                "documento y pulse «Marcar revisada».")
    if motivo == "Marcada por el usuario":
        return ("La apartó usted para gestión manual en una versión anterior: "
                "compruébela y pulse «Marcar revisada» para exportarla.")
    return f"{motivo}: compruébela con el documento y pulse «Marcar revisada»."


def cuadre_de(f: Factura) -> float:
    """Base + IVA + recargo + suplidos − retención de una fila."""
    return round((f.base_iva or 0) + (f.cuota_iva or 0)
                 + (f.cuota_requiv or 0) + (f.suplidos or 0)
                 - (f.cuota_irpf or 0), 2)


def encontrar_duplicados(facturas: List[Factura]) -> Dict[int, int]:
    """Facturas repetidas dentro del lote: {fila duplicada: fila original}.

    Misma factura = mismo nº + NIF + base + tipo de IVA. El tipo entra en la
    clave porque una factura con varios tipos de IVA son VARIAS filas con el
    mismo nº y NIF, y si dos de sus lineas tuvieran la misma base se marcarian
    como duplicadas sin serlo.
    """
    vistos: Dict[tuple, int] = {}
    dups: Dict[int, int] = {}
    for i, f in enumerate(facturas):
        clave = (
            (f.num_factura or "").strip().upper(),
            (f.nif or "").strip().upper(),
            round(f.base_iva or 0, 2),
            round(f.pct_iva or 0, 2),
        )
        if not any(clave):
            continue          # fila vacia: no se compara
        if clave in vistos:
            dups[i] = vistos[clave]
        else:
            vistos[clave] = i
    return dups


# --------------------------------------------------- huecos en la numeracion
# El alimentador arrastra a veces dos hojas pegadas y de esa factura NO se
# entera nadie: no da error, simplemente no esta. Si un mismo emisor lleva una
# serie seguida, un salto en la numeracion delata la hoja que falta.
#
# El numero de serie puede ir en cualquier sitio ("01/25", "F-2025-014",
# "A25/7"), asi que la factura se parte en trozos de texto y numeros, se
# agrupan las que comparten la misma forma, y se mira el unico numero que
# cambia entre ellas: ese es el contador.
MINIMO_SERIE = 3        # con menos de 3 no hay serie que valga
MAXIMO_HUECO = 12       # un salto enorme suele ser otra serie, no una perdida
# Más cifras que esto no es un contador (int() de miles de cifras incluso
# falla en Python 3.11+). Ojo: «2026000123» (año + contador) tiene 10 y es
# una serie de verdad; un número desbocado lo aparta _tramo_mayor.
MAX_CIFRAS_CONTADOR = 30


def _faltan(vistos: set, menor: int, mayor: int):
    """Los números que faltan entre `menor` y `mayor`, o None si son más de
    MAXIMO_HUECO (otra serie, o un número mal leído).

    Se cuentan antes de listarlos: un número de diez cifras en la serie
    obligaba a recorrer miles de millones y agotaba la memoria.
    """
    dentro = sum(1 for n in vistos if menor <= n <= mayor)
    if (mayor - menor + 1) - dentro > MAXIMO_HUECO:
        return None
    return [n for n in range(menor, mayor) if n not in vistos]


def _tramo_mayor(numeros: set) -> set:
    """Los números del tramo seguido (saltos de hasta MAXIMO_HUECO) con más
    facturas: un número mal leído o de otra serie queda fuera sin apartar
    los buenos por tener muchas cifras."""
    tramos, actual = [], []
    for n in sorted(numeros):
        if actual and n - actual[-1] > MAXIMO_HUECO + 1:
            tramos.append(actual)
            actual = []
        actual.append(n)
    if actual:
        tramos.append(actual)
    return set(max(tramos, key=len)) if tramos else set()


def _trozos(num_factura: str):
    """'01/25' -> (('', '/', ''), ('01', '25')): la forma y los numeros."""
    partes = re.split(r"(\d+)", str(num_factura or "").strip().upper())
    if len(partes) < 3:            # sin ningun numero: no hay serie posible
        return None
    texto = tuple(partes[0::2])
    numeros = tuple(partes[1::2])
    return texto, numeros


def _huecos_de_serie(identidad, texto, cuantos, por_numero,
                      ventas_anteriores=()):
    """Los números que faltan en UNA serie (ya escritos como en la factura)
    y de quién es, o None si no es una serie o no le falta nada."""
    entradas = list(por_numero.values())
    if len(entradas) < MINIMO_SERIE:
        return None
    # El contador es el unico hueco numerico que cambia (el resto suele ser
    # el año o el codigo de serie, y tiene que quedarse igual).
    cambian = [i for i in range(cuantos)
               if len({numeros[i] for numeros, _ in entradas}) > 1]
    if len(cambian) != 1:
        return None
    col = cambian[0]
    vistos = _tramo_mayor({int(numeros[col]) for numeros, _ in entradas
                           if len(numeros[col]) <= MAX_CIFRAS_CONTADOR})
    if len(vistos) < MINIMO_SERIE:
        return None
    if identidad == "__SERIE_INGRESOS__":
        # Las ventas ya exportadas de esta misma serie: las que caen dentro
        # del tramo del lote no faltan, y la última de antes es el punto
        # de partida (si falta la primera del trimestre, se ve).
        modelo_serie = entradas[0][0]
        de_la_serie = []
        for numero in ventas_anteriores:
            trozos = _trozos(numero)
            if not trozos or trozos[0] != texto or len(trozos[1]) != cuantos:
                continue
            otros = [p for i, p in enumerate(trozos[1]) if i != col]
            if otros != [p for i, p in enumerate(modelo_serie) if i != col]:
                continue
            if len(trozos[1][col]) > MAX_CIFRAS_CONTADOR:
                continue
            de_la_serie.append(int(trozos[1][col]))
        menor, mayor = min(vistos), max(vistos)
        vistos |= {n for n in de_la_serie if menor <= n <= mayor}
        antes = [n for n in de_la_serie if n < menor]
        if antes:
            con_anterior = vistos | {max(antes)}
            # Muy lejos: es otra cosa (otra serie, un año entero).
            if _faltan(con_anterior, min(con_anterior), mayor) is not None:
                vistos = con_anterior
    faltan = _faltan(vistos, min(vistos), max(vistos))
    if not faltan:
        return None
    modelo, quien = next(e for e in entradas
                         if len(e[0][col]) <= MAX_CIFRAS_CONTADOR
                         and int(e[0][col]) in vistos)
    ancho = len(modelo[col])

    def escribir(n):
        partes = list(modelo)
        partes[col] = f"{n:0{ancho}d}"
        return "".join(t + p for t, p in zip(texto, partes)) + texto[-1]

    return [escribir(n) for n in faltan[:8]], quien


def huecos_de_numeracion(facturas: List[Factura], tipos: List[str] | None = None,
                         cliente_nombre: str = "",
                         ventas_anteriores=()) -> List[str]:
    """Numeros que faltan en una serie seguida del mismo emisor.

    Devuelve avisos ya escritos. Es un AVISO, no un error: puede que esa
    factura simplemente no la haya traido el cliente.

    En los gastos, el emisor es la contraparte guardada en ``Factura`` y cada
    proveedor lleva su serie. En los ingresos ocurre al reves: el emisor es el
    cliente de la asesoria, mientras ``Factura.nombre`` es cada comprador. Por
    eso todas las ventas del lote se comprueban juntas, no comprador a
    comprador. Las varias lineas de IVA de un mismo apunte cuentan una vez.

    `ventas_anteriores`: los numeros de las ventas ya exportadas del cliente
    (del registro). La ultima de la misma serie se toma como punto de
    partida: asi se ve que falta la primera del trimestre (antes, solo los
    huecos dentro del lote abierto).
    """
    series: Dict[tuple, Dict[str, tuple]] = {}
    # Las mismas series, partidas por el año de la fecha (ver más abajo).
    por_anio: Dict[tuple, Dict[object, Dict[str, tuple]]] = {}
    for indice, f in enumerate(facturas):
        trozos = _trozos(f.num_factura)
        if not trozos:
            continue
        texto, numeros = trozos
        tipo = tipos[indice] if tipos and indice < len(tipos) else ""
        es_venta = tipo in ("venta", "ingreso")
        if es_venta:
            identidad = "__SERIE_INGRESOS__"
            quien = cliente_nombre or "la serie de ingresos del cliente"
        else:
            identidad = (f.nif or f.nombre or "").strip().upper()
            quien = f.nombre or ""
        clave = (identidad, texto, len(numeros))
        numero_completo = str(f.num_factura or "").strip().upper()
        series.setdefault(clave, {}).setdefault(
            numero_completo, (numeros, quien))
        dia = fecha_de(f.fecha) if f.fecha else None
        por_anio.setdefault(clave, {}).setdefault(
            dia.year if dia else None, {}).setdefault(
            numero_completo, (numeros, quien))

    def aviso(cuales, quien):
        return (f"FALTA la factura {', '.join(cuales)} de "
                f"{quien or 'este emisor'}: la numeración salta. ¿Se han "
                f"quedado hojas pegadas en el alimentador o sin traer?")

    avisos = []
    for clave, por_numero in series.items():
        dichos = set()
        hallado = _huecos_de_serie(*clave, por_numero, ventas_anteriores)
        if hallado:
            dichos.update(hallado[0])
            avisos.append(aviso(*hallado))
        # Con el cambio de año en el lote (el taco de diciembre con ventas de
        # enero), la serie entera deja de serlo: en «2026/098 … 2027/001»
        # cambian el año y el contador, y una numeración que reinicia tiene
        # dos tramos. Para que enero no apague los huecos de diciembre, cada
        # año de la fecha se mira también por separado (sin repetir lo dicho).
        anios = por_anio.get(clave, {})
        if len(anios) < 2:
            continue
        for anio in sorted(anios, key=lambda a: (a is None, a or 0)):
            hallado = _huecos_de_serie(*clave, anios[anio], ventas_anteriores)
            # Un número que sí está en el lote con fecha de otro año (la 97
            # fechada el 2 de enero entre las de diciembre) no falta.
            nuevos = [n for n in (hallado[0] if hallado else ())
                      if n not in dichos and n not in por_numero]
            if nuevos:
                dichos.update(nuevos)
                avisos.append(aviso(nuevos, hallado[1]))
    return avisos
