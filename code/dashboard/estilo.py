"""
estilo.py

ÚNICO fichero con colores, tipografías y tamaños del dashboard. Los demás los toman de aquí:
    - graficos.py usa las constantes y la plantilla de Plotly (PLANTILLA);
    - assets/estilo.css solo usa variables CSS (var(--fondo), var(--espacio)...), y esas variables
      las escribe variables_css() en la página, así que tampoco tiene ningún valor propio;
    - las tablas (DataTable) se estilan con los diccionarios del final.

Es el mismo tema oscuro de sala de control que la aplicación del Proyecto 2 (misma paleta y el mismo
acento cian, #33B8CC, con texto oscuro encima). Todos los textos cumplen el contraste mínimo de WCAG
para texto normal (4,5:1) sobre el fondo en el que van; los valores medidos están al lado de cada color.

Colores con significado, iguales en todo el dashboard:
    - pista: 24L en azul y 06R en naranja;
    - cumple / incumple: verde y rojo, y además con texto ("OK", "Infringement") o con forma
      (círculo / aspa) para que no dependa solo del color;
    - NADP 1 en lila y NADP 2 en amarillo.
"""

import plotly.graph_objects as go
import plotly.io as pio

# --- Colores generales (paleta del Proyecto 2) ---
FONDO = "#0E1621"
TARJETA = "#162130"
TARJETA_ELEVADA = "#1C2A3B"               # cabecera de tablas, campos y elementos encima de una tarjeta
BORDE = "#25344A"
CONTROL_BORDE = "#3A4C64"
CABECERA = "#0A111A"
TEXTO = "#E2E9F2"                         # sobre la tarjeta: 13,3:1
TEXTO_SECUNDARIO = "#A3B0C2"              # sobre la tarjeta: 7,4:1
TEXTO_SUAVE = "#8E9DB2"                   # sobre la tarjeta: 5,9:1 (el más tenue que se usa para texto)

# --- Acento: acciones principales, pestaña activa y selección ---
PRINCIPAL = "#33B8CC"                     # como texto sobre la tarjeta: 6,9:1
TEXTO_SOBRE_PRINCIPAL = "#04161C"         # 7,8:1 sobre el acento
SELECCION = "#1D4656"                     # fila elegida de una tabla

# --- Avisos ---
AVISO_FONDO = "#12293A"
AVISO_TEXTO = "#8FD0E4"                   # 8,8:1 sobre AVISO_FONDO
AVISO_BORDE = "#2B5B70"
ATENCION_FONDO = "#2E2414"                # aviso de algo que falta (periodo sin datos, sin internet)
ATENCION_TEXTO = "#F0C27A"                # 9,2:1 sobre ATENCION_FONDO
ATENCION_BORDE = "#6B5426"

# --- Colores con significado ---
PISTA_24L = "#4D9CFF"
PISTA_06R = "#FFA23A"
COLOR_PISTA = {"LEBL-24L": PISTA_24L, "LEBL-06R": PISTA_06R}
CUMPLE = "#4CC98A"                        # como texto sobre la tarjeta: 7,7:1
INCUMPLE = "#FF6B6B"                      # como texto sobre la tarjeta: 5,8:1
INCUMPLE_FONDO = "#3A1E26"                # fondo de las filas que incumplen en las tablas
NADP_1 = "#C792EA"
NADP_2 = "#F2D16B"
VIRAJE_PRONTO = "#E36FD0"                 # giro que empieza antes de 402 ft (magenta: no se confunde
                                          # con el verde, el rojo ni el amarillo del R-234)
NEUTRO = "#A3B0C2"                        # datos sin significado especial (por ejemplo, la zona TMA)
NO_APLICA_DONUT = "#5B6B80"               # porción "no aplica" / NA de los donuts (gris, no compite)
TEXTO_SOBRE_DONUT = "#04161C"             # porcentaje escrito dentro de las porciones (colores claros)

# Líneas de referencia de las gráficas (cada una con su rótulo)
REFERENCIA_RADAR = "#FF6B6B"              # 3 NM: es un límite, va en el rojo de "incumple"
REFERENCIA_LOA = "#F0C27A"
REFERENCIA_ESTELA = "#8FD0E4"
REFERENCIA_GENERAL = "#E2E9F2"            # 500 ft, 800 ft, 3000 ft, umbral NADP, radial 234...

