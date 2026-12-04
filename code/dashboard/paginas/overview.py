"""
overview.py

Página Overview: resumen de todo el periodo con los filtros actuales.
    - indicadores (KPI) de despegues, parejas, separaciones, NADP, viraje y umbral;
    - mapa con todas las trayectorias, de color según la pista;
    - despegues por hora, apilados por pista;
    - incumplimientos por tipo de separación;
    - donuts de los despegues por pista y de las parejas que cumplen o incumplen cada mínima.
"""

from dash import html

from dashboard import datos
from dashboard import graficos
from dashboard.paginas import comun

NADP_1 = "NADP 1"
NADP_2 = "NADP 2"


def texto_altitud(tabla, pista):
    """Mediana de la altitud de paso por el umbral de una pista (solo los que pasan), como "395"."""
    de_la_pista = tabla[(tabla["RUNWAY"] == pista) & datos.es_verdad(tabla["PASSES_THR"])]
    altitudes = de_la_pista["THR_ALT_FT"].dropna()
    if len(altitudes) == 0:
        return "-"
    return format(altitudes.median(), ".0f")


def kpis(filtrados):
    """Tarjetas KPI de la página."""
    despegues = filtrados["despegues"]
    separaciones = filtrados["separaciones"]
    nadp = filtrados["nadp"]
    viraje = filtrados["viraje"]
    umbral = filtrados["umbral"]

    total_despegues = len(despegues)
    en_24l = int((despegues["RUNWAY"] == "LEBL-24L").sum())
    en_06r = int((despegues["RUNWAY"] == "LEBL-06R").sum())

    parejas = len(separaciones)
    medidas_twr = int(separaciones["TWR_DIST_NM"].notna().sum())
    loa = int(datos.es_verdad(separaciones["INC_LOA"]).sum())
    radar_twr = int(datos.es_verdad(separaciones["INC_RADAR_TWR"]).sum())
    radar_tma = int(datos.es_verdad(separaciones["INC_RADAR_TMA"]).sum())
    estela = int((datos.es_verdad(separaciones["INC_WAKE_TWR"]) | datos.es_verdad(separaciones["INC_WAKE_TMA"])).sum())
    estela_aplica = int((separaciones["INC_WAKE_TWR"].astype(str) != datos.NO_APLICA).sum())

    nadp_1 = int((nadp["NADP"] == NADP_1).sum())
    nadp_2 = int((nadp["NADP"] == NADP_2).sum())
    clasificados = nadp_1 + nadp_2

    dentro = int((viraje["TURN_WINDOW"] == graficos.VENTANA_DENTRO).sum())
    con_altitud = int(viraje["TURN_WINDOW"].notna().sum())
    cruces = int(datos.es_verdad(viraje["CROSSES_R234"]).sum())

    return comun.fila_kpis([
        comun.kpi(str(total_despegues), "Departures", "24L: " + str(en_24l) + " · 06R: " + str(en_06r)),
        comun.kpi(str(parejas), "Pairs analysed", str(medidas_twr) + " measured in the TWR zone"),
        comun.kpi(comun.porcentaje(loa, parejas), "LoA infringements", comun.texto_de(loa, parejas, "pairs"),
                  comun.estado_incumplimientos(loa)),
        comun.kpi(comun.dos_porcentajes(radar_twr, radar_tma, parejas),
                  "Radar 3 NM, TWR / TMA",
                  str(radar_twr) + " and " + str(radar_tma) + " of " + str(parejas) + " pairs",
                  comun.estado_incumplimientos(radar_twr + radar_tma)),
        comun.kpi(comun.porcentaje(estela, parejas), "Wake infringements",
                  comun.texto_de(estela, parejas, "pairs") + " (applies to " + str(estela_aplica) + ")",
                  comun.estado_incumplimientos(estela)),
        comun.kpi(comun.dos_porcentajes(nadp_1, nadp_2, clasificados),
                  "NADP 1 / NADP 2 (24L)", str(nadp_1) + " / " + str(nadp_2) + " of " + str(clasificados)
                  + " classified"),
        comun.kpi(comun.porcentaje(dentro, con_altitud), "Turns in the 402-500 ft window",
                  comun.texto_de(dentro, con_altitud, "24L turns")),
        comun.kpi(str(cruces), "R-234 crossings", "of " + str(len(viraje)) + " 24L departures",
                  comun.estado_incumplimientos(cruces)),
        comun.kpi(texto_altitud(umbral, "LEBL-24L") + " / " + texto_altitud(umbral, "LEBL-06R") + " ft",
                  "Median altitude at the DER", "RWY 24L / RWY 06R"),
    ])


def contenido(filtrados, hay_conexion, hora_inicio, hora_fin):
    """Contenido de la página Overview con los datos ya filtrados."""
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()

    mapa = comun.tarjeta(
        "Departure trajectories",
        "Every radar detection of each departure up to 6000 ft, coloured by runway. Hover a point to see "
        "the flight, its SID, the time and the altitude.",
        html.Div(comun.aviso_sin_conexion(hay_conexion)
                 + [comun.grafica(graficos.mapa_trayectorias(filtrados["trayectorias"], hay_conexion))]),
        ancho_completo=True,
    )
    return html.Div([
        kpis(filtrados),
        comun.rejilla([
            mapa,
            comun.tarjeta_grafica(
                "Departures per hour",
                "Number of departures in each hour of ATOT, stacked by runway.",
                graficos.despegues_por_hora(filtrados["despegues"], hora_inicio, hora_fin)),
            comun.tarjeta_grafica(
                "Infringements by separation type",
                "Pairs of consecutive departures that infringe each minimum (green: none; red: some).",
                graficos.incumplimientos_por_tipo(filtrados["separaciones"])),
            comun.tarjeta_grafica(
                "Departures by runway",
                "Share of the departures of the period that take off from each runway.",
                graficos.donut_pistas(filtrados["despegues"])),
            comun.tarjeta_grafica(
                "Pairs that comply with each minimum",
                "Radar and wake: infringement in the TWR or the TMA zone; LoA: TWR zone only. Wake does not "
                "apply to most pairs (combinations outside the wake table).",
                graficos.donut_cumplimiento(filtrados["separaciones"])),
        ]),
    ], className="pagina")
