"""
main.py

Punto de entrada del proyecto. Pasos:
    0. decodificar_asterix  solo si se le da la carpeta de los .ast (python main.py "<carpeta>"): decodifica
                            los ficheros ASTERIX con nuestro decodificador (funciones/asterix.py) y escribe los
                            CSV de radar en datos/radar/ y decoding_summary.csv. Sin carpeta, se usan los CSV
                            de radar que ya hay en datos/radar/ (decodificados antes con este mismo paso).
    1. cargar_datos         radar (CSV de la carpeta de radar) y planes de vuelo (Excel de datos/planes/)
    2. calcular_periodo     para cada periodo: planes del periodo, sus detecciones radar con (x, y),
                            altitud estimada de los despegues sin corrección QNH y los análisis
                            (umbral, NADP, viraje y separaciones), con sus CSV en resultados/<periodo>/
                            y un resumen por pantalla

Los periodos se eligen por la hora ATOT del plan de vuelo. La lógica está en funciones/;
aquí solo se conectan los pasos. Las funciones están separadas para que también las pueda
llamar lanzador.py (el programa del .exe). Los mensajes por pantalla están en inglés.
"""

import os
import shutil
import sys
import time

import pandas as pd

from funciones import altitud
from funciones import asterix
from funciones import carga
from funciones import nadp
from funciones import planes as modulo_planes
from funciones import radar as modulo_radar
from funciones import separaciones
from funciones import umbral
from funciones import utilidades
from funciones import viraje

# Los datos de entrada están en datos/, al lado de este fichero. En el .exe también: PyInstaller los
# mete dentro y, al abrirlo, los descomprime junto al código en una carpeta temporal.
CARPETA_CODIGO = os.path.dirname(os.path.abspath(__file__))
CARPETA_RADAR = os.path.join(CARPETA_CODIGO, "datos", "radar")
CARPETA_PLANES = os.path.join(CARPETA_CODIGO, "datos", "planes")

# Carpeta de resultados: code/resultados al ejecutar el código. Con el .exe (sys.frozen lo pone
# PyInstaller) es una carpeta "results" al lado del .exe, porque la carpeta temporal se borra al cerrarlo.
if getattr(sys, "frozen", False):
    CARPETA_RESULTADOS = os.path.join(os.path.dirname(sys.executable), "results")
else:
    CARPETA_RESULTADOS = os.path.join(CARPETA_CODIGO, "resultados")

# Carpeta donde se escriben los CSV de radar al decodificar los .ast: datos/radar al ejecutar el código y,
# con el .exe, "radar_data" dentro de la carpeta de resultados (la carpeta de datos del .exe es temporal).
if getattr(sys, "frozen", False):
    CARPETA_RADAR_DECODIFICADO = os.path.join(CARPETA_RESULTADOS, "radar_data")
else:
    CARPETA_RADAR_DECODIFICADO = CARPETA_RADAR

FICHERO_TRAYECTORIAS = "departure_trajectories.csv"
FICHERO_SIN_RADAR = "departures_without_radar.csv"

# Formato de los CSV de resultados: el mismo que los CSV del Proyecto 2
SEPARADOR_CSV = ";"
SEPARADOR_DECIMAL = ","

# Periodos que se calculan (por ATOT): nombre (es también el de su carpeta), inicio y fin en
# segundos desde medianoche. El inicio entra en el periodo y el fin no.
# Son el día entero (el periodo principal) y las seis franjas de 4 horas de los ficheros radar. La entrega
# pide los resultados del día entero y de 04-08; las otras franjas se calculan para verlas en el dashboard.
# El día entero va el último para que su resumen sea el que queda a la vista al final de la consola.
SEGUNDOS_POR_HORA = 3600
HORAS_POR_FRANJA = 4
HORAS_DIA = 24
PERIODO_DIA_ENTERO = ("full_day", 0, HORAS_DIA * SEGUNDOS_POR_HORA)
PERIODOS = []
for hora_inicio in range(0, HORAS_DIA, HORAS_POR_FRANJA):
    hora_fin = hora_inicio + HORAS_POR_FRANJA
    nombre_franja = format(hora_inicio, "02d") + "-" + format(hora_fin, "02d")       # "00-04", "04-08"...
    PERIODOS.append((nombre_franja, hora_inicio * SEGUNDOS_POR_HORA, hora_fin * SEGUNDOS_POR_HORA))
