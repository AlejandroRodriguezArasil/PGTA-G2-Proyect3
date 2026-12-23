"""
comun.py

Piezas de la interfaz que usan todas las páginas: frase de entrada, términos con ayuda, tarjetas de
indicadores (KPI), tarjetas de gráfica, tablas, avisos y textos de porcentaje. Solo construyen componentes;
el aspecto está en assets/estilo.css (con las variables de estilo.py).
"""

import math

import pandas as pd
from dash import dash_table
from dash import dcc
from dash import html

from dashboard import estilo

# Estado de una tarjeta KPI o de una celda: cambia el color y el texto, para no depender solo del color
ESTADO_BIEN = "bien"
ESTADO_MAL = "mal"
ESTADO_NEUTRO = "neutro"
TEXTO_ESTADO = {ESTADO_BIEN: "OK", ESTADO_MAL: "Infringement", ESTADO_NEUTRO: ""}

TEXTO_SIN_CONEXION = "No internet connection: the maps are drawn on a plain background."
TEXTO_SIN_DESPEGUES = "No departures match the filters. Press Reset filters in the left panel."
TEXTO_NO_APLICA = "n/a"
TEXTO_SI = "Yes"
TEXTO_NO = "No"
VERDADERO = "True"
FALSO = "False"

# Unidad de los porcentajes, con un espacio que no se parte: así "%" no queda solo en la línea siguiente
UNIDAD_PORCENTAJE = "\u00a0%"

# Percentiles que se enseñan en las estadísticas
PERCENTIL_95 = 0.95
PERCENTIL_99 = 0.99

# Ayuda de los términos técnicos (sale al pasar el ratón por el término subrayado). Las definiciones son
# las de la página Methodology, en una frase.
GLOSARIO = {
    "DER": "Departure end of the runway: the far end of the runway used for take-off. Distances and the "
           "threshold values are measured there.",
    "THR": "Threshold. In this analysis, the end of the departure runway (DER), where altitude and IAS are taken.",
    "LoA": "Letter of Agreement between LEBL TWR and the Barcelona TMA: minimum distance between consecutive "
           "departures by engine class and same or different SID. Checked in the TWR zone only.",
    "NADP": "Noise abatement departure procedure. NADP 1 keeps the speed up to about 3000 ft; NADP 2 "
            "accelerates from about 800 ft. NADP 2 here if IAS(3000 ft) − IAS(800 ft) is 15 kt or more.",
    "IAS": "Indicated airspeed in kt, from the Mode S register BDS 6.0.",
    "TWR": "TWR zone: the first detection of the follower 0.5 NM or more past the DER of its runway. "
           "Radar, wake and LoA minima apply.",
    "TMA": "TMA zone: every later detection of the follower while the leader still has radar data. Radar "
           "and wake minima apply; the closest distance counts.",
    "R-234": "Radial 234 of the DVOR BCN, from the note of the RWY 24L SID chart. Departures that cross it "
             "are counted.",
    "wake": "ICAO wake turbulence category of the flight plan (Super Heavy, Heavy, Medium, Light). It sets "
            "the wake minimum between leader and follower.",
    "ATOT": "Actual take-off time, from the flight plan.",
    "SID": "Standard instrument departure route.",
    "engine": "Engine class of the course table (HP, R, LP, NR+, NR−, NR). With the SID, it sets the LoA "
              "minimum.",
    "loss": "Operational loss of separation: horizontal infringement with less than 1000 ft of altitude "
            "difference at the same time.",
    "P95": "95th percentile: 95 % of the values are below it.",
    "pair": "Two consecutive departures by ATOT, on either runway: the leader and the follower.",
    "window": "Window of the RWY 24L SID chart: keep the runway heading up to 402 ft and start the turn "
              "below 500 ft.",
}


def porcentaje(cuenta, total):
    """Texto del porcentaje con un decimal ("5.9 %"), o "-" si no hay casos."""
    if total == 0:
        return "-"
    return format(100 * cuenta / total, ".1f") + UNIDAD_PORCENTAJE


def dos_porcentajes(cuenta_1, cuenta_2, total):
    """Dos porcentajes en una sola cifra corta, para que quepan en una tarjeta: "8.6 / 91.4 %"."""
    if total == 0:
        return "-"
    return format(100 * cuenta_1 / total, ".1f") + " / " + format(100 * cuenta_2 / total, ".1f") + UNIDAD_PORCENTAJE


def cuenta_y_porcentaje(cuenta, total):
    """Texto de una cuenta con su porcentaje sobre el total: "497 (94.8 %)"."""
    return str(cuenta) + " (" + porcentaje(cuenta, total) + ")"


