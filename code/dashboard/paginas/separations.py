"""
separations.py

Página Separations: separaciones entre despegues consecutivos (radar, estela y LoA).
    - cuatro indicadores: parejas analizadas, incumplimientos LoA, distancia más corta y parejas con estela;
    - tabla resumen: radar / estela / LoA en TWR y TMA (incumplimientos y pérdidas operativas, "x of N (p %)");
    - donuts de las parejas que cumplen o incumplen cada mínima;
    - histogramas de la distancia TWR y de la mínima en TMA, con la línea de 3 NM;
    - dispersión del tiempo entre despegues frente a la distancia TWR;
    - cumplimiento de la LoA por pareja de clases de motor y misma / distinta SID;
    - estadísticas de la distancia TWR y de la mínima en TMA (media, varianza, desviación, P95, mínimo y
      máximo) y parejas que incumplen, en total y por grupo; el grupo se elige con un selector (pareja de
      estelas, misma / distinta SID, compañía o tipo del sucesivo, pareja de SID o pistas) que tiene su
      propio callback en app.py;
    - tabla de parejas (ordenar, filtrar, exportar) con las que incumplen resaltadas, con la pista de cada
      avión (las parejas se forman entre pistas);
    - detalle de la pareja elegida en la tabla: mapa y distancia frente al tiempo.
"""

import pandas as pd
from dash import dcc
from dash import html

from dashboard import datos
from dashboard import graficos
from dashboard.paginas import comun

ID_TABLA = "tabla-parejas"
ID_DETALLE = "detalle-pareja"
ID_VER_REPETICION = "ver-pareja-repeticion"
ID_HORA_PAREJA = "hora-pareja"

# Al ver una pareja en la repetición, empieza un poco antes del despegue del precedente
ANTELACION_REPETICION_S = 20

TEXTO_SI = "Yes"
TEXTO_NO = "No"
RESULTADO_INCUMPLE = "Infringement"
RESULTADO_CUMPLE = "OK"
DECIMALES_TABLA = 2

# Tablas de estadísticas de las distancias (en NM, con 2 decimales), por grupo
CABECERAS_ESTADISTICAS = ["Group", "Pairs", "Measured", "Mean", "Variance (NM²)", "Std. dev.", "P95", "Min",
                          "Max", "Infringing pairs"]
DECIMALES_ESTADISTICAS = 2
MAXIMO_GRUPOS = 10                         # los 10 grupos con más parejas; el resto, en "Others"
INCUMPLIMIENTOS_TWR = ["INC_RADAR_TWR", "INC_WAKE_TWR", "INC_LOA"]
INCUMPLIMIENTOS_TMA = ["INC_RADAR_TMA", "INC_WAKE_TMA"]

# Selector de la agrupación de las estadísticas: (valor, texto). Compañía y tipo son los del sucesivo, que
# es el que mantiene (o no) la separación respecto al precedente.
ID_AGRUPACION = "agrupacion-separaciones"
ID_ESTADISTICAS = "estadisticas-separaciones"
AGRUPACION_ESTELA = "estela"
AGRUPACION_MISMA_SID = "misma_sid"
AGRUPACION_COMPANIA = "compania"
AGRUPACION_TIPO = "tipo"
AGRUPACION_PAREJA_SID = "pareja_sid"
AGRUPACION_PISTAS = "pistas"
AGRUPACIONES = [
    (AGRUPACION_ESTELA, "Wake pair"),
    (AGRUPACION_MISMA_SID, "Same / different SID"),
    (AGRUPACION_COMPANIA, "Follower airline"),
    (AGRUPACION_TIPO, "Follower aircraft type"),
    (AGRUPACION_PAREJA_SID, "SID pair"),
    (AGRUPACION_PISTAS, "Runways"),
]
AGRUPACION_INICIAL = AGRUPACION_ESTELA

