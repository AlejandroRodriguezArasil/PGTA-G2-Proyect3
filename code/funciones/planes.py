"""
planes.py

Preparación de los planes de vuelo de los despegues:
    1. solo se quedan los despegues por la 24L y la 06R (el enunciado dice que las demás
       pistas, 24R, 06L y otras, no se tienen en cuenta);
    2. la estela se pasa al inglés (Light, Medium, Heavy, Super Heavy), como sale en los resultados;
    3. si el plan no trae la SID (ProcDesp = "-"), se deduce de la ruta (RutaSACTA):
       a) "route name": el último punto de la ruta que es un nombre de SID, completado con su número y su
          letra: en la 06R, los de la carta SID de la 06R del enunciado (DIPES -> DIPES1R); en la 24L, los más
          habituales de esa SID en los demás planes de la pista (DIPES -> DIPES1C);
       b) "BL waypoint": si la ruta no tiene ningún nombre de SID, con los puntos BLxxx de la salida. Con los
          planes del día que sí traen la SID se aprende por qué SID pasa cada BLxxx en cada pista, y se toma
          el último BLxxx de la ruta que es de una sola SID (con los planes que traen SID acierta 128 de 128);
       c) "most frequent": si ningún BLxxx de la ruta es de una sola SID, la más frecuente en los planes del
          día por esa pista de las SID del último BLxxx conocido;
    4. clase de motor del avión, según la tabla de clasificación de aeronaves;
    5. grupo de "misma SID" según la tabla de la pista (para la separación por LoA).

Columnas que se añaden:
    SID               la SID del plan o la deducida ("-" si no se ha podido deducir); la deducida de un nombre
                      lleva el número y la letra (paso 3a) o, si no se encuentran, solo el nombre
    SID_DEDUCIDA      True si se ha deducido de la ruta, False si venía en el plan
    METODO_SID        de dónde sale la SID: "plan", "route name", "BL waypoint", "most frequent" o "none"
    MOTOR             HP, NR, NR+, NR-, LP o R (Reactor)
    GRUPO_MISMA_SID   G1, G2 o G3 según la tabla de su pista; vacío si no está en ninguna
"""

PISTA_24L = "LEBL-24L"
PISTA_06R = "LEBL-06R"
PISTAS_ANALIZADAS = (PISTA_24L, PISTA_06R)

# Valor de ProcDesp cuando el plan no trae la SID
SID_VACIA = "-"

# Nombres de SID que se buscan en la ruta cuando el plan no trae la SID. Son los nombres que
# aparecen en las tablas de "misma SID" de las dos pistas.
NOMBRES_SID = (
    "OLOXO", "NATPI", "MOPAS", "GRAUS", "LOBAR", "MAMUK", "REBUL", "VIBOK",
    "DUQQI", "DUNES", "LARPA", "LOTOS", "SENIA", "DALIN", "AGENA", "DIPES",
)

# Lista de la carta SID RWY 06R del enunciado (viene en su cabecera): son las SID oficiales de la 06R.
# Se usan primero para poner el número y la letra a las SID deducidas de la 06R, porque en los planes
# del día casi ninguna salida de la 06R trae la SID. De la 24L no hay lista: la carta del enunciado es la
# versión antigua (las SID terminan en "Q") y no coincide con los planes, así que en la 24L se usa el
# número y la letra más habituales en los planes del día.
SIDS_CARTA_06R = (
    "CLE1R", "DUQQI1R", "GRAUS3R", "LOBAR4R", "MAMUK1R", "MOPAS3R", "NATPI2R", "OLOXO1R", "REBUL1R",
    "VIBOK1R", "AGENA4R", "DALIN4R", "DIPES1R", "DUNES4R", "LARPA4R", "LOTOS3R", "SENIA5R",
)
LETRAS_NUMERO_Y_LETRA = 2       # "DIPES1R" = nombre "DIPES" + número y letra "1R"

# En la ruta, algunos puntos llevan delante un número y el nombre va entre paréntesis
# ("012(DIPES)"), y otros llevan detrás velocidad y nivel separados por "/"
# ("4104N00122E/N0433F330").
PARENTESIS_ABRE = "("
PARENTESIS_CIERRA = ")"
SEPARADOR_VELOCIDAD_NIVEL = "/"

# Puntos de la salida de LEBL que salen en las rutas: "BL" y un número (BL800, BL804...)
PREFIJO_PUNTO_BL = "BL"

