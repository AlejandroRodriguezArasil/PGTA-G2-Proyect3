"""
methodology.py

Página Methodology: explica, en inglés, de dónde salen los datos y cómo se calcula cada parámetro.
Casi todo es texto fijo (no depende del periodo ni de los filtros). Lo único que sale de un fichero es la
tabla "Data decoding": el resumen de la decodificación de los .ast (decoding_summary.csv, una fila por
fichero y la del total), que main.py deja en la carpeta de resultados.
"""

from dash import html

from dashboard.paginas import comun
from funciones import umbral

CABECERAS_ESTELA = ["Leader → follower", "Heavy", "Medium", "Light"]
FILAS_ESTELA = [
    ["Super Heavy", "6 NM (2 min)", "7 NM (3 min)", "8 NM (3 min)"],
    ["Heavy", "4 NM (no time)", "5 NM (2 min)", "6 NM (2 min)"],
    ["Medium", "n/a", "n/a", "5 NM (2 min)"],
]

CABECERAS_LOA = ["Leader → follower", "HP", "R", "LP", "NR+", "NR-", "NR"]
FILAS_LOA = [
    ["HP", "5 / 3", "5 / 3", "5 / 3", "3 / 3", "3 / 3", "3 / 3"],
    ["R", "7 / 5", "5 / 3", "5 / 3", "3 / 3", "3 / 3", "3 / 3"],
    ["LP", "8 / 6", "6 / 4", "5 / 3", "3 / 3", "3 / 3", "3 / 3"],
    ["NR+", "11 / 8", "9 / 6", "9 / 6", "5 / 3", "3 / 3", "3 / 3"],
    ["NR-", "9 / 9", "9 / 9", "9 / 9", "9 / 6", "5 / 3", "3 / 3"],
    ["NR", "9 / 9", "9 / 9", "9 / 9", "9 / 9", "9 / 9", "5 / 3"],
]

# Tabla "Data decoding": (columna de decoding_summary.csv, cabecera). Las horas y los segundos se copian
# como vienen; los recuentos se escriben con separador de miles.
COLUMNAS_DECODIFICACION = [
    ("FILE", "File"),
    ("CAT048_RECORDS", "CAT048 records"),
    ("DISCARDED_NO_POSITION", "No position"),
    ("DISCARDED_OUTSIDE_AREA", "Outside the area"),
    ("NEXT_DAY_RECORDS", "Next day (24:00)"),
    ("DISCARDED_ON_GROUND", "On ground"),
    ("DISCARDED_NO_FL", "No FL"),
    ("DISCARDED_ABOVE_6000FT", "Above 6000 ft"),
    ("DUPLICATES_REMOVED", "Repeated"),
    ("MESSAGES_KEPT", "Kept"),
    ("FIRST_TIME", "First"),
    ("LAST_TIME", "Last"),
    ("SECONDS", "Time (s)"),
]
COLUMNAS_TEXTO_DECODIFICACION = ["FILE", "FIRST_TIME", "LAST_TIME", "SECONDS"]
DECIMALES_COORDENADAS = 7

# Nombres de las esquinas del polígono del THR, en el orden de funciones/umbral.py
NOMBRES_ESQUINAS = ["before the DER, left", "after the DER, left", "after the DER, right", "before the DER, right"]


def lista(elementos):
    """Lista de puntos con los textos dados."""
    puntos = []
    for texto in elementos:
        puntos.append(html.Li(texto))
    return html.Ul(puntos, className="metodo-lista")


def seccion(titulo, hijos):
    """Una sección de la metodología: tarjeta a todo el ancho con su título y su texto."""
    return html.Div([html.H3(titulo, className="tarjeta-titulo")] + hijos,
                    className="tarjeta tarjeta-completa metodo")


def texto_celda(columna, valor):
    """Texto de una celda de la tabla de decodificación: recuentos con separador de miles."""
    if columna in COLUMNAS_TEXTO_DECODIFICACION:
        if columna == "SECONDS":
            return comun.numero(valor, 1)
        return str(valor)
    return format(int(valor), ",")


def tabla_decodificacion(resumen):
    """Tabla del resumen de la decodificación (una fila por fichero .ast y la del total)."""
    if resumen is None:
        return comun.aviso("The decoding summary (decoding_summary.csv) is not in the results folder.")
    cabeceras = []
    for columna, cabecera in COLUMNAS_DECODIFICACION:
        cabeceras.append(cabecera)
    filas = []
    for indice in resumen.index:
        fila = []
        for columna, cabecera in COLUMNAS_DECODIFICACION:
            valor = resumen.at[indice, columna]
            if columna in ("FIRST_TIME", "LAST_TIME") and str(valor) == "nan":
                fila.append("")
            else:
                fila.append(texto_celda(columna, valor))
        filas.append(fila)
    return comun.tabla_html(cabeceras, filas)


