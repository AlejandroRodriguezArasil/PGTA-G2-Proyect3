"""
graficos.py

Funciones que devuelven las figuras de Plotly del dashboard. Solo dibujan: reciben tablas ya leídas y
filtradas (datos.py) y no calculan ningún resultado nuevo. Los colores, tamaños y la plantilla salen de
estilo.py, así que todas las gráficas se ven igual.

Los títulos y el subtítulo de cada gráfica ("cómo leerla") van en la tarjeta que la contiene (las
páginas), no dentro de la figura: así se leen mejor y se adaptan al ancho de la pantalla.
"""

import math

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from dashboard import datos
from dashboard import estilo
from dashboard.paginas import comun
from funciones import planes
from funciones import umbral

# Puntos de referencia (datos del enunciado y de la carta SID), en grados decimales:
#   THR 24L = DER 06R: 41°17'31.99"N 2°06'11.81"E      THR 06R = DER 24L: 41°16'56.32"N 2°04'27.66"E
THR_24L_LAT = 41.2922194
THR_24L_LON = 2.1032806
THR_06R_LAT = 41.2823111
THR_06R_LON = 2.0743500
#   DVOR BCN: 41°18'25.6"N 2°06'28.1"E        punto de costa del R-234: 41°16'05.4"N 2°02'00.0"E
DVOR_LAT = 41.3071111
DVOR_LON = 2.1078056
COSTA_LAT = 41.2681667
COSTA_LON = 2.0333333

# Extremos de cada pista de despegue: (umbral de despegue, DER). La 24L despega del THR 24L hacia el
# THR 06R (que es su DER) y la 06R al revés.
EXTREMOS_PISTA = {
    "LEBL-24L": (THR_24L_LAT, THR_24L_LON, THR_06R_LAT, THR_06R_LON),
    "LEBL-06R": (THR_06R_LAT, THR_06R_LON, THR_24L_LAT, THR_24L_LON),
}

# Valores de referencia de los análisis (los mismos que en funciones/), para dibujar sus líneas
MINIMA_RADAR_NM = 3
ALTITUD_INICIO_VIRAJE_FT = 500        # nota del AIP (funciones/viraje.py)
ALTITUD_MINIMA_VIRAJE_FT = 402        # rumbo de pista hasta 402 ft (carta SID, funciones/viraje.py)
VENTANA_ANTES = "Early"               # valores de TURN_WINDOW (funciones/viraje.py)
VENTANA_DENTRO = "In window"
VENTANA_DESPUES = "Late"
RADIAL_234_DEG = 234
ALTITUD_NADP_BAJA_FT = 800            # funciones/nadp.py
ALTITUD_NADP_ALTA_FT = 3000

# Barras y tablas por grupo (compañía, tipo, SID...): solo los grupos con más vuelos; el resto va junto
# en "Others"
MAXIMO_GRUPOS_NADP = 10
NOMBRE_RESTO = "Others"

# Gráficos de donut: hueco del centro (fracción del radio) y separación entre donuts de la misma figura
HUECO_DONUT = 0.55
SEPARACION_DONUTS = 0.04
# Fracción mínima de una porción para escribir su porcentaje dentro (las más pequeñas lo llevan fuera)
PORCION_MINIMA_DENTRO = 0.10

# Tramos de los histogramas
TRAMO_ALTITUD_FT = 80                 # como el ejemplo del enunciado para la altitud en el umbral
TRAMO_ALTITUD_VIRAJE_FT = 50
TRAMO_IAS_KT = 5
TRAMO_RADIAL_DEG = 1

# Ancho de los tramos de los histogramas de distancia
TRAMO_HISTOGRAMA_NM = 0.5

# Hueco por encima de la barra más alta, para que quepa el texto "x of N"
MARGEN_SUPERIOR_BARRAS = 1.25

# Fecha cualquiera para poder dibujar las horas "hh:mm:ss" en un eje de tiempo
FECHA_BASE = "2000-01-01 "
FORMATO_HORA_EJE_SEGUNDOS = "%H:%M:%S"

SEGUNDOS_POR_HORA = 3600
SEGUNDOS_POR_MINUTO = 60

MENSAJE_SIN_DATOS = "No data matches the filters"

# Incumplimientos que se enseñan por tipo: (columna de separations.csv, nombre en la gráfica)
TIPOS_INCUMPLIMIENTO = [
    ("INC_RADAR_TWR", "Radar TWR"),
    ("INC_RADAR_TMA", "Radar TMA"),
    ("INC_WAKE_TWR", "Wake TWR"),
    ("INC_WAKE_TMA", "Wake TMA"),
    ("INC_LOA", "LoA TWR"),
]


def segundos_a_hora(segundos):
    """Texto "hh:mm:ss" de unos segundos desde medianoche (para los tooltips)."""
    total = int(segundos)
    horas = total // SEGUNDOS_POR_HORA
    minutos = (total % SEGUNDOS_POR_HORA) // SEGUNDOS_POR_MINUTO
    resto = total % SEGUNDOS_POR_MINUTO
    return format(horas, "02d") + ":" + format(minutos, "02d") + ":" + format(resto, "02d")


def horas_a_fechas(horas):
    """Pasa una columna de horas "hh:mm:ss" a fechas, para usarla en un eje de tiempo."""
    return pd.to_datetime(FECHA_BASE + horas.astype(str))


def texto_numero(valor, decimales):
    """Número con 'decimales' decimales, o "-" si no hay dato (para los tooltips)."""
    if pd.isna(valor):
        return "-"
    return format(valor, "." + str(decimales) + "f")


def donuts(lista, alto=None):
    """
    Uno o varios gráficos de donut, uno al lado de otro en la misma figura. 'lista' tiene un elemento por
    donut: (título, etiquetas, valores, colores). El título va en el centro del donut con el total debajo;
    cada porción enseña su porcentaje y, al pasar el ratón, el número de casos. Las porciones con 0 casos no
    se dibujan, pero siguen en la leyenda.
    """
    if alto is None:
        alto = estilo.ALTO_DONUT
    total_general = 0
    for titulo, etiquetas, valores, colores in lista:
        total_general = total_general + sum(valores)
    if total_general == 0:
        return figura_vacia(alto)

    figura = go.Figure()
    ancho = 1 / len(lista)
    for posicion in range(len(lista)):
        titulo, etiquetas, valores, colores = lista[posicion]
        inicio = posicion * ancho + SEPARACION_DONUTS / 2
        fin = (posicion + 1) * ancho - SEPARACION_DONUTS / 2
        # Porcentaje dentro de las porciones grandes (letra oscura) y fuera de las pequeñas (letra clara).
        # Se decide porción a porción: con "auto", Plotly saca el texto que no cabe pero lo deja oscuro.
        # Las porciones con 0 casos no llevan texto (Plotly escribiría "0.0%" sin dibujar la porción).
        total = sum(valores)
        posiciones_texto = []
        textos = []
        for valor in valores:
            if total > 0 and valor / total >= PORCION_MINIMA_DENTRO:
                posiciones_texto.append("inside")
            else:
                posiciones_texto.append("outside")
            if valor > 0:
                textos.append("%{percent:.1%}")
            else:
                textos.append("")
        figura.add_trace(go.Pie(
            labels=etiquetas, values=valores, hole=HUECO_DONUT, sort=False, direction="clockwise",
            marker={"colors": colores, "line": {"color": estilo.TARJETA, "width": estilo.ANCHO_BORDE_DONUT}},
            texttemplate=textos, textposition=posiciones_texto, insidetextorientation="horizontal",
            insidetextfont={"color": estilo.TEXTO_SOBRE_DONUT, "size": estilo.TAMANO_AYUDA},
            outsidetextfont={"color": estilo.TEXTO, "size": estilo.TAMANO_AYUDA},
            domain={"x": [inicio, fin], "y": [0, 1]}, name=titulo,
            hovertemplate="<b>" + titulo + "</b><br>%{label}: %{value} (%{percent})<extra></extra>",
        ))
        # xanchor "center": con el valor por defecto, Plotly alinea a la izquierda o a la derecha los textos
        # que están en el primer o el último tercio de la figura y no quedan en el centro del donut
        figura.add_annotation(text="<b>" + titulo + "</b><br>" + str(sum(valores)), showarrow=False,
                              x=(inicio + fin) / 2, y=0.5, xref="paper", yref="paper", xanchor="center",
                              font={"color": estilo.TEXTO, "size": estilo.TAMANO_AYUDA})
    figura.update_layout(height=alto, margin={"l": 10, "r": 10, "t": estilo.MARGEN_ARRIBA_DONUT,
                                              "b": estilo.MARGEN_LEYENDA_ABAJO},
                         legend={"orientation": "h", "x": 0.5, "xanchor": "center", "y": 0, "yanchor": "top"})
    return figura


def donut_pistas(despegues):
    """Donut de los despegues por pista (24L y 06R)."""
    etiquetas = []
    valores = []
    colores = []
    for pista in datos.PISTAS:
        etiquetas.append(pista.replace("LEBL-", "RWY "))
        valores.append(int((despegues["RUNWAY"] == pista).sum()))
        colores.append(estilo.COLOR_PISTA[pista])
    return donuts([("Departures", etiquetas, valores, colores)])