def cuenta_de_total(cuenta, total):
    """Texto "2 of 523 (0.4 %)"."""
    return str(cuenta) + " of " + str(total) + " (" + porcentaje(cuenta, total) + ")"


def texto_de(cuenta, total, unidad):
    """Texto "7 of 118 pairs (5.9 %)"."""
    return str(cuenta) + " of " + str(total) + " " + unidad + " (" + porcentaje(cuenta, total) + ")"


def numero(valor, decimales, unidad=""):
    """Número con 'decimales' decimales y su unidad ("395 ft"), o "-" si no hay dato."""
    if valor is None or pd.isna(valor):
        return "-"
    texto = format(valor, "." + str(decimales) + "f")
    if unidad != "":
        texto = texto + " " + unidad
    return texto


def mediana(valores):
    """Mediana de una columna de pandas (sin vacíos), o None si está vacía."""
    if len(valores) == 0:
        return None
    return valores.median()


def percentil(valores, fraccion):
    """Percentil de una columna de pandas (fraccion 0,95 = P95), o None si está vacía."""
    if len(valores) == 0:
        return None
    return valores.quantile(fraccion)


def media(valores):
    """Media de una columna de pandas, o None si está vacía."""
    if len(valores) == 0:
        return None
    return valores.mean()


def desviacion(valores):
    """Desviación estándar (muestral) de una columna de pandas, o None si tiene menos de dos valores."""
    if len(valores) < 2:
        return None
    return valores.std()


def varianza(valores):
    """Varianza (muestral, la desviación al cuadrado) de una columna de pandas, o None con menos de dos valores."""
    if len(valores) < 2:
        return None
    return valores.var()


def grupos_principales(grupos, maximo, nombre_resto):
    """
    Para las tablas por grupo (compañía, tipo, SID...): devuelve una columna como 'grupos' en la que los
    'maximo' grupos con más filas mantienen su nombre y los demás pasan a 'nombre_resto'. Con el mismo
    número de filas, manda el orden alfabético. También devuelve la lista de nombres en el orden en que
    se enseñan (de más a menos filas y el resto al final).
    """
    cuentas = grupos.astype(str).value_counts()
    orden = []
    for nombre in cuentas.index:
        orden.append([-cuentas[nombre], nombre])
    orden.sort()
    principales = []
    for posicion in range(len(orden)):
        if posicion < maximo:
            principales.append(orden[posicion][1])
    nuevos = []
    for grupo in grupos.astype(str):
        if grupo in principales:
            nuevos.append(grupo)
        else:
            nuevos.append(nombre_resto)
    lista = list(principales)
    if len(orden) > maximo:
        lista.append(nombre_resto)
    return pd.Series(nuevos, index=grupos.index), lista


def minimo(valores):
    """Mínimo de una columna de pandas, o None si está vacía."""
    if len(valores) == 0:
        return None
    return valores.min()


def maximo(valores):
    """Máximo de una columna de pandas, o None si está vacía."""
    if len(valores) == 0:
        return None
    return valores.max()


def estado_incumplimientos(cuenta):
    """Estado de una tarjeta de incumplimientos: mal si hay alguno, bien si no hay ninguno."""
    if cuenta > 0:
        return ESTADO_MAL
    return ESTADO_BIEN


def termino(texto, clave=None):
    """
    Término técnico con ayuda: subrayado punteado y, al pasar el ratón, su definición del GLOSARIO.
    'clave' es la entrada del glosario cuando no coincide con el texto (por ejemplo "TWR zone" -> "TWR").
    """
    if clave is None:
        clave = texto
    return html.Abbr(texto, title=GLOSARIO[clave], className="termino")


def intro(hijos):
    """Frase de entrada de una página: qué enseña y qué se puede hacer en ella."""
    return html.P(hijos, className="pagina-intro")


def kpi(valor, etiqueta, detalle, estado=ESTADO_NEUTRO, con_rotulo=True):
    """
    Tarjeta de indicador: número grande, etiqueta corta y una línea de detalle. Si el estado es bien o mal,
    lleva además una franja de color y el rótulo "OK" / "Infringement", para no depender solo del color.
    con_rotulo=False quita el rótulo cuando la etiqueta ya dice "infringements" (sería repetirlo).
    """
    cabecera = [html.Span(etiqueta, className="kpi-etiqueta")]
    if estado != ESTADO_NEUTRO and con_rotulo:
        cabecera.append(html.Span(TEXTO_ESTADO[estado], className="kpi-estado kpi-estado-" + estado))
    # La clase "contador" hace que assets/efectos.js suba la cifra de 0 a su valor al aparecer
    return html.Div([html.Div(cabecera, className="kpi-cabecera"),
                     html.Div(valor, className="kpi-valor contador"),
                     html.Div(detalle, className="kpi-detalle")], className="kpi kpi-" + estado)