def tabla_poligono():
    """Esquinas del polígono del THR de cada pista (latitud y longitud), las de funciones/umbral.py."""
    filas = []
    for pista in umbral.POLIGONO_THR:
        esquinas = umbral.POLIGONO_THR[pista]
        for posicion in range(len(esquinas)):
            latitud, longitud = esquinas[posicion]
            filas.append([pista.replace("LEBL-", "RWY "), NOMBRES_ESQUINAS[posicion],
                          format(latitud, "." + str(DECIMALES_COORDENADAS) + "f"),
                          format(longitud, "." + str(DECIMALES_COORDENADAS) + "f")])
    return comun.tabla_html(["Runway", "Corner", "Latitude (°)", "Longitude (°)"], filas)


def contenido(resumen_decodificacion):
    """Contenido de la página Methodology. 'resumen_decodificacion' es la tabla de decoding_summary.csv."""
    return comun.pagina([
        comun.intro("Data sources and how each parameter is computed. The text does not depend on the period "
                    "or the filters."),
        seccion("1. Data", [
            lista([
                "Radar: ASTERIX CAT048 messages of the Barcelona radar for the whole test day, in six files "
                "of 4 hours (P3_00h_04h.ast to P3_20h_00h.ast), decoded by this program with the modules of the "
                "Project 2 decoder, file by file (little memory) but in time order as one continuous stream, so "
                "that the QNH of each aircraft is kept from one file to the next. Filters required by the "
                "assignment: geographic window (40.9° N to 41.7° N, 1.5° E to 2.6° E), CAT048 only, no aircraft "
                "on ground (I048/230 STAT), only messages with flight level and altitude up to 6000 ft. The "
                "messages repeated where two files overlap (each file ends about 1 minute after its last hour) "
                "are removed. All times are UTC (I048/140 Time of Day; the flight plans use the same scale). "
                "The last file ends with 93 records of the next day (00:00:01 to 00:00:59 UTC): they are kept "
                "with 24 h added to their time (24:00:01 to 24:00:59) and none belongs to a departure of the "
                "list. Result: 140,072 messages, saved in one CSV file per 4-hour slot.",
                "Flight plans: departures of LEBL of the whole test day. Only RWY 24L and 06R are analysed; the "
                "other runways are not taken into account.",
                "Tables of the course: aircraft classification by engine (HP, NR, NR+, NR-, LP; a type that is "
                "not in the table is R, jet) and the two tables of SIDs considered the same SID (24L and 06R).",
                "Periods, chosen by the ATOT of the flight plan: the full day (00:00–24:00) and the six 4-hour "
                "slots of the radar files (00:00–04:00 to 20:00–24:00). A pair whose two departures are in "
                "different slots only counts in the full day. "
                "A departure with no radar detection at all is not shown, and the header of the dashboard "
                "says how many there are (none with the data of the test day).",
            ]),
            html.H4("Data decoding (one row per .ast file)", className="metodo-subtitulo"),
            tabla_decodificacion(resumen_decodificacion),
            html.P("Discarded messages are counted in the order of the filters: without position, outside the "
                   "geographic window, on ground, without flight level and above 6000 ft. Next day: records "
                   "after midnight moved to 24:00:xx (not discarded). Repeated: identical "
                   "messages already decoded in the overlap with the previous file.", className="nota-tabla"),
        ]),
        seccion("2. Preparation of the data", [
            lista([
                "Missing callsign: taken from the next detection with the same Mode S address (TA) or, if there "
                "is none, from the previous one. The same aircraft can fly several flights a day with different "
                "callsigns, and in a departure the next detection belongs to the same flight. Detections without "
                "TA take the callsign of the closest detection in time with the same Mode 3/A code and the same "
                "radar track number (I048/161), if it is not more than 5 minutes away. The code alone is not "
                "enough: it is reused during the day and code 1000 (Mode S conspicuity code) is sent by many "
                "aircraft at the same time. With the data of the test day no detection meets both conditions.",
                "Detections of each flight plan: same callsign and time between ATOT − 2 min and ATOT + 30 min. "
                "The ATOT is the time the flight plan is activated; the first detection arrives 13 to 27 s "
                "before it.",
                "Missing SID, in this order: the last point of the route that is a SID name (OLOXO, NATPI, "
                "MOPAS, GRAUS, LOBAR, MAMUK, REBUL, VIBOK, DUQQI, DUNES, LARPA, LOTOS, SENIA, DALIN, AGENA, "
                "DIPES), completed with its number and letter (on 06R, from the list of the RWY 06R SID chart, "
                "DIPES → DIPES1R; on 24L, whose chart in the assignment is the old version, the most usual one "
                "of that SID in the other plans of the day on 24L, DIPES → DIPES1C). If the route has no SID "
                "name, its BLxxx points: the plans that do have a SID show which SIDs pass through each BL point "
                "on each runway, and the last point of the route that belongs to one SID only gives it. If no "
                "point does, the most frequent SID of the runway among the possible ones. The column "
                "SID_METHOD says which way was used (plan, route name, BL waypoint, most frequent). No departure "
                "is left without SID.",
                "Altitudes are always QNH corrected (Project 2 decoder, below 6000 ft). For a departure with no "
                "corrected altitude at all, the QNH is the median of the non-standard pressure settings "
                "(1013–1013.5 hPa is standard) sent by the other aircraft in the 10 minutes before its ATOT; "
                "if there is none, the last one sent before the ATOT, if it is not more than 60 minutes old "
                "(the QNH changes slowly and the airport publishes it every 30 minutes). Same formula: "
                "FL × 100 + (QNH − 1013.25) × 30 ft. These altitudes are marked as estimated.",
                "Positions are projected with the conformal stereographic projection of GeoUtils (TransLib), "
                "centred at 41° 06' 56.560\" N, 001° 41' 33.010\" E. All distances are 2D, in that plane.",
                "Interpolation to 1 s (used for the threshold, the NADP and the start of the turn; separations "
                "use the detections): x and y linear between detections; altitude = last detection + IVV × "
                "elapsed time; heading, IAS and IVV constant until the next detection; roll angle, track angle "
                "rate, ground speed and true track angle only at the real detections. All the times of the "
                "result files have milliseconds (hh:mm:ss.sss).",
            ]),
        ]),
        seccion("3. Separations between consecutive departures", [
            lista([
                "Pairs: all the departures of RWY 24L and 06R sorted by ATOT, each one with the next one, "
                "whatever the runway (the two runways share the same departure airspace).",
                "TWR zone: the first detection of the follower past the end of its runway (DER), at 0.5 NM or "
                "more from that DER and moving away from it. Radar, wake and LoA minima apply.",
                "TMA zone: every later detection of the follower while the leader has data. Radar and wake "
                "minima apply, and only the closest distance of the pair is counted.",
                "The position of the leader at the time of each detection of the follower is interpolated "
                "linearly between its detections before and after; its altitude is that of its previous "
                "detection plus IVV × elapsed time. If the leader has no detection after that time but its last "
                "one is at most 5 s old (one antenna turn), that last position and altitude are used as they "
                "are, without extrapolating (TWR and TMA zones).",
                "If the last detection of the leader is older (it has left the zone: above 6000 ft or outside "
                "the area) at the TWR detection, the pair is well separated: no distance is measured and it "
                "counts as compliant.",
                "Radar minimum: 3 NM. Operational loss of separation: horizontal infringement and, at the same "
                "time, less than 1000 ft of altitude difference.",
                "Wake (ICAO category of the flight plan): TWR by distance and by time (time between departures "
                "= ATOT difference); TMA by distance only. Combinations not in the table do not apply.",
                "LoA (TWR only): minimum by engine class and whether both fly the same SID: the same group of "
                "the table of their runway or exactly the same SID. No SID, a SID outside the tables that is "
                "not the same, or two different runways, is a different SID.",
                "Percentages are over all the pairs with data of both aircraft. The statistics of the distances "
                "(mean, variance, standard deviation, P95, minimum and maximum) are over the pairs with the "
                "distance measured.",
            ]),
            html.H4("Wake separation (TMA: the same distances, no time)", className="metodo-subtitulo"),
            comun.tabla_html(CABECERAS_ESTELA, FILAS_ESTELA),
            html.H4("LoA separation, same SID / different SID (NM)", className="metodo-subtitulo"),
            comun.tabla_html(CABECERAS_LOA, FILAS_LOA),
        ]),
        seccion("4. Start of the turn on RWY 24L and R-234 (DVOR BCN)", [
            lista([
                "Start of the turn, in the order of the assignment: comparing RA and TTA at the time t and at "
                "t + 16 s, the first BDS 5.0 sample with |roll angle| ≥ 3° whose true track angle has also "
                "changed at least 3° from the previous sample, to the same side as the roll angle. A roll that "
                "only corrects the drift with crosswind (the nose turns 2–4° but the track stays on the runway "
                "heading) is not a turn. The sample also counts if the whole roll fits before the next sample "
                "(wings almost level again and track changed at least 3°). Last case, only when a sample is "
                "missing: if more than 20 s pass between two samples (16 s plus one antenna turn, so the BDS "
                "5.0 sample in between has been lost) and both have |roll angle| < 3°, a track change of at "
                "least 3° between them means that the whole turn happened inside the gap. Example: VLG234R "
                "turns left just past the DER, loses four detections and reappears with the turn finished. "
                "If the flight sends no track angle, "
                "the roll angle alone is enough. If there is no roll angle, change of true track angle ≥ 3° from "
                "the first one; as a last resort, change of heading > 2° from the first one.",
                "RA and TTA only arrive every 16 s, so the time is refined with the heading (every 4 s): between "
                "the previous RA sample and the one that confirms the turn, the first detection from which the "
                "heading stays changed at least 2° in the same direction as the roll angle (on RWY 24L, to the "
                "left) up to that RA sample; a change to the other side or an isolated peak does not count, and "
                "if there is no such detection the RA detection is kept. Then, between that detection and the "
                "previous one, the heading is interpolated linearly second by second and the start is the first "
                "second with the 2° change; its altitude is that of the 1 s sample.",
                "Thresholds chosen from the noise measured in the straight part of the departures: |RA| has a "
                "median of 0.5° and a P95 of 2.1°; the heading changes a median of 0.5° (P95 1.9°) between two "
                "detections. A sensitivity table shows the effect of other values.",
                "Window of the SID chart: keep the runway heading (244°) up to 402 ft (394 ft of height on the "
                "chart plus the 8 ft of elevation of the threshold) and start the turn below 500 ft (AIP note). "
                "Each start of the turn is Early (below 402 ft), In window (402 to 500 ft) or Late (500 ft or "
                "above).",
                "Radial: true bearing from DVOR BCN (41° 18' 25.6\" N, 2° 06' 28.1\" E) to the start of the turn "
                "minus the magnetic variation, 1° E. Check: the coast point of the SID note gives 234.2°.",
                "A departure crosses R-234 if any segment between two consecutive detections cuts the half-line "
                "that starts at the DVOR and passes through the coast point (41° 16' 05.4\" N, 2° 02' 00.0\" E).",
            ]),
        ]),
        seccion("5. NADP on RWY 24L", [
            lista([
                "IAS (BDS 6.0) at the first 1 s sample with corrected altitude ≥ 800 ft and ≥ 3000 ft; if that "
                "sample has no IAS, the next valid one. The time and altitude taken are kept.",
                "NADP 1 keeps the speed at V2 + 10–20 kt up to about 3000 ft, so the difference IAS(3000) − "
                "IAS(800) stays below about 10 kt; NADP 2 accelerates from about 800 ft.",
                "Threshold: 15 kt. With NADP 1 the IAS stays between V2 + 10 and V2 + 20 kt, so it changes at "
                "most about 10 kt; 5 kt are added because the IAS taken may come from a later detection and the "
                "aircraft may have started to accelerate. A sensitivity table shows the result with 10 and "
                "20 kt. A departure without an altitude of 800 or 3000 ft in the data (it leaves the data "
                "first) or without IAS (it sends no BDS 6.0) is not classified (NA).",
            ]),
        ]),
        seccion("6. Altitude and IAS over the threshold", [
            lista([
                "The threshold of the analysis is the end of the departure runway (DER): THR 24L = DER 06R and "
                "THR 06R = DER 24L.",
                "Geographic filter: a polygon of 60 m on each side of the runway axis (the runway, 45 m wide, "
                "with its shoulders) and 150 m before and after the DER. A departure passes over the threshold "
                "if any of its 1 s samples falls inside.",
                "Size of the polygon (unique aircraft against repetitions of the same callsign): in the full day "
                "488 of the 497 departures of RWY 24L (98.2 %) cross the DER line less than 60 m from the axis and "
                "the rest are scattered further out, up to about 140 m, so 60 m is where the distribution breaks; "
                "the ones outside do not fly over the threshold. The 300 m of length give about 4 samples per "
                "aircraft; longer, it would add samples far from the DER.",
                "Value taken: the 1 s sample inside the polygon closest to the DER line (time, altitude = last "
                "detection + IVV × elapsed time, as in the example of the assignment, and IAS).",
                "Each aircraft counts once. The statistics table gives the aircraft inside / total, the "
                "percentage that never enter and the mean number of samples inside per aircraft.",
            ]),
            html.H4("Corners of the THR polygon", className="metodo-subtitulo"),
            tabla_poligono(),
        ]),
        seccion("7. Limitations", [
            lista([
                "Position, heading, IAS, IVV and altitude arrive every 4 s (one antenna turn); roll angle, true "
                "track angle, ground speed and track angle rate every 16 s. The 1 s samples are interpolated "
                "between detections, so all the results are approximations.",
                "Only detections up to 6000 ft and inside the geographic window are available: the TMA zone ends "
                "when the leader leaves them.",
                "When a flight does not send some data item (callsign, IAS, heading, roll angle) the methods "
                "above use the next valid value or the next method, as described in each section.",
            ]),
        ]),
    ])