PERIODOS.append(PERIODO_DIA_ENTERO)


def decodificar_asterix(carpeta_ast, carpeta_salida, informar=None):
    """
    Paso 0: decodifica los .ast de carpeta_ast (funciones/asterix.py) y escribe los CSV de radar y
    decoding_summary.csv en carpeta_salida. 'informar' se pasa a asterix.decodificar_ficheros (progreso de
    la ventana del .exe). Devuelve True si había algún .ast y se ha decodificado.
    """
    rutas = asterix.ficheros_ast(carpeta_ast)
    if len(rutas) == 0:
        print("There are no .ast files in " + str(carpeta_ast))
        return False
    print("Decoding " + str(len(rutas)) + " ASTERIX files (CAT048, one continuous stream) from " + carpeta_ast)
    instante_inicio = time.time()
    recuentos = asterix.decodificar_ficheros(rutas, carpeta_salida, informar)
    total = asterix.fila_total(recuentos)
    print("Decoding finished in " + format(time.time() - instante_inicio, ".0f") + " s: "
          + format(total["MESSAGES_KEPT"], ",") + " messages after the filters -> " + carpeta_salida)
    print("")
    return True


def copiar_resumen_decodificacion(carpeta_radar):
    """
    Copia decoding_summary.csv de la carpeta de radar a la de resultados, donde lo lee el dashboard. Si la
    carpeta de radar no lo tiene, no se copia nada.
    """
    origen = os.path.join(carpeta_radar, asterix.FICHERO_RESUMEN)
    if not os.path.exists(origen):
        return
    os.makedirs(CARPETA_RESULTADOS, exist_ok=True)
    shutil.copyfile(origen, os.path.join(CARPETA_RESULTADOS, asterix.FICHERO_RESUMEN))


def cargar_datos(carpeta_radar=CARPETA_RADAR):
    """
    Lee el radar (los CSV de carpeta_radar) y los planes y los deja preparados para calcular cualquier
    periodo. Devuelve (radar, planes); radar es None si no hay ningún CSV de radar.
    """
    radar = carga.leer_radar(carpeta_radar)
    planes_dia = carga.leer_planes(CARPETA_PLANES)
    clasificacion = carga.leer_clasificacion(CARPETA_PLANES)
    tabla_24l, tabla_06r = carga.leer_tablas_misma_sid(CARPETA_PLANES)

    planes, completadas = modulo_planes.preparar_planes(planes_dia, clasificacion, tabla_24l, tabla_06r)
    print("Flight plans of the day: " + str(len(planes_dia)) + "; on 24L and 06R: " + str(len(planes)))
    for linea in modulo_planes.resumen_sid(planes, completadas):
        print("  " + linea)

    if radar is None:
        print("There is no radar CSV file in " + carpeta_radar)
        return None, planes
    copiar_resumen_decodificacion(carpeta_radar)

    por_ta, por_modo_3a = modulo_radar.completar_callsign(radar)
    print("Radar detections: " + str(len(radar)) + " (from " + utilidades.segundos_a_hora(radar["TIME_S"].min())
          + " to " + utilidades.segundos_a_hora(radar["TIME_S"].max()) + "); callsign filled in from the TA in "
          + str(por_ta) + " and from the Mode 3/A (no TA) in " + str(por_modo_3a))
    return radar, planes


def planes_del_periodo(planes, inicio_s, fin_s):
    """Planes con el ATOT dentro del periodo [inicio_s, fin_s)."""
    mascara = (planes["ATOT_S"] >= inicio_s) & (planes["ATOT_S"] < fin_s)
    return planes[mascara]


def ruta_resultado(nombre_periodo, nombre_fichero):
    """Ruta de un fichero de resultados del periodo (crea la carpeta si no existe)."""
    carpeta = os.path.join(CARPETA_RESULTADOS, nombre_periodo)
    os.makedirs(carpeta, exist_ok=True)
    return os.path.join(carpeta, nombre_fichero)


def guardar_csv(tabla, nombre_periodo, nombre_fichero):
    """Escribe una tabla de resultados en resultados/<periodo>/ con el formato del CSV del Proyecto 2."""
    tabla.to_csv(ruta_resultado(nombre_periodo, nombre_fichero), sep=SEPARADOR_CSV,
                 decimal=SEPARADOR_DECIMAL, index=False, encoding="utf-8")


