"""
threshold.py

Página Threshold: altitud e IAS de los despegues al pasar por el umbral del análisis (el DER de cada
pista), con los datos de thr_altitude_speed.csv.
    - tabla estadística de las dos pistas, como la del enunciado, con el efecto del filtro geográfico
      (aeronaves dentro del polígono / total, % que no entran y media de muestras de 1 s dentro);
    - altitud e IAS por grupo (SID, compañía o tipo: mediana, P95 y media), con su selector;
    - selector de pista (24L / 06R) y, para la pista elegida: indicadores, histogramas de altitud (tramos de
      80 ft) y de IAS, altitud por SID, mapa ampliado del DER con el polígono del THR y la muestra tomada de
      cada vuelo, y tabla de vuelos.
Los dos selectores tienen su propio callback (app.py), que vuelve a llamar a tabla_agrupada o a seccion_pista.
"""

from dash import dcc
from dash import html

from dashboard import datos
from dashboard import graficos
from dashboard.paginas import comun

ID_SELECTOR = "selector-pista-umbral"
ID_SECCION = "seccion-umbral"
ID_TABLA = "tabla-umbral"
PISTA_INICIAL = "LEBL-24L"
DECIMALES_TABLA = 1

COLUMNAS_TABLA = [
    ("CALLSIGN", "Callsign", "text"),
    ("ATOT", "ATOT", "text"),
    ("SID", "SID", "text"),
    ("AIRCRAFT_TYPE", "Type", "text"),
    ("WAKE", "Wake", "text"),
    ("THR_TIME", "Time of the sample", "text"),
    ("THR_ALT_FT", "Altitude (ft)", "numeric"),
    ("THR_IAS_KT", "IAS (kt)", "numeric"),
    ("THR_LATERAL_OFFSET_M", "Lateral offset (m)", "numeric"),
    ("THR_DIST_TO_DER_LINE_M", "Distance to the DER line (m)", "numeric"),
    ("THR_SAMPLES_INSIDE", "1 s samples inside", "numeric"),
    ("PASSES_THR", "Inside the polygon", "text"),
    ("ALT_ESTIMATED", "Estimated altitude", "text"),
]

CABECERAS_ESTADISTICA = ["Runway", "Departures", "Inside the polygon", "Median (ft)", "P95 (ft)", "P99 (ft)",
                         "Mean (ft)", "Never inside", "Mean 1 s samples inside"]
DECIMALES_MUESTRAS = 1

# Tabla de altitud e IAS por grupo (selector con su propio callback en app.py): (valor, texto, columna)
ID_AGRUPACION = "agrupacion-umbral"
ID_AGRUPADAS = "umbral-agrupado"
AGRUPACIONES = [
    ("SID", "SID", "SID"),
    ("COMPANY", "Company", "COMPANY"),
    ("AIRCRAFT_TYPE", "Aircraft type", "AIRCRAFT_TYPE"),
]
AGRUPACION_INICIAL = "SID"
MAXIMO_GRUPOS = 10                         # los 10 grupos con más despegues; el resto, en "Others"
CABECERAS_AGRUPADAS = ["Runway · group", "Departures", "Altitude median (ft)", "Altitude P95 (ft)",
                       "Altitude mean (ft)", "IAS median (kt)", "IAS P95 (kt)", "IAS mean (kt)"]


def pasan(umbral):
    """Despegues con alguna muestra de 1 s dentro del polígono del THR (PASSES_THR)."""
    return umbral[datos.es_verdad(umbral["PASSES_THR"])]


def fuera_del_filtro(fuera, total):
    """Texto de los que no pasan por el filtro: número y porcentaje ("1 (0.2 %)")."""
    return str(fuera) + " (" + comun.porcentaje(fuera, total) + ")"


