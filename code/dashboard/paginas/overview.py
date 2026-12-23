"""
overview.py

Página Overview: resumen de todo el periodo con los filtros actuales.
    - cuatro cifras grandes (despegues, parejas, incumplimientos LoA y la pareja más cercana) que suben de 0 a
      su valor al cargar la página (assets/efectos.js), y debajo el resto de indicadores;
    - "Briefing": tres o cuatro frases de conclusión calculadas con los datos filtrados (hora punta,
      incumplimiento más frecuente, pareja más cercana y viraje), así que cambian con el periodo y los filtros;
    - línea del tiempo del periodo: despegues cada 10 minutos por pista, con una marca encima de cada pareja
      que incumple alguna mínima (al pulsarla se abre Live replay en ese momento);
    - mapa con todas las trayectorias, de color según la pista;
    - incumplimientos por tipo de separación y donuts de pistas y de cumplimiento.
"""

import pandas as pd
from dash import dcc
from dash import html

from dashboard import datos
from dashboard import estilo
from dashboard import graficos
from dashboard.paginas import comun

NADP_1 = "NADP 1"
NADP_2 = "NADP 2"

# Identificador de la línea del tiempo (su clickData lo usa el callback de app.py para ir a Live replay)
ID_LINEA_TIEMPO = "overview-linea-tiempo"

SEGUNDOS_TRAMO_PUNTA = graficos.SEGUNDOS_TRAMO_LINEA_TIEMPO
MINIMA_RADAR_NM = graficos.MINIMA_RADAR_NM


def texto_altitud(tabla, pista):
    """Mediana de la altitud de paso por el umbral de una pista (solo los que pasan), como "395"."""
    de_la_pista = tabla[(tabla["RUNWAY"] == pista) & datos.es_verdad(tabla["PASSES_THR"])]
    altitudes = de_la_pista["THR_ALT_FT"].dropna()
    if len(altitudes) == 0:
        return "-"
    return format(altitudes.median(), ".0f")


def cuentas_incumplimientos(separaciones):
    """Diccionario con las parejas que incumplen cada cosa, las medidas en TWR y las que tienen pérdida operativa."""
    estela_twr = datos.es_verdad(separaciones["INC_WAKE_TWR"])
    estela_tma = datos.es_verdad(separaciones["INC_WAKE_TMA"])
    radar_twr = datos.es_verdad(separaciones["INC_RADAR_TWR"])
    radar_tma = datos.es_verdad(separaciones["INC_RADAR_TMA"])
    # Pérdida operativa: incumplimiento con menos de 1000 ft de diferencia de altitud (radar o estela)
    perdida_twr = datos.es_verdad(separaciones["LOSS_RADAR_TWR"]) | datos.es_verdad(separaciones["LOSS_WAKE_TWR"])
    perdida_tma = datos.es_verdad(separaciones["LOSS_RADAR_TMA"]) | datos.es_verdad(separaciones["LOSS_WAKE_TMA"])
    return {
        "parejas": len(separaciones),
        "medidas_twr": int(separaciones["TWR_DIST_NM"].notna().sum()),
        "loa": int(datos.es_verdad(separaciones["INC_LOA"]).sum()),
        "radar_twr": int(radar_twr.sum()),
        "radar_tma": int(radar_tma.sum()),
        "radar": int((radar_twr | radar_tma).sum()),
        "estela": int((estela_twr | estela_tma).sum()),
        "estela_aplica": int((separaciones["INC_WAKE_TWR"].astype(str) != datos.NO_APLICA).sum()),
        "perdidas_twr": int(perdida_twr.sum()),
        "perdidas_tma": int(perdida_tma.sum()),
    }


def pareja_mas_cercana(separaciones):
    """
    La pareja que más se acerca en todo el periodo (en la zona TWR o en la TMA): diccionario con la distancia,
    los callsigns, la zona y la hora, o None si no hay ninguna distancia medida.
    """
    mejor = None
    for indice, pareja in separaciones.iterrows():
        for columna_distancia, columna_hora, zona in (("TWR_DIST_NM", "TWR_TIME", "TWR"),
                                                      ("TMA_MIN_DIST_NM", "TMA_MIN_TIME", "TMA")):
            distancia = pareja[columna_distancia]
            if pd.isna(distancia):              # esa zona no tiene medida
                continue
            if mejor is None or distancia < mejor["distancia"]:
                mejor = {"distancia": distancia, "precedente": pareja["LEADER_CALLSIGN"],
                         "sucesivo": pareja["FOLLOWER_CALLSIGN"], "zona": zona, "hora": str(pareja[columna_hora])}
    return mejor


