"""
juego.py

Página "Be the controller": un minijuego con las parejas reales del periodo.

En cada ronda se enseña una pareja de despegues consecutivos de separations.csv (solo las que se han medido
en la zona TWR): los dos aviones como fichas de progresión, con su tipo, su categoría de estela, su clase de
motor para la LoA, su SID y el tiempo entre los dos despegues, pero sin la distancia. El jugador contesta:
    1. cuál es la mínima de separación que se aplica en la zona TWR (la mayor de radar 3 NM, estela y LoA);
    2. si la pareja incumplió alguna mínima.
Al pulsar "Check" se descubre la respuesta con su explicación (cada mínima, la distancia medida y los
incumplimientos), y se suma un punto por cada respuesta acertada. Todo sale de los resultados reales: aquí no
se calcula ninguna separación, solo se leen las columnas de separations.csv.

Para que no se gane diciendo siempre "no hubo incumplimiento" (en el día entero cumplen nueve de cada diez),
la mitad de las rondas se sacan de las parejas que incumplen.
"""

import random

import pandas as pd
from dash import dcc
from dash import html

from dashboard import datos
from dashboard.paginas import comun

# Identificadores de los componentes (los usan los callbacks de app.py)
ID_PAREJAS = "juego-parejas"           # lista de parejas del periodo (dcc.Store)
ID_RONDA = "juego-ronda"               # pareja de la ronda actual y si ya se ha contestado (dcc.Store)
ID_MARCADOR = "juego-marcador"         # puntuación; está en el layout general para no perderla al cambiar de página
ID_TABLERO = "juego-tablero"
ID_PREGUNTA = "juego-pregunta"
ID_MINIMA = "juego-minima"
ID_RESULTADO = "juego-resultado"
ID_COMPROBAR = "juego-comprobar"
ID_SIGUIENTE = "juego-siguiente"
ID_REINICIAR = "juego-reiniciar"
ID_SOLUCION = "juego-solucion"
ID_VER_REPETICION = "juego-ver-repeticion"
ID_HORA = "juego-hora"

PROBABILIDAD_INCUMPLE = 0.5            # fracción de rondas que se sacan de las parejas que incumplen
MINIMA_RADAR_NM = 3
OPCIONES_MINIMA_NM = [3, 4, 5, 6, 7, 8, 9]
SI = "yes"
NO = "no"

# Clases de los botones Check y Next pair: el destacado es el que toca pulsar ahora (Check mientras se contesta,
# Next pair cuando la ronda ya está comprobada)
CLASE_BOTON_DESTACADO = "boton boton-principal juego-boton"
CLASE_BOTON_NORMAL = "boton juego-boton"
SEGUNDOS_POR_MINUTO = 60
ANTELACION_REPETICION_S = 45           # "Watch in Live replay" empieza unos segundos antes de la medida

MARCADOR_INICIAL = {"puntos": 0, "rondas": 0, "racha": 0, "mejor_racha": 0}

# Incumplimientos de una pareja: (columna de separations.csv, texto)
INCUMPLIMIENTOS = [
    ("INC_RADAR_TWR", "radar 3 NM in the TWR zone"),
    ("INC_WAKE_TWR_DIST", "wake distance in the TWR zone"),
    ("INC_WAKE_TWR_TIME", "wake time in the TWR zone"),
    ("INC_LOA", "LoA in the TWR zone"),
    ("INC_RADAR_TMA", "radar 3 NM in the TMA zone"),
    ("INC_WAKE_TMA", "wake distance in the TMA zone"),
]

# Mensaje del resultado según los puntos de la ronda (0, 1 o 2)
MENSAJES = {2: "Both answers right.", 1: "One answer right.", 0: "Both answers wrong."}


def numero_o_none(valor):
    """Número de una celda (float), o None si está vacía."""
    if pd.isna(valor):
        return None
    return float(valor)


