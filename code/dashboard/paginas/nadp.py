"""
nadp.py

Página NADP 24L: procedimiento de reducción de ruido de los despegues por la 24L (nadp_24L.csv).
    - indicadores: % NADP 1 / NADP 2, umbral usado, mediana de la IAS a 800 y a 3000 ft y cuántos NA;
    - histograma de la diferencia de IAS con el umbral y las dos zonas rotuladas;
    - IAS a 800 ft frente a IAS a 3000 ft, por NADP, con la diagonal;
    - reparto NADP 1 / NADP 2 por compañía, por tipo de avión y por SID (los 10 con más vuelos y el resto en
      "Others") y donut con el reparto de todo el filtro;
    - tabla de sensibilidad al umbral (nadp_sensitivity.csv), con el motivo de los 15 kt;
    - tabla de vuelos.
"""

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

CABECERAS_SENSIBILIDAD = ["Threshold (kt)", "NADP 1", "NADP 2", "Not classified (NA)"]
TEXTO_SENSIBILIDAD = ("With NADP 1 the IAS is kept between V2 + 10 and V2 + 20 kt up to 3000 ft, so it changes at most "
                      "about 10 kt. A margin of 5 kt is added because the IAS taken may come from a later detection and "
                      "3000 ft and the aircraft may have started to accelerate: 15 kt. The table shows how many "
                      "NADP 1 and NADP 2 there are with other thresholds (all the 24L departures of the period, "
                      "without the filters).")


def tabla_sensibilidad(sensibilidad):
    """Tabla de sensibilidad al umbral, con una frase que explica por qué se eligieron 15 kt."""
    filas = []
    for indice in sensibilidad.index:
        fila = sensibilidad.loc[indice]
        filas.append([str(fila["THRESHOLD_KT"]), str(fila["NADP_1"]), str(fila["NADP_2"]), str(fila["NA"])])
    return html.Div([html.P(TEXTO_SENSIBILIDAD, className="nota-tabla"),
                     comun.tabla_html(CABECERAS_SENSIBILIDAD, filas)])


def kpis(nadp):
    """Tarjetas KPI de la página."""
    nadp_1 = int((nadp["NADP"] == graficos.NADP_1).sum())
    nadp_2 = int((nadp["NADP"] == graficos.NADP_2).sum())
    clasificados = nadp_1 + nadp_2
    sin_clasificar = len(nadp) - clasificados
    return comun.fila_kpis([
        comun.kpi(comun.dos_porcentajes(nadp_1, nadp_2, clasificados), "NADP 1 / NADP 2",
                  str(nadp_1) + " / " + str(nadp_2) + " of " + str(clasificados) + " classified"),
        comun.kpi(comun.numero(graficos.umbral_nadp(nadp), 0, "kt"), "Threshold used",
                  "NADP 1 if IAS(3000 ft) − IAS(800 ft) is below it"),
        comun.kpi(comun.numero(comun.mediana(nadp["IAS_800_KT"].dropna()), 0, "kt"), "Median IAS at 800 ft",
                  "first 1 s sample at 800 ft or above"),
        comun.kpi(comun.numero(comun.mediana(nadp["IAS_3000_KT"].dropna()), 0, "kt"), "Median IAS at 3000 ft",
                  "first 1 s sample at 3000 ft or above"),
        comun.kpi(str(sin_clasificar), "Not classified (NA)", "no altitude or no IAS at 800 or 3000 ft"),
    ])


def contenido(filtrados):
    """Contenido de la página NADP 24L con los datos ya filtrados."""
    nadp = filtrados["nadp"].copy()
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()
    if len(nadp) == 0:
        return comun.pagina(comun.aviso("No RWY 24L departures match the current filters.", "aviso-atencion"))

    # Compañía: las 3 primeras letras del callsign (para el reparto por compañía)
    nadp["COMPANY"] = nadp["CALLSIGN"].str[:LETRAS_COMPANIA]

    return comun.pagina([
        kpis(nadp),
        comun.rejilla([
            comun.tarjeta_grafica(
                "IAS difference between 3000 and 800 ft",
                "With NADP 1 the aircraft keeps V2 + 10-20 kt up to about 3000 ft (small difference); with "
                "NADP 2 it accelerates from about 800 ft (large difference).",
                graficos.histograma_nadp(nadp)),
            comun.tarjeta_grafica(
                "IAS at 800 ft and at 3000 ft",
                "Each point is a departure. On the dashed diagonal the IAS is the same at both altitudes; the "
                "further above it, the more the aircraft has accelerated.",
                graficos.dispersion_nadp(nadp)),
            comun.tarjeta_grafica(
                "NADP by airline",
                "The 10 airlines (first 3 letters of the callsign) with most departures, the rest in Others. "
                "At the end of each bar, departures flying NADP 1 of the total.",
                graficos.nadp_por(nadp, "COMPANY", "Departures")),
            comun.tarjeta_grafica(
                "NADP by aircraft type",
                "The 10 aircraft types with most departures, the rest in Others. At the end of each bar, "
                "departures flying NADP 1 of the total.",
                graficos.nadp_por(nadp, "AIRCRAFT_TYPE", "Departures")),
            comun.tarjeta_grafica(
                "NADP 1 and NADP 2",
                "Share of the 24L departures that fly each procedure. NA: no altitude or no IAS at 800 or "
                "3000 ft.",
                graficos.donut_valores(nadp, "NADP", "24L departures",
                                       [(graficos.NADP_1, estilo.NADP_1), (graficos.NADP_2, estilo.NADP_2),
                                        (datos.NO_APLICA, estilo.NO_APLICA_DONUT)])),
            comun.tarjeta_grafica(
                "NADP by SID",
                "The 10 SIDs with most departures, the rest in Others. At the end of each bar, departures "
                "flying NADP 1 of the total.",
                graficos.nadp_por(nadp, "SID", "Departures")),
            comun.tarjeta(
                "Sensitivity to the threshold",
                "NADP 1 and NADP 2 with a threshold of 10, 15 and 20 kt.",
                tabla_sensibilidad(filtrados["sensibilidad_nadp"]), ancho_completo=True),
            comun.tarjeta(
                "Departures on RWY 24L",
                "IAS (BDS 6.0) at the first 1 s sample at 800 ft and at 3000 ft or above (or the next valid "
                "IAS), with the time and the altitude taken.",
                comun.tabla_datos(ID_TABLA, comun.filas_tabla(nadp, COLUMNAS_TABLA, DECIMALES_TABLA),
                                  COLUMNAS_TABLA), ancho_completo=True),
        ]),
    ])