def kpis(filtrados):
    """Las cuatro cifras grandes y la fila del resto de indicadores."""
    despegues = filtrados["despegues"]
    separaciones = filtrados["separaciones"]
    nadp = filtrados["nadp"]
    viraje = filtrados["viraje"]
    umbral = filtrados["umbral"]

    total_despegues = len(despegues)
    en_24l = int((despegues["RUNWAY"] == "LEBL-24L").sum())
    en_06r = int((despegues["RUNWAY"] == "LEBL-06R").sum())
    cuentas = cuentas_incumplimientos(separaciones)
    parejas = cuentas["parejas"]

    nadp_1 = int((nadp["NADP"] == NADP_1).sum())
    nadp_2 = int((nadp["NADP"] == NADP_2).sum())
    clasificados = nadp_1 + nadp_2

    dentro = int((viraje["TURN_WINDOW"] == graficos.VENTANA_DENTRO).sum())
    con_altitud = int(viraje["TURN_WINDOW"].notna().sum())
    cruces = int(datos.es_verdad(viraje["CROSSES_R234"]).sum())

    cercana = pareja_mas_cercana(separaciones)
    valor_cercana = "-"
    detalle_cercana = "no distance measured"
    estado_cercana = comun.ESTADO_NEUTRO
    if cercana is not None:
        valor_cercana = format(cercana["distancia"], ".2f") + " NM"
        detalle_cercana = cercana["precedente"] + " → " + cercana["sucesivo"] + ", " + cercana["zona"] + " zone"
        estado_cercana = comun.ESTADO_BIEN
        if cercana["distancia"] < MINIMA_RADAR_NM:
            estado_cercana = comun.ESTADO_MAL

    grandes = html.Div([
        comun.kpi_grande(str(total_despegues), "Departures",
                         "RWY 24L " + comun.cuenta_y_porcentaje(en_24l, total_despegues) + " · RWY 06R "
                         + comun.cuenta_y_porcentaje(en_06r, total_despegues)),
        comun.kpi_grande(str(parejas), [comun.termino("Pairs", "pair"), " analysed"],
                         [comun.cuenta_y_porcentaje(cuentas["medidas_twr"], parejas) + " measured in the ",
                          comun.termino("TWR zone", "TWR")]),
        comun.kpi_grande(str(cuentas["loa"]), [comun.termino("LoA"), " infringements"],
                         comun.porcentaje(cuentas["loa"], parejas) + " of " + str(parejas) + " pairs",
                         comun.estado_incumplimientos(cuentas["loa"]), con_rotulo=False),
        comun.kpi_grande(valor_cercana, "Closest pair", detalle_cercana, estado_cercana),
    ], className="fila-heroes")

    resto = comun.fila_kpis([
        comun.kpi(str(cuentas["radar_twr"]) + " / " + str(cuentas["radar_tma"]),
                  ["Radar 3 NM infringements, ", comun.termino("TWR"), " / ", comun.termino("TMA")],
                  comun.dos_porcentajes(cuentas["radar_twr"], cuentas["radar_tma"], parejas) + " of "
                  + str(parejas) + " pairs",
                  comun.estado_incumplimientos(cuentas["radar_twr"] + cuentas["radar_tma"]), con_rotulo=False),
        comun.kpi(str(cuentas["estela"]), [comun.termino("Wake", "wake"), " infringements"],
                  comun.porcentaje(cuentas["estela"], parejas) + " of " + str(parejas) + " pairs · "
                  + comun.porcentaje(cuentas["estela"], cuentas["estela_aplica"]) + " of the "
                  + str(cuentas["estela_aplica"]) + " with a wake minimum",
                  comun.estado_incumplimientos(cuentas["estela"]), con_rotulo=False),
        comun.kpi(str(cuentas["perdidas_twr"]) + " / " + str(cuentas["perdidas_tma"]),
                  [comun.termino("Operational losses", "loss"), ", ", comun.termino("TWR"), " / ",
                   comun.termino("TMA")],
                  comun.dos_porcentajes(cuentas["perdidas_twr"], cuentas["perdidas_tma"], parejas) + " of "
                  + str(parejas) + " pairs",
                  comun.estado_incumplimientos(cuentas["perdidas_twr"] + cuentas["perdidas_tma"]),
                  con_rotulo=False),
        comun.kpi(str(nadp_1) + " / " + str(nadp_2), [comun.termino("NADP"), " 1 / 2, RWY 24L"],
                  comun.dos_porcentajes(nadp_1, nadp_2, clasificados) + " of " + str(clasificados) + " classified"),
        comun.kpi(str(dentro), ["Turns in the 402–500 ft ", comun.termino("window")],
                  comun.porcentaje(dentro, con_altitud) + " of " + str(con_altitud) + " RWY 24L turns"),
        comun.kpi(str(cruces), [comun.termino("R-234 (DVOR BCN)", "R-234"), " crossings"],
                  comun.porcentaje(cruces, len(viraje)) + " of " + str(len(viraje)) + " RWY 24L departures",
                  comun.estado_incumplimientos(cruces)),
        comun.kpi(texto_altitud(umbral, "LEBL-24L") + " / " + texto_altitud(umbral, "LEBL-06R") + " ft",
                  ["Median altitude at the ", comun.termino("DER")], "RWY 24L / RWY 06R"),
    ])
    return html.Div([grandes, resto], className="bloque-kpis")