# Valores de METODO_SID (columna SID_METHOD de los resultados)
METODO_PLAN = "plan"
METODO_NOMBRE_RUTA = "route name"
METODO_PUNTO_BL = "BL waypoint"
METODO_MAS_FRECUENTE = "most frequent"
METODO_NINGUNO = "none"
METODOS_SID = (METODO_PLAN, METODO_NOMBRE_RUTA, METODO_PUNTO_BL, METODO_MAS_FRECUENTE, METODO_NINGUNO)

# Estela ICAO: en el Excel viene en castellano y en los resultados se escribe en inglés
ESTELA_EN_INGLES = {
    "Ligera": "Light",
    "Media": "Medium",
    "Pesada": "Heavy",
    "Super Pesada": "Super Heavy",
}

# Clase de motor para los tipos que no están en la tabla (lo dice el enunciado)
MOTOR_POR_DEFECTO = "R"

# Grupo de misma SID: las 5 primeras letras de la SID y un sufijo según la pista,
# como están escritas en las tablas ("OLOXO-C" en la 24L, "OLOXO-R" en la 06R)
LETRAS_NOMBRE_SID = 5
SUFIJO_GRUPO = {PISTA_24L: "-C", PISTA_06R: "-R"}
PREFIJO_COLUMNA_GRUPO = "Misma_SID_"      # las columnas se llaman Misma_SID_G1, G2 y G3


def filtrar_pistas(planes):
    """Se quedan solo los despegues por las pistas analizadas (24L y 06R)."""
    return planes[planes["PistaDesp"].isin(PISTAS_ANALIZADAS)].copy()


def nombre_punto(elemento_ruta):
    """
    Nombre del punto de un elemento de la ruta:
        "012(DIPES)"             -> "DIPES"
        "4104N00122E/N0433F330"  -> "4104N00122E"
        "BL800"                  -> "BL800"
    """
    nombre = elemento_ruta
    if PARENTESIS_ABRE in nombre:
        inicio = nombre.index(PARENTESIS_ABRE) + 1
        fin = nombre.index(PARENTESIS_CIERRA)
        nombre = nombre[inicio:fin]
    if SEPARADOR_VELOCIDAD_NIVEL in nombre:
        nombre = nombre.split(SEPARADOR_VELOCIDAD_NIVEL)[0]
    return nombre


def deducir_sid(ruta):
    """
    Devuelve el último punto de la ruta que es un nombre de SID (NOMBRES_SID), o SID_VACIA
    si no hay ninguno. Se toma el último porque la SID termina en su punto de nombre.
    """
    sid = SID_VACIA
    for elemento in ruta.split():
        punto = nombre_punto(elemento)
        if punto in NOMBRES_SID:
            sid = punto
    return sid


def contar_sids_de_los_planes(planes):
    """
    Cuenta cuántas veces sale cada SID completa en los planes que sí la traen, por pista y por nombre.
    Devuelve un diccionario (pista, nombre) -> {SID: veces}, por ejemplo
    ("LEBL-24L", "DIPES") -> {"DIPES1C": 29}. El nombre son las 5 primeras letras de la SID.
    """
    cuentas = {}
    for procedimiento, pista in zip(planes["ProcDesp"], planes["PistaDesp"]):
        if procedimiento == SID_VACIA:
            continue
        clave = (pista, procedimiento[:LETRAS_NOMBRE_SID])
        if clave not in cuentas:
            cuentas[clave] = {}
        veces_sid = cuentas[clave]
        if procedimiento in veces_sid:
            veces_sid[procedimiento] = veces_sid[procedimiento] + 1
        else:
            veces_sid[procedimiento] = 1
    return cuentas


def sid_mas_habitual(veces_sid):
    """
    La SID que más veces sale en el diccionario {SID: veces}. Si dos salen las mismas veces, se queda
    la primera por orden alfabético (con los planes del día de prueba no pasa: cada nombre tiene una sola
    variante por pista).
    """
    mejor = None
    for sid in sorted(veces_sid):
        if mejor is None or veces_sid[sid] > veces_sid[mejor]:
            mejor = sid
    return mejor


def sid_de_la_carta_06r(nombre):
    """La SID de la carta de la 06R con ese nombre ("DIPES" -> "DIPES1R"), o None si no está."""
    for sid in SIDS_CARTA_06R:
        if sid[:-LETRAS_NUMERO_Y_LETRA] == nombre:
            return sid
    return None


