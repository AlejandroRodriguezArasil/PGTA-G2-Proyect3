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
    - pantalla radar (PPI), en el mismo sitio que el mapa (botones "Map" / "Radar scope" o la tecla V): anillos
      de distancia, el haz girando y cada avión como un eco que se pinta al pasar el haz y luego se apaga
      (assets/radar.js, con el mismo reloj que el mapa);
    - perfil vertical (distancia al DER frente a altitud) con las altitudes de referencia del análisis;
    - fichas de progresión de vuelo (flight strips) de los aviones en el aire y tabla en directo de las parejas;
    - avisos emergentes cuando una pareja baja de su mínima después de las 0,5 NM del DER;
    - seguir a un avión con la cámara (pulsando su punto, su eco o su ficha) y atajos de teclado.

La distancia en directo sirve para ver cómo evoluciona cada pareja; los incumplimientos oficiales son los de la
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
ID_PAREJAS = "rep-parejas"
ID_INDICADORES = "rep-indicadores"
# Estos no son Output de ningún callback: los rellena y los mueve assets/replay.js directamente
ID_ESCENA = "rep-escena"                 # contenedor del mapa y de la pantalla radar (una encima de otra)
ID_RADAR = "rep-radar"                   # lienzo (canvas) de la pantalla radar
ID_VER_MAPA = "rep-ver-mapa"
ID_VER_RADAR = "rep-ver-radar"
ID_FICHAS = "rep-fichas"                 # fichas de progresión de los aviones en el aire
ID_AVISOS = "rep-avisos"                 # avisos emergentes
ID_SEGUIMIENTO = "rep-seguimiento"       # "Following VLG123" cuando la cámara sigue a un avión

# Cada cuánto se dibuja un fotograma (ms). 200 ms son 5 fotogramas por segundo: se ve fluido y el mapa no
# se atasca en un portátil normal.
MS_POR_FOTOGRAMA = 200

# Velocidades: segundos de la repetición por cada segundo real
VELOCIDADES = [1, 10, 30, 60, 120]
VELOCIDAD_INICIAL = 30

ALTO_MAPA_REPETICION = estilo.ALTO_VISTA_REPETICION
ZOOM_MAPA_REPETICION = 9.8
CENTRO_REPETICION_LAT = 41.22            # un poco al sur del aeropuerto: ahí giran y suben las salidas
CENTRO_REPETICION_LON = 2.08
ALTO_PERFIL_REPETICION = 300
OPACIDAD_TRAYECTORIAS_DIA = 0.18          # las trayectorias de todo el periodo, de fondo
DISTANCIA_MINIMA_PERFIL_NM = -2           # la carrera de despegue, antes del DER
DISTANCIA_MAXIMA_PERFIL_NM = 30
ALTITUD_MAXIMA_PERFIL_FT = 6500

SEGUNDOS_POR_HORA = 3600

# Altitudes de referencia del perfil: (altitud, rótulo, dónde va el rótulo). Las de 402, 500 y 800 ft están
# muy juntas: la de 402 ft lleva el rótulo debajo de la línea y la de 800 ft encima, los dos a la derecha.
# El de 500 ft va en el centro: a la izquierda tapaba la etiqueta del avión en la carrera de despegue, y a
# 14 NM del DER los aviones ya van muy por encima de 500 ft.
ALTITUDES_REFERENCIA = [
    (graficos.ALTITUD_MINIMA_VIRAJE_FT, "402 ft: earliest turn (SID)", "bottom right"),
    (graficos.ALTITUD_INICIO_VIRAJE_FT, "500 ft", "top"),
    (graficos.ALTITUD_NADP_BAJA_FT, "800 ft (NADP)", "top right"),
    (graficos.ALTITUD_NADP_ALTA_FT, "3000 ft (NADP)", "top right"),
    (6000, "6000 ft: top of the analysis", "top right"),
]

# Atajos de teclado (los atiende assets/replay.js): (teclas, qué hacen)
ATAJOS = [
    (["Space"], "play / pause"),
    (["←", "→"], "previous / next event"),
    (["1", "5"], "speed"),
    (["V"], "map / radar scope"),
    (["F"], "follow the latest departure"),
    (["Esc"], "stop following"),
]

NOMBRE_EVENTO = {repeticion.EVENTO_INCUMPLIMIENTO: "Infringement", repeticion.EVENTO_MAS_CERCANA: "Closest pair",
                 repeticion.EVENTO_VIRAJE: "Early turn"}


def figura_mapa_repeticion(datos_repeticion, hay_conexion):
    """
    Mapa de la repetición con lo que no se mueve: la pista y, muy tenues, todas las trayectorias del periodo
    (para ver por dónde van a pasar los aviones), como una capa GeoJSON del mapa. Los aviones, sus colas y
    las líneas entre parejas los añade assets/replay.js directamente al mapa en cada fotograma.
    uirevision hace que el zoom que elija el usuario no se pierda.
    """
    figura = graficos.figura_mapa(ALTO_MAPA_REPETICION, ZOOM_MAPA_REPETICION, hay_conexion)
    lineas = []
    for vuelo in datos_repeticion["vuelos"]:
        coordenadas = []
        for latitud, longitud in zip(vuelo["lat"], vuelo["lon"]):
            coordenadas.append([longitud, latitud])          # GeoJSON va en (longitud, latitud)
        lineas.append({"type": "Feature", "properties": {},
                       "geometry": {"type": "LineString", "coordinates": coordenadas}})
    capa = {"sourcetype": "geojson", "source": {"type": "FeatureCollection", "features": lineas},
            "type": "line", "color": estilo.TEXTO_SUAVE, "opacity": OPACIDAD_TRAYECTORIAS_DIA,
            "line": {"width": 1}}
    figura.update_layout(uirevision="repeticion", showlegend=False, map_layers=[capa],
                         map_center={"lat": CENTRO_REPETICION_LAT, "lon": CENTRO_REPETICION_LON})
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
                       textposition="top center", textfont={"color": estilo.TEXTO, "size": estilo.TAMANO_AYUDA},
                       marker={"size": 11, "color": estilo.PISTA_24L})
    return figura


