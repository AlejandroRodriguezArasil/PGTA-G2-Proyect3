"""
replay.py

Página Live replay: repetición del periodo con los despegues moviéndose sobre el mapa.

Esta página solo monta los controles y deja los datos en dos dcc.Store; la animación la hace el navegador con
assets/replay.js (ver repeticion.py). Qué se ve:
    - reloj de la repetición, botón de play/pausa, velocidad y barra de tiempo;
    - "eventos": incumplimientos, la pareja más cercana y los virajes antes de 402 ft, para saltar a ellos;
    - mapa con cada avión (punto del color de su pista, con su callsign y altitud), su cola de los últimos
      2 minutos y una línea entre cada pareja de despegues consecutivos que está en el aire a la vez, con la
      distancia entre los dos (verde: separada, ámbar: por debajo de su mínima de estela, rojo: por debajo de
      3 NM);
    - perfil vertical (distancia al DER frente a altitud) con las altitudes de referencia del análisis;
    - tablas en directo de los aviones en el aire y de las parejas.

La distancia en directo sirve para VER cómo evoluciona cada pareja; los incumplimientos oficiales son los de la
página Separations (la LoA, por ejemplo, solo se mide en la detección TWR).
"""

from dash import dcc
from dash import html

from dashboard import estilo
from dashboard import graficos
from dashboard import repeticion
from dashboard.paginas import comun

# Identificadores de los componentes (los usa el callback de app.py)
ID_DATOS = "rep-datos"
ID_ESTADO = "rep-estado"
ID_INTERVALO = "rep-intervalo"
ID_PLAY = "rep-play"
ID_VELOCIDAD = "rep-velocidad"
ID_SIGUIENTE = "rep-siguiente"
ID_ANTERIOR = "rep-anterior"
ID_TIEMPO = "rep-tiempo"
ID_EVENTO = "rep-evento"
ID_MAPA = "rep-mapa"
ID_PERFIL = "rep-perfil"
ID_RELOJ = "rep-reloj"
ID_AVIONES = "rep-aviones"
ID_PAREJAS = "rep-parejas"
ID_INDICADORES = "rep-indicadores"

# Cada cuánto se dibuja un fotograma (ms). 200 ms son 5 fotogramas por segundo: se ve fluido y el mapa no
# se atasca en un portátil normal.
MS_POR_FOTOGRAMA = 200

# Velocidades: segundos de la repetición por cada segundo real
VELOCIDADES = [1, 10, 30, 60, 120]
VELOCIDAD_INICIAL = 30

ALTO_MAPA_REPETICION = 600
ZOOM_MAPA_REPETICION = 9.8
CENTRO_REPETICION_LAT = 41.22            # un poco al sur del aeropuerto: ahí giran y suben las salidas
CENTRO_REPETICION_LON = 2.08
ALTO_PERFIL_REPETICION = 300
OPACIDAD_TRAYECTORIAS_DIA = 0.18          # las trayectorias de todo el periodo, de fondo
DISTANCIA_MINIMA_PERFIL_NM = -2           # la carrera de despegue, antes del DER
DISTANCIA_MAXIMA_PERFIL_NM = 30
ALTITUD_MAXIMA_PERFIL_FT = 6500

SEGUNDOS_POR_HORA = 3600

# Altitudes de referencia del perfil: (altitud, rótulo, dónde va el rótulo). Las de 402 y 500 ft están muy
# juntas, así que una lleva el rótulo debajo de la línea y la otra encima.
ALTITUDES_REFERENCIA = [
    (graficos.ALTITUD_MINIMA_VIRAJE_FT, "402 ft: earliest turn (SID)", "bottom right"),
    (graficos.ALTITUD_INICIO_VIRAJE_FT, "500 ft", "top right"),
    (graficos.ALTITUD_NADP_BAJA_FT, "800 ft (NADP)", "top right"),
    (graficos.ALTITUD_NADP_ALTA_FT, "3000 ft (NADP)", "top right"),
    (6000, "6000 ft: top of the analysis", "top right"),
]