def ficha_avion(pareja, prefijo):
    """Datos de un avión de la pareja: prefijo "LEADER" (precedente) o "FOLLOWER" (sucesivo)."""
    return {
        "callsign": str(pareja[prefijo + "_CALLSIGN"]),
        "tipo": str(pareja[prefijo + "_TYPE"]),
        "estela": str(pareja[prefijo + "_WAKE"]),
        "motor": str(pareja[prefijo + "_ENGINE"]),
        "sid": str(pareja[prefijo + "_SID"]),
        "pista": str(pareja[prefijo + "_RUNWAY"]).replace("LEBL-", ""),
        "atot": str(pareja[prefijo + "_ATOT"])[:8],
    }


def preparar_parejas(separaciones):
    """
    Lista de parejas del juego (diccionarios pequeños para un dcc.Store): las que tienen distancia en la zona
    TWR, con todo lo necesario para la pregunta y para la explicación.
    """
    parejas = []
    medidas = separaciones[separaciones["TWR_DIST_NM"].notna()]
    for indice, pareja in medidas.iterrows():
        estela = numero_o_none(pareja["WAKE_MIN_DIST_NM"])
        loa = numero_o_none(pareja["LOA_MIN_DIST_NM"])
        # La mínima que manda en la zona TWR es la mayor de las tres (la de estela solo si se aplica)
        minima = MINIMA_RADAR_NM
        if estela is not None and estela > minima:
            minima = estela
        if loa is not None and loa > minima:
            minima = loa
        incumplimientos = []
        for columna, texto in INCUMPLIMIENTOS:
            if str(pareja[columna]) == datos.VERDADERO:
                incumplimientos.append(texto)
        momento = datos.hora_atot_s(pareja["TWR_TIME"])
        parejas.append({
            "precedente": ficha_avion(pareja, "LEADER"),
            "sucesivo": ficha_avion(pareja, "FOLLOWER"),
            "misma_sid": str(pareja["SAME_SID"]) == datos.VERDADERO,
            "segundos": int(pareja["TIME_BETWEEN_DEP_S"]),
            "estela": estela,
            "tiempo_estela": numero_o_none(pareja["WAKE_MIN_TIME_S"]),
            "loa": loa,
            "minima": minima,
            "distancia": float(pareja["TWR_DIST_NM"]),
            "dif_altitud": numero_o_none(pareja["TWR_ALT_DIFF_FT"]),
            "distancia_tma": numero_o_none(pareja["TMA_MIN_DIST_NM"]),
            "incumplimientos": incumplimientos,
            "momento": momento,
        })
    return parejas


def elegir_pareja(parejas, anterior=None):
    """
    Número de la pareja de la siguiente ronda: con probabilidad PROBABILIDAD_INCUMPLE una de las que incumplen
    y si no, una de las que cumplen (si alguno de los dos grupos está vacío, del otro). No repite la anterior.
    """
    incumplen = []
    cumplen = []
    for numero in range(len(parejas)):
        if numero == anterior:
            continue
        if len(parejas[numero]["incumplimientos"]) > 0:
            incumplen.append(numero)
        else:
            cumplen.append(numero)
    grupo = cumplen
    if len(incumplen) > 0 and (len(cumplen) == 0 or random.random() < PROBABILIDAD_INCUMPLE):
        grupo = incumplen
    if len(grupo) == 0:
        return anterior
    return random.choice(grupo)


def texto_tiempo(segundos):
    """Texto "1 min 32 s" de unos segundos."""
    minutos = segundos // SEGUNDOS_POR_MINUTO
    resto = segundos % SEGUNDOS_POR_MINUTO
    if minutos == 0:
        return str(resto) + " s"
    return str(minutos) + " min " + str(resto) + " s"


def texto_nm(valor):
    """Texto "5 NM" (sin decimales si es entero) de una distancia."""
    if valor == int(valor):
        return str(int(valor)) + " NM"
    return format(valor, ".1f") + " NM"


# Piezas de la página