# Briefing: frases de conclusión calculadas con los datos

def frase(partes):
    """
    Una frase del briefing a partir de una lista de trozos: los textos van tal cual y las cifras, que se pasan
    como ("cifra", texto), van resaltadas.
    """
    hijos = []
    for parte in partes:
        if isinstance(parte, tuple):
            hijos.append(html.Strong(parte[1], className="briefing-cifra"))
        else:
            hijos.append(parte)
    return hijos


def frase_hora_punta(despegues):
    """Hora y tramo de 10 minutos con más despegues, con su % sobre todos los despegues."""
    if len(despegues) == 0:
        return None
    horas = (despegues["ATOT_S"] // datos.SEGUNDOS_POR_HORA).astype(int)
    cuentas_hora = horas.value_counts()
    hora_punta = int(cuentas_hora.idxmax())
    tramos = (despegues["ATOT_S"] // SEGUNDOS_TRAMO_PUNTA).astype(int)
    cuentas_tramo = tramos.value_counts()
    tramo_punta = int(cuentas_tramo.idxmax())
    inicio_tramo = tramo_punta * SEGUNDOS_TRAMO_PUNTA
    texto_tramo = (graficos.segundos_a_hora(inicio_tramo)[:5] + "–"
                   + graficos.segundos_a_hora(inicio_tramo + SEGUNDOS_TRAMO_PUNTA)[:5])
    texto_hora = format(hora_punta, "02d") + ":00–" + format(hora_punta + 1, "02d") + ":00"
    en_la_hora = int(cuentas_hora.max())
    en_el_tramo = int(cuentas_tramo.max())
    return frase(["Peak hour ", ("cifra", texto_hora), " UTC with ", ("cifra", str(en_la_hora)),
                  " departures (" + comun.porcentaje(en_la_hora, len(despegues)) + " of the total). "
                  "Busiest 10 minutes: " + texto_tramo + " UTC, ", ("cifra", str(en_el_tramo)),
                  " departures (" + comun.porcentaje(en_el_tramo, len(despegues)) + ")."])


def frase_incumplimientos(separaciones):
    """El tipo de separación que más se incumple, comparado con los otros dos."""
    cuentas = cuentas_incumplimientos(separaciones)
    parejas = cuentas["parejas"]
    if parejas == 0:
        return None
    tipos = [["LoA", cuentas["loa"]], ["Radar 3 NM", cuentas["radar"]], ["Wake", cuentas["estela"]]]
    # Del más frecuente al menos frecuente; con el mismo número, se mantiene el orden de la lista
    ordenados = []
    for numero in range(len(tipos)):
        ordenados.append([-tipos[numero][1], numero])
    ordenados.sort()
    primero = tipos[ordenados[0][1]]
    segundo = tipos[ordenados[1][1]]
    tercero = tipos[ordenados[2][1]]
    if primero[1] == 0:
        return frase(["No pair infringes any minimum (", ("cifra", "0"), " of " + str(parejas) + " pairs, "
                      + comun.porcentaje(0, parejas) + ")."])
    return frase([primero[0] + " is the most infringed minimum: ", ("cifra", str(primero[1])), " of ",
                  str(parejas), " pairs (", ("cifra", comun.porcentaje(primero[1], parejas)), "). ",
                  segundo[0] + ": " + str(segundo[1]) + " pairs (" + comun.porcentaje(segundo[1], parejas) + "). "
                  + tercero[0] + ": " + str(tercero[1]) + " pairs (" + comun.porcentaje(tercero[1], parejas)
                  + ")."])


def frase_mas_cercana(separaciones):
    """La pareja que más se acerca y si queda por debajo de la mínima radar."""
    cercana = pareja_mas_cercana(separaciones)
    if cercana is None:
        return None
    comparacion = "above"
    if cercana["distancia"] < MINIMA_RADAR_NM:
        comparacion = "below"
    return frase(["Closest pair: ", ("cifra", cercana["precedente"] + " → " + cercana["sucesivo"]), ", ",
                  ("cifra", format(cercana["distancia"], ".2f") + " NM"), " in the " + cercana["zona"]
                  + " zone at " + cercana["hora"][:8] + " UTC, " + comparacion + " the 3 NM radar minimum."])


def frase_viraje(viraje, nadp):
    """Cuántos virajes de la 24L empiezan en la ventana de 402 a 500 ft (o, sin virajes, el reparto de NADP)."""
    con_altitud = int(viraje["TURN_WINDOW"].notna().sum())
    if con_altitud > 0:
        dentro = int((viraje["TURN_WINDOW"] == graficos.VENTANA_DENTRO).sum())
        tarde = int((viraje["TURN_WINDOW"] == graficos.VENTANA_DESPUES).sum())
        return frase([("cifra", str(dentro)), " of " + str(con_altitud) + " RWY 24L turns (",
                      ("cifra", comun.porcentaje(dentro, con_altitud)),
                      ") start in the 402–500 ft window; ", ("cifra", str(tarde)), " ("
                      + comun.porcentaje(tarde, con_altitud) + ") start at 500 ft or above."])
    nadp_2 = int((nadp["NADP"] == NADP_2).sum())
    clasificados = int(nadp["NADP"].isin([NADP_1, NADP_2]).sum())
    if clasificados == 0:
        return None
    return frase([("cifra", str(nadp_2)), " of " + str(clasificados) + " RWY 24L departures (",
                  ("cifra", comun.porcentaje(nadp_2, clasificados)), ") fly NADP 2."])


def briefing(filtrados):
    """Tarjeta con las frases de conclusión (las que tienen datos con los filtros actuales)."""
    frases = [frase_hora_punta(filtrados["despegues"]), frase_incumplimientos(filtrados["separaciones"]),
              frase_mas_cercana(filtrados["separaciones"]), frase_viraje(filtrados["viraje"], filtrados["nadp"])]
    elementos = []
    for hijos in frases:
        if hijos is None:
            continue
        numero = format(len(elementos) + 1, "02d")
        elementos.append(html.Li([html.Span(numero, className="briefing-numero"),
                                  html.P(hijos, className="briefing-texto")], className="briefing-item"))
    return html.Div([
        html.Div(html.H3("Briefing", className="tarjeta-titulo"), className="tarjeta-cabecera"),
        html.Ol(elementos, className="briefing-lista"),
    ], className="tarjeta briefing")


def contenido(filtrados, hay_conexion, hora_inicio, hora_fin):
    """Contenido de la página Overview con los datos ya filtrados."""
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()

    linea = comun.tarjeta(
        "Timeline",
        "Departures every 10 minutes. Each mark is a pair that infringes a minimum: click it to watch that "
        "moment in Live replay.",
        dcc.Graph(id=ID_LINEA_TIEMPO,
                  figure=graficos.linea_tiempo(filtrados["despegues"], filtrados["separaciones"], hora_inicio,
                                               hora_fin),
                  config=estilo.CONFIG_GRAFICA, className="grafica grafica-pulsable"),
        ancho_completo=True,
    )
    mapa = comun.tarjeta(
        "Departure trajectories",
        "Radar detections up to 6000 ft. Hover a point to see the flight.",
        html.Div(comun.aviso_sin_conexion(hay_conexion)
                 + [comun.grafica(graficos.mapa_trayectorias(filtrados["trayectorias"], hay_conexion))]),
    )
    return html.Div([
        comun.intro("Main figures of the period with the current filters. Underlined terms show their "
                    "definition when you hover over them."),
        kpis(filtrados),
        html.Div([briefing(filtrados), mapa], className="rejilla-briefing"),
        linea,
        comun.rejilla([
            comun.tarjeta_grafica(
                "Departures per hour (ATOT)", None,
                graficos.despegues_por_hora(filtrados["despegues"], hora_inicio, hora_fin)),
            comun.tarjeta_grafica(
                "Infringements by separation type", None,
                graficos.incumplimientos_por_tipo(filtrados["separaciones"])),
            comun.tarjeta_grafica(
                "Departures by runway", None,
                graficos.donut_pistas(filtrados["despegues"])),
            comun.tarjeta_grafica(
                "Pairs that comply with each minimum",
                "Radar and wake: TWR or TMA zone. LoA: TWR zone only. Wake only applies to the combinations "
                "of the wake table.",
                graficos.donut_cumplimiento(filtrados["separaciones"])),
        ]),
    ], className="pagina")