# Columnas de la tabla: (identificador, título, tipo). Los identificadores son los de separations.csv
# salvo RESULT, WAKE y ENGINE, que se preparan en datos_tabla (igual que el texto de las pistas).
COLUMNAS_TABLA = [
    ("RESULT", "Result", "text"),
    ("LEADER_RUNWAY", "Leader runway", "text"),
    ("FOLLOWER_RUNWAY", "Follower runway", "text"),
    ("LEADER_CALLSIGN", "Leader", "text"),
    ("FOLLOWER_CALLSIGN", "Follower", "text"),
    ("LEADER_ATOT", "Leader ATOT", "text"),
    ("FOLLOWER_ATOT", "Follower ATOT", "text"),
    ("TIME_BETWEEN_DEP_S", "Time between (s)", "numeric"),
    ("TWR_DIST_NM", "TWR distance (NM)", "numeric"),
    ("TMA_MIN_DIST_NM", "TMA minimum (NM)", "numeric"),
    ("LOA_MIN_DIST_NM", "LoA minimum (NM)", "numeric"),
    ("SAME_SID", "Same SID", "text"),
    ("WAKE", "Wake L → F", "text"),
    ("ENGINE", "Engine L → F", "text"),
    ("INC_RADAR_TWR", "Radar TWR", "text"),
    ("INC_RADAR_TMA", "Radar TMA", "text"),
    ("INC_WAKE_TWR", "Wake TWR", "text"),
    ("INC_WAKE_TMA", "Wake TMA", "text"),
    ("INC_LOA", "LoA", "text"),
    ("LEADER_OUT_TWR", "Leader out at TWR", "text"),
]
COLUMNAS_SI_NO = ["SAME_SID", "INC_RADAR_TWR", "INC_RADAR_TMA", "INC_WAKE_TWR", "INC_WAKE_TMA", "INC_LOA",
                  "LEADER_OUT_TWR"]
COLUMNAS_DECIMALES = ["TWR_DIST_NM", "TMA_MIN_DIST_NM"]
COLUMNAS_ANCHAS = ["WAKE", "ENGINE"]
# Columnas de pista: en la tabla solo "24L" / "06R" (con "LEBL-24L" la celda salta de línea y la fila crece)
COLUMNAS_PISTA = ["LEADER_RUNWAY", "FOLLOWER_RUNWAY"]
PREFIJO_PISTA = "LEBL-"

# Tabla resumen: (criterio, [incumplimiento TWR, pérdida TWR, incumplimiento TMA, pérdida TMA]).
# None = no se aplica (la LoA solo es de la zona TWR y no tiene pérdida operativa).
FILAS_RESUMEN = [
    ("Radar 3 NM", ["INC_RADAR_TWR", "LOSS_RADAR_TWR", "INC_RADAR_TMA", "LOSS_RADAR_TMA"]),
    ("Wake", ["INC_WAKE_TWR", "LOSS_WAKE_TWR", "INC_WAKE_TMA", "LOSS_WAKE_TMA"]),
    ("LoA", ["INC_LOA", None, None, None]),
]
CABECERAS_RESUMEN = ["Minimum", "TWR infringements", "TWR operational losses", "TMA infringements",
                     "TMA operational losses"]


def si_no(valor):
    """Texto de la tabla para un valor True / False / NA del CSV."""
    texto = str(valor)
    if texto == datos.VERDADERO:
        return TEXTO_SI
    if texto == datos.NO_APLICA:
        return datos.NO_APLICA
    return TEXTO_NO


def distancia_mas_corta(separaciones):
    """
    La distancia más corta entre dos despegues seguidos, en TWR o en TMA. Devuelve (distancia, zona, pareja)
    o (None, "", None) si no hay ninguna distancia medida.
    """
    mejor = None
    zona = ""
    pareja = None
    for columna, nombre_zona, columna_hora in (("TWR_DIST_NM", "TWR", "TWR_TIME"),
                                               ("TMA_MIN_DIST_NM", "TMA", "TMA_MIN_TIME")):
        valores = separaciones[columna].dropna()
        if len(valores) == 0:
            continue
        indice = valores.idxmin()
        if mejor is None or valores[indice] < mejor:
            mejor = valores[indice]
            zona = nombre_zona + " zone at " + str(separaciones.at[indice, columna_hora])[:8] + " UTC"
            pareja = separaciones.loc[indice]
    return mejor, zona, pareja


