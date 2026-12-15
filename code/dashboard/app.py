"""
app.py

Crea el dashboard (Dash), su estructura general y conecta los callbacks. La lógica de los datos está en
datos.py, las figuras en graficos.py, cada página en paginas/ y el aspecto en estilo.py y
assets/estilo.css. Aquí solo se conectan.

Estructura de la ventana:
    - cabecera: logotipo de radar, título, selector de periodo, horas del periodo y fuente de los datos;
    - panel de filtros a la izquierda, siempre visible, que afecta a todas las páginas;
    - pestañas con las páginas (entre ellas el minijuego "Be the controller").

Arranque: lanzar_dashboard() abre el navegador y sirve el dashboard en este ordenador. Desde la carpeta
del código: python -m dashboard.app
"""

import threading
import urllib.request
import webbrowser

from dash import ClientsideFunction
from dash import Dash
from dash import Input
from dash import Output
from dash import State
from dash import callback
from dash import clientside_callback
from dash import dcc
from dash import html
from dash import no_update

from dashboard import datos
from dashboard import estilo
from dashboard import graficos
from dashboard import repeticion
from dashboard.paginas import airspace
from dashboard.paginas import comun
from dashboard.paginas import explorer
from dashboard.paginas import juego
from dashboard.paginas import methodology
from dashboard.paginas import nadp
from dashboard.paginas import overview
from dashboard.paginas import replay
from dashboard.paginas import separations
from dashboard.paginas import threshold
from dashboard.paginas import turn

TITULO = "LEBL departures analysis"
SUBTITULO = "RNAV1 SIDs, RWY 24L and RWY 06R"
ANTETITULO = "Barcelona-El Prat"
TEXTO_FUENTE = ("Source: Barcelona radar (ASTERIX CAT048) decoded by this program with our Project 2 decoder, "
                "and the LEBL departure flight plans of the test day.")

HOST = "127.0.0.1"
PUERTO = 8050
ESPERA_ABRIR_NAVEGADOR_S = 1.5

# Para saber si hay internet (las teselas del mapa vienen de aquí); si no responde, los mapas salen con
# un fondo liso y un aviso
URL_PRUEBA_MAPA = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json"
ESPERA_PRUEBA_MAPA_S = 3

# Hora a la que salta Live replay cuando se llega desde un botón de otra página
ID_SALTO_REPETICION = "salto-repeticion"

# Pestañas: (valor, título)
PESTANA_OVERVIEW = "overview"
PESTANA_REPLAY = "replay"
PESTANA_JUEGO = "juego"
PESTANA_3D = "vista3d"
PESTANA_SEPARATIONS = "separations"
PESTANA_TURN = "turn"
PESTANA_NADP = "nadp"
PESTANA_THRESHOLD = "threshold"
PESTANA_EXPLORER = "explorer"
PESTANA_METHODOLOGY = "methodology"
PESTANAS = [
    (PESTANA_OVERVIEW, "Overview"),
    (PESTANA_REPLAY, "Live replay"),
    (PESTANA_JUEGO, "Be the controller"),
    (PESTANA_3D, "3D view"),
    (PESTANA_SEPARATIONS, "Separations"),
    (PESTANA_TURN, "Turn 24L"),
    (PESTANA_NADP, "NADP 24L"),
    (PESTANA_THRESHOLD, "Threshold"),
    (PESTANA_EXPLORER, "Flight explorer"),
    (PESTANA_METHODOLOGY, "Methodology"),
]

# Los filtros del panel, en el orden en que los reciben los callbacks
ENTRADAS_FILTROS = [
    Input("filtro-pista", "value"), Input("filtro-horas", "value"),
    Input("filtro-compania", "value"), Input("filtro-tipo", "value"),
    Input("filtro-estela", "value"), Input("filtro-sid", "value"),
]
ESTADOS_FILTROS = [
    State("filtro-pista", "value"), State("filtro-horas", "value"),
    State("filtro-compania", "value"), State("filtro-tipo", "value"),
    State("filtro-estela", "value"), State("filtro-sid", "value"),
]

