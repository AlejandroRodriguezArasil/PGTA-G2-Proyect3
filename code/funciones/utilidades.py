"""
utilidades.py

Cálculos pequeños que usan varios módulos:
    - pasar coordenadas de grados, minutos y segundos a grados decimales
      (el enunciado da los puntos de referencia en ese formato);
    - pasar segundos desde medianoche a texto "hh:mm:ss" o, en los CSV de resultados, "hh:mm:ss.sss";
    - distancia 2D entre dos puntos del plano estereográfico, en NM;
    - interpolación lineal 2D de la posición de un avión en un instante dado;
    - diferencia entre dos ángulos y rumbo verdadero entre dos puntos;
    - saber si un tramo corta una semirrecta (cruce del radial 234) y si un punto está dentro de un
      polígono (filtro geográfico del umbral);
    - textos del resumen por pantalla: estadísticas e histogramas.

Las distancias se calculan en el plano horizontal (x, y), no en 3D: así lo pide el enunciado.
"""

import math

MINUTOS_POR_GRADO = 60.0
SEGUNDOS_POR_GRADO = 3600.0
SEGUNDOS_POR_HORA = 3600
SEGUNDOS_POR_MINUTO = 60
MILISEGUNDOS_POR_SEGUNDO = 1000

# Hemisferios que hacen que el ángulo sea negativo
HEMISFERIOS_NEGATIVOS = ("S", "W")

GRADOS_VUELTA = 360.0
GRADOS_MEDIA_VUELTA = 180.0

# Percentiles que se enseñan en las estadísticas del resumen
PERCENTIL_95 = 0.95
PERCENTIL_99 = 0.99


def gms_a_grados(grados, minutos, segundos, hemisferio):
    """
    Pasa un ángulo en grados, minutos y segundos a grados decimales.
    hemisferio es "N", "S", "E" o "W": con "S" y "W" el resultado es negativo.
    Ejemplo: 41° 06' 56,560" N -> 41.11571...
    """
    resultado = grados + minutos / MINUTOS_POR_GRADO + segundos / SEGUNDOS_POR_GRADO
    if hemisferio in HEMISFERIOS_NEGATIVOS:
        resultado = -resultado
    return resultado


def segundos_a_hora(segundos):
    """Pasa segundos desde medianoche a texto "hh:mm:ss" (sin decimales), por ejemplo 14499 -> "04:01:39"."""
    total = int(segundos)
    horas = total // SEGUNDOS_POR_HORA
    minutos = (total % SEGUNDOS_POR_HORA) // SEGUNDOS_POR_MINUTO
    resto = total % SEGUNDOS_POR_MINUTO
    return format(horas, "02d") + ":" + format(minutos, "02d") + ":" + format(resto, "02d")


def segundos_a_hora_ms(segundos):
    """
    Pasa segundos desde medianoche a texto "hh:mm:ss.sss" (con milisegundos), por ejemplo
    21743.336 -> "06:02:23.336". Es el formato de las horas de los CSV de resultados.
    Se redondea primero a milisegundos para que 59,9996 s no salga como "59.1000".
    """
    milisegundos_totales = round(segundos * MILISEGUNDOS_POR_SEGUNDO)
    total = milisegundos_totales // MILISEGUNDOS_POR_SEGUNDO
    milisegundos = milisegundos_totales % MILISEGUNDOS_POR_SEGUNDO
    return segundos_a_hora(total) + "." + format(milisegundos, "03d")


def distancia_nm(x1, y1, x2, y2):
    """Distancia 2D en NM entre los puntos (x1, y1) y (x2, y2), con x e y en NM."""
    return math.hypot(x2 - x1, y2 - y1)


def interpolar_posicion(instante, instante_antes, x_antes, y_antes,
                        instante_despues, x_despues, y_despues):
    """
    Posición (x, y) de un avión en 'instante', interpolando en línea recta entre su detección de
    antes (instante_antes, x_antes, y_antes) y la de después (instante_despues, x_despues, y_despues).
    Hace falta porque cada avión se detecta en un momento distinto de la vuelta de la antena
    (cada 4 s): para comparar dos aviones hay que tenerlos en el mismo instante.
    Si las dos detecciones son del mismo instante, devuelve la de antes.
    """
    duracion = instante_despues - instante_antes
    if duracion == 0:
        return x_antes, y_antes
    fraccion = (instante - instante_antes) / duracion
    x = x_antes + fraccion * (x_despues - x_antes)
    y = y_antes + fraccion * (y_despues - y_antes)
    return x, y


def diferencia_angulos(angulo, referencia):
    """
    Diferencia angulo - referencia en grados, entre -180 y 180. Así, por ejemplo, de 359° a 1°
    hay 2° de diferencia y no 358°.
    """
    diferencia = (angulo - referencia + GRADOS_MEDIA_VUELTA) % GRADOS_VUELTA - GRADOS_MEDIA_VUELTA
    return diferencia


