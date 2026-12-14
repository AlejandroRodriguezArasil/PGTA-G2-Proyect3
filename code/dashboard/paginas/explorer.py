"""
explorer.py

Página Flight explorer: todos los datos de un despegue.
    - desplegable con buscador para elegir el vuelo (callsign, hora y pista);
    - ficha con sus datos: tipo, estela, motor, SID, ATOT, NADP, umbral, inicio de giro, R-234 y parejas
      con incumplimiento;
    - mapa de su trayectoria con los puntos clave: paso por el THR, inicio de giro, 800 ft y 3000 ft;
    - perfiles de altitud y de IAS frente al tiempo, con los mismos puntos clave.
El desplegable tiene su propio callback (app.py), que vuelve a llamar a detalle_vuelo. El detalle usa los
datos del periodo sin filtrar (así se ve también con quién forma pareja aunque no cumpla los filtros).
"""

import pandas as pd
from dash import dcc
from dash import html

from dashboard import datos
from dashboard import estilo
from dashboard import graficos
from dashboard.paginas import comun

ID_SELECTOR = "selector-vuelo"
ID_DETALLE = "detalle-vuelo"
ID_VER_REPETICION = "ver-vuelo-repeticion"
ID_HORA_VUELO = "hora-vuelo"

# Al ver un vuelo en la repetición, empieza un poco antes de su primera detección
ANTELACION_REPETICION_S = 20

# Líneas de referencia del perfil de altitud: (altitud en ft, rótulo, posición del rótulo). El de 500 ft va
# debajo de su línea porque la de 800 ft está muy cerca.
LINEAS_ALTITUD = [
    (graficos.ALTITUD_INICIO_VIRAJE_FT, "500 ft", "bottom right"),
    (graficos.ALTITUD_NADP_BAJA_FT, "800 ft", "top right"),
    (graficos.ALTITUD_NADP_ALTA_FT, "3000 ft", "top right"),
]


def fila_de(tabla, clave):
    """La fila de una tabla de resultados de un despegue (por su clave), o None si no está."""
    filas = tabla[tabla["CLAVE"] == clave]
    if len(filas) == 0:
        return None
    return filas.iloc[0]


def opciones_vuelos(despegues):
    """Opciones del desplegable: "VLG3YR · 05:00:28 · RWY 24L", ordenadas por ATOT."""
    opciones = []
    for indice in despegues.sort_values("ATOT_S").index:
        fila = despegues.loc[indice]
        texto = fila["CALLSIGN"] + " · " + fila["ATOT"] + " · " + fila["RUNWAY"].replace("LEBL-", "RWY ")
        opciones.append({"label": texto, "value": fila["CLAVE"]})
    return opciones


def punto_clave(nombre, color, latitud, longitud, hora, altitud, ias):
    """Diccionario con los datos de un punto clave (para el mapa y los perfiles)."""
    return {"nombre": nombre, "color": color, "lat": latitud, "lon": longitud,
            "instante_s": datos.hora_atot_s(hora), "altitud": altitud, "ias": ias,
            "texto": nombre + " · " + str(hora) + " · " + comun.numero(altitud, 0, "ft")}


def puntos_clave(trayectoria, umbral, viraje, nadp):
    """Lista de puntos clave del vuelo que tienen datos: THR, inicio de giro, 800 ft y 3000 ft."""
    puntos = []
    if umbral is not None and not pd.isna(umbral["THR_LAT"]):
        puntos.append(punto_clave("THR (DER)", estilo.PUNTO_THR, umbral["THR_LAT"], umbral["THR_LON"],
                                  umbral["THR_TIME"], umbral["THR_ALT_FT"], umbral["THR_IAS_KT"]))
    if viraje is not None and not pd.isna(viraje["TURN_LAT"]):
        deteccion = graficos.deteccion_a_la_hora(trayectoria, viraje["TURN_TIME"])
        puntos.append(punto_clave("Start of turn", estilo.PUNTO_GIRO, viraje["TURN_LAT"], viraje["TURN_LON"],
                                  viraje["TURN_TIME"], viraje["TURN_ALT_FT"], deteccion["IAS_KT"]))
    if nadp is not None:
        for altitud_ft, columna_hora, columna_altitud, columna_ias, color in (
                (graficos.ALTITUD_NADP_BAJA_FT, "TIME_800", "ALT_800_FT", "IAS_800_KT", estilo.PUNTO_800),
                (graficos.ALTITUD_NADP_ALTA_FT, "TIME_3000", "ALT_3000_FT", "IAS_3000_KT", estilo.PUNTO_3000)):
            if pd.isna(nadp[columna_hora]):
                continue
            deteccion = graficos.deteccion_a_la_hora(trayectoria, nadp[columna_hora])
            puntos.append(punto_clave(str(altitud_ft) + " ft", color, deteccion["LAT"], deteccion["LON"],
                                      nadp[columna_hora], nadp[columna_altitud], nadp[columna_ias]))
    return puntos