def imprimir_resumen(planes_periodo, planes_sin_detecciones, inicio_radar_s, fin_radar_s):
    """
    Por pista: planes del periodo, cuántos tienen detecciones y la lista de los que no.
    Los planes sin detecciones cuyo ATOT cae fuera de las horas que cubren los datos radar no se
    listan uno a uno (no se pueden encontrar): solo se cuentan.
    """
    for pista in modulo_planes.PISTAS_ANALIZADAS:
        de_la_pista = planes_periodo[planes_periodo["PistaDesp"] == pista]
        sin_detecciones = []
        sin_datos_radar = 0
        for indice in planes_sin_detecciones:
            if planes_periodo.at[indice, "PistaDesp"] != pista:
                continue
            atot = planes_periodo.at[indice, "ATOT_S"]
            if atot < inicio_radar_s or atot > fin_radar_s:
                sin_datos_radar = sin_datos_radar + 1
            else:
                sin_detecciones.append(indice)

        con_detecciones = len(de_la_pista) - len(sin_detecciones) - sin_datos_radar
        print("  " + pista + ": " + str(len(de_la_pista)) + " plans, " + str(con_detecciones)
              + " with radar detections, " + str(len(sin_detecciones)) + " without detections")
        if sin_datos_radar > 0:
            print("    (another " + str(sin_datos_radar) + " with the ATOT outside the hours with radar data)")

        for indice in sin_detecciones:
            print("    - " + planes_periodo.at[indice, "Indicativo"] + " (ATOT "
                  + planes_periodo.at[indice, "ATOT"] + ")")


def guardar_sin_radar(planes_periodo, planes_sin_detecciones, nombre_periodo):
    """
    Guarda los planes del periodo que no tienen ninguna detección radar (CALLSIGN, ATOT, RUNWAY). El
    dashboard no ve esos despegues (no están en las trayectorias), y con este fichero puede avisar de que
    faltan. Si no falta ninguno, el CSV queda solo con la cabecera.
    """
    tabla = planes_periodo.loc[planes_sin_detecciones, ["Indicativo", "ATOT", "PistaDesp"]]
    tabla = tabla.rename(columns={"Indicativo": "CALLSIGN", "PistaDesp": "RUNWAY"})
    guardar_csv(tabla, nombre_periodo, FICHERO_SIN_RADAR)


def imprimir_lineas(lineas):
    """Escribe por pantalla, con sangría, las líneas de resumen de un análisis."""
    for linea in lineas:
        print("  " + linea)


def calcular_analisis(trayectorias, planes_periodo, nombre_periodo):
    """
    Umbral, NADP y viraje (cada uno de los dos con su tabla de sensibilidad) y separaciones: calcula cada
    análisis, guarda sus CSV (y el KML del viraje) y escribe su resumen.
    """
    tabla_umbral = umbral.calcular_umbral(trayectorias)
    guardar_csv(tabla_umbral, nombre_periodo, umbral.FICHERO_RESULTADO)
    imprimir_lineas(umbral.resumen(tabla_umbral))

    tabla_nadp = nadp.calcular_nadp(trayectorias)
    guardar_csv(tabla_nadp, nombre_periodo, nadp.FICHERO_RESULTADO)
    imprimir_lineas(nadp.resumen(tabla_nadp))
    tabla_sensibilidad_nadp = nadp.tabla_sensibilidad(tabla_nadp)
    guardar_csv(tabla_sensibilidad_nadp, nombre_periodo, nadp.FICHERO_SENSIBILIDAD)
    imprimir_lineas(nadp.resumen_sensibilidad(tabla_sensibilidad_nadp))

    tabla_viraje = viraje.calcular_viraje(trayectorias)
    guardar_csv(tabla_viraje, nombre_periodo, viraje.FICHERO_RESULTADO)
    viraje.escribir_kml(tabla_viraje, ruta_resultado(nombre_periodo, viraje.FICHERO_KML))
    imprimir_lineas(viraje.resumen(tabla_viraje))

    tabla_sensibilidad = viraje.tabla_sensibilidad(trayectorias)
    guardar_csv(tabla_sensibilidad, nombre_periodo, viraje.FICHERO_SENSIBILIDAD)
    imprimir_lineas(viraje.resumen_sensibilidad(tabla_sensibilidad))

    tabla_parejas, tabla_muestras, parejas_sin_datos = separaciones.calcular_separaciones(trayectorias,
                                                                                        planes_periodo)
    guardar_csv(tabla_parejas, nombre_periodo, separaciones.FICHERO_RESULTADO)
    guardar_csv(tabla_muestras, nombre_periodo, separaciones.FICHERO_MUESTRAS)
    imprimir_lineas(separaciones.resumen(tabla_parejas, parejas_sin_datos))