def kpi_grande(valor, etiqueta, detalle, estado=ESTADO_NEUTRO, con_rotulo=True):
    """Tarjeta de indicador grande (las cuatro cifras principales del Overview): como kpi(), más grande."""
    cabecera = [html.Span(etiqueta, className="heroe-etiqueta")]
    if estado != ESTADO_NEUTRO and con_rotulo:
        cabecera.append(html.Span(TEXTO_ESTADO[estado], className="kpi-estado kpi-estado-" + estado))
    return html.Div([html.Div(cabecera, className="kpi-cabecera"),
                     html.Div(valor, className="heroe-valor contador"),
                     html.Div(detalle, className="heroe-detalle")], className="heroe heroe-" + estado)


def fila_kpis(tarjetas):
    """
    Rejilla de tarjetas KPI. Con pocas tarjetas van todas en una fila; con más de MAXIMO_COLUMNAS_KPI se
    reparten en dos filas iguales (por ejemplo 9 tarjetas: 5 + 4), para que no quede una tarjeta sola.
    El número de columnas se pasa al CSS con la variable --columnas-kpi.
    """
    columnas = len(tarjetas)
    if columnas > estilo.MAXIMO_COLUMNAS_KPI:
        columnas = math.ceil(len(tarjetas) / 2)
    return html.Div(tarjetas, className="fila-kpis", style={"--columnas-kpi": str(columnas)})


def tarjeta(titulo, subtitulo, contenido, ancho_completo=False):
    """
    Tarjeta con título, subtítulo corto (cómo leerla, solo si hace falta: None para no ponerlo) y su
    contenido debajo.
    """
    clase = "tarjeta"
    if ancho_completo:
        clase = "tarjeta tarjeta-completa"
    textos = [html.H3(titulo, className="tarjeta-titulo")]
    if subtitulo is not None:
        textos.append(html.P(subtitulo, className="tarjeta-subtitulo"))
    cabecera = html.Div(textos, className="tarjeta-cabecera")
    return html.Div([cabecera, contenido], className=clase)


def grafica(figura):
    """Componente de una figura de Plotly con la configuración común."""
    return dcc.Graph(figure=figura, config=estilo.CONFIG_GRAFICA, className="grafica")


def tarjeta_grafica(titulo, subtitulo, figura, ancho_completo=False):
    """Tarjeta con una gráfica."""
    return tarjeta(titulo, subtitulo, grafica(figura), ancho_completo)


def tarjeta_mapa(titulo, subtitulo, figura, hay_conexion, ancho_completo=False):
    """Tarjeta con un mapa y, si no hay internet, el aviso de que no se ve el fondo."""
    return tarjeta(titulo, subtitulo, html.Div(aviso_sin_conexion(hay_conexion) + [grafica(figura)]),
                   ancho_completo)


def rejilla(tarjetas):
    """Rejilla de tarjetas: dos columnas en pantallas anchas y una en las estrechas."""
    return html.Div(tarjetas, className="rejilla")


def aviso(texto, clase="aviso"):
    """Recuadro de aviso (clase "aviso" informativo o "aviso-atencion" para algo que falta)."""
    return html.Div(texto, className=clase)


def aviso_sin_conexion(hay_conexion):
    """Aviso encima de los mapas cuando no hay internet (lista vacía si hay conexión)."""
    if hay_conexion:
        return []
    return [aviso(TEXTO_SIN_CONEXION, "aviso-atencion")]


def sin_despegues():
    """Contenido de una página cuando los filtros no dejan ningún despegue."""
    return html.Div(aviso(TEXTO_SIN_DESPEGUES, "aviso-atencion"), className="pagina")


def pagina(hijos):
    """Contenedor de una página."""
    return html.Div(hijos, className="pagina")


# Tablas