def kpis(separaciones):
    """Las cuatro tarjetas de la página."""
    total = len(separaciones)
    medidas = int(separaciones["TWR_DIST_NM"].notna().sum())
    fuera = int(datos.es_verdad(separaciones["LEADER_OUT_TWR"]).sum())
    loa = int(datos.es_verdad(separaciones["INC_LOA"]).sum())

    # Parejas a las que se aplica la separación por estela y sus combinaciones (por ejemplo Heavy → Medium)
    aplica = separaciones[separaciones["INC_WAKE_TWR"].astype(str) != datos.NO_APLICA]
    combinaciones = []
    for precedente, sucesivo in zip(aplica["LEADER_WAKE"], aplica["FOLLOWER_WAKE"]):
        texto = str(precedente) + " → " + str(sucesivo)
        if texto not in combinaciones:
            combinaciones.append(texto)
    estela = int((datos.es_verdad(aplica["INC_WAKE_TWR"]) | datos.es_verdad(aplica["INC_WAKE_TMA"])).sum())
    # % de parejas a las que se aplica y, de esas, cuántas incumplen
    detalle_estela = (comun.porcentaje(len(aplica), total) + " of " + str(total) + " pairs · "
                      + comun.cuenta_y_porcentaje(estela, len(aplica)) + " of them infringing")
    if len(combinaciones) > 0:
        detalle_estela = detalle_estela + " · " + ", ".join(combinaciones)

    distancia, zona, pareja = distancia_mas_corta(separaciones)
    detalle_distancia = "-"
    if pareja is not None:
        detalle_distancia = pareja["LEADER_CALLSIGN"] + " → " + pareja["FOLLOWER_CALLSIGN"] + " · " + zona

    return comun.fila_kpis([
        comun.kpi(str(total), [comun.termino("Pairs", "pair"), " analysed"],
                  comun.cuenta_y_porcentaje(medidas, total) + " measured · "
                  + comun.cuenta_y_porcentaje(fuera, total) + " with the leader already out"),
        comun.kpi(comun.porcentaje(loa, total), [comun.termino("LoA"), " infringements"],
                  comun.texto_de(loa, total, "pairs"), comun.estado_incumplimientos(loa), con_rotulo=False),
        comun.kpi(comun.numero(distancia, 2, "NM"), "Closest pair", detalle_distancia),
        comun.kpi(str(len(aplica)), ["Pairs with a ", comun.termino("wake"), " minimum"], detalle_estela),
    ])


def tabla_resumen(separaciones):
    """Tabla resumen: una fila por mínima (radar, estela, LoA) y una columna por zona y tipo, "x of N (p %)"."""
    total = len(separaciones)
    filas = []
    for nombre, columnas in FILAS_RESUMEN:
        fila = [nombre]
        for columna in columnas:
            if columna is None:
                fila.append(comun.celda_no_aplica())
            else:
                fila.append(comun.celda_cuenta(int(datos.es_verdad(separaciones[columna]).sum()), total))
        filas.append(fila)
    distancia = int(datos.es_verdad(separaciones["INC_WAKE_TWR_DIST"]).sum())
    tiempo = int(datos.es_verdad(separaciones["INC_WAKE_TWR_TIME"]).sum())
    nota = ("Wake in the TWR zone counts infringements by distance, " + comun.cuenta_y_porcentaje(distancia, total)
            + ", or by time, " + comun.cuenta_y_porcentaje(tiempo, total)
            + ". An operational loss is an infringement with less than 1000 ft of altitude difference.")
    return html.Div([comun.tabla_html(CABECERAS_RESUMEN, filas), html.P(nota, className="nota-tabla")])


