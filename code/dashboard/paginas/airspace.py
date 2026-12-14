"""
airspace.py

Página 3D view: las trayectorias de los despegues en 3D (este, norte y altitud), para ver de un vistazo cómo
suben y giran. Se puede girar, acercar y elegir de qué color va cada trayectoria:
    - por pista (24L / 06R);
    - por NADP (24L: NADP 1 / NADP 2 / sin clasificar);
    - por el inicio del viraje (24L: antes de 402 ft, dentro de la ventana, después de 500 ft), con el punto
      donde empieza cada giro;
    - por estela.
Además se dibujan en el suelo la pista, el DVOR BCN y el radial 234 hasta la costa, y dos planos
transparentes a 402 y 500 ft encima del final de la 24L (la ventana de la carta SID). Con el desplegable se
resalta un vuelo.

Los ejes x e y son los del plano estereográfico (NM, este y norte) que usan los cálculos, así que las
distancias que se ven son las mismas que las de los análisis.
"""

import pandas as pd
import plotly.graph_objects as go
from dash import dcc
from dash import html

from dashboard import datos
from dashboard import estilo
from dashboard import graficos
from dashboard.paginas import comun
from funciones import radar
from funciones import umbral
from funciones import viraje

ID_COLOR = "vista3d-color"
ID_VUELO = "vista3d-vuelo"
ID_GRAFICA = "vista3d-grafica"

ALTO_3D = 720
ALTURA_SUELO_M = 0.0

# Tamaño de la ventana de la carta SID que se dibuja encima del final de la 24L (NM alrededor del DER)
LADO_VENTANA_NM = 1.5

# Proporciones de la caja 3D: la altitud (hasta 6000 ft) se exagera para que se vea la subida
PROPORCIONES = {"x": 1.7, "y": 1.2, "z": 0.6}
CAMARA_INICIAL = {"eye": {"x": -0.85, "y": -1.05, "z": 0.5}, "center": {"x": 0, "y": 0, "z": -0.2}}

COLOR_GRIS = estilo.NO_APLICA_DONUT

# Formas de colorear: (valor, texto)
MODOS = [
    ("pista", "Runway"),
    ("nadp", "NADP (24L)"),
    ("viraje", "Start of the turn (24L)"),
    ("estela", "Wake category"),
]
MODO_INICIAL = "pista"

# Colores de cada modo: lista de (valor de la clase, texto de la leyenda, color)
CLASES = {
    "pista": [("LEBL-24L", "RWY 24L", estilo.PISTA_24L), ("LEBL-06R", "RWY 06R", estilo.PISTA_06R)],
    "nadp": [(graficos.NADP_1, "NADP 1", estilo.NADP_1), (graficos.NADP_2, "NADP 2", estilo.NADP_2),
             (datos.NO_APLICA, "Not classified / RWY 06R", COLOR_GRIS)],
    "viraje": [(viraje.VENTANA_ANTES, "Before 402 ft (early)", estilo.VIRAJE_PRONTO),
               (viraje.VENTANA_DENTRO, "402-500 ft (in window)", estilo.CUMPLE),
               (viraje.VENTANA_DESPUES, "500 ft or above (late)", estilo.INCUMPLE),
               (datos.NO_APLICA, "No turn / RWY 06R", COLOR_GRIS)],
    "estela": [("Super Heavy", "Super Heavy", estilo.INCUMPLE), ("Heavy", "Heavy", estilo.NADP_2),
               ("Medium", "Medium", estilo.PISTA_24L), ("Light", "Light", estilo.CUMPLE)],
}


def proyectar(latitud, longitud):
    """Punto del suelo pasado al plano estereográfico (x, y en NM), como en los cálculos."""
    return radar.proyectar(latitud, longitud, ALTURA_SUELO_M)


def clase_de_cada_vuelo(filtrados, modo):
    """Diccionario clave del vuelo -> clase (pista, NADP, ventana del giro o estela) según el modo."""
    clases = {}
    despegues = filtrados["despegues"]
    for clave, pista, estela in zip(despegues["CLAVE"], despegues["RUNWAY"], despegues["WAKE"]):
        if modo == "pista":
            clases[clave] = pista
        elif modo == "estela":
            clases[clave] = str(estela)
        else:
            clases[clave] = datos.NO_APLICA
    if modo == "nadp":
        for clave, nadp in zip(filtrados["nadp"]["CLAVE"], filtrados["nadp"]["NADP"]):
            clases[clave] = str(nadp)
    if modo == "viraje":
        for clave, ventana in zip(filtrados["viraje"]["CLAVE"], filtrados["viraje"]["TURN_WINDOW"]):
            if not pd.isna(ventana):
                clases[clave] = ventana
    return clases


