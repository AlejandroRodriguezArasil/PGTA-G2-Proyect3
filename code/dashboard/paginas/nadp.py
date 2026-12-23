"""
nadp.py

Página NADP 24L: procedimiento de reducción de ruido de los despegues por la 24L (nadp_24L.csv).
    - indicadores: % NADP 1 / NADP 2, umbral usado, mediana de la IAS a 800 y a 3000 ft y cuántos NA;
    - histograma de la diferencia de IAS con el umbral y las dos zonas rotuladas;
    - IAS a 800 ft frente a IAS a 3000 ft, por NADP, con la diagonal;
    - reparto NADP 1 / NADP 2 por compañía, por tipo de avión y por SID (los 10 con más vuelos y el resto en
      "Others") y donut con el reparto de todo el filtro;
    - tabla de sensibilidad al umbral (nadp_sensitivity.csv), con el motivo de los 15 kt;
    - "prueba otro umbral": un deslizador que vuelve a clasificar los despegues con el umbral elegido y una
      curva con el % de NADP 1 para todos los umbrales (para ver que alrededor de 15 kt casi no cambia);
    - tabla de vuelos.
"""

import pandas as pd
import plotly.graph_objects as go
from dash import dcc
from dash import html

from dashboard import datos
from dashboard import estilo
from dashboard import graficos
from dashboard.paginas import comun

ID_TABLA = "tabla-nadp"
DECIMALES_TABLA = 1
LETRAS_COMPANIA = 3

COLUMNAS_TABLA = [
    ("CALLSIGN", "Callsign", "text"),
    ("ATOT", "ATOT", "text"),
    ("SID", "SID", "text"),
    ("AIRCRAFT_TYPE", "Type", "text"),
    ("WAKE", "Wake", "text"),
    ("IAS_800_KT", "IAS 800 ft (kt)", "numeric"),
    ("TIME_800", "Time 800 ft", "text"),
    ("ALT_800_FT", "Altitude taken 800 (ft)", "numeric"),
    ("IAS_3000_KT", "IAS 3000 ft (kt)", "numeric"),
    ("TIME_3000", "Time 3000 ft", "text"),
    ("ALT_3000_FT", "Altitude taken 3000 (ft)", "numeric"),
    ("IAS_DIFF_KT", "IAS difference (kt)", "numeric"),
    ("THRESHOLD_KT", "Threshold (kt)", "numeric"),
    ("NADP", "NADP", "text"),
]

# Prueba de otros umbrales (deslizador con su callback en app.py)
ID_UMBRAL = "nadp-umbral"
ID_PRUEBA = "nadp-prueba"
UMBRAL_MINIMO_KT = 0
UMBRAL_MAXIMO_KT = 40
PASO_MARCAS_KT = 5

CABECERAS_SENSIBILIDAD = ["Threshold (kt)", "NADP 1", "NADP 2", "Not classified (NA)"]
TEXTO_SENSIBILIDAD = ("With NADP 1 the IAS stays between V2 + 10 and V2 + 20 kt up to 3000 ft, so it changes about "
                      "10 kt at most. A 5 kt margin covers an IAS taken from a later detection, when the aircraft "
                      "may have started to accelerate: 15 kt. The table uses all the RWY 24L departures of the "
                      "period, without the filters; the percentages are over all of them.")


def tabla_sensibilidad(sensibilidad):
    """Tabla de sensibilidad al umbral, con una frase que explica por qué se eligieron 15 kt."""
    filas = []
    for indice in sensibilidad.index:
        fila = sensibilidad.loc[indice]
        total = fila["NADP_1"] + fila["NADP_2"] + fila["NA"]
        filas.append([str(fila["THRESHOLD_KT"]), comun.cuenta_y_porcentaje(fila["NADP_1"], total),
                      comun.cuenta_y_porcentaje(fila["NADP_2"], total),
                      comun.cuenta_y_porcentaje(fila["NA"], total)])
    return html.Div([html.P(TEXTO_SENSIBILIDAD, className="nota-tabla"),
                     comun.tabla_html(CABECERAS_SENSIBILIDAD, filas)])


def reclasificar(nadp, umbral):
    """
    Copia de la tabla de NADP clasificada con otro umbral: NADP 1 si la diferencia de IAS es menor que el
    umbral y NADP 2 si no (la misma regla que funciones/nadp.py). Los que no tienen diferencia siguen en NA.
    """
    nueva = nadp.copy()
    clases = []
    for diferencia, actual in zip(nueva["IAS_DIFF_KT"], nueva["NADP"]):
        if pd.isna(diferencia):
            clases.append(actual)
        elif diferencia < umbral:
            clases.append(graficos.NADP_1)
        else:
            clases.append(graficos.NADP_2)
    nueva["NADP"] = clases
    nueva["THRESHOLD_KT"] = umbral
    return nueva