def completar_nombre_sid(nombre, pista, cuentas):
    """
    Pone el número y la letra a una SID deducida (que solo tiene el nombre):
        - en la 06R, primero la SID de la carta de la 06R del enunciado;
        - si no (24L, o nombre que no está en la carta), la más habitual con ese nombre en los planes
          de la misma pista ('cuentas', de contar_sids_de_los_planes).
    Si no se encuentra en ningún sitio (o es SID_VACIA), se devuelve el nombre tal cual.
    """
    if pista == PISTA_06R:
        sid_carta = sid_de_la_carta_06r(nombre)
        if sid_carta is not None:
            return sid_carta
    clave = (pista, nombre)
    if clave in cuentas:
        return sid_mas_habitual(cuentas[clave])
    return nombre


def puntos_bl(ruta):
    """Lista de los puntos BLxxx de la ruta, en el orden en que salen ("BL800", "BL804"...)."""
    puntos = []
    for elemento in ruta.split():
        punto = nombre_punto(elemento)
        if punto.startswith(PREFIJO_PUNTO_BL) and punto[len(PREFIJO_PUNTO_BL):].isdigit():
            puntos.append(punto)
    return puntos


def aprender_puntos_bl(planes):
    """
    Con los planes que sí traen la SID, por qué SID pasa cada punto BLxxx en cada pista. Devuelve un
    diccionario (pista, punto) -> conjunto de SID, por ejemplo ("LEBL-24L", "BL808") -> {"LOTOS1C"}.
    """
    sids_por_punto = {}
    for procedimiento, ruta, pista in zip(planes["ProcDesp"], planes["RutaSACTA"], planes["PistaDesp"]):
        if procedimiento == SID_VACIA:
            continue
        for punto in puntos_bl(ruta):
            clave = (pista, punto)
            if clave not in sids_por_punto:
                sids_por_punto[clave] = set()
            sids_por_punto[clave].add(procedimiento)
    return sids_por_punto


def contar_sids_por_pista(planes):
    """Cuántas veces sale cada SID completa en los planes que la traen, por pista: (pista, SID) -> veces."""
    veces = {}
    for procedimiento, pista in zip(planes["ProcDesp"], planes["PistaDesp"]):
        if procedimiento == SID_VACIA:
            continue
        clave = (pista, procedimiento)
        if clave in veces:
            veces[clave] = veces[clave] + 1
        else:
            veces[clave] = 1
    return veces


def sid_por_puntos_bl(ruta, pista, sids_por_punto, veces_por_pista):
    """
    SID de una ruta sin nombre de SID, por sus puntos BLxxx (pasos 3b y 3c del principio del módulo).
    Devuelve (SID, método), o (SID_VACIA, METODO_NINGUNO) si ningún punto BLxxx de la ruta es conocido.
    """
    puntos = puntos_bl(ruta)

    # b) el último punto BLxxx de la ruta que es de una sola SID
    sid_unica = None
    for punto in puntos:
        clave = (pista, punto)
        if clave in sids_por_punto and len(sids_por_punto[clave]) == 1:
            sid_unica = list(sids_por_punto[clave])[0]
    if sid_unica is not None:
        return sid_unica, METODO_PUNTO_BL

    # c) el último punto BLxxx conocido es de varias SID: la más frecuente de ellas en los planes de la pista
    for numero in range(len(puntos) - 1, -1, -1):
        clave = (pista, puntos[numero])
        if clave in sids_por_punto:
            veces_sid = {}
            for sid in sids_por_punto[clave]:
                veces_sid[sid] = veces_por_pista[(pista, sid)]
            return sid_mas_habitual(veces_sid), METODO_MAS_FRECUENTE
    return SID_VACIA, METODO_NINGUNO


def completar_sid(planes):
    """
    Añade las columnas SID, SID_DEDUCIDA y METODO_SID. Si el plan trae la SID, se copia tal cual (aunque no
    esté en ninguna tabla, como dice el enunciado); si no, se deduce de un nombre de SID de la ruta (con el
    número y la letra de completar_nombre_sid, para que se escriba igual que las del plan) o, si la ruta no
    tiene ninguno, de sus puntos BLxxx (sid_por_puntos_bl). Devuelve cuántas SID deducidas de un nombre se
    han completado con su número y su letra.
    """
    cuentas = contar_sids_de_los_planes(planes)
    sids_por_punto = aprender_puntos_bl(planes)
    veces_por_pista = contar_sids_por_pista(planes)
    sids = []
    deducidas = []
    metodos = []
    completadas = 0
    for procedimiento, ruta, pista in zip(planes["ProcDesp"], planes["RutaSACTA"], planes["PistaDesp"]):
        if procedimiento != SID_VACIA:
            sids.append(procedimiento)
            deducidas.append(False)
            metodos.append(METODO_PLAN)
            continue
        nombre = deducir_sid(ruta)
        if nombre != SID_VACIA:
            sid = completar_nombre_sid(nombre, pista, cuentas)
            if sid != nombre:
                completadas = completadas + 1
            metodo = METODO_NOMBRE_RUTA
        else:
            sid, metodo = sid_por_puntos_bl(ruta, pista, sids_por_punto, veces_por_pista)
        sids.append(sid)
        deducidas.append(True)
        metodos.append(metodo)
    planes["SID"] = sids
    planes["SID_DEDUCIDA"] = deducidas
    planes["METODO_SID"] = metodos
    return completadas