# Mapas
PISTA_DIBUJO = "#E2E9F2"                  # la pista dibujada encima de las teselas
PRECEDENTE = "#E2E9F2"                    # en el detalle de una pareja
SUCESIVO = PRINCIPAL
DVOR = "#E2E9F2"                          # el DVOR BCN en el mapa del viraje
RADIAL_234 = "#F0C27A"                    # la línea del R-234
FRANJA_UMBRAL = "#8FD0E4"                 # el polígono del THR (±60 m) dibujado alrededor del DER
TMA = "#B7A0F0"                           # histograma de la zona TMA (se distingue bien del cian de TWR)
# Puntos clave del explorador de vuelos
PUNTO_THR = "#8FD0E4"
PUNTO_GIRO = "#F0C27A"
PUNTO_800 = "#C792EA"
PUNTO_3000 = "#E2E9F2"                    # blanco: se distingue del amarillo del inicio de giro

# --- Tipografía (Segoe UI viene con Windows; las demás, por si se abre en otro sistema) ---
FAMILIA = "'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
TAMANO_TITULO = 20
TAMANO_SUBTITULO = 13
TAMANO_SECCION = 15
TAMANO_TEXTO = 13
TAMANO_AYUDA = 12
TAMANO_CIFRA = 26
TAMANO_GRAFICA = 12

# --- Tamaños (px) ---
ESPACIO = 16                              # separación general entre bloques
ESPACIO_PEQUENO = 8
RADIO = 10
ANCHO_PANEL_FILTROS = 260
ANCHO_MINIMO_KPI = 190
MAXIMO_COLUMNAS_KPI = 5                   # con más tarjetas se reparten en dos filas iguales
ALTO_GRAFICA = 330
ALTO_DONUT = 260                          # gráficos de donut (uno o varios en la misma figura)
ANCHO_BORDE_DONUT = 2                     # borde entre porciones, del color de la tarjeta
MARGEN_ARRIBA_DONUT = 30                  # hueco para los porcentajes de las porciones pequeñas (van fuera)
ALTO_MAPA = 460
ALTO_MAPA_PAREJA = 420
ALTO_MAPA_UMBRAL = 420
ALTO_MAPA_VUELO = 440
ALTO_PERFIL = 260                         # perfiles de altitud e IAS del explorador de vuelos
ALTO_POR_BARRA = 30                       # barras horizontales: el alto crece con el número de categorías
ALTO_MINIMO_BARRAS = 220
ALTO_MARGENES_BARRAS = 90                 # títulos de ejes y leyenda de las barras horizontales
MARGEN_LEYENDA_ABAJO = 50                 # hueco debajo del mapa de una pareja para su leyenda
FILAS_POR_PAGINA_TABLA = 12
ANCHO_COLUMNA_ANCHA = "170px"             # columnas de texto largo de las tablas: "Medium -> Medium" en una línea
ALTO_BARRA_DESPLAZAMIENTO = 10            # barra horizontal de las tablas que no caben enteras
ANCHO_SELECTOR_PERIODO = 150               # desplegable del periodo en la cabecera ("00:00-04:00" cabe entero)
ALTO_LISTA_PERIODOS = 300                 # lista abierta del desplegable: caben los 7 periodos sin desplazarse
ALTO_CABECERA = 64                        # el panel de filtros empieza debajo de la cabecera fija
ALTO_CABECERA_DOS_LINEAS = 96             # en portátiles pequeños la fuente de los datos baja de línea
ANCHO_FRANJA_KPI = 4                      # franja de color a la izquierda de las tarjetas KPI
RELLENO_CONTROL = "6px 14px"              # botones del selector de periodo, avisos y botón de exportar
RELLENO_TARJETA_PEQUENA = "12px 14px"     # tarjetas KPI
LADO_MUESTRA_COLOR = 12                   # cuadradito de color de cada pista en el filtro

# --- Ventana del .exe (lanzador.py, tkinter): mismos colores; tipografía y medidas propias ---
FUENTE_VENTANA = "Segoe UI"
TAMANO_TITULO_VENTANA = 15
TAMANO_TEXTO_VENTANA = 10
ANCHO_VENTANA = 640
ALTO_VENTANA = 400
MARGEN_VENTANA = 18                       # px alrededor del contenido
ESPACIO_VENTANA = 10                      # px entre bloques
LARGO_BARRA_PROGRESO = 600
ANCHO_TEXTO_VENTANA = 600                 # px a partir de los cuales los textos largos saltan de línea

# Colores de los componentes de Dash 4 (sus variables --Dash-*), sacados de la paleta de arriba.
# "Inverse" es el fondo de los controles y de las listas desplegables.
VARIABLES_DASH = {
    "Dash-Fill-Inverse-Strong": TARJETA_ELEVADA,
    "Dash-Text-Primary": TEXTO,
    "Dash-Text-Strong": TEXTO,
    "Dash-Text-Weak": TEXTO_SECUNDARIO,
    "Dash-Text-Disabled": TEXTO_SUAVE,
    "Dash-Fill-Interactive-Strong": PRINCIPAL,
    "Dash-Fill-Interactive-Weak": "rgba(51, 184, 204, 0.12)",     # el acento, muy transparente
    "Dash-Fill-Primary-Hover": "rgba(226, 233, 242, 0.06)",       # el texto, muy transparente
    "Dash-Fill-Primary-Active": "rgba(226, 233, 242, 0.12)",
    "Dash-Fill-Disabled": BORDE,
    "Dash-Stroke-Strong": CONTROL_BORDE,
    "Dash-Stroke-Weak": BORDE,
}