def tabla_estadistica(umbral):
    """
    Tabla estadística de la altitud en el umbral de las dos pistas, como la del enunciado, con el efecto
    del filtro geográfico: aeronaves que entran en el polígono, las que no entran nunca (número y %) y la
    media de muestras de 1 s que deja dentro cada aeronave.
    """
    filas = []
    for pista in datos.PISTAS:
        de_la_pista = umbral[umbral["RUNWAY"] == pista]
        dentro = pasan(de_la_pista)
        altitudes = dentro["THR_ALT_FT"].dropna()
        filas.append([pista.replace("LEBL-", "RWY "), str(len(de_la_pista)),
                      str(len(dentro)) + " of " + str(len(de_la_pista)),
                      comun.numero(comun.mediana(altitudes), 0),
                      comun.numero(comun.percentil(altitudes, comun.PERCENTIL_95), 0),
                      comun.numero(comun.percentil(altitudes, comun.PERCENTIL_99), 0),
                      comun.numero(comun.media(altitudes), 0),
                      fuera_del_filtro(len(de_la_pista) - len(dentro), len(de_la_pista)),
                      comun.numero(comun.media(dentro["THR_SAMPLES_INSIDE"]), DECIMALES_MUESTRAS)])
    return html.Div([
        comun.tabla_html(CABECERAS_ESTADISTICA, filas),
        html.P("Geographic filter: polygon of 60 m on each side of the runway axis (the runway with its "
               "shoulders) and 150 m before and after the DER, applied to the 1 s interpolated samples. Each "
               "aircraft counts once; the value taken is the sample inside the polygon closest to the DER line. "
               "Never inside: the departure does not fly over the threshold (it moves away from the axis before "
               "the end of the runway).", className="nota-tabla"),
    ])


def tabla_agrupada(umbral, agrupacion):
    """
    Altitud e IAS en el umbral por grupo (SID, compañía o tipo), de los despegues que entran en el polígono:
    mediana, P95 y media. El grupo lleva delante la pista (las SID son de una pista y el umbral también).
    """
    dentro = pasan(umbral)
    columna = AGRUPACION_INICIAL
    for valor, texto, nombre_columna in AGRUPACIONES:
        if valor == agrupacion:
            columna = nombre_columna
    if columna == "COMPANY":
        grupos = dentro["CALLSIGN"].str[:datos.LETRAS_COMPANIA]
    else:
        grupos = dentro[columna].astype(str)
    grupos = dentro["RUNWAY"].str.replace("LEBL-", "") + " · " + grupos
    grupos, orden = comun.grupos_principales(grupos, MAXIMO_GRUPOS, graficos.NOMBRE_RESTO)

    filas = []
    for nombre in orden:
        del_grupo = dentro[grupos == nombre]
        altitudes = del_grupo["THR_ALT_FT"].dropna()
        velocidades = del_grupo["THR_IAS_KT"].dropna()
        filas.append([nombre, str(len(del_grupo)),
                      comun.numero(comun.mediana(altitudes), 0),
                      comun.numero(comun.percentil(altitudes, comun.PERCENTIL_95), 0),
                      comun.numero(comun.media(altitudes), 0),
                      comun.numero(comun.mediana(velocidades), 0),
                      comun.numero(comun.percentil(velocidades, comun.PERCENTIL_95), 0),
                      comun.numero(comun.media(velocidades), 0)])
    if len(filas) == 0:
        return comun.aviso("No departures inside the polygon match the current filters.")
    return comun.tabla_html(CABECERAS_AGRUPADAS, filas)


def selector_agrupacion():
    """Selector de la agrupación de la tabla de altitud e IAS por grupo."""
    opciones = []
    for valor, texto, columna in AGRUPACIONES:
        opciones.append({"label": texto, "value": valor})
    return html.Div([html.Span("Group by", className="selector-etiqueta"),
                     dcc.RadioItems(id=ID_AGRUPACION, options=opciones, value=AGRUPACION_INICIAL, inline=True,
                                    className="selector-periodo")], className="selector-pagina")


def kpis(de_la_pista):
    """Tarjetas KPI de una pista."""
    dentro = pasan(de_la_pista)
    altitudes = dentro["THR_ALT_FT"].dropna()
    velocidades = dentro["THR_IAS_KT"].dropna()
    p95 = comun.numero(comun.percentil(altitudes, comun.PERCENTIL_95), 0)
    p99 = comun.numero(comun.percentil(altitudes, comun.PERCENTIL_99), 0)
    return comun.fila_kpis([
        comun.kpi(str(len(de_la_pista)), "Departures", "with radar detections"),
        comun.kpi(str(len(dentro)), "Inside the THR polygon",
                  comun.texto_de(len(dentro), len(de_la_pista), "departures")),
        comun.kpi(comun.numero(comun.mediana(altitudes), 0, "ft"), "Median altitude", "at the DER, QNH corrected"),
        comun.kpi(p95 + " / " + p99 + " ft", "P95 / P99 altitude", "of the departures that pass"),
        comun.kpi(comun.numero(comun.media(altitudes), 0, "ft"), "Mean altitude", "of the departures that pass"),
        comun.kpi(comun.numero(comun.mediana(velocidades), 0, "kt"), "Median IAS", "at the DER (BDS 6.0)"),
    ])


