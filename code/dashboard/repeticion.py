"""
repeticion.py

Datos de la página Live replay: la repetición del día con los aviones moviéndose sobre el mapa.

La animación la hace el navegador (assets/replay.js), no Python: si cada fotograma pasara por el servidor
irían unas cinco peticiones por segundo con todo el mapa, y no se vería fluido. Por eso aquí solo se prepara,
una vez por periodo y filtros, un diccionario con lo que necesita el navegador:
    - vuelos: por cada despegue, sus detecciones (hora, posición, altitud, IAS, rumbo) y los datos del plan;
    - parejas: los despegues consecutivos de separations.csv, con las mínimas que les tocan;
    - eventos: momentos interesantes del día (incumplimientos, la pareja más cercana, virajes antes de
      402 ft) para saltar directamente a ellos.
El navegador interpola entre detecciones (línea recta, como interpolacion.py) y calcula en cada fotograma la
distancia entre las parejas que están en el aire a la vez.

Los números se redondean (posición a 5 decimales, unos 1 m) para que el diccionario pese poco: el día entero
son unas 25 000 detecciones.
"""

import math

import pandas as pd

from dashboard import datos
from funciones import planes
from funciones import umbral

DECIMALES_GRADOS = 5
DECIMALES_NM = 3
DECIMALES_HORA = 1

METROS_POR_NM = 1852

# Antes del primer despegue y después del último se deja un poco de margen en la barra de tiempo
MARGEN_INICIO_S = 60
MARGEN_FIN_S = 30

# Al saltar a un evento, la repetición empieza unos segundos antes para ver cómo se llega a él
ANTELACION_EVENTO_S = 45

# Al abrir la página, la repetición se pone en el tramo de 10 minutos con más despegues, para no empezar
# con el cielo vacío
SEGUNDOS_TRAMO_TRAFICO = 600

# Nombres cortos de las pistas (los que se ven en el mapa)
NOMBRE_PISTA = {planes.PISTA_24L: "24L", planes.PISTA_06R: "06R"}

# Tipos de evento (el navegador les pone el color)
EVENTO_INCUMPLIMIENTO = "incumplimiento"
EVENTO_MAS_CERCANA = "cercana"
EVENTO_VIRAJE = "viraje"

# Incumplimientos de una pareja: (columna de separations.csv, nombre corto, zona en la que se mide)
INCUMPLIMIENTOS = [
    ("INC_RADAR_TWR", "Radar 3 NM", "TWR"),
    ("INC_WAKE_TWR", "Wake", "TWR"),
    ("INC_LOA", "LoA", "TWR"),
    ("INC_RADAR_TMA", "Radar 3 NM", "TMA"),
    ("INC_WAKE_TMA", "Wake", "TMA"),
]


def redondear(valor, decimales):
    """Número redondeado, o None si no hay dato (en JSON sale null)."""
    if valor is None or pd.isna(valor):
        return None
    return round(float(valor), decimales)


def lista(columna, decimales):
    """Columna de pandas pasada a lista de números redondeados (None donde no hay dato)."""
    valores = []
    for valor in columna:
        valores.append(redondear(valor, decimales))
    return valores


def distancia_al_der(x, y, pista):
    """
    Distancia (NM) de un punto del plano estereográfico al DER de su pista, para el perfil vertical. Antes de
    llegar al DER (carrera de despegue) es negativa y se mide a lo largo del eje de la pista; después, en
    línea recta. Así el perfil empieza en la pista y no da la vuelta en el DER.
    """
    x_der, y_der, ux, uy = umbral.EJES[pista]
    a_lo_largo_m, lateral_m = umbral.posicion_respecto_eje(x, y, umbral.EJES[pista])
    if a_lo_largo_m < 0:
        return a_lo_largo_m / METROS_POR_NM
    return math.hypot(x - x_der, y - y_der)