# Deslizador de la franja horaria: pasos de un cuarto de hora. Con el panel de 260 px solo caben unas cinco
# marcas sin montarse, así que la separación entre marcas crece con la franja
PASO_HORAS = 0.25
HORAS_MAXIMAS_CON_MARCA_CADA_HORA = 4
MARCA_CADA_DOS_HORAS = 2
MARCA_CADA_SEIS_HORAS = 6
HORAS_MAXIMAS_CON_MARCA_CADA_DOS = 8
MINUTOS_POR_HORA = 60

PISTAS_FILTRO = [("LEBL-24L", "RWY 24L", "muestra-24l"), ("LEBL-06R", "RWY 06R", "muestra-06r")]


def comprobar_conexion():
    """True si se puede descargar el estilo del mapa (hay internet para las teselas)."""
    try:
        urllib.request.urlopen(URL_PRUEBA_MAPA, timeout=ESPERA_PRUEBA_MAPA_S)
        return True
    except OSError:
        return False


def texto_hora(horas):
    """Texto "hh:mm" de una hora decimal (4.25 -> "04:15")."""
    hora = int(horas)
    minutos = int(round((horas - hora) * MINUTOS_POR_HORA))
    return format(hora, "02d") + ":" + format(minutos, "02d")


def marcas_horas(inicio, fin):
    """Marcas del deslizador: una por hora, cada dos horas o cada seis (día entero) según lo larga que sea."""
    paso = 1
    if fin - inicio > HORAS_MAXIMAS_CON_MARCA_CADA_DOS:
        paso = MARCA_CADA_SEIS_HORAS
    elif fin - inicio > HORAS_MAXIMAS_CON_MARCA_CADA_HORA:
        paso = MARCA_CADA_DOS_HORAS
    marcas = {}
    for hora in range(inicio, fin + 1, paso):
        marcas[hora] = texto_hora(hora)
    return marcas


def periodos_disponibles():
    """Diccionario periodo -> True / False (si tiene resultados)."""
    disponibles = {}
    for periodo, texto, inicio, fin in datos.PERIODOS:
        disponibles[periodo] = datos.periodo_disponible(periodo)
    return disponibles


def periodo_inicial(disponibles):
    """Periodo que se enseña al abrir: el inicial si tiene datos y, si no, el primero que tenga."""
    if disponibles[datos.PERIODO_INICIAL]:
        return datos.PERIODO_INICIAL
    for periodo, texto, inicio, fin in datos.PERIODOS:
        if disponibles[periodo]:
            return periodo
    return None


def cabecera(disponibles, inicial):
    """Cabecera: título, subtítulo, selector de periodo (deshabilitado si no tiene datos) y fuente."""
    opciones = []
    faltan = []
    for periodo, texto, inicio, fin in datos.PERIODOS:
        opciones.append({"label": texto, "value": periodo, "disabled": not disponibles[periodo]})
        if not disponibles[periodo]:
            faltan.append(texto)

    # Desplegable y no botones: con siete periodos los botones no caben en la cabecera
    selector = [html.Span("Period", className="selector-etiqueta"),
                dcc.Dropdown(id="periodo", options=opciones, value=inicial, clearable=False, searchable=False,
                             maxHeight=estilo.ALTO_LISTA_PERIODOS, className="desplegable desplegable-periodo")]
    if len(faltan) > 0:
        selector.append(html.Span("No results for: " + ", ".join(faltan) + " (run main.py first)",
                                  className="selector-aviso"))
    # Logotipo: una pantalla de radar pequeña dibujada solo con CSS (anillos y un haz que gira)
    logotipo = html.Div(html.Div(className="logo-haz"), className="logo-radar")
    titulos = html.Div([html.Span(ANTETITULO, className="eyebrow"), html.H1(TITULO, className="titulo"),
                        html.P(SUBTITULO, className="subtitulo")], className="cabecera-titulos")
    # Horas del periodo elegido (las escribe preparar_filtros al cambiar de periodo)
    ventana = html.Div([html.Span("UTC", className="ventana-etiqueta"),
                        html.Span("--:--", id="ventana-horas", className="ventana-horas")],
                       className="cabecera-ventana")
    return html.Header([
        html.Div([logotipo, titulos], className="marca"),
        html.Div(selector, className="cabecera-periodo"),
        ventana,
        html.Div([html.P(TEXTO_FUENTE, className="fuente"), html.P(id="cobertura", className="fuente")],
                 className="cabecera-fuente"),
    ], className="cabecera")