def parejas_con_incumplimiento(separaciones, clave):
    """Texto con las parejas en las que está el vuelo y que incumplen algo, o "None"."""
    del_vuelo = separaciones[(separaciones["CLAVE_PRECEDENTE"] == clave) | (separaciones["CLAVE_SUCESIVO"] == clave)]
    incumplen = del_vuelo[datos.algun_incumplimiento(del_vuelo)]
    textos = []
    for indice in incumplen.index:
        pareja = incumplen.loc[indice]
        tipos = []
        for columna in datos.COLUMNAS_INCUMPLIMIENTO:
            if str(pareja[columna]) == datos.VERDADERO:
                tipos.append(columna.replace("INC_", "").replace("_", " "))
        if pareja["CLAVE_SUCESIVO"] == clave:
            texto = "behind " + pareja["LEADER_CALLSIGN"]
        else:
            texto = "ahead of " + pareja["FOLLOWER_CALLSIGN"]
        textos.append(texto + " (" + ", ".join(tipos) + ")")
    if len(textos) == 0:
        return "None"
    return "; ".join(textos)


def ficha_vuelo(trayectoria, umbral, viraje, nadp, separaciones, clave):
    """Ficha con los datos del vuelo."""
    primera = trayectoria.iloc[0]
    origen_sid = "from the flight plan"
    if str(primera["SID_DEDUCED"]) == datos.VERDADERO:
        origen_sid = "deduced from the route"
    pares = [
        ("Callsign", primera["CALLSIGN"]),
        ("Runway", primera["RUNWAY"].replace("LEBL-", "RWY ")),
        ("ATOT", primera["ATOT"]),
        ("Aircraft type", str(primera["AIRCRAFT_TYPE"])),
        ("Wake", str(primera["WAKE"])),
        ("Engine class", str(primera["ENGINE_CLASS"])),
        ("SID", str(primera["SID"]) + " (" + origen_sid + ")"),
    ]
    if umbral is not None and not pd.isna(umbral["THR_TIME"]):
        texto_pasa = "passes over the THR"
        if str(umbral["PASSES_THR"]) != datos.VERDADERO:
            texto_pasa = "crosses outside the THR polygon"
        pares.append(("At the threshold", comun.numero(umbral["THR_ALT_FT"], 0, "ft") + " · "
                      + comun.numero(umbral["THR_IAS_KT"], 0, "kt") + " · " + texto_pasa))
    else:
        pares.append(("At the threshold", "does not cross the DER line"))
    if nadp is not None:
        pares.append(("NADP", str(nadp["NADP"]) + " (IAS difference " + comun.numero(nadp["IAS_DIFF_KT"], 0, "kt")
                      + ")"))
    if viraje is not None and not pd.isna(viraje["TURN_TIME"]):
        pares.append(("Start of turn", str(viraje["TURN_TIME"]) + " · " + comun.numero(viraje["TURN_ALT_FT"], 0, "ft")
                      + " · method " + str(viraje["METHOD"])))
        texto_cruce = "No"
        if str(viraje["CROSSES_R234"]) == datos.VERDADERO:
            texto_cruce = "Yes"
        pares.append(("Crosses R-234", texto_cruce))
    pares.append(("Pairs with infringement", parejas_con_incumplimiento(separaciones, clave)))
    return comun.ficha(pares)