def tabla_datos(identificador, filas, columnas, anchas=None):
    """
    Tabla de datos (DataTable) que se puede ordenar, filtrar y exportar a CSV. Al pasar el ratón por una
    celda se ve su texto entero.
    'filas' es una lista de diccionarios y 'columnas', una lista de (identificador, título, tipo).
    'anchas' son las columnas de texto largo: llevan un ancho mínimo mayor y no saltan de línea.
    Si la tabla no cabe, se desplaza en horizontal dentro de su tarjeta.
    Las filas con RESULT = "Infringement" salen resaltadas (estilo.TABLA_DATOS_CONDICIONALES).
    """
    anchos = []
    if anchas is not None:
        for columna in anchas:
            # Ancho fijo y sin salto de línea, para que "Medium → Medium" no haga la fila muy alta
            anchos.append({"if": {"column_id": columna}, "minWidth": estilo.ANCHO_COLUMNA_ANCHA,
                           "whiteSpace": "nowrap"})

    lista_columnas = []
    for columna, titulo, tipo in columnas:
        lista_columnas.append({"id": columna, "name": titulo, "type": tipo})

    # Tooltip de cada celda con su texto entero
    tooltips = []
    for fila in filas:
        tooltip = {}
        for columna, titulo, tipo in columnas:
            valor = fila.get(columna)
            if valor is not None:
                tooltip[columna] = {"value": str(valor), "type": "text"}
        tooltips.append(tooltip)

    return dash_table.DataTable(
        id=identificador,
        data=filas,
        columns=lista_columnas,
        sort_action="native",
        filter_action="native",
        filter_options={"placeholder_text": "Filter..."},
        page_action="native",
        page_size=estilo.FILAS_POR_PAGINA_TABLA,
        export_format="csv",
        export_headers="display",
        tooltip_data=tooltips,
        tooltip_delay=0,
        tooltip_duration=None,
        style_table={"overflowX": "auto"},
        style_header=estilo.TABLA_CABECERA,
        style_cell=estilo.TABLA_CELDA,
        style_cell_conditional=anchos,
        style_filter=estilo.TABLA_FILTRO,
        style_data_conditional=estilo.TABLA_DATOS_CONDICIONALES,
    )


def filas_tabla(tabla, columnas, decimales):
    """
    Pasa una tabla de pandas a la lista de diccionarios de tabla_datos, solo con las columnas indicadas.
    Los números se redondean a 'decimales', los vacíos quedan como None y los True / False del CSV se
    escriben "Yes" / "No".
    """
    filas = []
    for indice in tabla.index:
        fila = {}
        for columna, titulo, tipo in columnas:
            valor = tabla.at[indice, columna]
            if pd.isna(valor):
                fila[columna] = None
            elif tipo == "numeric":
                fila[columna] = round(float(valor), decimales)
            elif str(valor) == VERDADERO:
                fila[columna] = TEXTO_SI
            elif str(valor) == FALSO:
                fila[columna] = TEXTO_NO
            else:
                fila[columna] = str(valor)
        filas.append(fila)
    return filas


def clase_celda(cuenta):
    """Clase CSS de una celda de incumplimientos: verde si es 0 y roja si hay alguno."""
    if cuenta > 0:
        return "celda-mal"
    return "celda-bien"


def celda_cuenta(cuenta, total):
    """Celda "2 of 523 (0.4 %)" de una tabla resumen: verde si es 0 y roja si hay alguno."""
    return html.Td(cuenta_de_total(cuenta, total), className=clase_celda(cuenta))


def celda_no_aplica():
    """Celda "n/a" de una tabla resumen (el criterio no se aplica en esa zona)."""
    return html.Td(TEXTO_NO_APLICA, className="celda-na")


def tabla_html(cabeceras, filas):
    """
    Tabla pequeña de resumen. 'cabeceras' es la lista de títulos y 'filas', una lista de listas de celdas:
    cada celda es un texto o un html.Td ya preparado (por ejemplo, celda_cuenta).
    """
    fila_cabecera = []
    for cabecera in cabeceras:
        fila_cabecera.append(html.Th(cabecera))
    cuerpo = []
    for fila in filas:
        celdas = []
        for celda in fila:
            if isinstance(celda, str):
                celdas.append(html.Td(celda))
            else:
                celdas.append(celda)
        cuerpo.append(html.Tr(celdas))
    return html.Div(html.Table([html.Thead(html.Tr(fila_cabecera)), html.Tbody(cuerpo)], className="tabla-resumen"),
                    className="tabla-resumen-contenedor")


def ficha(pares):
    """Lista de datos de un vuelo: pares (etiqueta, valor), en una rejilla de dos columnas por dato."""
    elementos = []
    for etiqueta, valor in pares:
        elementos.append(html.Div([html.Span(etiqueta, className="ficha-etiqueta"),
                                   html.Span(valor, className="ficha-valor")], className="ficha-dato"))
    return html.Div(elementos, className="ficha")