def trazas_trayectorias(trayectorias, clases, modo):
    """
    Una traza 3D por clase con todas sus trayectorias seguidas (separadas por un punto vacío para que la línea
    se corte entre un vuelo y el siguiente). Así son 3 o 4 trazas y no 500, y la vista se mueve sin atascarse.
    """
    trazas = []
    for valor, texto, color in CLASES[modo]:
        x = []
        y = []
        z = []
        textos = []
        for clave, detecciones in trayectorias.groupby("CLAVE", sort=False):
            if clases.get(clave) != valor:
                continue
            callsign = str(detecciones.iloc[0]["CALLSIGN"])
            x.extend(list(detecciones["X_NM"]) + [None])
            y.extend(list(detecciones["Y_NM"]) + [None])
            z.extend(list(detecciones["ALT_CORRECTED_FT"]) + [None])
            textos.extend([callsign] * len(detecciones) + [None])
        if len(x) == 0:
            continue
        trazas.append(go.Scatter3d(
            x=x, y=y, z=z, mode="lines", name=texto, text=textos, legendgroup=valor,
            line={"color": color, "width": 2.5}, opacity=0.75,
            hovertemplate="<b>%{text}</b><br>%{z:.0f} ft<extra>" + texto + "</extra>",
        ))
    return trazas


def trazas_suelo():
    """Pista, DVOR BCN y radial 234 hasta la costa, en el suelo (altitud 0)."""
    x_24l, y_24l = proyectar(umbral.THR_24L_LAT, umbral.THR_24L_LON)
    x_06r, y_06r = proyectar(umbral.THR_06R_LAT, umbral.THR_06R_LON)
    x_dvor, y_dvor = proyectar(viraje.DVOR_LAT, viraje.DVOR_LON)
    x_costa, y_costa = proyectar(viraje.COSTA_LAT, viraje.COSTA_LON)
    return [
        go.Scatter3d(x=[x_24l, x_06r], y=[y_24l, y_06r], z=[0, 0], mode="lines", name="RWY 24L / 06R",
                     line={"color": estilo.PISTA_DIBUJO, "width": 9}, hoverinfo="name"),
        go.Scatter3d(x=[x_dvor, x_costa], y=[y_dvor, y_costa], z=[0, 0], mode="lines", name="Radial 234 (DVOR BCN)",
                     line={"color": estilo.RADIAL_234, "width": 4, "dash": "dash"}, hoverinfo="name"),
        go.Scatter3d(x=[x_dvor], y=[y_dvor], z=[0], mode="markers+text", name="DVOR BCN", text=["DVOR BCN"],
                     showlegend=False,
                     textposition="top center", textfont={"color": estilo.TEXTO},
                     marker={"size": 5, "color": estilo.DVOR}, hoverinfo="name"),
    ]


def plano(altitud, nombre, color):
    """Plano horizontal transparente a una altitud, encima del final de la 24L (alrededor de su DER)."""
    x_der, y_der, ux, uy = umbral.EJES["LEBL-24L"]
    x = [x_der - LADO_VENTANA_NM, x_der + LADO_VENTANA_NM, x_der + LADO_VENTANA_NM, x_der - LADO_VENTANA_NM]
    y = [y_der - LADO_VENTANA_NM, y_der - LADO_VENTANA_NM, y_der + LADO_VENTANA_NM, y_der + LADO_VENTANA_NM]
    return go.Mesh3d(x=x, y=y, z=[altitud] * 4, i=[0, 0], j=[1, 2], k=[2, 3], color=color, opacity=0.18,
                     name=nombre, hoverinfo="name", showlegend=True)


def puntos_giro(viraje_tabla):
    """Puntos de inicio del viraje (24L), del color de su ventana."""
    trazas = []
    for valor, texto, color in CLASES["viraje"]:
        del_grupo = viraje_tabla[viraje_tabla["TURN_WINDOW"] == valor].dropna(subset=["TURN_ALT_FT"])
        if len(del_grupo) == 0:
            continue
        trazas.append(go.Scatter3d(
            x=del_grupo["TURN_X_NM"], y=del_grupo["TURN_Y_NM"], z=del_grupo["TURN_ALT_FT"], mode="markers",
            name="Start of turn: " + texto, text=del_grupo["CALLSIGN"], legendgroup=valor, showlegend=False,
            marker={"size": 3.5, "color": color, "line": {"width": 0}},
            hovertemplate="<b>%{text}</b><br>start of the turn at %{z:.0f} ft<extra></extra>",
        ))
    return trazas