def resumen_sid(planes, completadas):
    """Líneas del resumen por pantalla: cuántas SID salen de cada método y cuántas quedan sin SID."""
    texto = "SID by method:"
    for metodo in METODOS_SID:
        texto = texto + " " + metodo + " " + str((planes["METODO_SID"] == metodo).sum()) + ","
    lineas = [texto.rstrip(",")]
    lineas.append("SID deduced from a route name completed with their number and letter: " + str(completadas))
    sin_sid = planes[planes["SID"] == SID_VACIA]
    if len(sin_sid) > 0:
        lineas.append("Without SID: " + ", ".join(sin_sid["Indicativo"]))
    return lineas


def traducir_estela(planes):
    """
    Pasa los valores de la columna Estela al inglés (Light, Medium, Heavy, Super Heavy), que es como
    salen en los resultados. Un valor que no está en ESTELA_EN_INGLES se deja como está.
    """
    estelas = []
    for estela in planes["Estela"]:
        if estela in ESTELA_EN_INGLES:
            estelas.append(ESTELA_EN_INGLES[estela])
        else:
            estelas.append(estela)
    planes["Estela"] = estelas


def diccionario_motores(clasificacion):
    """
    Pasa la tabla de clasificación a un diccionario tipo de avión -> clase de motor.
    En la tabla, cada columna es una clase (HP, NR, NR+, NR-, LP) y contiene los tipos de esa clase.
    """
    motores = {}
    for clase in clasificacion.columns:
        for tipo in clasificacion[clase].dropna():
            motores[tipo.strip()] = clase
    return motores


def completar_motor(planes, clasificacion):
    """Añade la columna MOTOR; los tipos que no están en la tabla son MOTOR_POR_DEFECTO (Reactor)."""
    motores = diccionario_motores(clasificacion)
    clases = []
    for tipo in planes["TipoAeronave"]:
        if tipo in motores:
            clases.append(motores[tipo])
        else:
            clases.append(MOTOR_POR_DEFECTO)
    planes["MOTOR"] = clases


def diccionario_grupos(tabla_misma_sid):
    """
    Pasa una tabla de misma SID a un diccionario nombre -> grupo, por ejemplo "OLOXO-C" -> "G1".
    El grupo es el nombre de la columna sin el prefijo "Misma_SID_".
    """
    grupos = {}
    for columna in tabla_misma_sid.columns:
        grupo = columna.replace(PREFIJO_COLUMNA_GRUPO, "")
        for nombre in tabla_misma_sid[columna].dropna():
            grupos[nombre.strip()] = grupo
    return grupos


def completar_grupo_misma_sid(planes, tabla_24l, tabla_06r):
    """
    Añade la columna GRUPO_MISMA_SID: se buscan las 5 primeras letras de la SID con el sufijo de
    la pista ("-C" o "-R") en la tabla de esa pista. Si no está en ninguna columna, queda vacío.
    """
    grupos_por_pista = {PISTA_24L: diccionario_grupos(tabla_24l),
                        PISTA_06R: diccionario_grupos(tabla_06r)}
    grupos = []
    for sid, pista in zip(planes["SID"], planes["PistaDesp"]):
        clave = sid[:LETRAS_NOMBRE_SID] + SUFIJO_GRUPO[pista]
        grupos_pista = grupos_por_pista[pista]
        if clave in grupos_pista:
            grupos.append(grupos_pista[clave])
        else:
            grupos.append(None)
    planes["GRUPO_MISMA_SID"] = grupos


def preparar_planes(planes, clasificacion, tabla_24l, tabla_06r):
    """
    Hace los pasos del principio del módulo y devuelve los planes de la 24L y la 06R
    con las columnas nuevas, ordenados por ATOT, y cuántas SID deducidas se han completado con su sufijo.
    """
    preparados = filtrar_pistas(planes)
    traducir_estela(preparados)
    completadas = completar_sid(preparados)
    completar_motor(preparados, clasificacion)
    completar_grupo_misma_sid(preparados, tabla_24l, tabla_06r)
    preparados = preparados.sort_values("ATOT_S", kind="stable").reset_index(drop=True)
    return preparados, completadas