def grupo_filtro(titulo, control):
    """Un filtro del panel: título pequeño y el control debajo."""
    return html.Div([html.Label(titulo, className="filtro-titulo"), control], className="filtro")


def desplegable(identificador):
    """Desplegable de varias opciones; vacío significa "todos"."""
    return dcc.Dropdown(id=identificador, options=[], value=[], multi=True, placeholder="All",
                        className="desplegable")


def panel_filtros():
    """Panel de filtros de la izquierda, común a todas las páginas."""
    opciones_pista = []
    for valor, texto, clase in PISTAS_FILTRO:
        opciones_pista.append({"label": html.Span([html.Span(className="muestra-color " + clase), texto]),
                               "value": valor})
    return html.Aside([
        html.H2("Filters", className="panel-titulo"),
        grupo_filtro("Runway", dcc.Checklist(id="filtro-pista", options=opciones_pista, value=datos.PISTAS,
                                             className="casillas")),
        grupo_filtro("ATOT time range (UTC)", html.Div([
            dcc.RangeSlider(id="filtro-horas", min=0, max=datos.HORAS_DIA, step=PASO_HORAS,
                            value=[0, datos.HORAS_DIA], allowCross=False, className="deslizador"),
            html.Div(id="texto-horas", className="filtro-valor"),
        ])),
        grupo_filtro("Airline (callsign prefix)", desplegable("filtro-compania")),
        grupo_filtro("Aircraft type", desplegable("filtro-tipo")),
        grupo_filtro("Wake category", desplegable("filtro-estela")),
        grupo_filtro("SID", desplegable("filtro-sid")),
        html.Button("Reset filters", id="boton-reset", n_clicks=0, className="boton"),
        html.Div(id="cuenta-despegues", className="cuenta"),
    ], className="panel-filtros")


def layout(disponibles, inicial):
    """Estructura general de la página."""
    pestanas = []
    for valor, titulo in PESTANAS:
        pestanas.append(dcc.Tab(label=titulo, value=valor, className="pestana", selected_className="pestana-activa"))
    principal = [dcc.Tabs(id="pestanas", value=PESTANA_OVERVIEW, children=pestanas, className="pestanas"),
                 dcc.Loading(html.Div(id="contenido-pagina"), type="circle", color=estilo.PRINCIPAL)]
    if inicial is None:
        principal = [comun.aviso("There are no results yet. Run main.py to compute them and open the dashboard "
                                 "again.", "aviso-atencion")]
    return html.Div([
        # Hora a la que tiene que ir la repetición cuando se llega a ella desde otra página
        dcc.Store(id=ID_SALTO_REPETICION, data=None),
        # Puntuación del minijuego: aquí y no en su página para que no se pierda al cambiar de pestaña, y
        # guardada en la sesión del navegador para que tampoco se pierda al recargar
        dcc.Store(id=juego.ID_MARCADOR, data=juego.MARCADOR_INICIAL, storage_type="session"),
        cabecera(disponibles, inicial),
        html.Div([panel_filtros(), html.Main(principal, className="principal")], className="cuerpo"),
    ], className="app")


def pagina_html():
    """Plantilla HTML de Dash con las variables CSS de estilo.py dentro (las usa assets/estilo.css)."""
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n{%metas%}\n<title>{%title%}</title>\n{%favicon%}\n"
            "{%css%}\n<style>\n" + estilo.variables_css() + "\n</style>\n</head>\n<body>\n{%app_entry%}\n"
            "<footer>\n{%config%}\n{%scripts%}\n{%renderer%}\n</footer>\n</body>\n</html>")


def filtros_actuales(pistas, horas, companias, tipos, estelas, sids):
    """Diccionario de filtros que entiende datos.aplicar_filtros (None pasa a lista vacía)."""
    filtros = {"pistas": pistas, "horas": horas, "companias": companias, "tipos": tipos,
               "estelas": estelas, "sids": sids}
    for clave in filtros:
        if filtros[clave] is None:
            filtros[clave] = []
    return filtros


# Aplicación (se crea una sola vez, al importar este módulo)

# Qué periodos tienen resultados, cuál se enseña al abrir y si hay internet para los mapas
DISPONIBLES = periodos_disponibles()
INICIAL = periodo_inicial(DISPONIBLES)
HAY_CONEXION = comprobar_conexion()

app = Dash(__name__, title=TITULO, suppress_callback_exceptions=True)
app.index_string = pagina_html()
app.layout = layout(DISPONIBLES, INICIAL)


