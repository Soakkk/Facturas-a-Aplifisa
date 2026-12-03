from facturas_excel import notas_version


def test_notas_se_marcan_como_vistas(monkeypatch):
    datos = {}
    monkeypatch.setattr(notas_version.ajustes, "leer",
                        lambda clave, defecto=None: datos.get(clave, defecto))
    monkeypatch.setattr(notas_version.ajustes, "guardar",
                        lambda clave, valor: datos.__setitem__(clave, valor))

    assert not notas_version.ya_vistas("1.13.0")
    notas_version.marcar_vistas("1.13.0")
    assert notas_version.ya_vistas("1.13.0")
    assert "Cola para lotes grandes" in notas_version.contenido("1.13.0")


def test_la_1_26_1_cuenta_lo_de_la_estimacion_directa():
    """Corta y en su idioma: qué cambia, que se pregunta una vez por cliente
    y que lo ya importado como «Sólo IVA» no cambia solo."""
    texto = notas_version.contenido("1.26.1")
    assert "IRPF/IVA" in texto and "Sólo IVA" in texto
    assert "primera vez" in texto and "Régimen de IRPF de este cliente" in texto
    assert "no cambia solo" in texto


def test_la_1_26_2_cuenta_lo_del_nif_con_es():
    """Corta: el NIF español con «ES» delante se quita solo (para que
    Aplifisa reconozca al proveedor y lo deje como interior) y los de otros
    países de la UE siguen avisando."""
    texto = notas_version.contenido("1.26.2")
    assert "ESB12345674" in texto and "B12345674" in texto
    assert "interior" in texto and "otros países de la UE" in texto


def test_la_1_26_3_cuenta_lo_de_las_emitidas_al_reves():
    texto = notas_version.contenido("1.26.3")
    assert "INGRESO LEÍDO AL REVÉS" in texto and "N.I.F." in texto


def test_la_1_26_4_cuenta_los_arreglos_de_la_tabla():
    """En su idioma y corta: lo que nota al trabajar (selección con filtro,
    orden del Excel, «exportadas», transportista sociedad, avisos al vaciar,
    registro) y que las versiones de las piezas van fijadas."""
    texto = notas_version.contenido("1.26.4")
    for dicho in ("filtro", "orden del PDF escaneado", "exportadas",
                  "sociedad de transportes", "Vaciar todo", "Registro",
                  "recargo de equivalencia", "mismas", "versiones probadas"):
        assert dicho in " ".join(texto.split()), dicho
    assert len(texto) < 2200


def test_la_1_27_cuenta_lo_de_la_campana():
    """Lo que cambia para enero, en su idioma: el cambio de año, pasar de un
    cliente a otro y qué hace el programa cuando Gemini tarda."""
    texto = " ".join(notas_version.contenido("1.27.0").split())
    for dicho in ("Dejar fuera las de 2027", "fecha de operación", "4T",
                  "Siguiente cliente", "Campaña", "GASTOS_4T-2026",
                  "Todos los motivos", "Esperando a Gemini", "Ingresos"):
        assert dicho in texto, dicho


def test_la_1_27_1_cuenta_el_repaso_de_la_pantalla():
    from facturas_excel import __version__
    assert __version__ == "1.27.1"
    texto = " ".join(notas_version.contenido(__version__).split())
    for dicho in ("filtros", "Limpiar filtros", "Exportar a Aplifisa",
                  "desplegables", "ningún atajo"):
        assert dicho in texto, dicho
