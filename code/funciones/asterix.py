"""
asterix.py

Decodificación de los ficheros ASTERIX (.ast) del radar con nuestro decodificador del Proyecto 2 (carpeta
decodificador/, copiada sin cambiar su lógica). Hace lo que pide el enunciado antes de los análisis:
    1. Los .ast se recorren en orden cronológico (por nombre: P3_00h_04h.ast, P3_04h_08h.ast...) como un
       solo flujo de datos, con un único estado de QNH para todo el día: así el último QNH (BP) de cada avión
       no se pierde al pasar de un fichero al siguiente.
    2. Solo se decodifican los bloques CAT048; los de otras categorías se saltan (y se cuentan).
    3. Descartes del decodificador del P2: registros sin posición (I048/040) y fuera de la ventana
       geográfica (40,9-41,7° N, 1,5-2,6° E).
    3b. Registros del día siguiente: todas las horas son UTC (I048/140 Time of Day; los planes de vuelo usan
       la misma escala). El último fichero (P3_20h_00h.ast) acaba con registros de las 00:00:01 a las
       00:00:59 UTC del día siguiente. La hora del ASTERIX vuelve a 0 a medianoche, así que un registro cuya
       hora está más de SALTO_DE_DIA_S por debajo de la última hora del día ya leída es del día siguiente:
       se mantiene, pero sumando 24 h a su hora (sale como 24:00:01,xxx) para que siga el orden del día.
    4. Filtros del enunciado (los del P2): sin aeronaves en tierra, solo mensajes con FL y altitud de
       6000 ft o menos.
    5. Se quitan los mensajes repetidos: cada fichero acaba un minuto después de la hora a la que empieza
       el siguiente, y esos mensajes salen en los dos ficheros.
    6. Cada mensaje que queda se escribe en el CSV de su franja de 4 horas (radar_00-04.csv ...
       radar_20-24.csv), con las columnas y el formato del CSV del Proyecto 2. Los del día siguiente van
       a radar_20-24.csv (la última franja).
    7. decoding_summary.csv: por fichero, registros leídos, descartados en cada paso, registros del día
       siguiente pasados a 24:00:xx, repetidos quitados y mensajes que quedan.

Para gastar la mínima memoria RAM se trabaja fichero a fichero y bloque a bloque: cada fila que pasa los
filtros se escribe en su CSV en ese momento, y en memoria solo quedan el fichero que se está leyendo y los
mensajes de los últimos minutos (para encontrar los repetidos con el fichero siguiente).
"""

import collections
import csv
import os
import time

from decodificador import decodificar
from decodificador import exportar_csv
from decodificador import filtros
from decodificador import lector
from decodificador import qnh

EXTENSION_AST = ".ast"
CATEGORIA_048 = 48
CATEGORIA_021 = 21

# Altitud máxima del enunciado (con la altitud corregida si la hay, si no FL x 100; criterio del P2)
ALTITUD_MAXIMA_FT = 6000

# Franjas de los CSV de radar: de 4 en 4 horas, con el nombre radar_HH-HH.csv
SEGUNDOS_POR_HORA = 3600
HORAS_POR_FRANJA = 4
HORAS_DIA = 24
NUMERO_FRANJAS = HORAS_DIA // HORAS_POR_FRANJA
PREFIJO_CSV_RADAR = "radar_"
EXTENSION_CSV = ".csv"

# Ventana para buscar los mensajes repetidos: se guardan los mensajes de los últimos 5 minutos de cada
# fichero y se comparan con los del fichero siguiente. Los ficheros se solapan solo un minuto.
VENTANA_REPETIDOS_S = 5 * 60

# Salto hacia atrás de la hora que indica el cambio de día: los mensajes llegan en orden y solo se
# desordenan unos segundos, así que bajar más de 12 h solo puede ser pasar de las 23:59 a las 00:00.
SALTO_DE_DIA_S = 12 * SEGUNDOS_POR_HORA

# Segundos que se suman a la hora de los registros del día siguiente (00:00:01 pasa a 24:00:01)
SEGUNDOS_POR_DIA = HORAS_DIA * SEGUNDOS_POR_HORA

FICHERO_RESUMEN = "decoding_summary.csv"
SEPARADOR_CSV = ";"
BYTES_POR_MB = 1024 * 1024

# Columnas de decoding_summary.csv (en inglés, como el resto de resultados)
COLUMNAS_RESUMEN = [
    "FILE", "SIZE_MB", "DATA_BLOCKS", "OTHER_CATEGORY_BLOCKS", "CAT048_RECORDS",
    "DISCARDED_NO_POSITION", "DISCARDED_OUTSIDE_AREA", "NEXT_DAY_RECORDS", "DISCARDED_ON_GROUND",
    "DISCARDED_NO_FL", "DISCARDED_ABOVE_6000FT", "DUPLICATES_REMOVED", "MESSAGES_KEPT", "FIRST_TIME", "LAST_TIME",
    "DESYNCHRONISED_BLOCKS", "SECONDS",
]
NOMBRE_FILA_TOTAL = "Total"