def donut_cumplimiento(separaciones):
    """
    Tres donuts, uno por mínima (radar, estela y LoA): parejas que la cumplen y que la incumplen (en TWR o
    en TMA). En la estela, además, las parejas en las que no se aplica (combinaciones fuera de la tabla).
    """
    radar = datos.es_verdad(separaciones["INC_RADAR_TWR"]) | datos.es_verdad(separaciones["INC_RADAR_TMA"])
    estela = datos.es_verdad(separaciones["INC_WAKE_TWR"]) | datos.es_verdad(separaciones["INC_WAKE_TMA"])
    estela_no_aplica = separaciones["INC_WAKE_TWR"].astype(str) == datos.NO_APLICA
    loa = datos.es_verdad(separaciones["INC_LOA"])
    total = len(separaciones)

    cumplen_estela = total - int(estela.sum()) - int(estela_no_aplica.sum())
    colores = [estilo.CUMPLE, estilo.INCUMPLE]
    colores_estela = [estilo.CUMPLE, estilo.INCUMPLE, estilo.NO_APLICA_DONUT]
    return donuts([
        ("Radar 3 NM", ["Comply", "Infringe"], [total - int(radar.sum()), int(radar.sum())], colores),
        ("Wake", ["Comply", "Infringe", "Not applicable"],
         [cumplen_estela, int(estela.sum()), int(estela_no_aplica.sum())], colores_estela),
        ("LoA", ["Comply", "Infringe"], [total - int(loa.sum()), int(loa.sum())], colores),
    ])


def donut_valores(tabla, columna, titulo, valores_y_colores):
    """
    Donut de los valores de una columna de texto (por ejemplo NADP: NADP 1 / NADP 2 / NA).
    'valores_y_colores' es la lista [(valor, color), ...] en el orden en que se dibujan.
    """
    etiquetas = []
    valores = []
    colores = []
    for valor, color in valores_y_colores:
        etiquetas.append(valor)
        valores.append(int((tabla[columna].astype(str) == valor).sum()))
        colores.append(color)
    return donuts([(titulo, etiquetas, valores, colores)])


def figura_vacia(alto, mensaje=MENSAJE_SIN_DATOS):
    """Figura sin datos, con un mensaje en el centro en vez de unos ejes vacíos."""
    figura = go.Figure()
    figura.update_layout(height=alto, xaxis={"visible": False}, yaxis={"visible": False})
    figura.add_annotation(text=mensaje, showarrow=False, xref="paper", yref="paper", x=0.5, y=0.5,
                          font={"color": estilo.TEXTO_SUAVE, "size": estilo.TAMANO_TEXTO})
    return figura


def linea_horizontal(figura, valor, texto, color, trazo, posicion="top right"):
    """
    Línea de referencia horizontal rotulada (por ejemplo, la mínima radar de 3 NM). El rótulo lleva el
    fondo de la tarjeta para que se lea aunque pase por encima de una barra o de una caja.
    """
    figura.add_hline(y=valor, line_color=color, line_dash=trazo, line_width=estilo.ANCHO_LINEA_REFERENCIA,
                     annotation_text=texto, annotation_position=posicion, annotation_bgcolor=estilo.TARJETA,
                     annotation_font={"color": color, "size": estilo.TAMANO_AYUDA})


def linea_vertical(figura, valor, texto, color, trazo, posicion="top right"):
    """Línea de referencia vertical rotulada (con el fondo de la tarjeta en el rótulo)."""
    figura.add_vline(x=valor, line_color=color, line_dash=trazo, line_width=estilo.ANCHO_LINEA_REFERENCIA,
                     annotation_text=texto, annotation_position=posicion, annotation_bgcolor=estilo.TARJETA,
                     annotation_font={"color": color, "size": estilo.TAMANO_AYUDA})


# Mapas

def figura_mapa(alto, zoom, hay_conexion, leyenda_abajo=False):
    """
    Figura de mapa centrada en LEBL, con teselas de CARTO o, sin internet, con un fondo liso.
    Con leyenda_abajo, la leyenda va debajo del mapa (para que no tape nada en los mapas pequeños);
    si no, arriba a la izquierda, encima del mapa.
    """
    figura = go.Figure()
    estilo_mapa = estilo.ESTILO_MAPA
    if not hay_conexion:
        estilo_mapa = estilo.ESTILO_MAPA_SIN_CONEXION
    leyenda = {"x": 0.01, "y": 0.99, "xanchor": "left", "yanchor": "top", "bgcolor": estilo.TARJETA,
               "bordercolor": estilo.BORDE, "borderwidth": 1, "orientation": "v"}
    margen_abajo = 0
    if leyenda_abajo:
        leyenda = {"x": 0, "y": 0, "xanchor": "left", "yanchor": "top", "orientation": "h",
                   "bgcolor": "rgba(0,0,0,0)"}
        margen_abajo = estilo.MARGEN_LEYENDA_ABAJO
    figura.update_layout(
        height=alto,
        margin={"l": 0, "r": 0, "t": 0, "b": margen_abajo},
        map={"style": estilo_mapa, "zoom": zoom,
             "center": {"lat": estilo.CENTRO_MAPA_LAT, "lon": estilo.CENTRO_MAPA_LON}},
        legend=leyenda,
    )
    anadir_pista(figura)
    return figura


def anadir_pista(figura):
    """Dibuja la pista 24L/06R (de umbral a umbral) encima del mapa."""
    figura.add_trace(go.Scattermap(
        lat=[THR_24L_LAT, THR_06R_LAT],
        lon=[THR_24L_LON, THR_06R_LON],
        mode="lines",
        line={"color": estilo.PISTA_DIBUJO, "width": estilo.ANCHO_LINEA_PISTA},
        name="RWY 24L / 06R",
        hoverinfo="name",
    ))


def puntos_con_cortes(trayectorias):
    """
    Listas para dibujar varias trayectorias en una sola traza: entre un despegue y el siguiente se pone
    un punto vacío (None) para que la línea se corte. Devuelve (latitudes, longitudes, datos del tooltip).
    """
    latitudes = []
    longitudes = []
    tooltips = []
    clave_anterior = None
    for clave, latitud, longitud, callsign, tipo, sid, instante, altitud in zip(
            trayectorias["CLAVE"], trayectorias["LAT"], trayectorias["LON"], trayectorias["CALLSIGN"],
            trayectorias["AIRCRAFT_TYPE"], trayectorias["SID"], trayectorias["TIME_S"],
            trayectorias["ALT_CORRECTED_FT"]):
        if clave_anterior is not None and clave != clave_anterior:
            latitudes.append(None)
            longitudes.append(None)
            tooltips.append(["", "", "", "", ""])
        latitudes.append(latitud)
        longitudes.append(longitud)
        tooltips.append([callsign, tipo, sid, segundos_a_hora(instante), texto_numero(altitud, 0)])
        clave_anterior = clave
    return latitudes, longitudes, tooltips


PLANTILLA_TOOLTIP_TRAYECTORIA = ("<b>%{customdata[0]}</b> · %{customdata[1]}<br>SID %{customdata[2]}<br>"
                                 "%{customdata[3]} · %{customdata[4]} ft<extra></extra>")


def mapa_trayectorias(trayectorias, hay_conexion):
    """Mapa con las trayectorias de todos los despegues, de color según la pista."""
    figura = figura_mapa(estilo.ALTO_MAPA, estilo.ZOOM_MAPA, hay_conexion)
    ordenadas = trayectorias.sort_values(["CLAVE", "TIME_S"])
    for pista in datos.PISTAS:
        de_la_pista = ordenadas[ordenadas["RUNWAY"] == pista]
        if len(de_la_pista) == 0:
            continue
        latitudes, longitudes, tooltips = puntos_con_cortes(de_la_pista)
        figura.add_trace(go.Scattermap(
            lat=latitudes, lon=longitudes, mode="lines+markers",
            line={"color": estilo.COLOR_PISTA[pista], "width": estilo.ANCHO_LINEA_TRAYECTORIA},
            marker={"size": estilo.TAMANO_PUNTO_TRAYECTORIA, "color": estilo.COLOR_PISTA[pista]},
            opacity=estilo.OPACIDAD_TRAYECTORIA,
            name=pista.replace("LEBL-", "RWY ") + " departures",
            customdata=tooltips, hovertemplate=PLANTILLA_TOOLTIP_TRAYECTORIA,
        ))
    return figura


def deteccion_a_la_hora(trayectoria, hora):
    """Detección de una trayectoria más cercana a la hora "hh:mm:ss" (None si no hay hora o detecciones)."""
    if pd.isna(hora) or len(trayectoria) == 0:
        return None
    instante = datos.hora_atot_s(hora)
    diferencias = (trayectoria["TIME_S"] - instante).abs()
    return trayectoria.loc[diferencias.idxmin()]


def anadir_trayectoria_pareja(figura, trayectoria, nombre, color):
    """Una trayectoria del detalle de una pareja."""
    latitudes, longitudes, tooltips = puntos_con_cortes(trayectoria.sort_values("TIME_S"))
    figura.add_trace(go.Scattermap(
        lat=latitudes, lon=longitudes, mode="lines+markers",
        line={"color": color, "width": estilo.ANCHO_LINEA_PAREJA},
        marker={"size": estilo.TAMANO_PUNTO_PAREJA, "color": color},
        name=nombre, customdata=tooltips, hovertemplate=PLANTILLA_TOOLTIP_TRAYECTORIA,
    ))