def datos_vuelo(detecciones):
    """Diccionario de un despegue para el navegador (las claves son cortas: se repiten 500 veces)."""
    primera = detecciones.iloc[0]
    pista = primera["RUNWAY"]
    distancias = []
    for x, y in zip(detecciones["X_NM"], detecciones["Y_NM"]):
        distancias.append(round(distancia_al_der(x, y, pista), DECIMALES_NM))
    return {
        "clave": primera["CLAVE"],
        "callsign": str(primera["CALLSIGN"]),
        "pista": NOMBRE_PISTA.get(pista, str(pista)),
        "sid": str(primera["SID"]),
        "tipo": str(primera["AIRCRAFT_TYPE"]),
        "estela": str(primera["WAKE"]),
        "atot": str(primera["ATOT"]),
        "t": lista(detecciones["TIME_S"], DECIMALES_HORA),
        "lat": lista(detecciones["LAT"], DECIMALES_GRADOS),
        "lon": lista(detecciones["LON"], DECIMALES_GRADOS),
        "x": lista(detecciones["X_NM"], DECIMALES_NM),
        "y": lista(detecciones["Y_NM"], DECIMALES_NM),
        "alt": lista(detecciones["ALT_CORRECTED_FT"], 0),
        "ias": lista(detecciones["IAS_KT"], 0),
        "rumbo": lista(detecciones["HDG_DEG"], 0),
        "dist": distancias,
    }


def texto_incumplimientos(pareja):
    """Lista de incumplimientos de una pareja ("LoA TWR", "Radar 3 NM TMA"...)."""
    textos = []
    for columna, nombre, zona in INCUMPLIMIENTOS:
        if str(pareja[columna]) == datos.VERDADERO:
            textos.append(nombre + " " + zona)
    return textos


def datos_pareja(pareja, indices):
    """
    Diccionario de una pareja (índices del precedente y del sucesivo en la lista de vuelos y mínimas).
    La mínima que se usa en directo es la mayor de la radar (3 NM) y la de estela; la LoA solo se aplica en
    la zona TWR, así que se enseña aparte.
    """
    estela = redondear(pareja["WAKE_MIN_DIST_NM"], 1)
    loa = redondear(pareja["LOA_MIN_DIST_NM"], 1)
    return {
        "precedente": indices[pareja["CLAVE_PRECEDENTE"]],
        "sucesivo": indices[pareja["CLAVE_SUCESIVO"]],
        "estela": estela,
        "loa": loa,
        "incumple": texto_incumplimientos(pareja),
    }


def hora_s(texto):
    """Segundos desde medianoche de una hora "hh:mm:ss.sss", o None si está vacía."""
    if texto is None or pd.isna(texto) or str(texto) == "":
        return None
    return datos.hora_atot_s(texto)


def eventos_separacion(separaciones):
    """
    Eventos de las parejas: cada pareja que incumple alguna mínima (en el momento en que se mide: la detección
    TWR o el mínimo TMA) y la pareja más cercana del periodo.
    """
    eventos = []
    for indice, pareja in separaciones.iterrows():
        textos = texto_incumplimientos(pareja)
        if len(textos) == 0:
            continue
        # Si incumple en TWR, el momento es la detección TWR; si solo en TMA, el mínimo TMA
        solo_tma = True
        for texto in textos:
            if not texto.endswith("TMA"):
                solo_tma = False
        hora = hora_s(pareja["TWR_TIME"])
        distancia = pareja["TWR_DIST_NM"]
        if solo_tma:
            hora = hora_s(pareja["TMA_MIN_TIME"])
            distancia = pareja["TMA_MIN_DIST_NM"]
        if hora is None:
            continue
        eventos.append({"t": hora, "tipo": EVENTO_INCUMPLIMIENTO,
                        "texto": (pareja["LEADER_CALLSIGN"] + " → " + pareja["FOLLOWER_CALLSIGN"] + ": "
                                  + ", ".join(textos) + " (" + format(distancia, ".2f") + " NM)")})

    # La pareja más cercana de todo el periodo (en TWR o en TMA)
    mejor = None
    for indice, pareja in separaciones.iterrows():
        for columna_distancia, columna_hora in (("TWR_DIST_NM", "TWR_TIME"), ("TMA_MIN_DIST_NM", "TMA_MIN_TIME")):
            distancia = pareja[columna_distancia]
            if pd.isna(distancia):
                continue
            if mejor is None or distancia < mejor[0]:
                mejor = (distancia, hora_s(pareja[columna_hora]), pareja["LEADER_CALLSIGN"],
                         pareja["FOLLOWER_CALLSIGN"])
    if mejor is not None and mejor[1] is not None:
        eventos.append({"t": mejor[1], "tipo": EVENTO_MAS_CERCANA,
                        "texto": (mejor[2] + " → " + mejor[3] + ", " + format(mejor[0], ".2f")
                                  + " NM, the closest of the period")})
    return eventos