# --- Mapas ---
CENTRO_MAPA_LAT = 41.18
CENTRO_MAPA_LON = 2.12
ZOOM_MAPA = 9.1
ZOOM_MAPA_PAREJA = 9.6
ZOOM_MAPA_VIRAJE = 11.9
CENTRO_MAPA_VIRAJE_LAT = 41.288           # entre el final de la 24L, el DVOR y el punto de costa
CENTRO_MAPA_VIRAJE_LON = 2.071
ZOOM_MAPA_UMBRAL = 15.6
ZOOM_MAPA_VUELO = 9.6
ESTILO_MAPA = "carto-darkmatter"          # teselas de CARTO, no necesitan token
# Sin internet no se pueden descargar las teselas: se usa un fondo liso del color de la tarjeta (un
# estilo de MapLibre con una sola capa de fondo) y la página enseña un aviso.
ESTILO_MAPA_SIN_CONEXION = {
    "version": 8,
    "sources": {},
    "layers": [{"id": "fondo", "type": "background", "paint": {"background-color": TARJETA}}],
}
ANCHO_LINEA_TRAYECTORIA = 1.5
ANCHO_LINEA_PAREJA = 2.5                  # en el detalle de una pareja, algo más gruesas
TAMANO_PUNTO_PAREJA = 4
ANCHO_LINEA_PISTA = 5
TAMANO_PUNTO_TRAYECTORIA = 3
TAMANO_PUNTO_DESTACADO = 12
OPACIDAD_TRAYECTORIA = 0.75

# --- Marcadores de las gráficas ---
SIMBOLO_CUMPLE = "circle"
SIMBOLO_INCUMPLE = "x"
TAMANO_MARCADOR = 8
TAMANO_MARCADOR_INCUMPLE = 12
TAMANO_MARCADOR_LINEA = 6                 # puntos de la gráfica de distancia frente al tiempo
ANCHO_LINEA_GRAFICA = 2
ANCHO_LINEA_REFERENCIA = 1.5

# Configuración de las gráficas (barra de herramientas de Plotly más limpia, sin el logo)
CONFIG_GRAFICA = {
    "displaylogo": False,
    "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
}

# --- Plantilla de Plotly, la misma para todas las gráficas ---
PLANTILLA = go.layout.Template()
PLANTILLA.layout = go.Layout(
    paper_bgcolor=TARJETA,
    plot_bgcolor=TARJETA,
    font={"family": FAMILIA, "size": TAMANO_GRAFICA, "color": TEXTO_SECUNDARIO},
    colorway=[PISTA_24L, PISTA_06R, NADP_1, NADP_2, CUMPLE, INCUMPLE],
    margin={"l": 56, "r": 20, "t": 16, "b": 48},
    xaxis={"gridcolor": BORDE, "linecolor": CONTROL_BORDE, "zerolinecolor": CONTROL_BORDE,
           "tickcolor": CONTROL_BORDE, "title": {"font": {"color": TEXTO_SECUNDARIO}}},
    yaxis={"gridcolor": BORDE, "linecolor": CONTROL_BORDE, "zerolinecolor": CONTROL_BORDE,
           "tickcolor": CONTROL_BORDE, "title": {"font": {"color": TEXTO_SECUNDARIO}}},
    legend={"orientation": "h", "yanchor": "bottom", "y": 1.0, "xanchor": "left", "x": 0, "traceorder": "normal",
            "font": {"color": TEXTO_SECUNDARIO}, "bgcolor": "rgba(0,0,0,0)"},
    hoverlabel={"bgcolor": TARJETA_ELEVADA, "bordercolor": CONTROL_BORDE,
                "font": {"family": FAMILIA, "color": TEXTO, "size": TAMANO_GRAFICA}},
    bargap=0.15,
)
pio.templates["lebl_oscuro"] = PLANTILLA
pio.templates.default = "lebl_oscuro"