def datos_tabla(separaciones):
    """Filas de la tabla de parejas (lista de diccionarios), con los textos ya preparados."""
    incumplen = datos.algun_incumplimiento(separaciones)
    filas = []
    for indice in separaciones.index:
        pareja = separaciones.loc[indice]
        # El identificador de la fila es la clave del sucesivo: con él se sabe qué pareja se ha pulsado
        fila = {"id": pareja["CLAVE_SUCESIVO"]}
        for columna, titulo, tipo in COLUMNAS_TABLA:
            if columna in COLUMNAS_SI_NO:
                fila[columna] = si_no(pareja[columna])
            elif columna in COLUMNAS_DECIMALES:
                if pd.isna(pareja[columna]):
                    fila[columna] = None
                else:
                    fila[columna] = round(pareja[columna], DECIMALES_TABLA)
            elif columna == "RESULT":
                if incumplen[indice]:
                    fila[columna] = RESULTADO_INCUMPLE
                else:
                    fila[columna] = RESULTADO_CUMPLE
            elif columna in COLUMNAS_PISTA:
                fila[columna] = str(pareja[columna]).replace(PREFIJO_PISTA, "")
            elif columna == "WAKE":
                fila[columna] = str(pareja["LEADER_WAKE"]) + " → " + str(pareja["FOLLOWER_WAKE"])
            elif columna == "ENGINE":
                fila[columna] = str(pareja["LEADER_ENGINE"]) + " → " + str(pareja["FOLLOWER_ENGINE"])
            else:
                fila[columna] = pareja[columna]
        filas.append(fila)
    return filas


def pareja_inicial(separaciones):
    """Pareja que se enseña antes de elegir ninguna: la primera que incumple o, si no hay, la primera."""
    if len(separaciones) == 0:
        return None
    incumplen = separaciones[datos.algun_incumplimiento(separaciones)]
    if len(incumplen) > 0:
        return incumplen.iloc[0]["CLAVE_SUCESIVO"]
    return separaciones.iloc[0]["CLAVE_SUCESIVO"]


def detalle(datos_periodo, clave_sucesivo, hay_conexion):
    """Detalle de una pareja (por la clave de su sucesivo): mapa y distancia frente al tiempo."""
    separaciones = datos_periodo["separaciones"]
    elegida = separaciones[separaciones["CLAVE_SUCESIVO"] == clave_sucesivo]
    if len(elegida) == 0:
        return comun.aviso("Click a pair in the table to see its trajectories and its distance over time.")
    pareja = elegida.iloc[0]

    muestras = datos_periodo["muestras"]
    muestras = muestras[(muestras["LEADER_CALLSIGN"] == pareja["LEADER_CALLSIGN"])
                        & (muestras["FOLLOWER_CALLSIGN"] == pareja["FOLLOWER_CALLSIGN"])
                        & (muestras["RUNWAY"] == pareja["RUNWAY"])]

    nombre = pareja["LEADER_CALLSIGN"] + " → " + pareja["FOLLOWER_CALLSIGN"]
    resumen = (pareja["LEADER_RUNWAY"].replace("LEBL-", "RWY ") + " → "
               + pareja["FOLLOWER_RUNWAY"].replace("LEBL-", "RWY ") + " · ATOT " + pareja["LEADER_ATOT"] + " → "
               + pareja["FOLLOWER_ATOT"] + " · " + str(pareja["LEADER_TYPE"]) + " → " + str(pareja["FOLLOWER_TYPE"])
               + " · SID " + str(pareja["LEADER_SID"]) + " → " + str(pareja["FOLLOWER_SID"]))
    avisos = []
    if str(pareja["LEADER_OUT_TWR"]) == datos.VERDADERO:
        avisos.append(comun.aviso("At the TWR detection of the follower the leader had already left the radar "
                                  "data (above 6000 ft or outside the area): no distance is measured and the "
                                  "pair counts as compliant."))
    hora = datos.hora_atot_s(pareja["LEADER_ATOT"]) - ANTELACION_REPETICION_S
    return html.Div([
        html.Div([
            html.Div([html.H3("Selected pair: " + nombre, className="detalle-titulo"),
                      html.P(resumen, className="detalle-resumen")]),
            html.Button("▶  Watch this pair in Live replay", id=ID_VER_REPETICION, n_clicks=0,
                        className="boton boton-repeticion"),
            dcc.Store(id=ID_HORA_PAREJA, data=hora),
        ], className="fila-boton"),
        html.Div(avisos),
        comun.rejilla([
            comun.tarjeta_mapa(
                "Trajectories of the pair",
                "Leader in white, follower in cyan. The marked points are the TWR detection and the closest "
                "point in the TMA zone, joined to the leader position.",
                graficos.mapa_pareja(datos_periodo["trayectorias"], pareja, hay_conexion), hay_conexion),
            comun.tarjeta_grafica(
                "Distance over time",
                "Distance at each detection of the follower, with the minima of this pair.",
                graficos.distancia_tiempo(muestras, pareja)),
        ]),
    ])