# Callbacks: qué se actualiza cuando el usuario cambia algo

@callback(
    Output("filtro-horas", "min"), Output("filtro-horas", "max"), Output("filtro-horas", "marks"),
    Output("filtro-horas", "value"),
    Output("filtro-compania", "options"), Output("filtro-compania", "value"),
    Output("filtro-tipo", "options"), Output("filtro-tipo", "value"),
    Output("filtro-estela", "options"), Output("filtro-estela", "value"),
    Output("filtro-sid", "options"), Output("filtro-sid", "value"),
    Output("filtro-pista", "value"), Output("cobertura", "children"), Output("ventana-horas", "children"),
    Input("periodo", "value"), Input("boton-reset", "n_clicks"),
)
def preparar_filtros(periodo, pulsaciones):
    """
    Al cambiar de periodo o pulsar "Reset filters": pone en los filtros las opciones del periodo (horas,
    compañías, tipos, estelas y SID) y los deja todos sin elegir. También escribe la cobertura radar y
    las horas del periodo en la cabecera.
    'pulsaciones' no se usa: solo sirve para que el botón lance este callback.
    """
    datos_periodo = datos.cargar_periodo(periodo)
    if datos_periodo is None:
        sin_horas = [0, datos.HORAS_DIA]
        return (0, datos.HORAS_DIA, marcas_horas(0, datos.HORAS_DIA), sin_horas,
                [], [], [], [], [], [], [], [], datos.PISTAS, "", "--:--")

    # Las horas del deslizador son las de la definición del periodo (04-08: de 04:00 a 08:00)
    inicio, fin = datos.rango_horas(periodo)
    horas_periodo = texto_hora(inicio) + "–" + texto_hora(fin)
    opciones = datos.opciones_filtros(datos_periodo)
    primera, ultima = datos.cobertura_radar(datos_periodo)
    cobertura = ("Radar detections from " + graficos.segundos_a_hora(primera) + " to "
                 + graficos.segundos_a_hora(ultima) + " UTC.")
    # Solo si hay planes del periodo sin ninguna detección (departures_without_radar.csv tiene filas) se
    # avisa de que faltan: esos despegues no están en las trayectorias y no salen en ninguna página
    sin_radar = len(datos_periodo["sin_radar"])
    if sin_radar > 0:
        cobertura = cobertura + " " + str(sin_radar) + " departures without radar data are not shown."
    # El orden es el de los Output de arriba: deslizador, cuatro desplegables (opciones y valor), pistas,
    # cobertura y horas del periodo
    return (inicio, fin, marcas_horas(inicio, fin), [inicio, fin],
            opciones["companias"], [], opciones["tipos"], [], opciones["estelas"], [],
            opciones["sids"], [], datos.PISTAS, cobertura, horas_periodo)


def datos_filtrados(periodo, pistas, horas, companias, tipos, estelas, sids):
    """Datos del periodo y datos con los filtros aplicados: (datos_periodo, filtrados), o (None, None)."""
    datos_periodo = datos.cargar_periodo(periodo)
    if datos_periodo is None:
        return None, None
    filtros = filtros_actuales(pistas, horas, companias, tipos, estelas, sids)
    return datos_periodo, datos.aplicar_filtros(datos_periodo, filtros)


