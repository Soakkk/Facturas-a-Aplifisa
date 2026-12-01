"""La campaña de un trimestre, cliente a cliente: qué se ha exportado ya.

En enero se llevan muchos clientes seguidos. Esto junta, sin nada de
pantalla, lo que enseña el panel «Campaña»: los clientes conocidos y, de
cada uno, cuántas facturas de gastos y de ingresos del trimestre han salido
ya en un Excel y cuándo fue la última vez. Solo lee: del registro de
facturas, del directorio de la suite y de las fichas de clientes.

«Exportado» es que el Excel salió de este programa; si está importado en
Aplifisa no se sabe aquí (eso lo dice el cuadre con su listado).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

from . import clientes, registro_facturas, suite
from .validacion import fecha_de


def trimestre_anterior(hoy: Optional[date] = None) -> Tuple[int, int]:
    """(ejercicio, trimestre) del trimestre anterior al de hoy: el que se
    presenta ahora (en enero, el 4T del año pasado)."""
    hoy = hoy or date.today()
    trimestre = (hoy.month - 1) // 3 + 1
    return (hoy.year - 1, 4) if trimestre == 1 else (hoy.year, trimestre - 1)


def clientes_conocidos() -> List[Tuple[str, str]]:
    """[(NIF, nombre)] por orden de nombre: los del directorio de la suite,
    los que tienen ficha confirmada o un régimen puesto, y los que tienen
    facturas en el registro. Solo con NIF (los regímenes van por NIF)."""
    nombres: Dict[str, str] = {}
    for nif, nombre in registro_facturas.clientes():
        if nif:
            nombres[nif] = nombre
    for nif, ficha in clientes._leer_todo().items():
        if not isinstance(ficha, dict):
            continue
        if ficha.get("confirmado") or ficha.get("regimen_recargo") \
                or ficha.get("regimen_irpf") or nif in nombres:
            nombres[nif] = clientes.nombre_guardado(nif) or nombres.get(nif, "")
    for nif, nombre in suite.nombres_por_nif().items():
        if nif:
            nombres[nif] = nombre or nombres.get(nif, "")
    return sorted(nombres.items(), key=lambda par: (par[1].upper() or "~", par[0]))


@dataclass
class Exportado:
    """Lo exportado de un tipo (gastos o ingresos) de un cliente."""
    facturas: int = 0
    ultima: str = ""          # ISO del momento de la última exportación

    @property
    def texto(self) -> str:
        if not self.facturas:
            return "sin nada"
        try:
            dia = datetime.fromisoformat(self.ultima).strftime("%d/%m/%Y")
        except ValueError:
            dia = "?"
        return f"{self.facturas} · {dia}"


def exportado(ejercicio: int, trimestre: Optional[int] = None
              ) -> Dict[str, Dict[str, Exportado]]:
    """{NIF: {"gasto": Exportado, "venta": Exportado}} de las facturas de ese
    trimestre (por su fecha; `None`: el año entero)."""
    salida: Dict[str, Dict[str, Exportado]] = {}
    for nif, tipo, fecha, cuando in registro_facturas.exportadas_del_ejercicio(
            ejercicio):
        if trimestre:
            dia = fecha_de(fecha)
            if not dia or (dia.month - 1) // 3 + 1 != trimestre:
                continue
        apunte = salida.setdefault(
            nif, {"gasto": Exportado(), "venta": Exportado()})[tipo]
        apunte.facturas += 1
        apunte.ultima = max(apunte.ultima, cuando)
    return salida