COLOR_EVENTO = {repeticion.EVENTO_INCUMPLIMIENTO: "Infringement", repeticion.EVENTO_MAS_CERCANA: "Closest",
                repeticion.EVENTO_VIRAJE: "Early turn"}


def traza_mapa(modo, color, ancho=2, opacidad=1.0, texto=False, tamano=12):
    """
    Traza vacía del mapa para lo que se mueve (el navegador le pone los puntos en cada fotograma). Las líneas
    llevan el color en 'line' y los puntos en 'marker'; las de solo texto, en 'textfont'.
    """
    traza = {"type": "scattermap", "mode": modo, "lat": [], "lon": [], "showlegend": False, "opacity": opacidad}
    if "lines" in modo:
        traza["line"] = {"color": color, "width": ancho}
        traza["hoverinfo"] = "skip"
    if "markers" in modo:
        traza["marker"] = {"size": tamano, "color": color}
        traza["hoverinfo"] = "text"
    if texto and modo == "text":
        # Solo texto (la distancia entre una pareja): centrado en su punto y del color de la línea. Sin
        # marcador, MapLibre no sabe desplazar el texto, así que no se le da posición.
        traza["textfont"] = {"color": color, "size": 13}
        traza["hoverinfo"] = "skip"
    elif texto:
        traza["textfont"] = {"color": estilo.TEXTO, "size": 12}
        traza["textposition"] = "top right"
    return traza


def figura_mapa_repeticion(datos_repeticion, hay_conexion):
    """
    Mapa de la repetición. Primero lo fijo (la pista y, muy tenues, todas las trayectorias del periodo, para
    ver por dónde van a pasar los aviones) y después las trazas que se mueven, vacías, en el orden de
    TRAZAS_MAPA de assets/replay.js. uirevision hace que el zoom que elija el usuario no se pierda.
    """
    figura = graficos.figura_mapa(ALTO_MAPA_REPETICION, ZOOM_MAPA_REPETICION, hay_conexion)
    latitudes = []
    longitudes = []
    for vuelo in datos_repeticion["vuelos"]:
        latitudes.extend(vuelo["lat"] + [None])
        longitudes.extend(vuelo["lon"] + [None])
    figura.add_scattermap(lat=latitudes, lon=longitudes, mode="lines", hoverinfo="skip", showlegend=False,
                          line={"color": estilo.TEXTO_SUAVE, "width": 1}, opacity=OPACIDAD_TRAYECTORIAS_DIA)
    figura.update_layout(uirevision="repeticion", showlegend=False,
                         map_center={"lat": CENTRO_REPETICION_LAT, "lon": CENTRO_REPETICION_LON})

    # Lo que se mueve (mismo orden que TRAZAS_MAPA en replay.js)
    moviles = [
        traza_mapa("lines", estilo.PISTA_24L, 2, 0.55),                       # cola_24L
        traza_mapa("lines", estilo.PISTA_06R, 2, 0.55),                       # cola_06R
        traza_mapa("lines", estilo.CUMPLE, 2, 0.85),                          # linea_bien
        traza_mapa("lines", estilo.REFERENCIA_LOA, 3, 0.95),                  # linea_estela
        traza_mapa("lines", estilo.INCUMPLE, 3, 0.95),                        # linea_mal
        traza_mapa("lines", estilo.TEXTO, 2, 0.9),                            # morros
        traza_mapa("markers+text", estilo.PISTA_24L, texto=True),             # aviones_24L
        traza_mapa("markers+text", estilo.PISTA_06R, texto=True),             # aviones_06R
        traza_mapa("text", estilo.CUMPLE, texto=True),                        # rotulo_bien
        traza_mapa("text", estilo.REFERENCIA_LOA, texto=True),                # rotulo_estela
        traza_mapa("text", estilo.INCUMPLE, texto=True),                      # rotulo_mal
    ]
    for traza in moviles:
        figura.add_trace(traza)
    return figura