@callback(
    Output("contenido-pagina", "children"), Output("cuenta-despegues", "children"),
    Output("texto-horas", "children"), Output(ID_SALTO_REPETICION, "data", allow_duplicate=True),
    Input("pestanas", "value"), Input("periodo", "value"),
    ENTRADAS_FILTROS,
    State(ID_SALTO_REPETICION, "data"), State(juego.ID_MARCADOR, "data"),
    prevent_initial_call="initial_duplicate",
)
def mostrar_pagina(pestana, periodo, pistas, horas, companias, tipos, estelas, sids, salto, marcador):
    """
    Dibuja la página de la pestaña elegida con los filtros actuales y cuenta los despegues que quedan.
    Todas las cifras de todas las páginas salen de la misma tabla filtrada ('filtrados').
    Si se llega a Live replay desde un botón "Watch in replay", el salto se usa una vez y se borra (si no, al
    volver a la pestaña la repetición saltaría otra vez a esa hora).
    """
    datos_periodo, filtrados = datos_filtrados(periodo, pistas, horas, companias, tipos, estelas, sids)
    if datos_periodo is None:
        return comun.aviso("This period has no results.", "aviso-atencion"), "", "", None

    cuenta = (str(len(filtrados["despegues"])) + " of " + str(len(datos_periodo["despegues"]))
              + " departures match the filters")
    texto_horas = "ATOT from " + texto_hora(horas[0]) + " to " + texto_hora(horas[1]) + " UTC"

    if pestana == PESTANA_OVERVIEW:
        inicio, fin = datos.rango_horas(periodo)
        pagina = overview.contenido(filtrados, HAY_CONEXION, inicio, fin)
    elif pestana == PESTANA_REPLAY:
        pagina = replay.contenido(filtrados, HAY_CONEXION, salto)
    elif pestana == PESTANA_JUEGO:
        pagina = juego.contenido(filtrados, marcador)
    elif pestana == PESTANA_3D:
        pagina = airspace.contenido(filtrados)
    elif pestana == PESTANA_SEPARATIONS:
        pagina = separations.contenido(filtrados, datos_periodo, HAY_CONEXION)
    elif pestana == PESTANA_TURN:
        pagina = turn.contenido(filtrados, HAY_CONEXION)
    elif pestana == PESTANA_NADP:
        pagina = nadp.contenido(filtrados)
    elif pestana == PESTANA_THRESHOLD:
        pagina = threshold.contenido(filtrados, HAY_CONEXION)
    elif pestana == PESTANA_EXPLORER:
        pagina = explorer.contenido(filtrados, datos_periodo, HAY_CONEXION)
    else:
        pagina = methodology.contenido(datos.leer_resumen_decodificacion())
    return pagina, cuenta, texto_horas, None


@callback(
    Output(separations.ID_DETALLE, "children"),
    Input(separations.ID_TABLA, "active_cell"),
    State("periodo", "value"),
    prevent_initial_call=True,
)
def mostrar_pareja(celda, periodo):
    """
    Al pulsar una fila de la tabla de parejas, enseña el detalle de esa pareja. Cada fila de la tabla tiene
    como identificador ("row_id") la clave del sucesivo de la pareja. Se usan los datos del periodo sin
    filtrar, para que salgan las dos trayectorias aunque el precedente no cumpla los filtros.
    """
    datos_periodo = datos.cargar_periodo(periodo)
    if datos_periodo is None:
        return comun.aviso("This period has no results.", "aviso-atencion")
    if celda is None:
        return separations.detalle(datos_periodo, None, HAY_CONEXION)
    return separations.detalle(datos_periodo, celda["row_id"], HAY_CONEXION)


@callback(
    Output(separations.ID_ESTADISTICAS, "children"),
    Input(separations.ID_AGRUPACION, "value"),
    State("periodo", "value"),
    ESTADOS_FILTROS,
    prevent_initial_call=True,
)
def cambiar_agrupacion_separaciones(agrupacion, periodo, pistas, horas, companias, tipos, estelas, sids):
    """En la página Separations, al elegir otra agrupación, rehace las tablas de estadísticas (con los filtros)."""
    datos_periodo, filtrados = datos_filtrados(periodo, pistas, horas, companias, tipos, estelas, sids)
    if datos_periodo is None:
        return comun.aviso("This period has no results.", "aviso-atencion")
    return separations.tablas_estadisticas(filtrados["separaciones"], agrupacion)


@callback(
    Output(threshold.ID_AGRUPADAS, "children"),
    Input(threshold.ID_AGRUPACION, "value"),
    State("periodo", "value"),
    ESTADOS_FILTROS,
    prevent_initial_call=True,
)
def cambiar_agrupacion_umbral(agrupacion, periodo, pistas, horas, companias, tipos, estelas, sids):
    """En la página Threshold, al elegir otra agrupación, rehace la tabla de altitud e IAS por grupo."""
    datos_periodo, filtrados = datos_filtrados(periodo, pistas, horas, companias, tipos, estelas, sids)
    if datos_periodo is None:
        return comun.aviso("This period has no results.", "aviso-atencion")
    return threshold.tabla_agrupada(filtrados["umbral"], agrupacion)