def tira(avion, papel):
    """Ficha de progresión de un avión (como las de la torre): papel = "Leader" o "Follower"."""
    clase_pista = "tira-24l"
    if avion["pista"] == "06R":
        clase_pista = "tira-06r"
    return html.Div([
        html.Div(className="tira-franja"),
        html.Div([
            html.Div([html.Span(papel, className="tira-papel"), html.Span("RWY " + avion["pista"], className="tira-pista")],
                     className="tira-fila"),
            html.Div(avion["callsign"], className="tira-callsign"),
            html.Div([html.Span(avion["tipo"], className="tira-dato"),
                      html.Span(avion["estela"], className="tira-dato tira-dato-fuerte"),
                      html.Span("Engine class " + avion["motor"], className="tira-dato")], className="tira-fila"),
            html.Div([html.Span("SID " + avion["sid"], className="tira-dato"),
                      html.Span("ATOT " + avion["atot"], className="tira-dato")], className="tira-fila"),
        ], className="tira-cuerpo"),
    ], className="tira " + clase_pista)


def pregunta(pareja):
    """Las dos fichas y las pistas que da el juego (tiempo entre despegues y misma SID); la distancia, oculta."""
    misma = "different"
    if pareja["misma_sid"]:
        misma = "same"
    pistas = html.Div([
        html.Div([html.Span("Time between take-offs", className="juego-pista-etiqueta"),
                  html.Span(texto_tiempo(pareja["segundos"]), className="juego-pista-valor")], className="juego-pista"),
        html.Div([html.Span("SID group", className="juego-pista-etiqueta"),
                  html.Span(misma, className="juego-pista-valor")], className="juego-pista"),
        html.Div([html.Span("Distance", className="juego-pista-etiqueta"),
                  html.Span("? NM", className="juego-pista-valor juego-oculto")], className="juego-pista"),
    ], className="juego-pistas")
    return html.Div([
        html.Div([tira(pareja["precedente"], "Leader"), html.Div("→", className="juego-flecha"),
                  tira(pareja["sucesivo"], "Follower")], className="juego-tiras"),
        pistas,
    ], className="juego-escena")


def caja_tablero(valor, etiqueta):
    """Una casilla del marcador: la cifra y lo que es."""
    return html.Div([html.Div(str(valor), className="tablero-valor"),
                     html.Div(etiqueta, className="tablero-etiqueta")], className="tablero-caja")


def tablero(marcador):
    """Marcador: puntos, rondas, acierto y racha."""
    posibles = 2 * marcador["rondas"]
    acierto = "-"
    if posibles > 0:
        acierto = format(100 * marcador["puntos"] / posibles, ".0f") + " %"
    return html.Div([
        caja_tablero(marcador["puntos"], "points"),
        caja_tablero(marcador["rondas"], "rounds"),
        caja_tablero(acierto, "accuracy"),
        caja_tablero(marcador["racha"], "streak"),
        caja_tablero(marcador["mejor_racha"], "best streak"),
    ], className="tablero")


def explicacion(pareja):
    """Líneas de la explicación: cada mínima, cuál manda, la medida y el resultado oficial."""
    precedente = pareja["precedente"]
    sucesivo = pareja["sucesivo"]
    categorias = precedente["estela"] + " → " + sucesivo["estela"]
    lineas = [html.Li(["Radar: ", html.B("3 NM"), " always applies."])]
    if pareja["estela"] is None:
        lineas.append(html.Li(["Wake: ", html.B("no minimum"), " for " + categorias
                               + " (only behind a Heavy or Super Heavy, or Medium → Light)."]))
    else:
        tiempo = ""
        if pareja["tiempo_estela"] is not None:
            tiempo = " and " + texto_tiempo(int(pareja["tiempo_estela"]))
        lineas.append(html.Li(["Wake: ", html.B(texto_nm(pareja["estela"]) + tiempo), " for " + categorias + "."]))
    misma = "different SID"
    if pareja["misma_sid"]:
        misma = "same SID"
    lineas.append(html.Li(["LoA: ", html.B(texto_nm(pareja["loa"])), " for engine class " + precedente["motor"]
                           + " → " + sucesivo["motor"] + ", " + misma + "."]))
    lineas.append(html.Li(["The TWR zone minimum is the largest of them: ", html.B(texto_nm(pareja["minima"])),
                           "."]))
    medida = ("Distance at the first detection of the follower 0.5 NM past its DER: "
              + format(pareja["distancia"], ".2f") + " NM")
    if pareja["dif_altitud"] is not None:
        medida = medida + ", " + format(pareja["dif_altitud"], ".0f") + " ft apart"
    lineas.append(html.Li(medida + "."))
    if pareja["distancia_tma"] is not None:
        lineas.append(html.Li("Closest distance later, in the TMA zone: "
                              + format(pareja["distancia_tma"], ".2f") + " NM."))
    return html.Ul(lineas, className="juego-explicacion")


