"""
turn.py

Página Turn 24L: inicio del viraje de los despegues por la 24L (turn_24L.csv y turn_sensitivity.csv).
    - indicadores: giros detectados, % en la ventana de 402 a 500 ft de la carta (con los Early y Late),
      % por debajo de 500 ft, mediana de la altitud de inicio, cruces del R-234 y radial mediano;
    - mapa con los puntos de inicio de giro (Early / In window / Late), el DVOR BCN y el R-234;
    - histogramas de la altitud de inicio (con 402 y 500 ft) y del radial (con 234);
    - donuts de la ventana (Early / In window / Late) y del método con que se encuentra el giro;
    - altitud de inicio por SID;
    - tabla de sensibilidad a los umbrales y tabla de vuelos.
"""

from dash import html

from dashboard import datos
from dashboard import estilo
from dashboard import graficos
from dashboard.paginas import comun

ID_TABLA = "tabla-viraje"
DECIMALES_TABLA = 1

COLUMNAS_TABLA = [
    ("CALLSIGN", "Callsign", "text"),
    ("ATOT", "ATOT", "text"),
    ("SID", "SID", "text"),
    ("AIRCRAFT_TYPE", "Type", "text"),
    ("WAKE", "Wake", "text"),
    ("TURN_TIME", "Start of turn", "text"),
    ("TURN_ALT_FT", "Altitude (ft)", "numeric"),
    ("TURN_WINDOW", "Window 402–500 ft", "text"),
    ("TURN_BELOW_500FT", "Below 500 ft", "text"),
    ("METHOD", "Method", "text"),
    ("RA_DEG", "RA (°)", "numeric"),
    ("HDG_DEG", "HDG (°)", "numeric"),
    ("TTA_DEG", "TTA (°)", "numeric"),
    ("RA_SAMPLE_TIME", "RA sample", "text"),
    ("TURN_RADIAL_DEG", "Radial (°)", "numeric"),
    ("CROSSES_R234", "Crosses R-234 (DVOR BCN)", "text"),
    ("TURN_LAT", "Latitude", "numeric"),
    ("TURN_LON", "Longitude", "numeric"),
]
DECIMALES_POSICION = 5

# Donuts: ventanas de la carta (en el orden de TURN_WINDOW) y métodos de turn_24L.csv (columna METHOD)
VENTANAS = [graficos.VENTANA_ANTES, graficos.VENTANA_DENTRO, graficos.VENTANA_DESPUES]
METODOS = ["RA", "TTA", "HDG"]
TEXTO_SIN_GIRO = "Not found"

CABECERAS_SENSIBILIDAD = ["Varied threshold", "RA threshold (°)", "HDG threshold (°)", "Turns with altitude",
                          "Median altitude (ft)", "Below 500 ft", "In 402–500 ft window"]
TEXTO_SENSIBILIDAD = ("The turn is confirmed at the first BDS 5.0 sample with |RA| ≥ 3° and a TTA change ≥ 3° to "
                      "the same side, and refined with the first heading change of 2°. Both values come from the "
                      "noise in the straight part of the departures (P95 of RA 2.1°, P95 of the heading change "
                      "1.9°). TTA stays at 3° in every row. Percentages over the turns with altitude of each row.")


def kpis(viraje):
    """Tarjetas KPI de la página."""
    total = len(viraje)
    giros = int(viraje["METHOD"].notna().sum())
    por_debajo = int(datos.es_verdad(viraje["TURN_BELOW_500FT"]).sum())
    antes = int((viraje["TURN_WINDOW"] == graficos.VENTANA_ANTES).sum())
    dentro = int((viraje["TURN_WINDOW"] == graficos.VENTANA_DENTRO).sum())
    despues = int((viraje["TURN_WINDOW"] == graficos.VENTANA_DESPUES).sum())
    con_altitud = antes + dentro + despues
    cruces = int(datos.es_verdad(viraje["CROSSES_R234"]).sum())
    altitudes = viraje["TURN_ALT_FT"].dropna()
    radiales = viraje["TURN_RADIAL_DEG"].dropna()
    return comun.fila_kpis([
        comun.kpi(str(giros), "Turns detected",
                  comun.porcentaje(giros, total) + " of " + str(total) + " RWY 24L departures"),
        comun.kpi(comun.porcentaje(dentro, con_altitud), ["Turns in the 402–500 ft ", comun.termino("window")],
                  str(dentro) + " in window · " + comun.cuenta_y_porcentaje(antes, con_altitud) + " early · "
                  + comun.cuenta_y_porcentaje(despues, con_altitud) + " late"),
        comun.kpi(comun.porcentaje(por_debajo, giros), "Turns starting below 500 ft",
                  comun.texto_de(por_debajo, giros, "turns")),
        comun.kpi(comun.numero(comun.mediana(altitudes), 0, "ft"), "Median altitude at the start of the turn",
                  [comun.termino("P95"), " " + comun.numero(comun.percentil(altitudes, comun.PERCENTIL_95), 0, "ft")]),
        comun.kpi(str(cruces), [comun.termino("R-234 (DVOR BCN)", "R-234"), " crossings"],
                  comun.texto_de(cruces, total, "departures"),
                  comun.estado_incumplimientos(cruces)),
        comun.kpi(comun.numero(comun.mediana(radiales), 1, "°"), "Median radial from DVOR BCN",
                  "from " + comun.numero(comun.minimo(radiales), 1, "°") + " to "
                  + comun.numero(comun.maximo(radiales), 1, "°")),
    ])