def texto_pareja(columna_precedente, columna_sucesivo):
    """Columna de texto "precedente → sucesivo" (por ejemplo Medium → Medium)."""
    return columna_precedente.astype(str) + " → " + columna_sucesivo.astype(str)


def columna_grupos(separaciones, agrupacion):
    """Grupo de cada pareja según la agrupación elegida en el selector (ver AGRUPACIONES)."""
    if agrupacion == AGRUPACION_ESTELA:
        return texto_pareja(separaciones["LEADER_WAKE"], separaciones["FOLLOWER_WAKE"])
    if agrupacion == AGRUPACION_MISMA_SID:
        grupos = []
        for misma in datos.es_verdad(separaciones["SAME_SID"]):
            if misma:
                grupos.append("Same SID")
            else:
                grupos.append("Different SID")
        return pd.Series(grupos, index=separaciones.index)
    if agrupacion == AGRUPACION_COMPANIA:
        return separaciones["FOLLOWER_CALLSIGN"].str[:datos.LETRAS_COMPANIA]
    if agrupacion == AGRUPACION_TIPO:
        return separaciones["FOLLOWER_TYPE"].astype(str)
    if agrupacion == AGRUPACION_PAREJA_SID:
        return texto_pareja(separaciones["LEADER_SID"], separaciones["FOLLOWER_SID"])
    return texto_pareja(separaciones["LEADER_RUNWAY"].str.replace("LEBL-", ""),
                        separaciones["FOLLOWER_RUNWAY"].str.replace("LEBL-", ""))


def fila_estadisticas(nombre, parejas, total, columna, columnas_incumplimiento):
    """
    Fila de una tabla de estadísticas: grupo, parejas (con su % sobre las 'total' de la página), parejas con la
    distancia medida, media, varianza, desviación, P95, mínimo y máximo de la distancia, y parejas que
    incumplen alguna mínima de la zona. Las medidas y las que incumplen llevan el % sobre las parejas del grupo.
    """
    distancias = parejas[columna].dropna()
    incumplen = pd.Series(False, index=parejas.index)
    for columna_incumplimiento in columnas_incumplimiento:
        incumplen = incumplen | datos.es_verdad(parejas[columna_incumplimiento])
    cuenta = int(incumplen.sum())
    return [nombre, comun.cuenta_y_porcentaje(len(parejas), total),
            comun.cuenta_y_porcentaje(len(distancias), len(parejas)),
            comun.numero(comun.media(distancias), DECIMALES_ESTADISTICAS),
            comun.numero(comun.varianza(distancias), DECIMALES_ESTADISTICAS),
            comun.numero(comun.desviacion(distancias), DECIMALES_ESTADISTICAS),
            comun.numero(comun.percentil(distancias, comun.PERCENTIL_95), DECIMALES_ESTADISTICAS),
            comun.numero(comun.minimo(distancias), DECIMALES_ESTADISTICAS),
            comun.numero(comun.maximo(distancias), DECIMALES_ESTADISTICAS),
            html.Td(comun.cuenta_y_porcentaje(cuenta, len(parejas)), className=comun.clase_celda(cuenta))]


def filas_estadisticas(separaciones, agrupacion, columna, columnas_incumplimiento):
    """
    Filas de estadísticas de una distancia (TWR_DIST_NM o TMA_MIN_DIST_NM): todas las parejas y una fila por
    grupo (los MAXIMO_GRUPOS con más parejas y el resto junto en "Others"). La distancia solo existe en las
    parejas medidas (las LEADER_OUT_TWR no tienen), pero los incumplimientos cuentan sobre todas.
    """
    total = len(separaciones)
    filas = [fila_estadisticas("All pairs", separaciones, total, columna, columnas_incumplimiento)]
    grupos, orden = comun.grupos_principales(columna_grupos(separaciones, agrupacion), MAXIMO_GRUPOS,
                                             graficos.NOMBRE_RESTO)
    for nombre in orden:
        filas.append(fila_estadisticas(nombre, separaciones[grupos == nombre], total, columna,
                                       columnas_incumplimiento))
    return filas