def cuentas(nadp):
    """(NADP 1, NADP 2) de una tabla de NADP."""
    return int((nadp["NADP"] == graficos.NADP_1).sum()), int((nadp["NADP"] == graficos.NADP_2).sum())


def curva_umbrales(nadp, umbral):
    """
    % de NADP 1 de los despegues clasificados para cada umbral de 0 a 40 kt, con el umbral elegido y el de
    los cálculos (15 kt) marcados. Donde la curva es plana, el resultado no depende mucho del umbral.
    """
    diferencias = nadp["IAS_DIFF_KT"].dropna()
    umbrales = list(range(UMBRAL_MINIMO_KT, UMBRAL_MAXIMO_KT + 1))
    porcentajes = []
    for valor in umbrales:
        porcentajes.append(100 * (diferencias < valor).sum() / max(len(diferencias), 1))
    figura = go.Figure()
    figura.add_scatter(x=umbrales, y=porcentajes, mode="lines", line={"color": estilo.NADP_1, "width": 3},
                       name="NADP 1", hovertemplate="%{x} kt: %{y:.1f} % NADP 1<extra></extra>")
    elegido = 100 * (diferencias < umbral).sum() / max(len(diferencias), 1)
    figura.add_scatter(x=[umbral], y=[elegido], mode="markers+text", text=[format(elegido, ".1f") + " %"],
                       textposition="top left", marker={"size": 14, "color": estilo.PRINCIPAL},
                       textfont={"color": estilo.PRINCIPAL}, hoverinfo="skip", name="chosen")
    graficos.linea_vertical(figura, graficos.umbral_nadp(nadp), "used in the results",
                            estilo.REFERENCIA_GENERAL, "dash", "bottom right")
    figura.update_layout(height=estilo.ALTO_GRAFICA, showlegend=False,
                         xaxis_title="Threshold (kt)", yaxis_title="NADP 1 (% of classified)",
                         yaxis_range=[0, 100])
    return figura


def prueba_umbral(nadp, umbral):
    """Resultado de clasificar con el umbral del deslizador: frase con el cambio, histograma y curva."""
    nueva = reclasificar(nadp, umbral)
    nadp_1, nadp_2 = cuentas(nueva)
    antes_1, antes_2 = cuentas(nadp)
    cambian = abs(nadp_1 - antes_1)
    clasificados = nadp_1 + nadp_2
    frase = ("With " + str(umbral) + " kt: " + comun.cuenta_y_porcentaje(nadp_1, clasificados) + " NADP 1 and "
             + comun.cuenta_y_porcentaje(nadp_2, clasificados) + " NADP 2. "
             + comun.cuenta_y_porcentaje(cambian, clasificados)
             + " departures change procedure against the " + comun.numero(graficos.umbral_nadp(nadp), 0, "kt")
             + " of the results.")
    return html.Div([
        html.P(frase, className="nota-tabla"),
        comun.rejilla([comun.grafica(graficos.histograma_nadp(nueva)), comun.grafica(curva_umbrales(nadp, umbral))]),
    ])


def tarjeta_prueba(nadp):
    """Tarjeta "Try another threshold" con el deslizador (empieza en el umbral de los resultados)."""
    umbral = int(graficos.umbral_nadp(nadp))
    marcas = {}
    for valor in range(UMBRAL_MINIMO_KT, UMBRAL_MAXIMO_KT + 1, PASO_MARCAS_KT):
        marcas[valor] = str(valor) + " kt"
    return comun.tarjeta(
        "Try another threshold",
        "The results use " + str(umbral) + " kt. The curve shows the share of NADP 1 for every threshold.",
        html.Div([
            dcc.Slider(id=ID_UMBRAL, min=UMBRAL_MINIMO_KT, max=UMBRAL_MAXIMO_KT, step=1, value=umbral,
                       marks=marcas, allow_direct_input=False, className="deslizador"),
            html.Div(prueba_umbral(nadp, umbral), id=ID_PRUEBA),
        ]),
        ancho_completo=True,
    )