def rumbo_verdadero(latitud_1, longitud_1, latitud_2, longitud_2):
    """
    Rumbo verdadero (grados, de 0 a 360) del punto 1 al punto 2, con las coordenadas en grados.
    Es la fórmula del rumbo inicial sobre la esfera: a pocas millas, como aquí, la diferencia con el
    elipsoide es mucho menor que una décima de grado.
    """
    fi_1 = math.radians(latitud_1)
    fi_2 = math.radians(latitud_2)
    incremento_longitud = math.radians(longitud_2 - longitud_1)
    componente_este = math.sin(incremento_longitud) * math.cos(fi_2)
    componente_norte = (math.cos(fi_1) * math.sin(fi_2)
                        - math.sin(fi_1) * math.cos(fi_2) * math.cos(incremento_longitud))
    rumbo = math.degrees(math.atan2(componente_este, componente_norte))
    return rumbo % GRADOS_VUELTA


def producto_cruzado(ax, ay, bx, by):
    """Componente z del producto vectorial de (ax, ay) y (bx, by)."""
    return ax * by - ay * bx


def tramo_corta_semirrecta(origen_x, origen_y, paso_x, paso_y, x1, y1, x2, y2):
    """
    True si el tramo (x1, y1)-(x2, y2) corta la semirrecta que sale de (origen_x, origen_y) y pasa por
    (paso_x, paso_y). Se escribe el punto de corte de dos formas (desde el origen de la semirrecta,
    a una distancia s >= 0, y desde el principio del tramo, una fracción t entre 0 y 1) y se
    despejan s y t con productos vectoriales. Si son paralelos, no se cortan.
    """
    direccion_x = paso_x - origen_x
    direccion_y = paso_y - origen_y
    tramo_x = x2 - x1
    tramo_y = y2 - y1
    denominador = producto_cruzado(direccion_x, direccion_y, tramo_x, tramo_y)
    if denominador == 0:
        return False
    desde_origen_x = x1 - origen_x
    desde_origen_y = y1 - origen_y
    s = producto_cruzado(desde_origen_x, desde_origen_y, tramo_x, tramo_y) / denominador
    t = producto_cruzado(desde_origen_x, desde_origen_y, direccion_x, direccion_y) / denominador
    return s >= 0 and 0 <= t <= 1


def punto_en_poligono(x, y, vertices):
    """
    True si el punto (x, y) está dentro del polígono de 'vertices' (lista de (x, y) en orden, sin repetir el
    primero al final). Método del rayo: se cuenta cuántos lados corta una semirrecta horizontal que sale del
    punto hacia la derecha; si son impares, el punto está dentro.
    """
    dentro = False
    numero_vertices = len(vertices)
    for numero in range(numero_vertices):
        x1, y1 = vertices[numero]
        x2, y2 = vertices[(numero + 1) % numero_vertices]
        # El lado cruza la horizontal del punto si un extremo queda por encima y el otro no
        if (y1 > y) != (y2 > y):
            x_corte = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < x_corte:
                dentro = not dentro
    return dentro


def texto_estadisticas(valores, unidad):
    """
    Texto corto con la mediana, el P95, el P99 y la media de una columna de pandas (sin vacíos),
    por ejemplo "median 412.3, P95 520.1, P99 560.0, mean 420.7 ft".
    """
    if len(valores) == 0:
        return "no data"
    return ("median " + format(valores.median(), ".1f")
            + ", P95 " + format(valores.quantile(PERCENTIL_95), ".1f")
            + ", P99 " + format(valores.quantile(PERCENTIL_99), ".1f")
            + ", mean " + format(valores.mean(), ".1f") + " " + unidad)


def lineas_histograma(valores, ancho_tramo, unidad, maximo=None):
    """
    Histograma en texto, una línea por tramo de ancho 'ancho_tramo': "[0, 25) m: 12".
    Si se da 'maximo', los valores iguales o mayores van todos a una última línea (">= 500 m: 3").
    Salen todos los tramos entre el menor y el mayor valor, también los vacíos.
    """
    if len(valores) == 0:
        return ["no data"]

    cuentas = {}
    por_encima = 0
    for valor in valores:
        if maximo is not None and valor >= maximo:
            por_encima = por_encima + 1
            continue
        tramo = math.floor(valor / ancho_tramo)
        if tramo in cuentas:
            cuentas[tramo] = cuentas[tramo] + 1
        else:
            cuentas[tramo] = 1

    lineas = []
    if len(cuentas) > 0:
        for tramo in range(min(cuentas), max(cuentas) + 1):
            inicio = tramo * ancho_tramo
            fin = inicio + ancho_tramo
            cuenta = 0
            if tramo in cuentas:
                cuenta = cuentas[tramo]
            lineas.append("[" + format(inicio, "g") + ", " + format(fin, "g") + ") " + unidad + ": " + str(cuenta))
    if maximo is not None:
        lineas.append(">= " + format(maximo, "g") + " " + unidad + ": " + str(por_encima))
    return lineas