# --- Tablas (DataTable) ---
TABLA_CABECERA = {
    "backgroundColor": TARJETA_ELEVADA,
    "color": TEXTO,
    "fontWeight": "600",
    "border": "1px solid " + BORDE,
    "whiteSpace": "normal",
    "height": "auto",
}
TABLA_CELDA = {
    "backgroundColor": TARJETA,
    "color": TEXTO,
    "border": "1px solid " + BORDE,
    "fontFamily": FAMILIA,
    "fontSize": str(TAMANO_TEXTO) + "px",
    "padding": "6px",                    # relleno pequeño para que quepan más columnas
    "textAlign": "left",
    "whiteSpace": "normal",               # los textos largos saltan de línea en vez de cortarse
    "height": "auto",
    "minWidth": "56px",                   # las cabeceras largas saltan de línea
    "maxWidth": "240px",
}
TABLA_FILTRO = {
    "backgroundColor": FONDO,
    "color": TEXTO,
    "border": "1px solid " + BORDE,
}
TABLA_FILA_ALTERNA = "#1A2636"
TABLA_DATOS_CONDICIONALES = [
    {"if": {"row_index": "odd"}, "backgroundColor": TABLA_FILA_ALTERNA},
    {"if": {"filter_query": "{RESULT} = 'Infringement'"}, "backgroundColor": INCUMPLE_FONDO},
    {"if": {"filter_query": "{RESULT} = 'Infringement'", "column_id": "RESULT"},
     "color": INCUMPLE, "fontWeight": "600"},
    {"if": {"filter_query": "{RESULT} = 'OK'", "column_id": "RESULT"}, "color": CUMPLE},
    {"if": {"state": "active"}, "backgroundColor": SELECCION, "color": TEXTO, "border": "1px solid " + PRINCIPAL},
    {"if": {"state": "selected"}, "backgroundColor": SELECCION, "color": TEXTO, "border": "1px solid " + PRINCIPAL},
]


def variables_css():
    """
    Texto ":root { ... }" con las variables CSS que usa assets/estilo.css. Así los colores, las
    tipografías y los tamaños están solo en este fichero.
    """
    variables = {
        "fondo": FONDO,
        "tarjeta": TARJETA,
        "tarjeta-elevada": TARJETA_ELEVADA,
        "borde": BORDE,
        "control-borde": CONTROL_BORDE,
        "cabecera": CABECERA,
        "texto": TEXTO,
        "texto-secundario": TEXTO_SECUNDARIO,
        "texto-suave": TEXTO_SUAVE,
        "principal": PRINCIPAL,
        "texto-sobre-principal": TEXTO_SOBRE_PRINCIPAL,
        "aviso-fondo": AVISO_FONDO,
        "aviso-texto": AVISO_TEXTO,
        "aviso-borde": AVISO_BORDE,
        "atencion-fondo": ATENCION_FONDO,
        "atencion-texto": ATENCION_TEXTO,
        "atencion-borde": ATENCION_BORDE,
        "cumple": CUMPLE,
        "incumple": INCUMPLE,
        "pista-24l": PISTA_24L,
        "pista-06r": PISTA_06R,
        "familia": FAMILIA,
        "tamano-titulo": str(TAMANO_TITULO) + "px",
        "tamano-subtitulo": str(TAMANO_SUBTITULO) + "px",
        "tamano-seccion": str(TAMANO_SECCION) + "px",
        "tamano-texto": str(TAMANO_TEXTO) + "px",
        "tamano-ayuda": str(TAMANO_AYUDA) + "px",
        "tamano-cifra": str(TAMANO_CIFRA) + "px",
        "espacio": str(ESPACIO) + "px",
        "espacio-pequeno": str(ESPACIO_PEQUENO) + "px",
        "radio": str(RADIO) + "px",
        "ancho-panel-filtros": str(ANCHO_PANEL_FILTROS) + "px",
        "ancho-minimo-kpi": str(ANCHO_MINIMO_KPI) + "px",
        "ancho-selector-periodo": str(ANCHO_SELECTOR_PERIODO) + "px",
        "alto-cabecera": str(ALTO_CABECERA) + "px",
        "alto-cabecera-dos-lineas": str(ALTO_CABECERA_DOS_LINEAS) + "px",
        "ancho-franja-kpi": str(ANCHO_FRANJA_KPI) + "px",
        "relleno-control": RELLENO_CONTROL,
        "relleno-tarjeta-pequena": RELLENO_TARJETA_PEQUENA,
        "lado-muestra-color": str(LADO_MUESTRA_COLOR) + "px",
        "alto-barra-desplazamiento": str(ALTO_BARRA_DESPLAZAMIENTO) + "px",
    }
    # Variables propias de los componentes de Dash 4 (desplegables, deslizador, casillas). Por defecto
    # vienen en tema claro y morado; aquí se les da la paleta del dashboard.
    for nombre in VARIABLES_DASH:
        variables[nombre] = VARIABLES_DASH[nombre]

    lineas = [":root {"]
    for nombre in variables:
        lineas.append("  --" + nombre + ": " + variables[nombre] + ";")
    lineas.append("}")
    return "\n".join(lineas)