@callback(
    Output(threshold.ID_SECCION, "children"),
    Input(threshold.ID_SELECTOR, "value"),
    State("periodo", "value"),
    ESTADOS_FILTROS,
    prevent_initial_call=True,
)
def cambiar_pista_umbral(pista, periodo, pistas, horas, companias, tipos, estelas, sids):
    """En la página Threshold, al elegir otra pista, dibuja su parte con los filtros actuales."""
    datos_periodo, filtrados = datos_filtrados(periodo, pistas, horas, companias, tipos, estelas, sids)
    if datos_periodo is None:
        return comun.aviso("This period has no results.", "aviso-atencion")
    return threshold.seccion_pista(filtrados, pista, HAY_CONEXION)


@callback(
    Output(explorer.ID_DETALLE, "children"),
    Input(explorer.ID_SELECTOR, "value"),
    State("periodo", "value"),
    prevent_initial_call=True,
)
def elegir_vuelo(clave, periodo):
    """En la página Flight explorer, al elegir otro vuelo, enseña sus datos, su mapa y sus perfiles."""
    datos_periodo = datos.cargar_periodo(periodo)
    if datos_periodo is None:
        return comun.aviso("This period has no results.", "aviso-atencion")
    return explorer.detalle_vuelo(datos_periodo, clave, HAY_CONEXION)


@callback(
    Output(nadp.ID_PRUEBA, "children"),
    Input(nadp.ID_UMBRAL, "value"),
    State("periodo", "value"),
    ESTADOS_FILTROS,
    prevent_initial_call=True,
)
def probar_umbral_nadp(umbral, periodo, pistas, horas, companias, tipos, estelas, sids):
    """En la página NADP 24L, al mover el deslizador, clasifica otra vez los despegues con ese umbral."""
    datos_periodo, filtrados = datos_filtrados(periodo, pistas, horas, companias, tipos, estelas, sids)
    if datos_periodo is None or len(filtrados["nadp"]) == 0:
        return comun.aviso("No RWY 24L departure matches the filters.", "aviso-atencion")
    return nadp.prueba_umbral(filtrados["nadp"], umbral)


@callback(
    Output(threshold.ID_PRUEBA_ANCHO, "children"),
    Input(threshold.ID_ANCHO, "value"),
    State("periodo", "value"),
    ESTADOS_FILTROS,
    prevent_initial_call=True,
)
def probar_ancho_umbral(semiancho, periodo, pistas, horas, companias, tipos, estelas, sids):
    """En la página Threshold, al mover el deslizador, cuenta los despegues que quedarían fuera con ese ancho."""
    datos_periodo, filtrados = datos_filtrados(periodo, pistas, horas, companias, tipos, estelas, sids)
    if datos_periodo is None:
        return comun.aviso("This period has no results.", "aviso-atencion")
    return threshold.prueba_ancho(filtrados["umbral"], semiancho)


@callback(
    Output("pestanas", "value", allow_duplicate=True), Output(ID_SALTO_REPETICION, "data", allow_duplicate=True),
    Input(explorer.ID_VER_REPETICION, "n_clicks"),
    State(explorer.ID_HORA_VUELO, "data"),
    prevent_initial_call=True,
)
def ver_vuelo_en_repeticion(pulsaciones, hora):
    """Botón del explorador de vuelos: abre Live replay justo antes del despegue del vuelo elegido."""
    if not pulsaciones:
        return no_update, no_update
    return PESTANA_REPLAY, hora


@callback(
    Output("pestanas", "value", allow_duplicate=True), Output(ID_SALTO_REPETICION, "data", allow_duplicate=True),
    Input(separations.ID_VER_REPETICION, "n_clicks"),
    State(separations.ID_HORA_PAREJA, "data"),
    prevent_initial_call=True,
)
def ver_pareja_en_repeticion(pulsaciones, hora):
    """Botón del detalle de una pareja: abre Live replay justo antes del despegue del precedente."""
    if not pulsaciones:
        return no_update, no_update
    return PESTANA_REPLAY, hora


@callback(
    Output(airspace.ID_GRAFICA, "figure"),
    Input(airspace.ID_COLOR, "value"), Input(airspace.ID_VUELO, "value"),
    State("periodo", "value"),
    ESTADOS_FILTROS,
    prevent_initial_call=True,
)
def cambiar_vista_3d(modo, clave, periodo, pistas, horas, companias, tipos, estelas, sids):
    """En la página 3D view, al cambiar el color o el vuelo resaltado, dibuja otra vez la figura."""
    datos_periodo, filtrados = datos_filtrados(periodo, pistas, horas, companias, tipos, estelas, sids)
    if datos_periodo is None:
        return no_update
    return airspace.figura_3d(filtrados, modo, clave)