def calcular_periodo(nombre_periodo, inicio_s, fin_s, radar, planes):
    """
    Calcula un periodo: asocia a cada plan del periodo sus detecciones, calcula (x, y) y la altitud
    estimada, guarda el CSV de trayectorias, hace los análisis e imprime el resumen. Si los datos radar
    no cubren todo el periodo, lo avisa y sigue con lo que haya. Devuelve la tabla de trayectorias.
    """
    print("")
    print("Period " + nombre_periodo + " (ATOT from " + utilidades.segundos_a_hora(inicio_s)
          + " to " + utilidades.segundos_a_hora(fin_s) + ")")

    # Planes del periodo y aviso si el radar no cubre todas sus horas de despegue
    planes_periodo = planes_del_periodo(planes, inicio_s, fin_s)
    inicio_radar_s = radar["TIME_S"].min()
    fin_radar_s = radar["TIME_S"].max()

    hay_planes_sin_radar = False
    for atot in planes_periodo["ATOT_S"]:
        if atot < inicio_radar_s or atot > fin_radar_s:
            hay_planes_sin_radar = True
    if hay_planes_sin_radar:
        print("  Warning: radar data missing for this period (there is only from "
              + utilidades.segundos_a_hora(inicio_radar_s) + " to " + utilidades.segundos_a_hora(fin_radar_s)
              + "). It is computed with the available data.")

    # Asociación de cada plan con sus detecciones radar
    trayectorias, planes_sin_detecciones = modulo_radar.asociar_planes(radar, planes_periodo)
    imprimir_resumen(planes_periodo, planes_sin_detecciones, inicio_radar_s, fin_radar_s)
    guardar_sin_radar(planes_periodo, planes_sin_detecciones, nombre_periodo)

    if len(trayectorias) == 0:
        tabla = pd.DataFrame(columns=list(modulo_radar.COLUMNAS_TRAYECTORIAS.values()))
        guardar_csv(tabla, nombre_periodo, FICHERO_TRAYECTORIAS)
        print("  No radar detections associated: the analyses are not computed.")
        return trayectorias

    # Proyección (x, y), altitud estimada de los que no la tienen corregida y CSV de trayectorias
    modulo_radar.calcular_xy(trayectorias)
    despegues_estimados, despegues_sin_qnh, con_ultimo_qnh = altitud.estimar_altitudes(trayectorias, radar)
    guardar_csv(modulo_radar.tabla_trayectorias(trayectorias), nombre_periodo, FICHERO_TRAYECTORIAS)

    print("  Departures with no corrected altitude, estimated with the QNH of the other aircraft: "
          + str(despegues_estimados))
    if len(con_ultimo_qnh) > 0:
        print("    of them, with the last QNH of the previous 60 min (none in the previous 10 min): "
              + ", ".join(con_ultimo_qnh))
    if len(despegues_sin_qnh) > 0:
        print("  No corrected altitude and no QNH in the previous 60 min: " + ", ".join(despegues_sin_qnh))
    print("  Associated detections: " + str(len(trayectorias)) + " -> "
          + os.path.basename(CARPETA_RESULTADOS) + "/" + nombre_periodo + "/" + FICHERO_TRAYECTORIAS)

    # Separaciones, viraje, NADP y umbral
    calcular_analisis(trayectorias, planes_periodo, nombre_periodo)
    return trayectorias


def main():
    """
    Si se le da una carpeta (python main.py "<carpeta de los .ast>"), primero decodifica los .ast en
    datos/radar/. Después carga los datos y calcula todos los periodos de PERIODOS.
    """
    if len(sys.argv) > 1:
        decodificar_asterix(sys.argv[1], CARPETA_RADAR)
    radar, planes = cargar_datos(CARPETA_RADAR)
    if radar is None:
        return
    for nombre_periodo, inicio_s, fin_s in PERIODOS:
        calcular_periodo(nombre_periodo, inicio_s, fin_s, radar, planes)


if __name__ == "__main__":
    main()