def tablas_estadisticas(separaciones, agrupacion):
    """Dos tablas de estadísticas por grupo: distancia en la detección TWR y distancia mínima en TMA (NM)."""
    return html.Div([
        html.H4("Distance at the TWR detection (NM). Infringing pairs: radar, wake or LoA in the TWR zone",
                className="metodo-subtitulo"),
        comun.tabla_html(CABECERAS_ESTADISTICAS,
                         filas_estadisticas(separaciones, agrupacion, "TWR_DIST_NM", INCUMPLIMIENTOS_TWR)),
        html.H4("Closest distance in the TMA zone (NM). Infringing pairs: radar or wake in the TMA zone",
                className="metodo-subtitulo"),
        comun.tabla_html(CABECERAS_ESTADISTICAS,
                         filas_estadisticas(separaciones, agrupacion, "TMA_MIN_DIST_NM", INCUMPLIMIENTOS_TMA)),
    ])


def selector_agrupacion():
    """Selector de la agrupación de las tablas de estadísticas (tiene su propio callback en app.py)."""
    opciones = []
    for valor, texto in AGRUPACIONES:
        opciones.append({"label": texto, "value": valor})
    return html.Div([html.Span("Group by", className="selector-etiqueta"),
                     dcc.RadioItems(id=ID_AGRUPACION, options=opciones, value=AGRUPACION_INICIAL, inline=True,
                                    className="selector-periodo")], className="selector-pagina")


def contenido(filtrados, datos_periodo, hay_conexion):
    """Contenido de la página Separations con los datos ya filtrados."""
    separaciones = filtrados["separaciones"]
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()
    if len(separaciones) == 0:
        return comun.pagina(comun.aviso("No pair matches the filters. Press Reset filters in the left panel.",
                                        "aviso-atencion"))

    return comun.pagina([
        comun.intro(["Distance between consecutive departures against the radar, ", comun.termino("wake"),
                     " and ", comun.termino("LoA"), " minima. Click a row of the pairs table to see that pair "
                     "on the map and in Live replay."]),
        kpis(separaciones),
        comun.rejilla([
            comun.tarjeta(
                "Infringements and operational losses",
                "n/a: the minimum does not apply in that zone.",
                tabla_resumen(separaciones), ancho_completo=True),
            comun.tarjeta_grafica(
                "Pairs that comply with each minimum",
                "Radar and wake: TWR or TMA zone. LoA: TWR zone only. Wake only applies to the combinations "
                "of the wake table.",
                graficos.donut_cumplimiento(separaciones), ancho_completo=True),
            comun.tarjeta_grafica(
                "Distance in the TWR and TMA zones",
                "TWR: distance at the first detection of the follower. TMA: closest distance of each pair "
                "later on. Left of the red line: below the 3 NM radar minimum.",
                graficos.histograma_distancias(separaciones)),
            comun.tarjeta_grafica(
                "Time between departures and TWR distance", None,
                graficos.dispersion_tiempo_distancia(separaciones)),
            comun.tarjeta_grafica(
                "LoA compliance by engine class and SID",
                "Engine class leader → follower and same or different SID group. Red: TWR distance below the "
                "LoA minimum.",
                graficos.loa_por_clases(separaciones), ancho_completo=True),
            comun.tarjeta(
                "Distance statistics by group",
                ["All pairs and the 10 groups with most pairs (the rest in Others). ", comun.termino("P95"),
                 ": 95th percentile. Measured is lower than Pairs when the leader had already left the radar "
                 "data. Pairs: % of all the pairs. Measured and Infringing pairs: % of the pairs of the group."],
                html.Div([selector_agrupacion(),
                          html.Div(tablas_estadisticas(separaciones, AGRUPACION_INICIAL), id=ID_ESTADISTICAS)]),
                ancho_completo=True),
            comun.tarjeta(
                "All pairs",
                "Click a row to see the pair below. Infringing pairs are highlighted. Sort or filter any column, "
                "for example Yes under LoA.",
                html.Div(comun.tabla_datos(ID_TABLA, datos_tabla(separaciones), COLUMNAS_TABLA, COLUMNAS_ANCHAS),
                         className="tabla-pulsable"),
                ancho_completo=True),
        ]),
        html.Div(detalle(datos_periodo, pareja_inicial(separaciones), hay_conexion), id=ID_DETALLE),
    ])