def figura_perfil():
    """
    Perfil vertical: las líneas de las altitudes de referencia y las trazas que se mueven, vacías (orden de
    TRAZAS_PERFIL en replay.js: colas de la 24L y de la 06R y los puntos de los aviones).
    """
    figura = graficos.go.Figure()
    for altitud, texto, posicion in ALTITUDES_REFERENCIA:
        graficos.linea_horizontal(figura, altitud, texto, estilo.REFERENCIA_GENERAL, "dot", posicion)
    figura.update_layout(
        height=ALTO_PERFIL_REPETICION, margin={"l": 60, "r": 20, "t": 10, "b": 45}, showlegend=False,
        uirevision="perfil",
        xaxis={"title": "Distance from the DER of its runway (NM)",
               "range": [DISTANCIA_MINIMA_PERFIL_NM, DISTANCIA_MAXIMA_PERFIL_NM], "zeroline": False},
        yaxis={"title": "Altitude (ft, QNH)", "range": [0, ALTITUD_MAXIMA_PERFIL_FT], "zeroline": False},
    )
    for color in (estilo.PISTA_24L, estilo.PISTA_06R):
        figura.add_scatter(x=[], y=[], mode="lines", hoverinfo="skip", showlegend=False, opacity=0.5,
                           line={"color": color, "width": estilo.ANCHO_LINEA_GRAFICA})
    figura.add_scatter(x=[], y=[], mode="markers+text", hoverinfo="text", showlegend=False,
                       textposition="top center", textfont={"color": estilo.TEXTO, "size": 11},
                       marker={"size": 11, "color": estilo.PISTA_24L})
    return figura


