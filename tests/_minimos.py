"""Para cuando un panel pide más ancho del que hay: quién lo pide.

En Windows los mínimos salen distintos que en Linux; sin el desglose, del
fallo solo se sabía el número.
"""

from PySide6.QtWidgets import QApplication, QWidget


def desglose(raiz, cuantos=25) -> str:
    """Las piezas visibles que más ancho mínimo piden, de mayor a menor."""
    from PySide6.QtGui import QFontInfo, QFontMetrics
    fuente = QApplication.font()
    lineas = [f"letra real: {QFontInfo(fuente).family()}; «Todas las facturas» mide "
              f"{QFontMetrics(fuente).horizontalAdvance('Todas las facturas')} px",
              f"letra: {fuente.family()} {fuente.pointSizeF()}pt/"
              f"{fuente.pixelSize()}px, estilo {QApplication.style().objectName()}"]
    piezas = []
    for w in [raiz, *raiz.findChildren(QWidget)]:
        if not w.isVisibleTo(raiz) and w is not raiz:
            continue
        pide = max(w.minimumSizeHint().width(), w.minimumWidth())
        texto = ""
        for leer in ("text", "currentText", "placeholderText", "title"):
            try:
                texto = str(getattr(w, leer)())[:40]
            except Exception:
                continue
            if texto:
                break
        fondo = 0
        padre = w
        while padre is not None and padre is not raiz:
            padre = padre.parentWidget()
            fondo += 1
        piezas.append((pide, fondo, type(w).__name__, w.objectName(), w.width(), texto))
    piezas.sort(key=lambda p: (-p[0], p[1]))
    for pide, fondo, clase, nombre, ancho, texto in piezas[:cuantos]:
        lineas.append(f"  pide {pide:5d} (mide {ancho:5d}) nivel {fondo} "
                      f"{clase} «{nombre}» {texto!r}")
    return "\n".join(lineas)