def seccion_pista(filtrados, pista, hay_conexion):
    """Indicadores, gráficas, mapa y tabla de una pista."""
    de_la_pista = filtrados["umbral"][filtrados["umbral"]["RUNWAY"] == pista]
    if len(de_la_pista) == 0:
        return comun.aviso("No departures on " + pista.replace("LEBL-", "RWY ") + " match the current filters.",
                           "aviso-atencion")
    dentro = pasan(de_la_pista)
    nombre = pista.replace("LEBL-", "RWY ")
    return html.Div([
        kpis(de_la_pista),
        comun.rejilla([
            comun.tarjeta_grafica(
                "Altitude over the threshold, " + nombre,
                "Departures that pass over the THR by altitude (QNH corrected) in steps of 80 ft, as in the "
                "example of the assignment.",
                graficos.histograma_umbral(dentro, "THR_ALT_FT", graficos.TRAMO_ALTITUD_FT, "ft",
                                           "Altitude at the DER (ft)", pista)),
            comun.tarjeta_grafica(
                "IAS over the threshold, " + nombre,
                "Departures that pass over the THR by indicated airspeed, in steps of 5 kt.",
                graficos.histograma_umbral(dentro, "THR_IAS_KT", graficos.TRAMO_IAS_KT, "kt",
                                           "IAS at the DER (kt)", pista)),
            comun.tarjeta_grafica(
                "Altitude over the threshold by SID, " + nombre,
                "One box per SID (name without number and letter; a SID that is not one of the 16 known names keeps "
                "its full name) of the departures that pass over the THR: the line is the median and each point a "
                "departure.",
                graficos.altitud_umbral_por_sid(dentro, pista), ancho_completo=True),
            comun.tarjeta_mapa(
                "Samples taken at the end of the runway, " + nombre,
                "The blue polygon is the THR filter (60 m on each side of the axis, 150 m before and after the "
                "DER, with the DER line across). Each point is the 1 s sample taken for a departure: the one "
                "inside the polygon closest to the DER line or, if it never enters, the one where it crosses "
                "the DER line.",
                graficos.mapa_umbral(de_la_pista, pista, hay_conexion), hay_conexion, ancho_completo=True),
            comun.tarjeta(
                "Departures on " + nombre,
                "Time, altitude (last detection + IVV × time) and IAS of the 1 s sample taken at the DER.",
                comun.tabla_datos(ID_TABLA, comun.filas_tabla(de_la_pista, COLUMNAS_TABLA, DECIMALES_TABLA),
                                  COLUMNAS_TABLA), ancho_completo=True),
        ]),
    ])


def contenido(filtrados, hay_conexion):
    """Contenido de la página Threshold con los datos ya filtrados."""
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()
    opciones = []
    for pista in datos.PISTAS:
        opciones.append({"label": pista.replace("LEBL-", "RWY "), "value": pista})
    return comun.pagina([
        comun.tarjeta(
            "Altitude over the threshold, both runways",
            "Statistics of the altitude when flying over the DER of each runway and effect of the THR polygon.",
            tabla_estadistica(filtrados["umbral"]), ancho_completo=True),
        comun.tarjeta(
            "Altitude and IAS over the threshold by group",
            "Median, P95 and mean of the altitude and the IAS of the departures inside the polygon, by SID, "
            "company or aircraft type (the 10 groups with more departures and the rest in Others).",
            html.Div([selector_agrupacion(),
                      html.Div(tabla_agrupada(filtrados["umbral"], AGRUPACION_INICIAL), id=ID_AGRUPADAS)]),
            ancho_completo=True),
        html.Div([html.Span("Runway", className="selector-etiqueta"),
                  dcc.RadioItems(id=ID_SELECTOR, options=opciones, value=PISTA_INICIAL, inline=True,
                                 className="selector-periodo")], className="selector-pagina"),
        html.Div(seccion_pista(filtrados, PISTA_INICIAL, hay_conexion), id=ID_SECCION),
    ])