def anadir_punto_distancia(figura, precedente, sucesivo, hora, distancia, rotulo, color):
    """
    Marca en el mapa una muestra de distancia de la pareja: la posición del sucesivo y la detección del
    precedente más cercana en el tiempo, unidas con una línea y rotuladas con la distancia del CSV.
    """
    punto_sucesivo = deteccion_a_la_hora(sucesivo, hora)
    punto_precedente = deteccion_a_la_hora(precedente, hora)
    if punto_sucesivo is None or punto_precedente is None:
        return
    texto = rotulo + " " + texto_numero(distancia, 2) + " NM"
    figura.add_trace(go.Scattermap(
        lat=[punto_sucesivo["LAT"], punto_precedente["LAT"]],
        lon=[punto_sucesivo["LON"], punto_precedente["LON"]],
        mode="lines+markers+text",
        line={"color": color, "width": estilo.ANCHO_LINEA_GRAFICA},
        marker={"size": estilo.TAMANO_PUNTO_DESTACADO, "color": color},
        text=[texto, ""], textposition="bottom right",
        textfont={"color": color, "size": estilo.TAMANO_AYUDA},
        name=texto + " (" + str(hora) + ")",
        hovertemplate=texto + " at " + str(hora) + "<extra></extra>",
    ))


def mapa_pareja(trayectorias, pareja, hay_conexion):
    """Mapa de una pareja: las dos trayectorias, la muestra de la zona TWR y la del mínimo en TMA."""
    figura = figura_mapa(estilo.ALTO_MAPA_PAREJA, estilo.ZOOM_MAPA_PAREJA, hay_conexion, leyenda_abajo=True)
    precedente = trayectorias[trayectorias["CLAVE"] == pareja["CLAVE_PRECEDENTE"]]
    sucesivo = trayectorias[trayectorias["CLAVE"] == pareja["CLAVE_SUCESIVO"]]
    # El mapa se centra en el punto medio de las dos trayectorias
    juntas = trayectorias[trayectorias["CLAVE"].isin([pareja["CLAVE_PRECEDENTE"], pareja["CLAVE_SUCESIVO"]])]
    if len(juntas) > 0:
        figura.update_layout(map_center={"lat": juntas["LAT"].mean(), "lon": juntas["LON"].mean()})
    anadir_trayectoria_pareja(figura, precedente, "Leader " + pareja["LEADER_CALLSIGN"], estilo.PRECEDENTE)
    anadir_trayectoria_pareja(figura, sucesivo, "Follower " + pareja["FOLLOWER_CALLSIGN"], estilo.SUCESIVO)
    anadir_punto_distancia(figura, precedente, sucesivo, pareja["TWR_TIME"], pareja["TWR_DIST_NM"],
                           "TWR", estilo.REFERENCIA_LOA)
    anadir_punto_distancia(figura, precedente, sucesivo, pareja["TMA_MIN_TIME"], pareja["TMA_MIN_DIST_NM"],
                           "TMA closest", estilo.REFERENCIA_ESTELA)
    return figura


# Overview