def marca_acierto(acierto, texto):
    """Línea de una respuesta: con una marca verde si se ha acertado y roja si no."""
    clase = "juego-marca juego-marca-mal"
    simbolo = "✕ "
    if acierto:
        clase = "juego-marca juego-marca-bien"
        simbolo = "✓ "
    return html.Div(simbolo + texto, className=clase)


def solucion(pareja, minima, veredicto, puntos):
    """Panel que se descubre al comprobar: los aciertos, la respuesta correcta y su explicación."""
    incumple = len(pareja["incumplimientos"]) > 0
    acierta_minima = minima == pareja["minima"]
    acierta_veredicto = (veredicto == SI) == incumple
    texto_veredicto = "no infringement."
    clase_veredicto = "juego-veredicto-bien"
    if incumple:
        texto_veredicto = "infringement of " + ", ".join(pareja["incumplimientos"]) + "."
        clase_veredicto = "juego-veredicto-mal"

    return html.Div([
        html.Div([
            html.Div("+" + str(puntos), className="juego-puntos"),
            html.Div(MENSAJES[puntos], className="juego-mensaje"),
        ], className="juego-resultado-cabecera"),
        html.Div([
            marca_acierto(acierta_minima, "Minimum: " + texto_nm(pareja["minima"])),
            marca_acierto(acierta_veredicto, "Verdict: " + texto_veredicto),
        ], className="juego-marcas"),
        html.Div([html.Span("Distance", className="juego-pista-etiqueta"),
                  html.Span(format(pareja["distancia"], ".2f") + " NM", className="juego-distancia " + clase_veredicto)],
                 className="juego-revelado"),
        explicacion(pareja),
        html.Div([
            html.Button("▶  Watch this pair in Live replay", id=ID_VER_REPETICION, n_clicks=0,
                        className="boton boton-repeticion"),
            dcc.Store(id=ID_HORA, data=max(0, pareja["momento"] - ANTELACION_REPETICION_S)),
        ], className="fila-boton"),
    ], className="juego-solucion-panel")


def espera(texto="Answer both questions and press Check."):
    """Contenido del panel de la solución antes de comprobar (o un recordatorio si falta una respuesta)."""
    return html.Div(texto, className="juego-espera")


def puntuar(pareja, minima, veredicto):
    """Puntos de una ronda: uno por acertar la mínima y otro por acertar si hubo incumplimiento."""
    puntos = 0
    if minima == pareja["minima"]:
        puntos = puntos + 1
    incumple = len(pareja["incumplimientos"]) > 0
    if (veredicto == SI) == incumple:
        puntos = puntos + 1
    return puntos


def sumar(marcador, puntos):
    """Marcador nuevo después de una ronda (la racha sigue solo si se aciertan las dos preguntas)."""
    nuevo = dict(marcador)
    nuevo["rondas"] = marcador["rondas"] + 1
    nuevo["puntos"] = marcador["puntos"] + puntos
    if puntos == 2:
        nuevo["racha"] = marcador["racha"] + 1
    else:
        nuevo["racha"] = 0
    if nuevo["racha"] > marcador["mejor_racha"]:
        nuevo["mejor_racha"] = nuevo["racha"]
    return nuevo


def opciones_minima(bloqueadas=False):
    """Opciones de la primera pregunta (botones de 3 a 9 NM). Con bloqueadas=True no se pueden cambiar."""
    opciones = []
    for valor in OPCIONES_MINIMA_NM:
        opciones.append({"label": str(valor) + " NM", "value": valor, "disabled": bloqueadas})
    return opciones