def eventos_viraje(viraje):
    """Eventos de los virajes de la 24L que empiezan antes de 402 ft (antes de lo que permite la carta SID)."""
    eventos = []
    pronto = viraje[viraje["TURN_WINDOW"] == "Early"]
    for indice, fila in pronto.iterrows():
        hora = hora_s(fila["TURN_TIME"])
        if hora is None:
            continue
        eventos.append({"t": hora, "tipo": EVENTO_VIRAJE,
                        "texto": (fila["CALLSIGN"] + " at " + format(fila["TURN_ALT_FT"], ".0f")
                                  + " ft (below 402 ft)")})
    return eventos


def hora_evento(evento):
    """Hora de un evento (para ordenarlos)."""
    return evento["t"]


def momento_con_trafico(despegues):
    """
    Momento en que empieza la repetición: el despegue del medio del tramo de 10 minutos con más despegues.
    Para entonces los primeros del tramo ya están en el aire y los demás salen enseguida.
    """
    horas = sorted(despegues["ATOT_S"].dropna())
    mejor_inicio = 0
    mejor_cuenta = 0
    for inicio in range(len(horas)):
        fin = inicio
        while fin < len(horas) and horas[fin] < horas[inicio] + SEGUNDOS_TRAMO_TRAFICO:
            fin = fin + 1
        if fin - inicio > mejor_cuenta:
            mejor_inicio = inicio
            mejor_cuenta = fin - inicio
    return horas[mejor_inicio + mejor_cuenta // 2]


def preparar(filtrados):
    """
    Diccionario de la repetición con los despegues que cumplen los filtros: vuelos, parejas, eventos,
    principio y final de la barra de tiempo y el momento en que empieza.
    """
    trayectorias = filtrados["trayectorias"].sort_values(["CLAVE", "TIME_S"])
    vuelos = []
    indices = {}
    for clave, detecciones in trayectorias.groupby("CLAVE", sort=False):
        indices[clave] = len(vuelos)
        vuelos.append(datos_vuelo(detecciones))

    # Solo las parejas con los dos despegues en la repetición (el precedente puede no cumplir los filtros)
    parejas = []
    separaciones = filtrados["separaciones"]
    for indice, pareja in separaciones.iterrows():
        if pareja["CLAVE_PRECEDENTE"] in indices and pareja["CLAVE_SUCESIVO"] in indices:
            parejas.append(datos_pareja(pareja, indices))

    eventos = eventos_separacion(separaciones) + eventos_viraje(filtrados["viraje"])
    eventos.sort(key=hora_evento)
    for evento in eventos:
        evento["salto"] = max(0, evento["t"] - ANTELACION_EVENTO_S)
        evento["t"] = round(evento["t"], DECIMALES_HORA)

    if len(vuelos) == 0:
        return {"vuelos": [], "parejas": [], "eventos": [], "inicio": 0, "fin": 1, "arranque": 0}
    inicio = trayectorias["TIME_S"].min() - MARGEN_INICIO_S
    fin = trayectorias["TIME_S"].max() + MARGEN_FIN_S
    arranque = min(max(momento_con_trafico(filtrados["despegues"]), inicio), fin)
    return {"vuelos": vuelos, "parejas": parejas, "eventos": eventos,
            "inicio": math.floor(inicio), "fin": math.ceil(fin), "arranque": math.floor(arranque)}