def despegues_por_hora(despegues, hora_inicio, hora_fin):
    """Barras apiladas: despegues por hora de ATOT, por pista (el % del tooltip es sobre todos los despegues)."""
    if len(despegues) == 0:
        return figura_vacia(estilo.ALTO_GRAFICA)
    horas = list(range(hora_inicio, hora_fin))
    etiquetas = []
    for hora in horas:
        etiquetas.append(format(hora, "02d") + ":00")

    figura = go.Figure()
    for pista in datos.PISTAS:
        de_la_pista = despegues[despegues["RUNWAY"] == pista]
        cuentas = []
        for hora in horas:
            en_la_hora = (de_la_pista["ATOT_S"] // SEGUNDOS_POR_HORA) == hora
            cuentas.append(int(en_la_hora.sum()))
        porcentajes = []
        for cuenta in cuentas:
            porcentajes.append(comun.porcentaje(cuenta, len(despegues)))
        figura.add_trace(go.Bar(
            x=etiquetas, y=cuentas, name=pista.replace("LEBL-", "RWY "),
            marker_color=estilo.COLOR_PISTA[pista], customdata=porcentajes,
            hovertemplate="%{x} · " + pista.replace("LEBL-", "RWY ")
                          + ": %{y} departures (%{customdata})<extra></extra>",
        ))
    figura.update_layout(height=estilo.ALTO_GRAFICA, barmode="stack",
                         xaxis_title="Hour of ATOT (UTC)", yaxis_title="Departures")
    return figura


def incumplimientos_por_tipo(separaciones):
    """Barras: número de parejas que incumplen cada tipo de separación, con "x of N" encima (y el % en el tooltip)."""
    if len(separaciones) == 0:
        return figura_vacia(estilo.ALTO_GRAFICA)
    total = len(separaciones)
    nombres = []
    cuentas = []
    textos = []
    porcentajes = []
    colores = []
    for columna, nombre in TIPOS_INCUMPLIMIENTO:
        cuenta = int(datos.es_verdad(separaciones[columna]).sum())
        nombres.append(nombre)
        cuentas.append(cuenta)
        textos.append(str(cuenta) + " of " + str(total))
        porcentajes.append(comun.porcentaje(cuenta, total))
        if cuenta > 0:
            colores.append(estilo.INCUMPLE)
        else:
            colores.append(estilo.CUMPLE)
    figura = go.Figure(go.Bar(
        x=nombres, y=cuentas, text=textos, textposition="outside", marker_color=colores,
        textfont={"color": estilo.TEXTO}, cliponaxis=False, customdata=porcentajes,
        hovertemplate="%{x}: %{text} pairs (%{customdata})<extra></extra>",
    ))
    maximo = max(cuentas)
    if maximo == 0:
        maximo = 1
    figura.update_layout(height=estilo.ALTO_GRAFICA, showlegend=False,
                         yaxis={"title": "Infringing pairs", "range": [0, maximo * MARGEN_SUPERIOR_BARRAS],
                                "rangemode": "tozero"},
                         xaxis_title="Separation type")
    return figura


# Línea del tiempo del día (Overview)

SEGUNDOS_TRAMO_LINEA_TIEMPO = 600            # barras de 10 minutos
FRACCION_ANCHO_BARRA = 0.85                  # hueco entre barras
MILISEGUNDOS_POR_SEGUNDO = 1000
HORAS_CON_DESLIZADOR = 8                     # con periodos más largos (el día entero) se añade el rangeslider
ALTO_DESLIZADOR_TIEMPO = 0.08                # alto del rangeslider, en fracción de la gráfica
SEPARACION_MARCAS = 0.9                      # varias marcas en la misma barra se apilan con este paso
HUECO_PRIMERA_MARCA = 0.8                    # la primera marca va un poco por encima de la barra

# Tipos de marca de la línea del tiempo, del más grave al menos grave. A cada pareja se le pone una sola marca,
# la del incumplimiento más grave que tenga: (nombre, columnas que lo indican, símbolo, color).
MARCAS_LINEA_TIEMPO = [
    ("Radar 3 NM infringement", ["INC_RADAR_TWR", "INC_RADAR_TMA"], "x", estilo.INCUMPLE),
    ("Wake infringement", ["INC_WAKE_TWR", "INC_WAKE_TMA"], "triangle-up", estilo.BAJO_ESTELA),
    ("LoA infringement", ["INC_LOA"], "diamond-open", estilo.LOA),
]


def segundos_a_fechas_lista(segundos):
    """Lista de segundos desde medianoche pasada a fechas (sirve también para las 24:00 del final del día)."""
    fechas = []
    for valor in segundos:
        fechas.append(pd.Timestamp(FECHA_BASE.strip()) + pd.Timedelta(seconds=valor))
    return fechas


def tipo_marca(pareja):
    """Número del tipo de marca (posición en MARCAS_LINEA_TIEMPO) de una pareja, o None si no incumple nada."""
    for numero in range(len(MARCAS_LINEA_TIEMPO)):
        nombre, columnas, simbolo, color = MARCAS_LINEA_TIEMPO[numero]
        for columna in columnas:
            if str(pareja[columna]) == datos.VERDADERO:
                return numero
    return None


def momento_medida(pareja):
    """
    Segundos del momento en que se mide el incumplimiento de una pareja: la detección TWR si la hay y, si no, el
    mínimo TMA. Sirve para saltar a ese momento en Live replay al pulsar la marca.
    """
    for columna in ("TWR_TIME", "TMA_MIN_TIME"):
        valor = pareja[columna]
        if not pd.isna(valor) and str(valor) != "":
            return datos.hora_atot_s(valor)
    return datos.hora_atot_s(pareja["FOLLOWER_ATOT"])


def linea_tiempo(despegues, separaciones, hora_inicio, hora_fin):
    """
    Línea del tiempo del periodo: barras apiladas con los despegues de cada 10 minutos por pista y, encima de
    cada barra, una marca por cada pareja que incumple alguna mínima (en el tramo del despegue del sucesivo).
    Cada marca guarda en customdata el momento de la medida: el callback de app.py la usa para abrir Live
    replay justo antes de ese momento.
    """
    if len(despegues) == 0:
        return figura_vacia(estilo.ALTO_LINEA_TIEMPO)
    inicio_s = hora_inicio * SEGUNDOS_POR_HORA
    fin_s = hora_fin * SEGUNDOS_POR_HORA
    tramos = list(range(inicio_s, fin_s, SEGUNDOS_TRAMO_LINEA_TIEMPO))
    centros = []
    for tramo in tramos:
        centros.append(tramo + SEGUNDOS_TRAMO_LINEA_TIEMPO / 2)
    ancho_ms = SEGUNDOS_TRAMO_LINEA_TIEMPO * MILISEGUNDOS_POR_SEGUNDO * FRACCION_ANCHO_BARRA

    figura = go.Figure()
    total_por_tramo = [0] * len(tramos)
    for pista in datos.PISTAS:
        de_la_pista = despegues[despegues["RUNWAY"] == pista]
        cuentas = [0] * len(tramos)
        for atot in de_la_pista["ATOT_S"]:
            posicion = int((atot - inicio_s) // SEGUNDOS_TRAMO_LINEA_TIEMPO)
            if 0 <= posicion < len(tramos):
                cuentas[posicion] = cuentas[posicion] + 1
        for posicion in range(len(tramos)):
            total_por_tramo[posicion] = total_por_tramo[posicion] + cuentas[posicion]
        # Texto entero del tooltip de cada barra: tramo, pista, despegues y su % sobre todos los despegues
        nombre = pista.replace("LEBL-", "RWY ")
        textos = []
        for tramo, cuenta in zip(tramos, cuentas):
            horas = segundos_a_hora(tramo)[:5] + "-" + segundos_a_hora(tramo + SEGUNDOS_TRAMO_LINEA_TIEMPO)[:5]
            textos.append(horas + " · " + nombre + ": " + str(cuenta) + " departures ("
                          + comun.porcentaje(cuenta, len(despegues)) + ")")
        figura.add_trace(go.Bar(
            x=segundos_a_fechas_lista(centros), y=cuentas, width=ancho_ms, name=nombre,
            marker={"color": estilo.COLOR_PISTA[pista], "line": {"width": 0}}, customdata=textos,
            hovertemplate="%{customdata}<extra></extra>",
        ))

    # Marcas de los incumplimientos: una traza por tipo, apiladas encima de la barra de su tramo
    marcas_por_tramo = [0] * len(tramos)
    puntos = []
    for numero in range(len(MARCAS_LINEA_TIEMPO)):
        puntos.append({"x": [], "y": [], "momento": [], "texto": []})
    for indice, pareja in separaciones.iterrows():
        numero = tipo_marca(pareja)
        if numero is None:
            continue
        atot = datos.hora_atot_s(pareja["FOLLOWER_ATOT"])
        posicion = int((atot - inicio_s) // SEGUNDOS_TRAMO_LINEA_TIEMPO)
        if posicion < 0 or posicion >= len(tramos):
            continue
        altura = total_por_tramo[posicion] + HUECO_PRIMERA_MARCA + marcas_por_tramo[posicion] * SEPARACION_MARCAS
        marcas_por_tramo[posicion] = marcas_por_tramo[posicion] + 1
        puntos[numero]["x"].append(centros[posicion])
        puntos[numero]["y"].append(altura)
        puntos[numero]["momento"].append(momento_medida(pareja))
        puntos[numero]["texto"].append(pareja["LEADER_CALLSIGN"] + " → " + pareja["FOLLOWER_CALLSIGN"])
    for numero in range(len(MARCAS_LINEA_TIEMPO)):
        nombre, columnas, simbolo, color = MARCAS_LINEA_TIEMPO[numero]
        if len(puntos[numero]["x"]) == 0:
            continue
        figura.add_trace(go.Scatter(
            x=segundos_a_fechas_lista(puntos[numero]["x"]), y=puntos[numero]["y"], mode="markers", name=nombre,
            marker={"symbol": simbolo, "color": color, "size": estilo.TAMANO_MARCADOR_INCUMPLE,
                    "line": {"width": 2, "color": color}},
            customdata=puntos[numero]["momento"], text=puntos[numero]["texto"],
            hovertemplate="<b>%{text}</b><br>" + nombre + "<br>Click to watch it in Live replay<extra></extra>",
        ))

    eje_x = {"title": "ATOT (UTC), 10-minute bins", "type": "date", "tickformat": "%H:%M",
             "range": segundos_a_fechas_lista([inicio_s, fin_s])}
    if hora_fin - hora_inicio > HORAS_CON_DESLIZADOR:
        eje_x["rangeslider"] = {"visible": True, "thickness": ALTO_DESLIZADOR_TIEMPO,
                                "bgcolor": estilo.FONDO, "bordercolor": estilo.BORDE}
    figura.update_layout(height=estilo.ALTO_LINEA_TIEMPO, barmode="stack", xaxis=eje_x,
                         yaxis={"title": "Departures", "rangemode": "tozero"},
                         hovermode="closest", margin={"l": 56, "r": 20, "t": 36, "b": 40})
    return figura


# Separations

def histograma_distancias(separaciones):
    """
    Dos histogramas pequeños, uno al lado del otro: la distancia en la zona TWR (primera detección del
    sucesivo) y la distancia mínima de cada pareja en la zona TMA, los dos con la línea de 3 NM.
    """
    distancias_twr = separaciones["TWR_DIST_NM"].dropna()
    distancias_tma = separaciones["TMA_MIN_DIST_NM"].dropna()
    if len(distancias_twr) == 0 and len(distancias_tma) == 0:
        return figura_vacia(estilo.ALTO_GRAFICA)
    figura = make_subplots(rows=1, cols=2, shared_yaxes=True, horizontal_spacing=0.06,
                           subplot_titles=["TWR zone (first detection)", "TMA zone (closest point of each pair)"])
    figura.add_trace(go.Histogram(
        x=distancias_twr, name="TWR", xbins={"start": 0, "size": TRAMO_HISTOGRAMA_NM},
        marker_color=estilo.PRINCIPAL, showlegend=False,
        hovertemplate="TWR %{x} NM: %{y} pairs<extra></extra>",
    ), row=1, col=1)
    figura.add_trace(go.Histogram(
        x=distancias_tma, name="TMA", xbins={"start": 0, "size": TRAMO_HISTOGRAMA_NM},
        marker_color=estilo.TMA, showlegend=False,
        hovertemplate="TMA closest %{x} NM: %{y} pairs<extra></extra>",
    ), row=1, col=2)
    for columna in (1, 2):
        figura.add_vline(x=MINIMA_RADAR_NM, row=1, col=columna, line_color=estilo.REFERENCIA_RADAR,
                         line_dash="dash", line_width=estilo.ANCHO_LINEA_REFERENCIA,
                         annotation_text="3 NM", annotation_position="top right",
                         annotation_font={"color": estilo.REFERENCIA_RADAR, "size": estilo.TAMANO_AYUDA})
        figura.update_xaxes(title_text="Distance (NM)", rangemode="tozero", row=1, col=columna)
    figura.update_yaxes(title_text="Pairs", row=1, col=1)
    # Los títulos de los dos histogramas, con la tipografía de los ejes
    figura.update_annotations(font={"color": estilo.TEXTO_SECUNDARIO, "size": estilo.TAMANO_AYUDA})
    figura.update_layout(height=estilo.ALTO_GRAFICA, margin={"t": 36})
    return figura


def textos_pareja(separaciones):
    """Datos del tooltip de cada pareja: callsigns, tipos, SID, distancias y mínima LoA."""
    textos = []
    for indice in separaciones.index:
        fila = separaciones.loc[indice]
        textos.append([
            fila["LEADER_CALLSIGN"] + " → " + fila["FOLLOWER_CALLSIGN"],
            str(fila["LEADER_TYPE"]) + " → " + str(fila["FOLLOWER_TYPE"]),
            str(fila["LEADER_SID"]) + " → " + str(fila["FOLLOWER_SID"]),
            texto_numero(fila["TWR_DIST_NM"], 2),
            str(fila["TIME_BETWEEN_DEP_S"]),
            texto_numero(fila["LOA_MIN_DIST_NM"], 0),
            str(fila["FOLLOWER_ATOT"]),
        ])
    return textos


PLANTILLA_TOOLTIP_PAREJA = ("<b>%{customdata[0]}</b><br>%{customdata[1]} · %{customdata[2]}<br>"
                            "Follower ATOT %{customdata[6]}<br>TWR distance %{customdata[3]} NM "
                            "(LoA minimum %{customdata[5]} NM)<br>Time between departures %{customdata[4]} s"
                            "<extra></extra>")


def dispersion_tiempo_distancia(separaciones):
    """
    Dispersión: tiempo entre despegues frente a distancia TWR. Las parejas que incumplen alguna
    separación van en rojo y con aspa; las demás, en verde y con círculo.
    """
    con_distancia = separaciones.dropna(subset=["TWR_DIST_NM"])
    if len(con_distancia) == 0:
        return figura_vacia(estilo.ALTO_GRAFICA)
    incumplen = datos.algun_incumplimiento(con_distancia)
    figura = go.Figure()
    grupos = [
        (con_distancia[~incumplen], "OK", estilo.CUMPLE, estilo.SIMBOLO_CUMPLE, estilo.TAMANO_MARCADOR),
        (con_distancia[incumplen], "Infringement", estilo.INCUMPLE, estilo.SIMBOLO_INCUMPLE,
         estilo.TAMANO_MARCADOR_INCUMPLE),
    ]
    for tabla, nombre, color, simbolo, tamano in grupos:
        if len(tabla) == 0:
            continue
        figura.add_trace(go.Scatter(
            x=tabla["TIME_BETWEEN_DEP_S"], y=tabla["TWR_DIST_NM"], mode="markers", name=nombre,
            marker={"color": color, "symbol": simbolo, "size": tamano,
                    "line": {"width": 1, "color": estilo.TARJETA}},
            customdata=textos_pareja(tabla), hovertemplate=PLANTILLA_TOOLTIP_PAREJA,
        ))
    linea_horizontal(figura, MINIMA_RADAR_NM, "Radar minimum 3 NM", estilo.REFERENCIA_RADAR, "dash")
    figura.update_layout(height=estilo.ALTO_GRAFICA,
                         xaxis={"title": "Time between departures, ATOT difference (s)", "rangemode": "tozero"},
                         yaxis={"title": "Distance at the TWR detection (NM)", "rangemode": "tozero"})
    return figura


def alto_barras(numero_categorias):
    """Alto de una gráfica de barras horizontales: crece con el número de categorías para que se lean."""
    alto = numero_categorias * estilo.ALTO_POR_BARRA + estilo.ALTO_MARGENES_BARRAS
    if alto < estilo.ALTO_MINIMO_BARRAS:
        alto = estilo.ALTO_MINIMO_BARRAS
    return alto


def barras_horizontales(categorias, nombre_a, nombre_b, color_a, color_b, rayado_b, titulo_x, textos,
                        que_cuenta_texto, ultima=None):
    """
    Barras horizontales apiladas, una por categoría, ordenadas de más a menos casos (la mayor arriba).
    'categorias' es un diccionario nombre -> [casos del grupo a, casos del grupo b]; 'textos' es un
    diccionario nombre -> texto que se escribe al final de cada barra (por ejemplo "6 of 34") y
    'que_cuenta_texto' dice qué cuenta ese texto (sale en la ayuda al pasar el ratón). En esa ayuda, cada
    cuenta lleva su % sobre el total de su barra.
    Con rayado_b, las barras del grupo b llevan además aspas, para no depender solo del color.
    'ultima' es una categoría que va siempre abajo del todo aunque tenga más casos (por ejemplo "Others").
    """
    # Orden: de menos casos a más, porque Plotly dibuja la primera categoría abajo (la mayor queda arriba)
    totales = []
    for nombre in categorias:
        if nombre != ultima:
            totales.append([categorias[nombre][0] + categorias[nombre][1], nombre])
    totales.sort()
    if ultima in categorias:
        totales.insert(0, [categorias[ultima][0] + categorias[ultima][1], ultima])
    nombres = []
    cuentas_a = []
    cuentas_b = []
    porcentajes_a = []
    porcentajes_b = []
    lista_textos = []
    for total, nombre in totales:
        nombres.append(nombre)
        cuentas_a.append(categorias[nombre][0])
        cuentas_b.append(categorias[nombre][1])
        porcentajes_a.append(comun.porcentaje(categorias[nombre][0], total))
        porcentajes_b.append(comun.porcentaje(categorias[nombre][1], total))
        lista_textos.append(textos[nombre])

    marcador_b = {"color": color_b}
    if rayado_b:
        marcador_b = {"color": color_b, "pattern": {"shape": "x", "fgcolor": estilo.TARJETA, "bgcolor": color_b}}
    figura = go.Figure()
    figura.add_trace(go.Bar(y=nombres, x=cuentas_a, orientation="h", name=nombre_a, marker_color=color_a,
                            customdata=porcentajes_a,
                            hovertemplate="%{y}<br>" + nombre_a + ": %{x} (%{customdata})<extra></extra>"))
    figura.add_trace(go.Bar(y=nombres, x=cuentas_b, orientation="h", name=nombre_b, marker=marcador_b,
                            text=lista_textos, textposition="outside", cliponaxis=False,
                            textfont={"color": estilo.TEXTO}, customdata=porcentajes_b,
                            hovertemplate="%{y}<br>" + nombre_b + ": %{x} (%{customdata})<br>" + que_cuenta_texto
                                          + ": %{text}<extra></extra>"))
    figura.update_layout(height=alto_barras(len(nombres)), barmode="stack",
                         xaxis={"title": titulo_x, "rangemode": "tozero"},
                         yaxis={"automargin": True}, margin={"r": 70})
    return figura


def loa_por_clases(separaciones):
    """
    Barras horizontales por pareja de clases de motor (precedente -> sucesivo) y misma / distinta SID:
    parejas que cumplen la LoA (verde) y que la incumplen (rojo con aspas), con "x of N" en cada barra.
    """
    if len(separaciones) == 0:
        return figura_vacia(estilo.ALTO_GRAFICA)
    misma = datos.es_verdad(separaciones["SAME_SID"])
    incumple = datos.es_verdad(separaciones["INC_LOA"])
    categorias = {}
    for motor_precedente, motor_sucesivo, es_misma, es_incumple in zip(
            separaciones["LEADER_ENGINE"], separaciones["FOLLOWER_ENGINE"], misma, incumple):
        texto_sid = "different SID"
        if es_misma:
            texto_sid = "same SID"
        categoria = str(motor_precedente) + " → " + str(motor_sucesivo) + " · " + texto_sid
        if categoria not in categorias:
            categorias[categoria] = [0, 0]
        if es_incumple:
            categorias[categoria][1] = categorias[categoria][1] + 1
        else:
            categorias[categoria][0] = categorias[categoria][0] + 1

    textos = {}
    for categoria in categorias:
        total = categorias[categoria][0] + categorias[categoria][1]
        textos[categoria] = str(categorias[categoria][1]) + " of " + str(total)
    return barras_horizontales(categorias, "OK", "Infringement", estilo.CUMPLE, estilo.INCUMPLE, True,
                               "Pairs", textos, "Infringements")


def distancia_tiempo(muestras, pareja):
    """
    Distancia entre los dos aviones de una pareja a lo largo del tiempo (separation_samples.csv), con las
    líneas de la mínima radar, la mínima LoA y la mínima por estela si aplica.
    """
    if len(muestras) == 0:
        return figura_vacia(estilo.ALTO_MAPA_PAREJA, "No distance samples for this pair")
    instantes = horas_a_fechas(muestras["TIME"])
    tooltips = []
    for zona, diferencia in zip(muestras["ZONE"], muestras["ALT_DIFF_FT"]):
        tooltips.append([zona, texto_numero(diferencia, 0)])

    figura = go.Figure()
    figura.add_trace(go.Scatter(
        x=instantes, y=muestras["DIST_NM"], mode="lines+markers", name="Distance",
        line={"color": estilo.SUCESIVO, "width": estilo.ANCHO_LINEA_GRAFICA},
        marker={"size": estilo.TAMANO_MARCADOR_LINEA, "color": estilo.SUCESIVO},
        customdata=tooltips,
        hovertemplate="%{x|%H:%M:%S} · %{customdata[0]}<br>%{y:.2f} NM · altitude difference "
                      "%{customdata[1]} ft<extra></extra>",
    ))
    es_twr = muestras["ZONE"] == "TWR"
    if es_twr.any():
        figura.add_trace(go.Scatter(
            x=instantes[es_twr], y=muestras.loc[es_twr, "DIST_NM"], mode="markers", name="TWR detection",
            marker={"size": estilo.TAMANO_PUNTO_DESTACADO, "color": estilo.REFERENCIA_LOA, "symbol": "diamond"},
            hovertemplate="TWR detection %{x|%H:%M:%S}: %{y:.2f} NM<extra></extra>",
        ))

    linea_horizontal(figura, MINIMA_RADAR_NM, "Radar minimum 3 NM", estilo.REFERENCIA_RADAR, "dash")
    texto_sid = "different SID"
    if str(pareja["SAME_SID"]) == datos.VERDADERO:
        texto_sid = "same SID"
    linea_horizontal(figura, pareja["LOA_MIN_DIST_NM"],
                     "LoA minimum " + texto_numero(pareja["LOA_MIN_DIST_NM"], 0) + " NM (" + texto_sid + ")",
                     estilo.REFERENCIA_LOA, "dashdot")
    if not pd.isna(pareja["WAKE_MIN_DIST_NM"]):
        linea_horizontal(figura, pareja["WAKE_MIN_DIST_NM"],
                         "Wake minimum " + texto_numero(pareja["WAKE_MIN_DIST_NM"], 0) + " NM",
                         estilo.REFERENCIA_ESTELA, "dot")
    figura.update_layout(height=estilo.ALTO_MAPA_PAREJA,
                         xaxis={"title": "Time (UTC)", "tickformat": FORMATO_HORA_EJE_SEGUNDOS},
                         yaxis={"title": "Distance between the two aircraft (NM)", "rangemode": "tozero"})
    return figura


# Piezas comunes de las páginas de un despegue

SIN_SID = "No SID"
LETRAS_FAMILIA_SID = 5


def segundos_a_fechas(segundos):
    """Pasa una columna de segundos desde medianoche a fechas, para usarla en un eje de tiempo."""
    return pd.to_datetime(FECHA_BASE) + pd.to_timedelta(segundos, unit="s")


def familia_sid(sid):
    """
    Nombre de la SID sin su número ni su letra ("OLOXO1C" -> "OLOXO"), si es una de las 16 SID conocidas
    (planes.NOMBRES_SID). Así se juntan las SID del plan y las deducidas de la ruta, que solo tienen el
    nombre. Cualquier otra SID se deja con su nombre completo ("LEBL1W"), para no confundirla con otra.
    Sin SID ("-"): "No SID".
    """
    texto = str(sid)
    if texto == "-" or texto == "nan":
        return SIN_SID
    nombre = texto[:LETRAS_FAMILIA_SID]
    if nombre in planes.NOMBRES_SID:
        return nombre
    return texto


def histograma(valores, tramo, color, titulo_x, titulo_y, unidad):
    """Histograma de una columna con tramos de ancho 'tramo' que empiezan en un múltiplo del tramo."""
    if len(valores) == 0:
        return figura_vacia(estilo.ALTO_GRAFICA)
    inicio = math.floor(valores.min() / tramo) * tramo
    figura = go.Figure(go.Histogram(
        x=valores, xbins={"start": inicio, "size": tramo}, marker_color=color,
        hovertemplate="%{x} " + unidad + ": %{y}<extra></extra>",
    ))
    figura.update_layout(height=estilo.ALTO_GRAFICA, xaxis_title=titulo_x, yaxis_title=titulo_y,
                         showlegend=False)
    return figura


def anadir_marcador_mapa(figura, nombre, latitud, longitud, color, texto, tooltip):
    """Un punto rotulado en un mapa (DVOR, DER, punto clave de un vuelo...)."""
    figura.add_trace(go.Scattermap(
        lat=[latitud], lon=[longitud], mode="markers+text", name=nombre,
        marker={"size": estilo.TAMANO_PUNTO_DESTACADO, "color": color},
        text=[texto], textposition="top right", textfont={"color": color, "size": estilo.TAMANO_AYUDA},
        hovertemplate=tooltip + "<extra></extra>",
    ))


# Turn 24L

PLANTILLA_TOOLTIP_VIRAJE = ("<b>%{customdata[0]}</b> · %{customdata[1]}<br>SID %{customdata[2]}<br>"
                            "Start of turn %{customdata[3]} · %{customdata[4]} ft<br>Radial %{customdata[5]}° · "
                            "method %{customdata[6]}<extra></extra>")


def textos_viraje(tabla):
    """Datos del tooltip de cada inicio de giro."""
    textos = []
    for indice in tabla.index:
        fila = tabla.loc[indice]
        textos.append([fila["CALLSIGN"], fila["AIRCRAFT_TYPE"], fila["SID"], fila["TURN_TIME"],
                       texto_numero(fila["TURN_ALT_FT"], 0), texto_numero(fila["TURN_RADIAL_DEG"], 1),
                       fila["METHOD"]])
    return textos


def mapa_virajes(viraje, hay_conexion):
    """
    Mapa de los inicios de giro de la 24L por la ventana de la carta: magenta antes de 402 ft (Early), verde
    de 402 a 500 ft (In window) y rojo a 500 ft o más (Late), con el DVOR BCN y la línea del R-234.
    """
    figura = figura_mapa(estilo.ALTO_MAPA, estilo.ZOOM_MAPA_VIRAJE, hay_conexion)
    figura.update_layout(map_center={"lat": estilo.CENTRO_MAPA_VIRAJE_LAT, "lon": estilo.CENTRO_MAPA_VIRAJE_LON})
    figura.add_trace(go.Scattermap(
        lat=[DVOR_LAT, COSTA_LAT], lon=[DVOR_LON, COSTA_LON], mode="lines",
        line={"color": estilo.RADIAL_234, "width": estilo.ANCHO_LINEA_GRAFICA},
        name="R-234 (DVOR BCN)", hoverinfo="name",
    ))
    anadir_marcador_mapa(figura, "R-234 (DVOR BCN) at the coast", COSTA_LAT, COSTA_LON, estilo.RADIAL_234,
                         "R-234 (DVOR BCN)", "Coast point of the SID note")
    anadir_marcador_mapa(figura, "DVOR BCN", DVOR_LAT, DVOR_LON, estilo.DVOR, "DVOR BCN", "DVOR-DME BCN")

    con_punto = viraje.dropna(subset=["TURN_LAT"])
    grupos = [
        (con_punto[con_punto["TURN_WINDOW"] == VENTANA_ANTES], "Early: below 402 ft", estilo.VIRAJE_PRONTO),
        (con_punto[con_punto["TURN_WINDOW"] == VENTANA_DENTRO], "In window: 402 to 500 ft", estilo.CUMPLE),
        (con_punto[con_punto["TURN_WINDOW"] == VENTANA_DESPUES], "Late: 500 ft or above", estilo.INCUMPLE),
        (con_punto[con_punto["TURN_WINDOW"].isna()], "Altitude unknown", estilo.NEUTRO),
    ]
    for tabla, nombre, color in grupos:
        if len(tabla) == 0:
            continue
        figura.add_trace(go.Scattermap(
            lat=tabla["TURN_LAT"], lon=tabla["TURN_LON"], mode="markers", name=nombre,
            marker={"size": estilo.TAMANO_MARCADOR, "color": color},
            customdata=textos_viraje(tabla), hovertemplate=PLANTILLA_TOOLTIP_VIRAJE,
        ))
    return figura


def histograma_altitud_viraje(viraje):
    """Histograma de la altitud de inicio de giro, con las líneas de 402 y 500 ft (ventana de la carta)."""
    figura = histograma(viraje["TURN_ALT_FT"].dropna(), TRAMO_ALTITUD_VIRAJE_FT, estilo.PISTA_24L,
                        "Altitude at the start of the turn (ft)", "Departures", "ft")
    linea_vertical(figura, ALTITUD_MINIMA_VIRAJE_FT, "402 ft", estilo.VIRAJE_PRONTO, "dash", "top left")
    linea_vertical(figura, ALTITUD_INICIO_VIRAJE_FT, "500 ft", estilo.REFERENCIA_GENERAL, "dash")
    return figura


def histograma_radial(viraje):
    """Histograma del radial del DVOR BCN en el que empieza el giro, con la línea del 234."""
    figura = histograma(viraje["TURN_RADIAL_DEG"].dropna(), TRAMO_RADIAL_DEG, estilo.PISTA_24L,
                        "Radial from DVOR BCN at the start of the turn (°)", "Departures", "°")
    linea_vertical(figura, RADIAL_234_DEG, "R-234 (DVOR BCN)", estilo.RADIAL_234, "dash")
    return figura


def cajas_por_sid(tabla, columna, nombre, titulo_y, color):
    """
    Una caja por SID (nombre sin número ni letra) con todos sus vuelos como puntos, para la columna dada.
    La línea de dentro de cada caja es la mediana. Devuelve None si no hay ningún valor.
    """
    con_valor = tabla.dropna(subset=[columna])
    if len(con_valor) == 0:
        return None
    familias = []
    for sid in con_valor["SID"]:
        familias.append(familia_sid(sid))
    figura = go.Figure(go.Box(
        x=familias, y=con_valor[columna], boxpoints="all", jitter=0.4, pointpos=0,
        marker={"color": color, "size": estilo.TAMANO_MARCADOR_LINEA},
        line={"color": estilo.TEXTO_SECUNDARIO}, fillcolor="rgba(0,0,0,0)",
        customdata=con_valor["CALLSIGN"], name=nombre,
        hovertemplate="%{customdata} · SID %{x}<br>%{y:.0f} ft<extra></extra>",
    ))
    figura.update_layout(height=estilo.ALTO_GRAFICA, showlegend=False,
                         xaxis={"title": "SID", "categoryorder": "category ascending"},
                         yaxis={"title": titulo_y, "rangemode": "tozero"})
    return figura


def altitud_por_sid(viraje):
    """Altitud de inicio de giro por SID, con las líneas de 402 y 500 ft (ventana de la carta)."""
    figura = cajas_por_sid(viraje, "TURN_ALT_FT", "Start of turn", "Altitude at the start of the turn (ft)",
                           estilo.PISTA_24L)
    if figura is None:
        return figura_vacia(estilo.ALTO_GRAFICA)
    linea_horizontal(figura, ALTITUD_MINIMA_VIRAJE_FT, "402 ft", estilo.VIRAJE_PRONTO, "dash", "bottom right")
    linea_horizontal(figura, ALTITUD_INICIO_VIRAJE_FT, "500 ft", estilo.REFERENCIA_GENERAL, "dash")
    return figura


def altitud_umbral_por_sid(pasan, pista):
    """Altitud en el umbral (DER) por SID de los despegues que pasan por él, del color de la pista."""
    figura = cajas_por_sid(pasan, "THR_ALT_FT", "Over the threshold", "Altitude at the DER (ft)",
                           estilo.COLOR_PISTA[pista])
    if figura is None:
        return figura_vacia(estilo.ALTO_GRAFICA)
    return figura


# NADP 24L

NADP_1 = "NADP 1"
NADP_2 = "NADP 2"


def umbral_nadp(nadp):
    """Umbral de NADP usado en los cálculos (columna THRESHOLD_KT del CSV)."""
    return nadp["THRESHOLD_KT"].dropna().iloc[0]


def histograma_nadp(nadp):
    """
    Histograma de la diferencia de IAS entre 3000 y 800 ft, con la línea del umbral y las dos zonas
    rotuladas: a la izquierda NADP 1 (casi no acelera) y a la derecha NADP 2 (acelera pronto).
    """
    clasificados = nadp.dropna(subset=["IAS_DIFF_KT"])
    if len(clasificados) == 0:
        return figura_vacia(estilo.ALTO_GRAFICA)
    umbral = umbral_nadp(nadp)
    inicio = math.floor(clasificados["IAS_DIFF_KT"].min() / TRAMO_IAS_KT) * TRAMO_IAS_KT
    figura = go.Figure()
    for nombre, color in ((NADP_1, estilo.NADP_1), (NADP_2, estilo.NADP_2)):
        del_grupo = clasificados[clasificados["NADP"] == nombre]
        figura.add_trace(go.Histogram(
            x=del_grupo["IAS_DIFF_KT"], name=nombre, marker_color=color,
            xbins={"start": inicio, "size": TRAMO_IAS_KT},
            hovertemplate=nombre + " · %{x} kt: %{y} departures<extra></extra>",
        ))
    figura.add_vline(x=umbral, line_color=estilo.REFERENCIA_GENERAL, line_dash="dash",
                     line_width=estilo.ANCHO_LINEA_REFERENCIA)
    figura.add_annotation(x=umbral, y=1, xref="x", yref="paper", xanchor="right", yanchor="top",
                          text="← NADP 1  ", showarrow=False, font={"color": estilo.NADP_1})
    figura.add_annotation(x=umbral, y=1, xref="x", yref="paper", xanchor="left", yanchor="top",
                          text="  NADP 2 →", showarrow=False, font={"color": estilo.NADP_2})
    figura.add_annotation(x=umbral, y=0.9, xref="x", yref="paper", xanchor="left", yanchor="top",
                          text="  threshold " + texto_numero(umbral, 0) + " kt", showarrow=False,
                          font={"color": estilo.REFERENCIA_GENERAL, "size": estilo.TAMANO_AYUDA})
    figura.update_layout(height=estilo.ALTO_GRAFICA, barmode="overlay",
                         xaxis_title="IAS at 3000 ft − IAS at 800 ft (kt)", yaxis_title="Departures")
    return figura


def dispersion_nadp(nadp):
    """IAS a 800 ft frente a IAS a 3000 ft, por NADP, con la diagonal (la misma velocidad en las dos)."""
    clasificados = nadp.dropna(subset=["IAS_800_KT", "IAS_3000_KT"])
    if len(clasificados) == 0:
        return figura_vacia(estilo.ALTO_GRAFICA)
    figura = go.Figure()
    for nombre, color in ((NADP_1, estilo.NADP_1), (NADP_2, estilo.NADP_2)):
        del_grupo = clasificados[clasificados["NADP"] == nombre]
        textos = []
        for indice in del_grupo.index:
            fila = del_grupo.loc[indice]
            textos.append([fila["CALLSIGN"], fila["AIRCRAFT_TYPE"], fila["SID"], texto_numero(fila["IAS_DIFF_KT"], 0)])
        figura.add_trace(go.Scatter(
            x=del_grupo["IAS_800_KT"], y=del_grupo["IAS_3000_KT"], mode="markers", name=nombre,
            marker={"color": color, "size": estilo.TAMANO_MARCADOR}, customdata=textos,
            hovertemplate="<b>%{customdata[0]}</b> · %{customdata[1]} · SID %{customdata[2]}<br>"
                          "IAS 800 ft %{x:.0f} kt → 3000 ft %{y:.0f} kt (%{customdata[3]} kt)<extra></extra>",
        ))
    minimo = min(clasificados["IAS_800_KT"].min(), clasificados["IAS_3000_KT"].min())
    maximo = max(clasificados["IAS_800_KT"].max(), clasificados["IAS_3000_KT"].max())
    figura.add_trace(go.Scatter(x=[minimo, maximo], y=[minimo, maximo], mode="lines", name="Same IAS",
                                line={"color": estilo.REFERENCIA_GENERAL, "dash": "dash",
                                      "width": estilo.ANCHO_LINEA_REFERENCIA},
                                hoverinfo="skip"))
    figura.update_layout(height=estilo.ALTO_GRAFICA, xaxis_title="IAS at 800 ft (kt)",
                         yaxis_title="IAS at 3000 ft (kt)")
    return figura


def nadp_por(nadp, columna_grupo, titulo_x):
    """
    Barras horizontales apiladas NADP 1 / NADP 2 por grupo (compañía o tipo de avión). Solo salen los
    MAXIMO_GRUPOS_NADP grupos con más vuelos; los demás se suman en una barra "Others", abajo del todo.
    Al final de cada barra, "x of N": vuelos con NADP 1 de los N clasificados del grupo.
    """
    clasificados = nadp[(nadp["NADP"] == NADP_1) | (nadp["NADP"] == NADP_2)]
    if len(clasificados) == 0:
        return figura_vacia(estilo.ALTO_GRAFICA)
    cuentas = {}
    for grupo, procedimiento in zip(clasificados[columna_grupo], clasificados["NADP"]):
        if grupo not in cuentas:
            cuentas[grupo] = [0, 0]
        if procedimiento == NADP_1:
            cuentas[grupo][0] = cuentas[grupo][0] + 1
        else:
            cuentas[grupo][1] = cuentas[grupo][1] + 1

    # Grupos ordenados de más a menos vuelos (con el mismo número, por orden alfabético)
    orden = []
    for grupo in cuentas:
        orden.append([-(cuentas[grupo][0] + cuentas[grupo][1]), grupo])
    orden.sort()

    categorias = {}
    for posicion in range(len(orden)):
        grupo = orden[posicion][1]
        if posicion < MAXIMO_GRUPOS_NADP:
            categorias[grupo] = cuentas[grupo]
        else:
            if NOMBRE_RESTO not in categorias:
                categorias[NOMBRE_RESTO] = [0, 0]
            categorias[NOMBRE_RESTO][0] = categorias[NOMBRE_RESTO][0] + cuentas[grupo][0]
            categorias[NOMBRE_RESTO][1] = categorias[NOMBRE_RESTO][1] + cuentas[grupo][1]

    textos = {}
    for grupo in categorias:
        total = categorias[grupo][0] + categorias[grupo][1]
        textos[grupo] = str(categorias[grupo][0]) + " of " + str(total)
    return barras_horizontales(categorias, NADP_1, NADP_2, estilo.NADP_1, estilo.NADP_2, False, titulo_x, textos,
                               "NADP 1", NOMBRE_RESTO)


# Threshold

def histograma_umbral(pasan, columna, tramo, unidad, titulo_x, pista):
    """Histograma de la altitud o la IAS en el umbral de los despegues que pasan por él."""
    return histograma(pasan[columna].dropna(), tramo, estilo.COLOR_PISTA[pista], titulo_x, "Departures", unidad)


def anadir_poligono(figura, pista):
    """
    Dibuja el polígono del THR de la pista (las cuatro esquinas de funciones/umbral.py, cerrado) y la línea
    del DER, que va del punto medio de un lado largo al del otro.
    """
    esquinas = umbral.POLIGONO_THR[pista]
    latitudes = []
    longitudes = []
    for latitud, longitud in esquinas:
        latitudes.append(latitud)
        longitudes.append(longitud)
    # Se vuelve a la primera esquina para cerrar el polígono y se corta la línea antes de la del DER
    latitudes.append(esquinas[0][0])
    longitudes.append(esquinas[0][1])
    latitudes.append(None)
    longitudes.append(None)
    # Esquinas en orden: antes-izquierda, después-izquierda, después-derecha, antes-derecha
    latitudes.append((esquinas[0][0] + esquinas[1][0]) / 2)
    longitudes.append((esquinas[0][1] + esquinas[1][1]) / 2)
    latitudes.append((esquinas[2][0] + esquinas[3][0]) / 2)
    longitudes.append((esquinas[2][1] + esquinas[3][1]) / 2)
    figura.add_trace(go.Scattermap(
        lat=latitudes, lon=longitudes, mode="lines",
        line={"color": estilo.FRANJA_UMBRAL, "width": estilo.ANCHO_LINEA_REFERENCIA},
        name="THR polygon (±60 m) · DER line", hoverinfo="name",
    ))


def mapa_umbral(umbral, pista, hay_conexion):
    """
    Mapa ampliado del DER de una pista con el polígono del THR y la muestra de 1 s que se toma de cada
    despegue (la de dentro del polígono más cercana a la línea del DER).
    """
    figura = figura_mapa(estilo.ALTO_MAPA_UMBRAL, estilo.ZOOM_MAPA_UMBRAL, hay_conexion, leyenda_abajo=True)
    lat_inicio, lon_inicio, lat_der, lon_der = EXTREMOS_PISTA[pista]
    figura.update_layout(map_center={"lat": lat_der, "lon": lon_der})
    anadir_poligono(figura, pista)
    nombre_der = "DER " + pista.replace("LEBL-", "")
    anadir_marcador_mapa(figura, nombre_der, lat_der, lon_der, estilo.REFERENCIA_GENERAL, nombre_der,
                         nombre_der + " (threshold of the analysis)")

    con_cruce = umbral.dropna(subset=["THR_LAT"])
    pasan = datos.es_verdad(con_cruce["PASSES_THR"])
    for tabla, nombre, color in ((con_cruce[pasan], "Inside the THR polygon", estilo.CUMPLE),
                                 (con_cruce[~pasan], "Never inside the polygon", estilo.INCUMPLE)):
        if len(tabla) == 0:
            continue
        textos = []
        for indice in tabla.index:
            fila = tabla.loc[indice]
            textos.append([fila["CALLSIGN"], fila["AIRCRAFT_TYPE"], fila["THR_TIME"],
                           texto_numero(fila["THR_ALT_FT"], 0), texto_numero(fila["THR_IAS_KT"], 0),
                           texto_numero(fila["THR_LATERAL_OFFSET_M"], 0)])
        figura.add_trace(go.Scattermap(
            lat=tabla["THR_LAT"], lon=tabla["THR_LON"], mode="markers", name=nombre,
            marker={"size": estilo.TAMANO_MARCADOR, "color": color}, customdata=textos,
            hovertemplate="<b>%{customdata[0]}</b> · %{customdata[1]} · %{customdata[2]}<br>%{customdata[3]} ft · "
                          "%{customdata[4]} kt · %{customdata[5]} m from the axis<extra></extra>",
        ))
    return figura


# Flight explorer

def mapa_vuelo(trayectoria, puntos, hay_conexion):
    """
    Mapa de la trayectoria de un vuelo con sus puntos clave. 'puntos' es una lista de diccionarios con
    "nombre", "lat", "lon", "color" y "texto" (paso por el THR, inicio de giro, 800 ft y 3000 ft).
    """
    figura = figura_mapa(estilo.ALTO_MAPA_VUELO, estilo.ZOOM_MAPA_VUELO, hay_conexion, leyenda_abajo=True)
    if len(trayectoria) == 0:
        return figura
    figura.update_layout(map_center={"lat": trayectoria["LAT"].mean(), "lon": trayectoria["LON"].mean()})
    pista = trayectoria.iloc[0]["RUNWAY"]
    anadir_trayectoria_pareja(figura, trayectoria, "Trajectory " + trayectoria.iloc[0]["CALLSIGN"],
                              estilo.COLOR_PISTA[pista])
    for punto in puntos:
        anadir_marcador_mapa(figura, punto["nombre"], punto["lat"], punto["lon"], punto["color"],
                             punto["nombre"], punto["texto"])
    return figura


def perfil(trayectoria, columna, titulo_y, unidad, lineas, puntos, color):
    """
    Perfil de un valor (altitud o IAS) frente al tiempo de un vuelo. 'lineas' es una lista de
    (valor, rótulo, posición del rótulo) de referencia y 'puntos', una lista de diccionarios con "nombre",
    "instante_s", "valor" y "color" (los mismos puntos clave del mapa).
    """
    con_valor = trayectoria.dropna(subset=[columna])
    if len(con_valor) == 0:
        return figura_vacia(estilo.ALTO_PERFIL, "No " + titulo_y.lower() + " data for this departure")
    figura = go.Figure(go.Scatter(
        x=segundos_a_fechas(con_valor["TIME_S"]), y=con_valor[columna], mode="lines+markers", name=titulo_y,
        line={"color": color, "width": estilo.ANCHO_LINEA_GRAFICA},
        marker={"size": estilo.TAMANO_PUNTO_PAREJA, "color": color},
        hovertemplate="%{x|%H:%M:%S} · %{y:.0f} " + unidad + "<extra></extra>",
    ))
    for valor, rotulo, posicion in lineas:
        linea_horizontal(figura, valor, rotulo, estilo.REFERENCIA_GENERAL, "dot", posicion)
    for punto in puntos:
        if punto["valor"] is None or pd.isna(punto["valor"]):
            continue
        figura.add_trace(go.Scatter(
            x=segundos_a_fechas(pd.Series([punto["instante_s"]])), y=[punto["valor"]], mode="markers",
            name=punto["nombre"], marker={"size": estilo.TAMANO_PUNTO_DESTACADO, "color": punto["color"],
                                          "line": {"width": 1, "color": estilo.TARJETA}},
            hovertemplate=punto["nombre"] + " · %{x|%H:%M:%S} · %{y:.0f} " + unidad + "<extra></extra>",
        ))
    figura.update_layout(height=estilo.ALTO_PERFIL, margin={"t": 30},
                         xaxis={"title": "Time (UTC)", "tickformat": FORMATO_HORA_EJE_SEGUNDOS},
                         yaxis={"title": titulo_y + " (" + unidad + ")"})
    return figura


# Gráfica de cómo se detecta el inicio del viraje (explorador de vuelos): se enseña desde el despegue hasta un
# poco después del inicio del giro
SEGUNDOS_DESPUES_DEL_GIRO = 90
ALTO_DETECCION_VIRAJE = 470


def deteccion_viraje(trayectoria, viraje):
    """
    Tres gráficas con el mismo eje de tiempo que enseñan cómo se ha encontrado el inicio del viraje:
        - RA (alabeo, BDS 5.0, cada 16 s) con la banda de ±3°;
        - cambio del TTA (derrota, BDS 5.0) respecto a la muestra anterior, con la banda de ±3°;
        - heading (BDS 6.0, cada 4 s).
    La línea vertical es el inicio del viraje que ha salido del cálculo (funciones/viraje.py), con su método.
    """
    if viraje is None or pd.isna(viraje["TURN_TIME"]):
        return figura_vacia(ALTO_DETECCION_VIRAJE, "No start of turn for this departure (RWY 24L only)")
    hora_giro = datos.hora_atot_s(viraje["TURN_TIME"])
    tramo = trayectoria[trayectoria["TIME_S"] <= hora_giro + SEGUNDOS_DESPUES_DEL_GIRO]

    figura = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.06,
                           subplot_titles=("Roll angle RA (°)", "Change of the true track angle TTA from the "
                                           "previous sample (°)", "Heading HDG (°)"))
    color = estilo.PISTA_24L

    con_ra = tramo.dropna(subset=["RA_DEG"])
    figura.add_trace(go.Scatter(x=segundos_a_fechas(con_ra["TIME_S"]), y=con_ra["RA_DEG"], mode="lines+markers",
                                line={"color": color}, marker={"size": 8}, name="RA",
                                hovertemplate="%{x|%H:%M:%S} · RA %{y:.1f}°<extra></extra>"), row=1, col=1)

    # Cambio del TTA entre dos muestras seguidas (llega con el RA, cada 16 s)
    con_tta = tramo.dropna(subset=["TTA_DEG"])
    cambios = []
    anterior = None
    for tta in con_tta["TTA_DEG"]:
        if anterior is None:
            cambios.append(0.0)
        else:
            # Diferencia de ángulos entre -180 y 180 (de 359° a 1° son 2°, no -358°)
            cambios.append((tta - anterior + 180) % 360 - 180)
        anterior = tta
    figura.add_trace(go.Bar(x=segundos_a_fechas(con_tta["TIME_S"]), y=cambios, marker_color=estilo.NADP_1,
                            name="TTA change", hovertemplate="%{x|%H:%M:%S} · %{y:+.1f}°<extra></extra>"),
                     row=2, col=1)

    con_hdg = tramo.dropna(subset=["HDG_DEG"])
    figura.add_trace(go.Scatter(x=segundos_a_fechas(con_hdg["TIME_S"]), y=con_hdg["HDG_DEG"], mode="lines+markers",
                                line={"color": estilo.REFERENCIA_ESTELA}, marker={"size": 5}, name="HDG",
                                hovertemplate="%{x|%H:%M:%S} · HDG %{y:.1f}°<extra></extra>"), row=3, col=1)

    # Bandas de ±3° (por debajo se considera que el avión aún va recto)
    for fila in (1, 2):
        for valor in (-3, 3):
            figura.add_hline(y=valor, line_dash="dot", line_color=estilo.REFERENCIA_GENERAL,
                             line_width=estilo.ANCHO_LINEA_REFERENCIA, row=fila, col=1)

    # Inicio del viraje, en las tres gráficas
    texto = ("start of the turn · " + format(viraje["TURN_ALT_FT"], ".0f") + " ft · method " + str(viraje["METHOD"]))
    instante = segundos_a_fechas(pd.Series([hora_giro])).iloc[0]
    for fila in (1, 2, 3):
        figura.add_vline(x=instante, line_color=estilo.PUNTO_GIRO, line_width=2, row=fila, col=1)
    # El rótulo va por encima de las tres gráficas, para no taparse con el título de la primera
    figura.add_annotation(x=instante, y=1.07, xref="x", yref="paper", text=texto, showarrow=False,
                          xanchor="left", yanchor="bottom", font={"color": estilo.PUNTO_GIRO})
    figura.update_layout(height=ALTO_DETECCION_VIRAJE, showlegend=False, margin={"t": 75},
                         xaxis3={"title": "Time (UTC)", "tickformat": FORMATO_HORA_EJE_SEGUNDOS})
    for anotacion in figura.layout.annotations:
        if anotacion.text != texto:
            anotacion.font = {"size": estilo.TAMANO_AYUDA, "color": estilo.TEXTO_SECUNDARIO}
    return figura