def detalle_vuelo(datos_periodo, clave, hay_conexion):
    """Ficha, mapa y perfiles de un vuelo (por su clave "CALLSIGN ATOT")."""
    trayectoria = datos_periodo["trayectorias"]
    trayectoria = trayectoria[trayectoria["CLAVE"] == clave].sort_values("TIME_S")
    if len(trayectoria) == 0:
        return comun.aviso("Choose a flight in the list above.")
    umbral = fila_de(datos_periodo["umbral"], clave)
    viraje = fila_de(datos_periodo["viraje"], clave)
    nadp = fila_de(datos_periodo["nadp"], clave)
    puntos = puntos_clave(trayectoria, umbral, viraje, nadp)

    puntos_altitud = []
    puntos_ias = []
    for punto in puntos:
        puntos_altitud.append({"nombre": punto["nombre"], "color": punto["color"],
                               "instante_s": punto["instante_s"], "valor": punto["altitud"]})
        puntos_ias.append({"nombre": punto["nombre"], "color": punto["color"],
                           "instante_s": punto["instante_s"], "valor": punto["ias"]})
    color = estilo.COLOR_PISTA[trayectoria.iloc[0]["RUNWAY"]]

    boton = html.Div([
        html.Button("▶  Watch this departure in Live replay", id=ID_VER_REPETICION, n_clicks=0,
                    className="boton boton-repeticion"),
        dcc.Store(id=ID_HORA_VUELO, data=trayectoria["TIME_S"].min() - ANTELACION_REPETICION_S),
    ], className="fila-boton")
    return html.Div([boton, comun.rejilla([
        comun.tarjeta("Flight data", "Data of the flight plan and results of every analysis for this departure.",
                      ficha_vuelo(trayectoria, umbral, viraje, nadp, datos_periodo["separaciones"], clave)),
        comun.tarjeta_mapa(
            "Trajectory and key points",
            "Every radar detection of the flight, with the crossing of the threshold, the start of the turn and "
            "the detections taken at 800 ft and 3000 ft.",
            graficos.mapa_vuelo(trayectoria, puntos, hay_conexion), hay_conexion),
        comun.tarjeta_grafica(
            "Altitude profile",
            "QNH-corrected altitude at each detection, with 500, 800 and 3000 ft and the key points.",
            graficos.perfil(trayectoria, "ALT_CORRECTED_FT", "Altitude", "ft", LINEAS_ALTITUD, puntos_altitud, color)),
        comun.tarjeta_grafica(
            "IAS profile",
            "Indicated airspeed (BDS 6.0) at each detection, with the same key points.",
            graficos.perfil(trayectoria, "IAS_KT", "IAS", "kt", [], puntos_ias, color)),
        comun.tarjeta_grafica(
            "How the start of the turn is found",
            "RA and the change of TTA arrive every 16 s: the turn starts at the first sample with |RA| ≥ 3° and a "
            "change of TTA ≥ 3° to the same side; then the instant is refined to the second with the heading "
            "(every 4 s). Dotted lines: ±3°. Only RWY 24L departures.",
            graficos.deteccion_viraje(trayectoria, viraje), ancho_completo=True),
    ])])


def contenido(filtrados, datos_periodo, hay_conexion):
    """Contenido de la página Flight explorer: el desplegable y el detalle del primer vuelo."""
    despegues = filtrados["despegues"]
    if len(despegues) == 0:
        return comun.sin_despegues()
    opciones = opciones_vuelos(despegues)
    inicial = opciones[0]["value"]
    return comun.pagina([
        html.Div([
            html.Label("Flight (type to search by callsign, time or runway)", className="filtro-titulo"),
            dcc.Dropdown(id=ID_SELECTOR, options=opciones, value=inicial, clearable=False, searchable=True,
                         className="desplegable selector-vuelo"),
        ], className="tarjeta"),
        html.Div(detalle_vuelo(datos_periodo, inicial, hay_conexion), id=ID_DETALLE),
    ])