@callback(
    Output("pestanas", "value", allow_duplicate=True), Output(ID_SALTO_REPETICION, "data", allow_duplicate=True),
    Input(overview.ID_LINEA_TIEMPO, "clickData"),
    prevent_initial_call=True,
)
def ver_marca_en_repeticion(clic):
    """
    Línea del tiempo del Overview: al pulsar la marca de un incumplimiento se abre Live replay unos segundos
    antes del momento en que se midió. Las marcas llevan ese momento (segundos) en customdata; las barras
    llevan un texto, así que un clic en una barra no hace nada.
    """
    if clic is None or len(clic["points"]) == 0:
        return no_update, no_update
    momento = clic["points"][0].get("customdata")
    if not isinstance(momento, (int, float)):
        return no_update, no_update
    return PESTANA_REPLAY, max(0, momento - repeticion.ANTELACION_EVENTO_S)


# Minijuego "Be the controller"

@callback(
    Output(juego.ID_PREGUNTA, "children"), Output(juego.ID_RONDA, "data", allow_duplicate=True),
    Output(juego.ID_MINIMA, "value"), Output(juego.ID_RESULTADO, "value"),
    Output(juego.ID_SOLUCION, "children", allow_duplicate=True),
    Output(juego.ID_MINIMA, "options", allow_duplicate=True),
    Output(juego.ID_RESULTADO, "options", allow_duplicate=True),
    Output(juego.ID_COMPROBAR, "disabled", allow_duplicate=True),
    Output(juego.ID_COMPROBAR, "className", allow_duplicate=True),
    Output(juego.ID_SIGUIENTE, "className", allow_duplicate=True),
    Input(juego.ID_SIGUIENTE, "n_clicks"),
    State(juego.ID_PAREJAS, "data"), State(juego.ID_RONDA, "data"),
    prevent_initial_call=True,
)
def siguiente_ronda(pulsaciones, parejas, ronda):
    """
    Botón "Next pair": otra pareja al azar (distinta de la actual), las respuestas en blanco y las preguntas y el
    botón Check otra vez activos (la ronda nueva está abierta).
    """
    if not pulsaciones:
        return (no_update, no_update, no_update, no_update, no_update,
                no_update, no_update, no_update, no_update, no_update)
    numero = juego.elegir_pareja(parejas, ronda["numero"])
    minimas, resultados, check_desactivado, clase_check, clase_siguiente = juego.estado_controles(False)
    return (juego.pregunta(parejas[numero]), {"numero": numero, "contestada": False}, None, None,
            juego.espera(), minimas, resultados, check_desactivado, clase_check, clase_siguiente)


@callback(
    Output(juego.ID_SOLUCION, "children", allow_duplicate=True),
    Output(juego.ID_MARCADOR, "data", allow_duplicate=True), Output(juego.ID_TABLERO, "children", allow_duplicate=True),
    Output(juego.ID_RONDA, "data", allow_duplicate=True),
    Output(juego.ID_MINIMA, "options", allow_duplicate=True),
    Output(juego.ID_RESULTADO, "options", allow_duplicate=True),
    Output(juego.ID_COMPROBAR, "disabled", allow_duplicate=True),
    Output(juego.ID_COMPROBAR, "className", allow_duplicate=True),
    Output(juego.ID_SIGUIENTE, "className", allow_duplicate=True),
    Input(juego.ID_COMPROBAR, "n_clicks"),
    State(juego.ID_MINIMA, "value"), State(juego.ID_RESULTADO, "value"),
    State(juego.ID_PAREJAS, "data"), State(juego.ID_RONDA, "data"), State(juego.ID_MARCADOR, "data"),
    prevent_initial_call=True,
)
def comprobar_respuesta(pulsaciones, minima, veredicto, parejas, ronda, marcador):
    """
    Botón "Check": descubre la respuesta de la pareja, suma los puntos y cierra la ronda (preguntas y Check
    desactivados hasta pulsar Next pair). Una ronda solo puntúa una vez (si llegara otra pulsación, no cambia
    nada) y hay que haber contestado las dos preguntas.
    """
    sin_cambios = (no_update, no_update, no_update, no_update, no_update, no_update, no_update, no_update, no_update)
    if not pulsaciones or ronda["contestada"]:
        return sin_cambios
    if minima is None or veredicto is None:
        return (juego.espera("Answer both questions first, then press Check."), no_update, no_update, no_update,
                no_update, no_update, no_update, no_update, no_update)
    pareja = parejas[ronda["numero"]]
    puntos = juego.puntuar(pareja, minima, veredicto)
    nuevo = juego.sumar(marcador, puntos)
    minimas, resultados, check_desactivado, clase_check, clase_siguiente = juego.estado_controles(True)
    return (juego.solucion(pareja, minima, veredicto, puntos), nuevo, juego.tablero(nuevo),
            {"numero": ronda["numero"], "contestada": True},
            minimas, resultados, check_desactivado, clase_check, clase_siguiente)