def donuts_viraje(viraje):
    """
    Dos donuts: ventana de la carta (Early / In window / Late) y método con el que se ha encontrado el inicio
    del giro (RA, TTA, HDG o sin encontrar).
    """
    etiquetas_ventana = []
    valores_ventana = []
    for ventana in VENTANAS:
        etiquetas_ventana.append(ventana)
        valores_ventana.append(int((viraje["TURN_WINDOW"] == ventana).sum()))
    etiquetas_metodo = []
    valores_metodo = []
    for metodo in METODOS:
        etiquetas_metodo.append(metodo)
        valores_metodo.append(int((viraje["METHOD"] == metodo).sum()))
    etiquetas_metodo.append(TEXTO_SIN_GIRO)
    valores_metodo.append(int(viraje["METHOD"].isna().sum()))
    return graficos.donuts([
        ("Window", etiquetas_ventana, valores_ventana,
         [estilo.VIRAJE_PRONTO, estilo.CUMPLE, estilo.INCUMPLE]),
        ("Method", etiquetas_metodo, valores_metodo,
         [estilo.PRINCIPAL, estilo.TMA, estilo.NADP_2, estilo.NO_APLICA_DONUT]),
    ])


def tabla_sensibilidad(sensibilidad):
    """Tabla de sensibilidad a los umbrales, con una frase que explica por qué se eligieron 3° y 2°."""
    filas = []
    for indice in sensibilidad.index:
        fila = sensibilidad.loc[indice]
        con_altitud = fila["TURNS_WITH_ALTITUDE"]
        filas.append([str(fila["VARIED_THRESHOLD"]), str(fila["RA_THRESHOLD_DEG"]), str(fila["HDG_THRESHOLD_DEG"]),
                      str(con_altitud), comun.numero(fila["MEDIAN_TURN_ALT_FT"], 1),
                      comun.cuenta_y_porcentaje(fila["TURNS_BELOW_500FT"], con_altitud),
                      comun.cuenta_y_porcentaje(fila["TURNS_IN_WINDOW"], con_altitud)])
    return html.Div([html.P(TEXTO_SENSIBILIDAD, className="nota-tabla"),
                     comun.tabla_html(CABECERAS_SENSIBILIDAD, filas)])


def filas_tabla(viraje):
    """Filas de la tabla de vuelos (las posiciones con más decimales que el resto)."""
    filas = comun.filas_tabla(viraje, COLUMNAS_TABLA, DECIMALES_TABLA)
    for fila, latitud, longitud in zip(filas, viraje["TURN_LAT"], viraje["TURN_LON"]):
        if fila["TURN_LAT"] is not None:
            fila["TURN_LAT"] = round(float(latitud), DECIMALES_POSICION)
            fila["TURN_LON"] = round(float(longitud), DECIMALES_POSICION)
    return filas


def contenido(filtrados, hay_conexion):
    """Contenido de la página Turn 24L con los datos ya filtrados."""
    viraje = filtrados["viraje"]
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()
    if len(viraje) == 0:
        return comun.pagina(comun.aviso("No RWY 24L departure matches the filters. Tick RWY 24L in the left panel "
                                        "or press Reset filters.", "aviso-atencion"))

    return comun.pagina([
        comun.intro(["Where and at what altitude the RWY 24L departures start the turn, against the 402–500 ft ",
                     comun.termino("window"), " of the SID chart and ", comun.termino("R-234 (DVOR BCN)", "R-234"), "."]),
        kpis(viraje),
        comun.rejilla([
            comun.tarjeta_mapa(
                "Start of the turn", None,
                graficos.mapa_virajes(viraje, hay_conexion), hay_conexion, ancho_completo=True),
            comun.tarjeta_grafica(
                "Altitude at the start of the turn",
                "QNH corrected altitude. Between the two lines, the turn starts in the window of the SID chart.",
                graficos.histograma_altitud_viraje(viraje)),
            comun.tarjeta_grafica(
                "Radial from DVOR BCN at the start of the turn",
                "Magnetic radial. Below 234°: south of R-234 (DVOR BCN).",
                graficos.histograma_radial(viraje)),
            comun.tarjeta_grafica(
                "Window of the SID chart and detection method",
                "Right: how the start was found. RA: roll angle, TTA: true track angle, HDG: heading.",
                donuts_viraje(viraje), ancho_completo=True),
            comun.tarjeta_grafica(
                "Altitude at the start of the turn by SID",
                "SID name without number and letter. The line in each box is the median; each point is a "
                "departure.",
                graficos.altitud_por_sid(viraje), ancho_completo=True),
            comun.tarjeta(
                "Sensitivity to the thresholds", None,
                tabla_sensibilidad(filtrados["sensibilidad"]), ancho_completo=True),
            comun.tarjeta(
                "Departures on RWY 24L",
                "HDG: heading interpolated at the start of the turn. RA and TTA: values of the BDS 5.0 sample "
                "that confirms the turn (RA sample).",
                comun.tabla_datos(ID_TABLA, filas_tabla(viraje), COLUMNAS_TABLA), ancho_completo=True),
        ]),
    ])