def vuelo_resaltado(trayectorias, clave):
    """Trayectoria del vuelo elegido, gruesa y en blanco, encima de todo."""
    detecciones = trayectorias[trayectorias["CLAVE"] == clave].sort_values("TIME_S")
    if len(detecciones) == 0:
        return []
    callsign = str(detecciones.iloc[0]["CALLSIGN"])
    return [go.Scatter3d(
        x=detecciones["X_NM"], y=detecciones["Y_NM"], z=detecciones["ALT_CORRECTED_FT"], mode="lines",
        name="Selected: " + callsign, line={"color": estilo.TEXTO, "width": 8},
        hovertemplate="<b>" + callsign + "</b><br>%{z:.0f} ft<extra></extra>",
    )]


def figura_3d(filtrados, modo, clave):
    """Figura 3D completa con el modo de color y el vuelo resaltado elegidos."""
    trayectorias = filtrados["trayectorias"].sort_values(["CLAVE", "TIME_S"])
    clases = clase_de_cada_vuelo(filtrados, modo)
    figura = go.Figure()
    for traza in trazas_trayectorias(trayectorias, clases, modo):
        figura.add_trace(traza)
    for traza in trazas_suelo():
        figura.add_trace(traza)
    if modo == "viraje":
        figura.add_trace(plano(viraje.ALTITUD_MINIMA_INICIO_VIRAJE_FT, "402 ft (SID window)", estilo.CUMPLE))
        figura.add_trace(plano(viraje.ALTITUD_MAXIMA_INICIO_VIRAJE_FT, "500 ft (SID window)", estilo.INCUMPLE))
        for traza in puntos_giro(filtrados["viraje"]):
            figura.add_trace(traza)
    if clave:
        for traza in vuelo_resaltado(trayectorias, clave):
            figura.add_trace(traza)

    eje = {"backgroundcolor": estilo.FONDO, "gridcolor": estilo.BORDE, "zerolinecolor": estilo.BORDE,
           "color": estilo.TEXTO_SECUNDARIO, "showbackground": True}
    figura.update_layout(
        height=ALTO_3D, margin={"l": 0, "r": 0, "t": 0, "b": 0},
        uirevision="vista3d",            # al cambiar el color o el vuelo, la cámara se queda donde estaba
        legend={"x": 0.01, "y": 0.99, "orientation": "v", "bgcolor": estilo.TARJETA, "bordercolor": estilo.BORDE,
                "borderwidth": 1, "font": {"size": estilo.TAMANO_AYUDA}},
        scene={
            "xaxis": dict(eje, title="East (NM)"),
            "yaxis": dict(eje, title="North (NM)"),
            "zaxis": dict(eje, title="Altitude (ft)", range=[0, 6500]),
            "aspectmode": "manual", "aspectratio": PROPORCIONES, "camera": CAMARA_INICIAL,
        },
    )
    return figura


def contenido(filtrados):
    """Página 3D view con los despegues que cumplen los filtros."""
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()
    opciones_modo = []
    for valor, texto in MODOS:
        opciones_modo.append({"label": texto, "value": valor})
    opciones_vuelo = []
    for clave, callsign, atot, pista in zip(filtrados["despegues"]["CLAVE"], filtrados["despegues"]["CALLSIGN"],
                                           filtrados["despegues"]["ATOT"], filtrados["despegues"]["RUNWAY"]):
        opciones_vuelo.append({"label": callsign + " · " + atot + " · " + pista.replace("LEBL-", "RWY "),
                               "value": clave})

    controles = html.Div([
        html.Span("Colour by", className="selector-etiqueta"),
        dcc.RadioItems(id=ID_COLOR, options=opciones_modo, value=MODO_INICIAL, inline=True,
                       className="selector-periodo"),
        dcc.Dropdown(id=ID_VUELO, options=opciones_vuelo, value=None, placeholder="Highlight a flight...",
                     className="desplegable vista3d-vuelo"),
    ], className="selector-pagina vista3d-controles")

    return comun.pagina([
        comun.tarjeta(
            "Departures in 3D",
            "Every radar detection up to 6000 ft, in the same stereographic plane (NM) used by the analysis. "
            "Drag to rotate, scroll to zoom, double click to reset. Colour by start of the turn to see the "
            "402-500 ft window of the SID chart over the end of RWY 24L and where each turn starts.",
            html.Div([controles,
                      dcc.Graph(id=ID_GRAFICA, figure=figura_3d(filtrados, MODO_INICIAL, None),
                                config=estilo.CONFIG_GRAFICA, className="grafica")]),
            ancho_completo=True),
    ])