@callback(
    Output(juego.ID_MARCADOR, "data", allow_duplicate=True), Output(juego.ID_TABLERO, "children", allow_duplicate=True),
    Input(juego.ID_REINICIAR, "n_clicks"),
    prevent_initial_call=True,
)
def reiniciar_marcador(pulsaciones):
    """Botón "Reset score": la puntuación vuelve a cero."""
    if not pulsaciones:
        return no_update, no_update
    return juego.MARCADOR_INICIAL, juego.tablero(juego.MARCADOR_INICIAL)


@callback(
    Output("pestanas", "value", allow_duplicate=True), Output(ID_SALTO_REPETICION, "data", allow_duplicate=True),
    Input(juego.ID_VER_REPETICION, "n_clicks"),
    State(juego.ID_HORA, "data"),
    prevent_initial_call=True,
)
def ver_ronda_en_repeticion(pulsaciones, hora):
    """Botón de la solución del minijuego: abre Live replay justo antes de la medida de esa pareja."""
    if not pulsaciones:
        return no_update, no_update
    return PESTANA_REPLAY, hora


# Live replay: cada fotograma lo calcula el navegador (assets/replay.js, función "avanzar"). Este callback
# solo le dice a Dash qué entra y qué sale; el orden de los Output es el de la lista que devuelve avanzar().
# El mapa, el perfil, la pantalla radar, las fichas y los avisos no salen como Output: avanzar() los mueve
# directamente (capas de MapLibre en el mapa, Plotly.restyle en el perfil, un canvas en el radar y elementos
# HTML en las fichas y los avisos).
clientside_callback(
    ClientsideFunction(namespace="repeticion", function_name="avanzar"),
    Output(replay.ID_RELOJ, "children"), Output(replay.ID_TIEMPO, "value"), Output(replay.ID_INTERVALO, "disabled"),
    Output(replay.ID_PLAY, "children"),
    Output(replay.ID_PAREJAS, "children"),
    Output(replay.ID_INDICADORES, "children"), Output(replay.ID_ESTADO, "data"),
    Input(replay.ID_INTERVALO, "n_intervals"), Input(replay.ID_TIEMPO, "value"), Input(replay.ID_PLAY, "n_clicks"),
    Input(replay.ID_VELOCIDAD, "value"), Input(replay.ID_SIGUIENTE, "n_clicks"),
    Input(replay.ID_ANTERIOR, "n_clicks"), Input(replay.ID_EVENTO, "value"),
    State(replay.ID_DATOS, "data"), State(replay.ID_ESTADO, "data"),
)


def abrir_navegador():
    """Abre el dashboard en el navegador por defecto."""
    webbrowser.open("http://" + HOST + ":" + str(PUERTO) + "/")


def servir():
    """Sirve el dashboard en este ordenador (no vuelve hasta que se para el programa)."""
    app.run(host=HOST, port=PUERTO, debug=False)


def lanzar_dashboard():
    """
    Abre el navegador y sirve el dashboard en este ordenador (hasta cerrar la ventana de la consola).
    El navegador se abre un poco después, cuando el servidor ya está escuchando. La ventana del .exe
    (lanzador.py) no usa esta función: arranca servir() en otro hilo y abre el navegador ella misma.
    """
    threading.Timer(ESPERA_ABRIR_NAVEGADOR_S, abrir_navegador).start()
    servir()


if __name__ == "__main__":
    lanzar_dashboard()