def marcas_tiempo(inicio, fin):
    """Marcas de la barra de tiempo: cada hora en punto (cada 2 h si el periodo es el día entero)."""
    paso = SEGUNDOS_POR_HORA
    if fin - inicio > 8 * SEGUNDOS_POR_HORA:
        paso = 2 * SEGUNDOS_POR_HORA
    marcas = {}
    hora = (inicio // SEGUNDOS_POR_HORA + 1) * SEGUNDOS_POR_HORA
    while hora < fin:
        marcas[int(hora)] = graficos.segundos_a_hora(hora)[:5]
        hora = hora + paso
    return marcas


def opciones_eventos(eventos):
    """Opciones del desplegable de eventos: "hh:mm:ss · tipo · texto"."""
    opciones = []
    for numero in range(len(eventos)):
        evento = eventos[numero]
        texto = (graficos.segundos_a_hora(evento["t"]) + " · " + COLOR_EVENTO[evento["tipo"]] + " · "
                 + evento["texto"])
        opciones.append({"label": texto, "value": numero})
    return opciones


def controles(datos_repeticion):
    """Fila de controles: play, velocidad, eventos anterior/siguiente, desplegable de eventos y barra."""
    opciones_velocidad = []
    for velocidad in VELOCIDADES:
        opciones_velocidad.append({"label": str(velocidad) + "×", "value": velocidad})
    return html.Div([
        html.Div([
            html.Button("▶  Play", id=ID_PLAY, n_clicks=0, className="boton boton-principal rep-boton-play"),
            dcc.RadioItems(id=ID_VELOCIDAD, options=opciones_velocidad, value=VELOCIDAD_INICIAL, inline=True,
                           className="selector-periodo"),
            html.Button("◀ Previous event", id=ID_ANTERIOR, n_clicks=0, className="boton"),
            html.Button("Next event ▶", id=ID_SIGUIENTE, n_clicks=0, className="boton"),
            dcc.Dropdown(id=ID_EVENTO, options=opciones_eventos(datos_repeticion["eventos"]), value=None,
                         placeholder="Jump to an event (" + str(len(datos_repeticion["eventos"])) + ")...",
                         className="desplegable rep-desplegable-eventos"),
        ], className="rep-fila-controles"),
        dcc.Slider(id=ID_TIEMPO, min=datos_repeticion["inicio"], max=datos_repeticion["fin"], step=1,
                   value=datos_repeticion["arranque"], updatemode="drag", allow_direct_input=False,
                   marks=marcas_tiempo(datos_repeticion["inicio"], datos_repeticion["fin"]),
                   className="deslizador rep-barra"),
    ], className="tarjeta rep-controles")


def leyenda():
    """Cómo leer el mapa (los colores de las líneas entre parejas)."""
    return html.Div([
        html.Span([html.Span(className="rep-punto rep-punto-24l"), "RWY 24L departure"]),
        html.Span([html.Span(className="rep-punto rep-punto-06r"), "RWY 06R departure"]),
        html.Span([html.Span(className="rep-raya rep-raya-bien"), "pair separated"]),
        html.Span([html.Span(className="rep-raya rep-raya-estela"), "below its wake minimum"]),
        html.Span([html.Span(className="rep-raya rep-raya-mal"), "below 3 NM (radar)"]),
    ], className="rep-leyenda")


def contenido(filtrados, hay_conexion, salto=None):
    """
    Página Live replay con los despegues que cumplen los filtros. 'salto' es la hora (segundos) a la que hay
    que ir si se ha llegado desde el botón "Watch ... in Live replay" de otra página: entonces la repetición
    empieza ya en marcha en ese momento.
    """
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()
    datos_repeticion = repeticion.preparar(filtrados)
    estado = {"t": datos_repeticion["arranque"], "jugando": False, "velocidad": VELOCIDAD_INICIAL, "ultimo": None}
    if salto is not None:
        estado["t"] = min(max(salto, datos_repeticion["inicio"]), datos_repeticion["fin"])
        estado["jugando"] = True
        datos_repeticion["arranque"] = int(estado["t"])

    reloj = html.Div([
        dcc.Markdown(id=ID_RELOJ, dangerously_allow_html=True, className="rep-reloj"),
        dcc.Markdown(id=ID_INDICADORES, dangerously_allow_html=True),
    ], className="tarjeta rep-cabecera")

    mapa = comun.tarjeta(
        "Airspace",
        "Each dot is a departure (colour of its runway) with its callsign and altitude, and its tail of the last "
        "2 minutes. The lines join consecutive departures that are in the air at the same time, with the "
        "distance between them. Zoom and pan with the mouse; hover a dot to see the flight.",
        html.Div([dcc.Graph(id=ID_MAPA, figure=figura_mapa_repeticion(datos_repeticion, hay_conexion),
                            config=estilo.CONFIG_GRAFICA, className="grafica"), leyenda()]),
    )
    lado = html.Div([
        comun.tarjeta("In the air now", "Departures in the air at this moment, in order of take-off.",
                      dcc.Markdown(id=ID_AVIONES, dangerously_allow_html=True)),
        comun.tarjeta("Pairs in the air", "Consecutive departures in the air at the same time, closest first. "
                      "The official infringements are those of the Separations page (LoA is only measured at "
                      "the TWR detection).", dcc.Markdown(id=ID_PAREJAS, dangerously_allow_html=True)),
    ], className="rep-lado")
    perfil = comun.tarjeta(
        "Vertical profile",
        "Altitude of each departure against its distance from the end of its runway (DER), with the reference "
        "altitudes of the analysis: the turn of the 24L SIDs, the NADP altitudes and the 6000 ft limit.",
        dcc.Graph(id=ID_PERFIL, figure=figura_perfil(), config=estilo.CONFIG_GRAFICA, className="grafica"),
        ancho_completo=True,
    )

    return comun.pagina([
        dcc.Store(id=ID_DATOS, data=datos_repeticion),
        dcc.Store(id=ID_ESTADO, data=estado),
        dcc.Interval(id=ID_INTERVALO, interval=MS_POR_FOTOGRAMA, disabled=not estado["jugando"]),
        reloj,
        controles(datos_repeticion),
        html.Div([mapa, lado], className="rep-rejilla"),
        perfil,
    ])
