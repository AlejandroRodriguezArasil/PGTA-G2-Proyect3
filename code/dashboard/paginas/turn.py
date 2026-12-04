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
    ("TURN_WINDOW", "Window 402-500 ft", "text"),
    ("TURN_BELOW_500FT", "Below 500 ft", "text"),
    ("METHOD", "Method", "text"),
    ("RA_DEG", "RA (°)", "numeric"),
    ("HDG_DEG", "HDG (°)", "numeric"),
    ("TTA_DEG", "TTA (°)", "numeric"),
    ("RA_SAMPLE_TIME", "RA sample", "text"),
    ("TURN_RADIAL_DEG", "Radial (°)", "numeric"),
    ("CROSSES_R234", "Crosses R-234", "text"),
    ("TURN_LAT", "Latitude", "numeric"),
    ("TURN_LON", "Longitude", "numeric"),
]
DECIMALES_POSICION = 5

# Donuts: ventanas de la carta (en el orden de TURN_WINDOW) y métodos de turn_24L.csv (columna METHOD)
VENTANAS = [graficos.VENTANA_ANTES, graficos.VENTANA_DENTRO, graficos.VENTANA_DESPUES]
METODOS = ["RA", "TTA", "HDG"]
TEXTO_SIN_GIRO = "Not found"

CABECERAS_SENSIBILIDAD = ["Varied threshold", "RA threshold (°)", "HDG threshold (°)", "Turns with altitude",
                          "Median altitude (ft)", "Below 500 ft", "In 402-500 ft window"]
TEXTO_SENSIBILIDAD = ("The start of the turn is confirmed at the first BDS 5.0 sample with |RA| ≥ 3° and a change "
                      "of TTA ≥ 3° to the same side from the previous sample (16 s before), and then refined with "
                      "the first heading change of 2°. These values were chosen from the noise measured in the straight part of "
                      "the departures: RA has a P95 of 2.1° and the heading changes a P95 of 1.9° between two "
                      "detections. The table shows how the result changes with other values (TTA stays at 3°).")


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
        comun.kpi(str(giros), "Turns detected", "of " + str(total) + " 24L departures"),
        comun.kpi(comun.porcentaje(dentro, con_altitud), "Turns in the 402-500 ft window",
                  str(dentro) + " in window · " + str(antes) + " early · " + str(despues) + " late"),
        comun.kpi(comun.porcentaje(por_debajo, giros), "Turns started below 500 ft",
                  comun.texto_de(por_debajo, giros, "turns")),
        comun.kpi(comun.numero(comun.mediana(altitudes), 0, "ft"), "Median altitude at the start",
                  "P95 " + comun.numero(comun.percentil(altitudes, comun.PERCENTIL_95), 0, "ft")),
        comun.kpi(str(cruces), "R-234 crossings", comun.texto_de(cruces, total, "departures"),
                  comun.estado_incumplimientos(cruces)),
        comun.kpi(comun.numero(comun.mediana(radiales), 1, "°"), "Median radial of DVOR BCN",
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
        filas.append([str(fila["VARIED_THRESHOLD"]), str(fila["RA_THRESHOLD_DEG"]), str(fila["HDG_THRESHOLD_DEG"]),
                      str(fila["TURNS_WITH_ALTITUDE"]), comun.numero(fila["MEDIAN_TURN_ALT_FT"], 1),
                      str(fila["TURNS_BELOW_500FT"]), str(fila["TURNS_IN_WINDOW"])])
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
        return comun.pagina(comun.aviso("No RWY 24L departures match the current filters.", "aviso-atencion"))

    return comun.pagina([
        kpis(viraje),
        comun.rejilla([
            comun.tarjeta_mapa(
                "Start of the turn",
                "Point where each 24L departure starts turning. The SID chart asks to keep the runway heading "
                "up to 402 ft and to start the turn below 500 ft: magenta before 402 ft (early), green between "
                "402 and 500 ft (in window), red at 500 ft or above (late). The yellow line is the radial 234 of "
                "DVOR BCN up to the coast, which must not be crossed.",
                graficos.mapa_virajes(viraje, hay_conexion), hay_conexion, ancho_completo=True),
            comun.tarjeta_grafica(
                "Altitude at the start of the turn",
                "Departures by altitude (QNH corrected) where the turn starts. Between the two lines (402 and "
                "500 ft) the turn starts in the window of the SID chart.",
                graficos.histograma_altitud_viraje(viraje)),
            comun.tarjeta_grafica(
                "Radial of DVOR BCN at the start of the turn",
                "Magnetic radial from DVOR BCN to the start of the turn. Radials below 234 are south of R-234.",
                graficos.histograma_radial(viraje)),
            comun.tarjeta_grafica(
                "Window of the SID chart and detection method",
                "Left: turns that start before 402 ft (early), between 402 and 500 ft (in window) and at 500 ft "
                "or above (late). Right: how the start was found (bank angle RA, true track angle TTA or "
                "heading) and departures where no turn was found.",
                donuts_viraje(viraje), ancho_completo=True),
            comun.tarjeta_grafica(
                "Altitude at the start of the turn by SID",
                "One box per SID (name without number and letter; a SID that is not one of the 16 known names keeps "
                "its full name): the line is the median and each point a departure.",
                graficos.altitud_por_sid(viraje), ancho_completo=True),
            comun.tarjeta(
                "Sensitivity to the thresholds",
                "Median altitude, turns below 500 ft and turns in the 402-500 ft window with other RA and heading "
                "thresholds.",
                tabla_sensibilidad(filtrados["sensibilidad"]), ancho_completo=True),
            comun.tarjeta(
                "Departures on RWY 24L",
                "One row per departure. The start is refined to the second with the heading interpolated "
                "between two detections: HDG is that interpolated heading. RA and TTA are those of the BDS 5.0 "
                "detection that confirms the turn (RA sample time).",
                comun.tabla_datos(ID_TABLA, filas_tabla(viraje), COLUMNAS_TABLA), ancho_completo=True),
        ]),
    ])