def opciones_resultado(bloqueadas=False):
    """Opciones de la segunda pregunta (Yes / No). Con bloqueadas=True no se pueden cambiar."""
    return [{"label": "Yes, infringement", "value": SI, "disabled": bloqueadas},
            {"label": "No, well separated", "value": NO, "disabled": bloqueadas}]


def estado_controles(contestada):
    """
    Cómo quedan las preguntas y los botones según la ronda esté comprobada o no. Al pulsar Check la ronda se
    cierra: las dos preguntas y el propio Check se desactivan (así no se puede cambiar la respuesta después de
    ver la solución) y Next pair pasa a ser el botón destacado. Next pair lo vuelve a abrir todo.
    Devuelve: opciones de la mínima, opciones del resultado, Check desactivado, clase de Check y clase de Next pair.
    """
    if contestada:
        return opciones_minima(True), opciones_resultado(True), True, CLASE_BOTON_NORMAL, CLASE_BOTON_DESTACADO
    return opciones_minima(False), opciones_resultado(False), False, CLASE_BOTON_DESTACADO, CLASE_BOTON_NORMAL


def contenido(filtrados, marcador):
    """Página del minijuego con las parejas del periodo filtrado y la puntuación acumulada."""
    if len(filtrados["despegues"]) == 0:
        return comun.sin_despegues()
    parejas = preparar_parejas(filtrados["separaciones"])
    if len(parejas) == 0:
        return comun.pagina([comun.aviso("No pair measured in the TWR zone matches the filters. Press Reset "
                                         "filters in the left panel.", "aviso-atencion")])
    if marcador is None:
        marcador = MARCADOR_INICIAL
    numero = elegir_pareja(parejas)
    incumplen = 0
    for pareja in parejas:
        if len(pareja["incumplimientos"]) > 0:
            incumplen = incumplen + 1

    cabecera = html.Div([
        html.Div([
            html.Span("Mini-game", className="eyebrow"),
            html.H2("Be the controller", className="juego-titulo"),
            html.P("How to play: pick the minimum that applies to the pair in the TWR zone, say whether any "
                   "minimum was infringed and press Check. One point per right answer.",
                   className="pagina-intro"),
            html.P(str(len(parejas)) + " real pairs of this period, "
                   + comun.cuenta_y_porcentaje(incumplen, len(parejas)) + " with an infringement. "
                   "Half of the rounds are infringing pairs.", className="tarjeta-subtitulo"),
        ]),
        html.Div(tablero(marcador), id=ID_TABLERO),
    ], className="tarjeta juego-cabecera")

    preguntas = html.Div([
        html.Div([
            html.Div(["1. Which minimum applies in the ", comun.termino("TWR zone", "TWR"), "?"],
                     className="juego-enunciado"),
            dcc.RadioItems(id=ID_MINIMA, options=opciones_minima(), value=None, inline=True,
                           className="selector-periodo juego-opciones"),
        ], className="juego-pregunta"),
        html.Div([
            html.Div("2. Was any minimum infringed?", className="juego-enunciado"),
            dcc.RadioItems(id=ID_RESULTADO, options=opciones_resultado(), value=None, inline=True,
                           className="selector-periodo juego-opciones"),
        ], className="juego-pregunta"),
        html.Div([
            html.Button("Check", id=ID_COMPROBAR, n_clicks=0, className=CLASE_BOTON_DESTACADO),
            html.Button("Next pair ▶", id=ID_SIGUIENTE, n_clicks=0, className=CLASE_BOTON_NORMAL),
            html.Button("Reset score", id=ID_REINICIAR, n_clicks=0, className="boton juego-boton juego-boton-suave"),
        ], className="juego-botones"),
    ], className="juego-preguntas")

    return comun.pagina([
        dcc.Store(id=ID_PAREJAS, data=parejas),
        dcc.Store(id=ID_RONDA, data={"numero": numero, "contestada": False}),
        cabecera,
        html.Div([
            html.Div([html.Div(pregunta(parejas[numero]), id=ID_PREGUNTA), preguntas], className="tarjeta juego-mesa"),
            html.Div(espera(), id=ID_SOLUCION,
                     className="tarjeta juego-solucion"),
        ], className="juego-rejilla"),
    ])