def escena_radar():
    """
    Lo fijo de la pantalla radar, en grados: el centro (el DVOR BCN), la pista y la radial 234 (del DVOR al
    punto de costa). assets/radar.js lo pasa a millas respecto al centro.
    """
    return {
        "centro": [graficos.DVOR_LAT, graficos.DVOR_LON],
        "pista": [graficos.THR_24L_LAT, graficos.THR_24L_LON, graficos.THR_06R_LAT, graficos.THR_06R_LON],
        "costa": [graficos.COSTA_LAT, graficos.COSTA_LON],
    }


def atajos():
    """Recordatorio de los atajos de teclado, debajo de los controles."""
    elementos = []
    for teclas, texto in ATAJOS:
        hijos = []
        for numero in range(len(teclas)):
            if numero > 0:
                # "1 - 5" es un intervalo; "← →", dos teclas
                separador = " "
                if teclas[0] == "1":
                    separador = "-"
                hijos.append(separador)
            hijos.append(html.Kbd(teclas[numero]))
        hijos.append(" " + texto)
        elementos.append(html.Span(hijos, className="atajo"))
    return html.Div(elementos, className="atajos")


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
        texto = (graficos.segundos_a_hora(evento["t"]) + " · " + NOMBRE_EVENTO[evento["tipo"]] + " · "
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
        atajos(),
    ], className="tarjeta rep-controles")


def leyenda():
    """Cómo leer el mapa (los colores de las líneas entre parejas)."""
    return html.Div([
        html.Span([html.Span(className="rep-punto rep-punto-24l"), "RWY 24L departure"]),
        html.Span([html.Span(className="rep-punto rep-punto-06r"), "RWY 06R departure"]),
        html.Span([html.Span(className="rep-raya rep-raya-bien"), "pair above its minimum"]),
        html.Span([html.Span(className="rep-raya rep-raya-estela"), "below its wake minimum"]),
        html.Span([html.Span(className="rep-raya rep-raya-mal"), "below the 3 NM radar minimum"]),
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

    datos_repeticion["escena"] = escena_radar()

    vistas = html.Div([
        html.Div([
            html.Button("Map", id=ID_VER_MAPA, n_clicks=0, className="vista-boton vista-boton-activo"),
            html.Button("Radar scope", id=ID_VER_RADAR, n_clicks=0, className="vista-boton"),
        ], className="vista-selector"),
        html.Div(id=ID_SEGUIMIENTO, className="rep-seguimiento"),
    ], className="rep-vistas")
    reloj = html.Div([
        dcc.Markdown(id=ID_RELOJ, dangerously_allow_html=True, className="rep-reloj"),
        dcc.Markdown(id=ID_INDICADORES, dangerously_allow_html=True),
        vistas,
    ], className="tarjeta rep-cabecera")

    # El mapa y la pantalla radar van uno encima del otro en la misma caja; replay.js enseña uno u otro con
    # una transición. El mapa nunca se oculta del todo (si no, MapLibre pierde su tamaño).
    escena = comun.tarjeta(
        "Airspace",
        "Click an aircraft, a radar echo or a flight strip to follow it with the camera. On the radar scope, "
        "scroll to change the range.",
        html.Div([
            html.Div(comun.aviso_sin_conexion(hay_conexion)),
            html.Div([
                html.Div(dcc.Graph(id=ID_MAPA, figure=figura_mapa_repeticion(datos_repeticion, hay_conexion),
                                   config=estilo.CONFIG_GRAFICA, className="grafica"), className="rep-capa-mapa"),
                html.Canvas(id=ID_RADAR, className="rep-capa-radar"),
            ], id=ID_ESCENA, className="rep-escena rep-escena-mapa"),
            leyenda(),
        ]),
    )
    lado = html.Div([
        comun.tarjeta("Flight strips", "Newest on top. Click a strip to follow the aircraft. The bar fills up "
                      "to 6000 ft.", html.Div(id=ID_FICHAS, className="rep-fichas")),
        comun.tarjeta("Pairs in the air", "Closest first. Live distance only: the official infringements are "
                      "on the Separations page.", dcc.Markdown(id=ID_PAREJAS, dangerously_allow_html=True)),
    ], className="rep-lado")
    perfil = comun.tarjeta(
        "Vertical profile", None,
        dcc.Graph(id=ID_PERFIL, figure=figura_perfil(), config=estilo.CONFIG_GRAFICA, className="grafica"),
        ancho_completo=True,
    )

    return comun.pagina([
        comun.intro("Replay of the departures with the radar data. Press Play or Space, and Next event to jump "
                    "to infringements, the closest pair and early turns."),
        dcc.Store(id=ID_DATOS, data=datos_repeticion),
        dcc.Store(id=ID_ESTADO, data=estado),
        dcc.Interval(id=ID_INTERVALO, interval=MS_POR_FOTOGRAMA, disabled=not estado["jugando"]),
        reloj,
        controles(datos_repeticion),
        html.Div([escena, lado], className="rep-rejilla"),
        perfil,
        html.Div(id=ID_AVISOS, className="rep-avisos"),
    ])