def kpis(nadp):
    """Tarjetas KPI de la página."""
    nadp_1 = int((nadp["NADP"] == graficos.NADP_1).sum())
    nadp_2 = int((nadp["NADP"] == graficos.NADP_2).sum())
    clasificados = nadp_1 + nadp_2
    sin_clasificar = len(nadp) - clasificados
    return comun.fila_kpis([
        comun.kpi(comun.dos_porcentajes(nadp_1, nadp_2, clasificados), [comun.termino("NADP"), " 1 / NADP 2"],
                  str(nadp_1) + " / " + str(nadp_2) + " of " + str(clasificados) + " classified"),
        comun.kpi(comun.numero(graficos.umbral_nadp(nadp), 0, "kt"), "Threshold",
                  "NADP 1 if IAS(3000 ft) − IAS(800 ft) is below it"),
        comun.kpi(comun.numero(comun.mediana(nadp["IAS_800_KT"].dropna()), 0, "kt"),
                  ["Median ", comun.termino("IAS"), " at 800 ft"], "first 1 s sample at 800 ft or above"),
        comun.kpi(comun.numero(comun.mediana(nadp["IAS_3000_KT"].dropna()), 0, "kt"),
                  ["Median ", comun.termino("IAS"), " at 3000 ft"], "first 1 s sample at 3000 ft or above"),
        comun.kpi(str(sin_clasificar), "Not classified (NA)",
                  comun.porcentaje(sin_clasificar, len(nadp)) + " of " + str(len(nadp))
                  + " departures · no altitude or no IAS at 800 or 3000 ft"),
    ])


def contenido(filtrados):
    """Contenido de la página NADP 24L con los datos ya filtrados."""
    nadp = filtrados["nadp"].copy()
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()
    if len(nadp) == 0:
        return comun.pagina(comun.aviso("No RWY 24L departure matches the filters. Tick RWY 24L in the left panel "
                                        "or press Reset filters.", "aviso-atencion"))

    # Compañía: las 3 primeras letras del callsign (para el reparto por compañía)
    nadp["COMPANY"] = nadp["CALLSIGN"].str[:LETRAS_COMPANIA]

    return comun.pagina([
        comun.intro(["Noise abatement procedure of the RWY 24L departures, from the ", comun.termino("IAS"),
                     " at 800 and 3000 ft. Move the slider further down to try another threshold."]),
        kpis(nadp),
        comun.rejilla([
            comun.tarjeta_grafica(
                "IAS difference between 3000 and 800 ft",
                "NADP 1 keeps V2 + 10–20 kt up to 3000 ft (small difference). NADP 2 accelerates from 800 ft "
                "(large difference).",
                graficos.histograma_nadp(nadp)),
            comun.tarjeta_grafica(
                "IAS at 800 ft and at 3000 ft",
                "On the dashed diagonal the IAS is the same at both altitudes. Further above it, more "
                "acceleration.",
                graficos.dispersion_nadp(nadp)),
            comun.tarjeta_grafica(
                "NADP by airline",
                "Callsign prefix. The 10 with most departures, the rest in Others. At the end of each bar: NADP "
                "1 departures of the total.",
                graficos.nadp_por(nadp, "COMPANY", "Departures")),
            comun.tarjeta_grafica(
                "NADP by aircraft type",
                "The 10 with most departures, the rest in Others. At the end of each bar: NADP 1 departures of "
                "the total.",
                graficos.nadp_por(nadp, "AIRCRAFT_TYPE", "Departures")),
            comun.tarjeta_grafica(
                "NADP 1 and NADP 2",
                "NA: no altitude or no IAS at 800 or 3000 ft.",
                graficos.donut_valores(nadp, "NADP", "RWY 24L departures",
                                       [(graficos.NADP_1, estilo.NADP_1), (graficos.NADP_2, estilo.NADP_2),
                                        (datos.NO_APLICA, estilo.NO_APLICA_DONUT)])),
            comun.tarjeta_grafica(
                "NADP by SID",
                "The 10 with most departures, the rest in Others. At the end of each bar: NADP 1 departures of "
                "the total.",
                graficos.nadp_por(nadp, "SID", "Departures")),
            tarjeta_prueba(nadp),
            comun.tarjeta(
                "Sensitivity to the threshold", None,
                tabla_sensibilidad(filtrados["sensibilidad_nadp"]), ancho_completo=True),
            comun.tarjeta(
                "Departures on RWY 24L",
                "IAS (BDS 6.0) at the first 1 s sample at or above 800 ft and 3000 ft, or the next valid IAS.",
                comun.tabla_datos(ID_TABLA, comun.filas_tabla(nadp, COLUMNAS_TABLA, DECIMALES_TABLA),
                                  COLUMNAS_TABLA), ancho_completo=True),
        ]),
    ])