def ficheros_ast(carpeta):
    """
    Lista de rutas de los .ast de la carpeta, ordenadas por nombre. Con los nombres de los ficheros del
    enunciado (P3_00h_04h.ast, P3_04h_08h.ast...) ese orden es el cronológico. Lista vacía si no hay.
    """
    rutas = []
    if carpeta is None or not os.path.isdir(carpeta):
        return rutas
    for nombre in sorted(os.listdir(carpeta)):
        if nombre.lower().endswith(EXTENSION_AST):
            rutas.append(os.path.join(carpeta, nombre))
    return rutas


def nombre_csv_franja(numero_franja):
    """Nombre del CSV de radar de una franja: 0 -> "radar_00-04.csv", 1 -> "radar_04-08.csv"..."""
    hora_inicio = numero_franja * HORAS_POR_FRANJA
    hora_fin = hora_inicio + HORAS_POR_FRANJA
    return PREFIJO_CSV_RADAR + format(hora_inicio, "02d") + "-" + format(hora_fin, "02d") + EXTENSION_CSV


def franja_de(segundos):
    """
    Número de franja (0 a 5) de una hora en segundos desde medianoche. Las horas de 24:00:00 en adelante
    (registros del día siguiente) se quedan en la última franja.
    """
    numero = int(segundos // (HORAS_POR_FRANJA * SEGUNDOS_POR_HORA))
    return min(numero, NUMERO_FRANJAS - 1)


def crear_recuento_fichero(ruta):
    """Contadores de un fichero para decoding_summary.csv (los del decodificador van aparte)."""
    return {
        "FILE": os.path.basename(ruta),
        "SIZE_MB": round(os.path.getsize(ruta) / BYTES_POR_MB, 1),
        "DATA_BLOCKS": 0,
        "OTHER_CATEGORY_BLOCKS": 0,
        "CAT048_RECORDS": 0,
        "DISCARDED_NO_POSITION": 0,
        "DISCARDED_OUTSIDE_AREA": 0,
        "NEXT_DAY_RECORDS": 0,
        "DISCARDED_ON_GROUND": 0,
        "DISCARDED_NO_FL": 0,
        "DISCARDED_ABOVE_6000FT": 0,
        "DUPLICATES_REMOVED": 0,
        "MESSAGES_KEPT": 0,
        "FIRST_TIME": None,
        "LAST_TIME": None,
        "DESYNCHRONISED_BLOCKS": 0,
        "SECONDS": 0.0,
    }


def pasar_dia_siguiente_a_24h(filas, ultimo_instante_dia, recuento):
    """
    Todas las horas son UTC. Las filas del día siguiente (su hora está más de SALTO_DE_DIA_S por debajo de
    la última hora del día de prueba leída hasta ahora, ultimo_instante_dia, None al principio) se mantienen,
    pero con SEGUNDOS_POR_DIA sumados a TIME_S y la hora en texto rehecha: 00:00:01,xxx pasa a 24:00:01,xxx.
    Así siguen el orden del día y caen en la última franja. Se cuentan en NEXT_DAY_RECORDS.
    Devuelve (filas, última hora del día actualizada); las del día siguiente no la actualizan.
    """
    resultado = []
    for fila in filas:
        instante = exportar_csv.valor(fila, "TIME_S")
        if ultimo_instante_dia is not None and instante < ultimo_instante_dia - SALTO_DE_DIA_S:
            # Las filas son tuplas: se pasa a lista para cambiar la hora y se vuelve a tupla
            valores = list(fila)
            valores[exportar_csv.INDICE_COLUMNA["TIME_S"]] = instante + SEGUNDOS_POR_DIA
            valores[exportar_csv.INDICE_COLUMNA["TIME"]] = lector.formatear_hora(instante + SEGUNDOS_POR_DIA)
            resultado.append(tuple(valores))
            recuento["NEXT_DAY_RECORDS"] = recuento["NEXT_DAY_RECORDS"] + 1
            continue
        if ultimo_instante_dia is None or instante > ultimo_instante_dia:
            ultimo_instante_dia = instante
        resultado.append(fila)
    return resultado, ultimo_instante_dia


def aplicar_filtros(filas, recuento):
    """
    Filtros del enunciado sobre las filas (tuplas) de un bloque, en el mismo orden que en el Proyecto 2:
    sin aeronaves en tierra, solo con FL y altitud <= 6000 ft. Cuenta cuántas quita cada uno y devuelve las
    que pasan. (El filtro de categoría no hace falta: solo se decodifican bloques CAT048.)
    """
    antes = len(filas)
    filas = filtros.quitar_en_tierra(filas)
    recuento["DISCARDED_ON_GROUND"] = recuento["DISCARDED_ON_GROUND"] + antes - len(filas)

    antes = len(filas)
    filas = filtros.solo_con_fl(filas)
    recuento["DISCARDED_NO_FL"] = recuento["DISCARDED_NO_FL"] + antes - len(filas)

    antes = len(filas)
    filas = filtros.filtrar_altitud_maxima(filas, ALTITUD_MAXIMA_FT)
    recuento["DISCARDED_ABOVE_6000FT"] = recuento["DISCARDED_ABOVE_6000FT"] + antes - len(filas)
    return filas


def apuntar_hora(recuento, segundos):
    """
    Guarda la hora (TIME_S) del primer y del último mensaje que quedan de un fichero, en el orden en que
    llegan (los del día siguiente ya llevan las 24 h sumadas).
    """
    if recuento["FIRST_TIME"] is None:
        recuento["FIRST_TIME"] = segundos
    recuento["LAST_TIME"] = segundos


def decodificar_fichero(ruta, estados_qnh, anteriores, ultimo_instante_dia, escritores, recuento):
    """
    Decodifica un .ast bloque a bloque con el mismo bucle que decodificar.decodificar_fichero del Proyecto 2,
    pero con el estado de QNH que se le pasa (el de todo el día) y solo los bloques CAT048. Las filas del día
    siguiente pasan a 24:00:xx. Cada fila que pasa los filtros y no está repetida ('anteriores': filas del
    final del fichero anterior) se escribe en el CSV de su franja. 'ultimo_instante_dia' es la última hora del día leída en los ficheros
    anteriores (None en el primero). Devuelve (conjunto de filas de los últimos VENTANA_REPETIDOS_S segundos
    de este fichero, para buscar los repetidos en el siguiente; última hora del día leída).
    """
    instante_inicio = time.time()
    datos = lector.leer_fichero(ruta)
    recuentos_decodificador = decodificar.crear_recuentos()

    # Filas de los últimos minutos del fichero, con su hora: (TIME_S, fila)
    recientes = collections.deque()
    ultimo_instante = None

    posicion = 0
    while posicion < len(datos):
        # Si un bloque no se puede leer (fichero cortado o LEN mal), se para aquí con lo leído
        if lector.problema_bloque(datos, posicion) != "":
            break
        categoria, longitud_bloque = lector.leer_cabecera_bloque(datos, posicion)
        recuento["DATA_BLOCKS"] = recuento["DATA_BLOCKS"] + 1

        if categoria != CATEGORIA_048:
            recuento["OTHER_CATEGORY_BLOCKS"] = recuento["OTHER_CATEGORY_BLOCKS"] + 1
            posicion = posicion + longitud_bloque
            continue

        filas_bloque = decodificar.decodificar_bloque(datos, posicion, longitud_bloque, categoria,
                                                      estados_qnh, recuentos_decodificador)
        tuplas = []
        for fila in filas_bloque:
            tuplas.append(exportar_csv.fila_a_tupla(fila))
        tuplas, ultimo_instante_dia = pasar_dia_siguiente_a_24h(tuplas, ultimo_instante_dia, recuento)
        tuplas = aplicar_filtros(tuplas, recuento)

        for fila in tuplas:
            if fila in anteriores:
                recuento["DUPLICATES_REMOVED"] = recuento["DUPLICATES_REMOVED"] + 1
                continue
            instante = exportar_csv.valor(fila, "TIME_S")
            escritores[franja_de(instante)].writerow(exportar_csv.formatear_fila(fila))
            recuento["MESSAGES_KEPT"] = recuento["MESSAGES_KEPT"] + 1
            apuntar_hora(recuento, instante)
            recientes.append((instante, fila))
            if ultimo_instante is None or instante > ultimo_instante:
                ultimo_instante = instante

        # Se olvidan las filas que ya tienen más de VENTANA_REPETIDOS_S respecto a la última hora leída
        while len(recientes) > 0 and recientes[0][0] < ultimo_instante - VENTANA_REPETIDOS_S:
            recientes.popleft()

        posicion = posicion + longitud_bloque

    recuento["CAT048_RECORDS"] = recuentos_decodificador["registros_048"]
    recuento["DISCARDED_NO_POSITION"] = recuentos_decodificador["descartados_048_sin_posicion"]
    recuento["DISCARDED_OUTSIDE_AREA"] = recuentos_decodificador["descartados_048_fuera_de_zona"]
    recuento["DESYNCHRONISED_BLOCKS"] = recuentos_decodificador["bloques_desincronizados"]
    recuento["SECONDS"] = round(time.time() - instante_inicio, 1)

    filas_finales = set()
    for instante, fila in recientes:
        filas_finales.add(fila)
    return filas_finales, ultimo_instante_dia


def fila_total(recuentos):
    """Fila "Total" de decoding_summary.csv: la suma de los contadores de todos los ficheros."""
    total = {}
    for columna in COLUMNAS_RESUMEN:
        total[columna] = None
    total["FILE"] = NOMBRE_FILA_TOTAL
    for columna in COLUMNAS_RESUMEN:
        if columna in ("FILE", "FIRST_TIME", "LAST_TIME"):
            continue
        suma = 0
        for recuento in recuentos:
            suma = suma + recuento[columna]
        total[columna] = suma
    total["SIZE_MB"] = round(total["SIZE_MB"], 1)
    total["SECONDS"] = round(total["SECONDS"], 1)
    return total


def texto_celda(columna, valor):
    """Texto de una celda del resumen: horas como "hh:mm:ss,sss" (como el CSV de radar) y coma decimal."""
    if valor is None:
        return ""
    if columna in ("FIRST_TIME", "LAST_TIME"):
        return lector.formatear_hora(valor)
    if columna == "FILE":
        return valor
    return str(valor).replace(".", ",")


def escribir_resumen(recuentos, carpeta_salida):
    """Escribe decoding_summary.csv: una fila por fichero y la fila del total."""
    filas = list(recuentos)
    filas.append(fila_total(recuentos))
    ruta = os.path.join(carpeta_salida, FICHERO_RESUMEN)
    with open(ruta, "w", newline="", encoding="utf-8") as fichero:
        escritor = csv.writer(fichero, delimiter=SEPARADOR_CSV)
        escritor.writerow(COLUMNAS_RESUMEN)
        for recuento in filas:
            celdas = []
            for columna in COLUMNAS_RESUMEN:
                celdas.append(texto_celda(columna, recuento[columna]))
            escritor.writerow(celdas)
    return ruta


def decodificar_ficheros(rutas, carpeta_salida, informar=None):
    """
    Decodifica los .ast de 'rutas' (ya en orden cronológico) como un flujo continuo y escribe los seis CSV de
    radar y decoding_summary.csv en carpeta_salida. Escribe por pantalla una línea por fichero. Si se pasa
    informar(numero, total, nombre), se le llama antes de cada fichero (la ventana del .exe lo usa para su
    barra de progreso). Devuelve la lista de recuentos (uno por fichero).
    """
    os.makedirs(carpeta_salida, exist_ok=True)

    # Un único estado de QNH para todo el día (el decodificador lo pide por categoría)
    estados_qnh = {CATEGORIA_048: qnh.crear_estado(), CATEGORIA_021: qnh.crear_estado()}

    # Los seis CSV de radar se abren al principio y cada fila se escribe en el de su franja
    ficheros_csv = []
    escritores = []
    for numero_franja in range(NUMERO_FRANJAS):
        ruta_csv = os.path.join(carpeta_salida, nombre_csv_franja(numero_franja))
        fichero = open(ruta_csv, "w", newline="", encoding="utf-8")
        escritor = csv.writer(fichero, delimiter=exportar_csv.SEPARADOR_CSV)
        escritor.writerow(exportar_csv.COLUMNAS)
        ficheros_csv.append(fichero)
        escritores.append(escritor)

    recuentos = []
    anteriores = set()
    ultimo_instante_dia = None
    try:
        for numero in range(len(rutas)):
            ruta = rutas[numero]
            recuento = crear_recuento_fichero(ruta)
            if informar is not None:
                informar(numero, len(rutas), recuento["FILE"])
            print("  [" + str(numero + 1) + "/" + str(len(rutas)) + "] " + recuento["FILE"] + " ("
                  + format(recuento["SIZE_MB"], ".1f") + " MB)...", end=" ", flush=True)
            anteriores, ultimo_instante_dia = decodificar_fichero(ruta, estados_qnh, anteriores,
                                                                  ultimo_instante_dia, escritores, recuento)
            print(format(recuento["CAT048_RECORDS"], ",") + " CAT048 records, "
                  + format(recuento["MESSAGES_KEPT"], ",") + " messages kept, "
                  + str(recuento["DUPLICATES_REMOVED"]) + " repeated removed ("
                  + format(recuento["SECONDS"], ".1f") + " s)")
            recuentos.append(recuento)
    finally:
        for fichero in ficheros_csv:
            fichero.close()

    escribir_resumen(recuentos, carpeta_salida)
    return recuentos
