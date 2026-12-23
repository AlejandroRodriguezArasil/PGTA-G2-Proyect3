# PGTA · Project 3 · Group 02 · Analysis of the LEBL departures

Statistical computation of technical and operational parameters of the departures from Barcelona-El Prat
(LEBL) on runways **24L** and **06R**, from the detections of the Barcelona radar (ASTERIX CAT048) and the
flight plans of the test day:

- loss of separation between consecutive departures (radar minimum, wake and LoA), in the TWR and TMA zones;
- position and altitude of the start of the turn in the 24L departures, and crossing of radial 234 of the BCN DVOR;
- noise abatement departure procedure (NADP) of the 24L departures;
- altitude and IAS when flying over the threshold of each runway.

**Status:** everything is done: decoding of the ASTERIX files (with the modules of the Project 2 decoder),
data loading, flight plans, association of the radar detections with each departure, stereographic
projection, estimated altitude when the QNH correction is missing, interpolation to 1 s and all the
analyses (threshold, NADP, start of turn and separations between consecutive departures). The dashboard is
done with all its pages, and so are the executable, the user manual and the report.

## Folder structure

```
main.py                  entry point: decodes the .ast files (if given), loads the data and computes each period
lanzador.py              program of the executable: window to choose the .ast folder, decoding, computation of
                         every period and button to open the dashboard
crear_exe.bat            builds the executable LEBLDeparturesAnalysis.exe with PyInstaller
decodificador/           modules of the Project 2 ASTERIX decoder, with the same logic (only the imports change):
                         lector, cat048, cat021, bds, geo (GeoUtils), qnh, filtros, decodificar, exportar_csv
funciones/
  asterix.py             decoding of the six .ast files as one continuous stream, filters, repeated messages,
                         radar CSV files and decoding_summary.csv
  carga.py               reading of the radar CSV files and the flight plan Excel files
  planes.py              analysed runways, SID (deduced from the route or its BL points if missing), engine class
                         and same-SID group
  radar.py               missing callsign (TA, then Mode 3/A), detections of each plan and (x, y) position
  altitud.py             estimated altitude for the departures with no QNH-corrected altitude
  interpolacion.py       samples every 1 s between the detections of a flight
  umbral.py              altitude and IAS over the runway threshold (24L and 06R), polygon of the THR
  nadp.py                NADP of the 24L departures
  viraje.py              start of the turn of the 24L departures and crossing of radial 234 (CSV and KML)
  separaciones.py        separations between consecutive departures: radar minimum, wake and LoA
  utilidades.py          degrees-minutes-seconds, times with milliseconds, 2D distance, interpolation, point in
                         polygon, statistics
datos/
  radar/                 radar CSV files, one per 4-hour slot (radar_00-04.csv ... radar_20-24.csv), and
                         decoding_summary.csv, decoded from the six .ast files with this program
  planes/                the four Excel files of the course
resultados/
  full_day/              results of the whole day (the main period)
  00-04/ ... 20-24/      results of each 4-hour slot (00-04, 04-08, 08-12, 12-16, 16-20, 20-24)
dashboard/
  app.py                 creates the dashboard (Dash), its general layout and its callbacks; lanzar_dashboard()
  datos.py               reads the result CSV files of a period and applies the filters
  repeticion.py          prepares the data of the Live replay page (flights, pairs and events)
  graficos.py            functions that return the Plotly figures
  estilo.py              the only place with colours, fonts and sizes (and the Plotly template)
  paginas/               one file per page (overview, replay, juego, airspace, separations, turn, nadp,
                         threshold, explorer, methodology) and comun.py with the pieces they share
  paginas/juego.py       the "Be the controller" mini-game (rounds with the real pairs of separations.csv)
  assets/estilo.css      layout of the page, using the CSS variables written by estilo.py
  assets/replay.js       animation of the Live replay page (it runs in the browser)
  assets/radar.js        radar scope of the Live replay page (a canvas with the same clock as the map)
  assets/efectos.js      count-up animation of the figures of the indicator cards
requirements.txt         libraries and versions
```

The sources of the documents (report, user manual, software flow diagram and planning) are not part of the program:
they are in the folder `fuentes_documentos/`, next to `code/` in the repository (see "User manual" and
"Report" below).

The code (names of modules, functions and variables, comments and docstrings) is in Spanish; the results
(CSV column names and values), the messages on screen and this README are in English.

## Installation and execution

Windows and Python 3 are needed (tested with Python 3.14). From this folder:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
python -m dashboard.app
```

`python -m dashboard.app` opens the dashboard in the browser (http://127.0.0.1:8050). It only reads the CSV
files that `main.py` writes, so `main.py` has to be run first. Close the console window to stop it.

`main.py` prints a summary on screen for each period (with the statistics and histograms used to choose
the thresholds) and writes the result files in `resultados/<period>/`. It takes about 15 seconds.

To decode the ASTERIX files again, give `main.py` the folder that holds them:

```
python main.py "C:\...\Asterix files - Radar data"
```

It decodes every `.ast` file of the folder (one line per file on screen; the six files of the test day take
about 50 s and less than 100 MB of memory, because they are read one by one), writes `datos/radar/radar_HH-HH.csv`
and `datos/radar/decoding_summary.csv` and then computes every period as before. Without the folder it uses
the radar CSV files already in `datos/radar/`.

`python lanzador.py` opens the window of the executable (see below): decoding, computation and dashboard.

## Executable

`LEBLDeparturesAnalysis.exe` is in the delivery folder, next to `code`. It works on its own on any Windows
computer, without Python: the Excel files, the dashboard style sheet and the radar CSV files decoded from the
six `.ast` files of the test day are inside it. The `.ast` files themselves are in the folder
`Asterix files - Radar data`, next to the `.exe`.

How to use it:

1. Double-click `LEBLDeparturesAnalysis.exe`. A window opens with the dark theme of the dashboard (the
   console window stays behind it, with the detailed summary and any error).
2. **Step 1 · Choose the folder with the ASTERIX data** (the highlighted box at the top of the window). The
   folder must contain the six `.ast` files of the test day. The delivery has them in `Asterix files - Radar data`, next to
   the `.exe`, and that folder is already selected when the window opens. To use another one, press
   **Choose folder…** and select it: the window shows its path and, in green, how many `.ast` files it has
   (for example "6 .ast files found"). If the folder has no `.ast` files, an amber note says so and asks to
   choose the folder that contains the ASTERIX files. If the folder `Asterix files - Radar data` is not next
   to the `.exe`, the window says **No folder selected**. Without `.ast`
   files the analysis can still be run: the text below **Run analysis** says so before starting ("No .ast
   files selected: the radar data already decoded from the six .ast files will be used"), and the radar CSV
   files inside the program (decoded with this same software from the six `.ast` files) are used.
3. **Run analysis.** The progress bar shows the current step: decoding of each `.ast` file (if there are
   any; the decoded CSV files go to `results/radar_data/`), reading of the data and computation of each
   period. The result files are written in a `results` folder next to the `.exe`, one folder per period
   (`results/full_day/` and `results/00-04/` to `results/20-24/`, with the same files as `resultados/`), and
   the decoding summary in `results/decoding_summary.csv`.
4. **Open dashboard** is enabled at the end: it starts the dashboard and opens it in the web browser at
   http://127.0.0.1:8050 (pressing it again opens another browser tab).
5. Close the window to stop everything, dashboard included.

The map backgrounds need internet; without it the dashboard works the same, on a plain background. The
console does not list each request of the browser (only errors). The user manual (`User_Manual.pdf`, next to
the `.exe`) explains every step and every page.

### How to build it again

Double-click `crear_exe.bat` (in `code`). It only needs Python 3 installed:

1. it looks for Python (`py -3` or `python`);
2. it creates the `.venv` environment if it does not exist and installs `requirements.txt` and
   PyInstaller 6.22.3 (the first time it takes a few minutes and needs internet);
3. it runs PyInstaller and leaves `LEBLDeparturesAnalysis.exe` in the folder above `code`. The temporary
   files of PyInstaller go to `%TEMP%` and are deleted at the end.

The executable is built from `lanzador.py` with one file (`--onefile`) and a console window (`--console`),
adding the folders `datos` and `dashboard/assets` and the data files of Dash and Plotly (the packages
`decodificador`, `funciones` and `dashboard` and `tkinter` are found through the imports). If the `.exe` is
open, close it first: Windows does not let it be overwritten.

## User manual

`User_Manual.pdf` (26 pages, in English, next to the `.exe`) is the guide for someone who has never seen the
application: what it does, requirements, how to open and close the executable, the dashboard at a glance,
the filters, every tab with numbered marks on its screenshot, the tables, the result files and
troubleshooting.

Its source is `fuentes_documentos/manual/manual.html`. To make the PDF again, double-click
`fuentes_documentos/crear_manual.bat`: it prints the HTML to PDF with Microsoft Edge (headless, it comes with
Windows) and writes `User_Manual.pdf` in the delivery folder, next to the `.exe`.
The screenshots in `fuentes_documentos/manual/capturas/` are of the dashboard page in the browser
(1440 × 900, period Full day, real data) and of the launcher window of the executable, with numbered red
marks.

## Report

`report/Report_P3_PGTA_G02.pdf` (9 pages, in English) is the project report, in the IEEE two-column paper format:
abstract, input data, decoding and filtering, preparation of the data, the four analyses (separations, start
of the turn, NADP and threshold) with their equations and a real example each, results of the full day and of
04:00-08:00, software, validation and sensitivity, project management, conclusions, references and an
appendix with the 50 pairs with an infringement. All its numbers come from the result CSV files.

Its source is `fuentes_documentos/memoria/memoria.html`. Its figures (`fuentes_documentos/memoria/figuras/`)
are made by `fuentes_documentos/memoria/figuras.py` from the result CSV files of `code/resultados/`; the flow
diagram (`figuras/flujo.png`) comes from `fuentes_documentos/memoria/flujo.dot` with Graphviz, and
`figuras/dashboard.png` is a montage of three screenshots of the dashboard. To make the PDF files again,
double-click `fuentes_documentos/crear_memoria.bat` (Microsoft Edge, headless): it writes `report/Report_P3_PGTA_G02.pdf`,
prints the software flow diagram (`fuentes_documentos/flujo/software_flow.html`) to
`report/Software_flow_P3.pdf` and the planning of the project (`fuentes_documentos/planning/planning.html`)
to `report/Planning.pdf`.

The delivery folder (`PGTA_Group_02_P3`) has `LEBLDeparturesAnalysis.exe`, `User_Manual.pdf`,
`Report_P3_PGTA_G02.pdf`, `GitHub_Link.txt`, `Asterix files - Radar data/`, `code/` and `report/`.
`Asterix files - Radar data/` has the six `.ast` files of the test day (only in the delivery, not in GitHub).
`report/` holds `Report_P3_PGTA_G02.pdf` (the same file as the one outside), `Software_flow_P3.pdf`, `Planning.pdf`,
the filled form of the project (`Formulario_P3_G02.ods`, in Spanish, with `THR_polygon_24L_06R.png`, the image
of the THR polygon, and `turn_24L_google_earth.png`), `decoding_summary.csv` and the result files (CSV and KML)
of `full_day/` and `04-08/`, the two periods the assignment asks for. The other 4-hour slots are in
`code/resultados/` and in the dashboard.

## Input data

### Radar: `datos/radar/radar_00-04.csv` ... `radar_20-24.csv`

The radar data of the whole test day come in six files of the course, one per 4 hours:
`P3_00h_04h.ast`, `P3_04h_08h.ast`, `P3_08h_12h.ast`, `P3_12h_16h.ast`, `P3_16h_20h.ast` and
`P3_20h_00h.ast`. They are decoded **by this program** (`funciones/asterix.py`) with the modules of **the
ASTERIX decoder from Project 2**, copied in `decodificador/` with the same logic, in time order and as
**one continuous stream**: the six files are read one after the other with a single QNH state. The QNH
correction of the decoder keeps the last non-standard BP of each aircraft; decoding each file on its own
would lose it at 04:00, 08:00..., and the aircraft that cross those times would be left without corrected
altitude. Each file is decoded block by block and its messages are written as they come, so only one file is
in memory at a time (peak of about 60 MB; 50 s for the six files). Only CAT048 blocks are decoded. The
filters are the ones the assignment requires for this project:

| Filter | Criterion |
| --- | --- |
| Geographic filter | 40.9° N < latitude < 41.7° N and 1.5° E < longitude < 2.6° E (the decoder always applies it) |
| CAT048 only | Barcelona radar |
| No aircraft on ground | messages with I048/230 STAT = 1 or 3 are removed |
| FL only | messages without I048/090 are removed |
| Maximum altitude 6000 ft | QNH-corrected altitude (or FL × 100 if there is no correction) ≤ 6000 ft |

Each file ends about one minute after its last hour (for example `P3_04h_08h.ast` goes from 04:00:00 to
08:01:01), so consecutive files overlap and repeat the same messages: a message identical to one decoded in
the last 5 minutes is skipped (598 after the filters). The messages are split by `TIME_S` into one CSV per
time slot, with the Project 2 format (82 columns, `;` separator and decimal comma). `main.py` reads all the
`radar_*.csv` files of `datos/radar/` and joins them.

`decoding_summary.csv` has one row per `.ast` file and a total row: FILE, SIZE_MB, DATA_BLOCKS,
OTHER_CATEGORY_BLOCKS, CAT048_RECORDS, DISCARDED_NO_POSITION, DISCARDED_OUTSIDE_AREA, NEXT_DAY_RECORDS
(records after midnight moved to 24:00:xx, not discarded), DISCARDED_ON_GROUND, DISCARDED_NO_FL,
DISCARDED_ABOVE_6000FT (counted in the order of the filters), DUPLICATES_REMOVED, MESSAGES_KEPT, FIRST_TIME,
LAST_TIME (first and last message kept, in the order of the file), DESYNCHRONISED_BLOCKS and SECONDS. Of the
2,752,869 CAT048 records of the day, 140,072 messages are kept.
`main.py` copies it to `resultados/` and the dashboard shows it on the Methodology page.

| File | Messages | First / last time |
| --- | --- | --- |
| `radar_00-04.csv` | 2,196 | 00:06:02 / 03:59:59 |
| `radar_04-08.csv` | 20,703 | 04:00:00 / 07:59:59 |
| `radar_08-12.csv` | 43,043 | 08:00:00 / 11:59:59 |
| `radar_12-16.csv` | 37,360 | 12:00:00 / 15:59:59 |
| `radar_16-20.csv` | 24,637 | 16:00:00 / 19:59:58 |
| `radar_20-24.csv` | 12,133 | 20:00:00 / 24:00:59 |
| **Total** | **140,072** | |

All times are UTC: the radar time is I048/140 (Time of Day, seconds since midnight UTC) and the flight plans
use the same scale. `P3_20h_00h.ast` goes past midnight: after 23:59:59 it has 93 records from 00:00:01 to
00:00:59 UTC of the next day. The ASTERIX time goes back to 0 at midnight, so a record whose time is more than
12 h below the last time of the day already read belongs to the next day: it is kept with 24 h added to its
time (24:00:01 to 24:00:59), so it stays in time order and goes to `radar_20-24.csv` (NEXT_DAY_RECORDS = 93).
31 of them pass the filters (RYR56YL, RYR6851 and TAP1040); none belongs to a departure of the list, so no
result depends on them.

### Flight plans: `datos/planes/`

`P3_DEP_LEBL.xlsx` (departures of the whole day), `Tabla_Clasificacion_aeronaves.xlsx`,
`Tabla_misma_SID_24L.xlsx` and `Tabla_misma_SID_06R.xlsx`: copies of the course files.

## How the data are prepared

### Flight plans (`funciones/planes.py`)

| Step | Criterion |
| --- | --- |
| Runways | only `LEBL-24L` and `LEBL-06R`; the other runways are not taken into account |
| Wake | the ICAO wake category of the plan (in Spanish in the Excel file) is written in English: Light, Medium, Heavy, Super Heavy |
| Empty SID (`ProcDesp` = "-") | the **last** point of `RutaSACTA` that is a SID name is taken: OLOXO, NATPI, MOPAS, GRAUS, LOBAR, MAMUK, REBUL, VIBOK, DUQQI, DUNES, LARPA, LOTOS, SENIA, DALIN, AGENA or DIPES. In the route, a point such as `012(DIPES)` is read as `DIPES`. If there is none, see the next row. Then the number and letter are added, so that it is written like the SIDs of the plans. On 06R they come from the list of SIDs in the header of the RWY 06R SID chart of the assignment (CLE1R, DUQQI1R, GRAUS3R, LOBAR4R, MAMUK1R, MOPAS3R, NATPI2R, OLOXO1R, REBUL1R, VIBOK1R, AGENA4R, DALIN4R, DIPES1R, DUNES4R, LARPA4R, LOTOS3R, SENIA5R; for example `DIPES` → `DIPES1R`), because almost no 06R plan of the day brings the SID. On 24L the chart of the assignment is the old version (SIDs ending in "Q") and does not match the plans, so the most usual SID with that name in the other plans of the day on 24L is taken (for example `DIPES` → `DIPES1C`). If the name is not found, only the name is kept: `DUQQI` and `MOPAS` on 24L. Of the 289 SIDs deduced from a route name in the day, 287 are completed. The `SID_DEDUCED` column says whether the SID came in the plan or has been deduced |
| No SID name in the route | the route's `BLxxx` points. The plans that bring a SID show, for each runway, which SIDs pass through each BL point (`aprender_puntos_bl`). The last BL point of the route that belongs to **one SID only** gives the SID; if no point does, the **most frequent** SID of the runway among the ones that pass through its BL points. Checked on the plans that do bring a SID: the first rule gives the right SID in 128 of 128 cases. In the day, 3 SIDs come from a BL point and 3 from the most frequent one, so **no departure is left without SID** |
| SID_METHOD | how the SID was obtained: `plan`, `route name`, `BL waypoint` or `most frequent` (day: 229, 289, 3 and 3) |
| SID not in the tables | it is left as it is |
| Engine class | from the aircraft classification table (HP, NR, NR+, NR-, LP); a type that is not in the table is `R` (jet) |
| Same-SID group | the first 5 letters of the SID with `-C` (24L) or `-R` (06R), looked up in the table of its runway (G1, G2 or G3). If it is not there, no group |

### Radar detections (`funciones/radar.py`)

| Step | Criterion |
| --- | --- |
| Order | all the detections are sorted by time (`TIME_S`) |
| Missing callsign | if a detection has no callsign (TI), the one of the **next** detection with the same Mode S address (TA) is taken and, if there is none, the one of the previous detection. The same aircraft can fly several flights in a day with different callsigns, and in a departure the next detection belongs to the same flight (22 detections of the day) |
| Missing callsign and TA | the callsign of the detection with the same Mode 3/A code **and** the same radar track number (I048/161, `I048_161_TRACK_NUMBER`), with a callsign, closest in time, if it is not more than `VENTANA_MODO_3A_S` = 5 min away. The code alone is not enough: it is reused during the day, and code 1000 (the Mode S conspicuity code) is sent by many aircraft at the same time. With the data of the test day no detection meets both conditions (with the code alone, 13 detections of other aircraft were taken, for example one of VLG1510 at 04:19:09, see the report) |
| Detections of each plan | same callsign and `TIME_S` between ATOT − 2 min and ATOT + 30 min. This way two flights with the same callsign on the same day, or detections of an earlier flight of the same aircraft, are not mixed |
| Position (x, y) | GeoUtils (TransLib) conformal stereographic projection from latitude, longitude and height, centred at 41° 06' 56.560" N, 001° 41' 33.010" E; x points east and y north, in NM |

### Estimated altitude (`funciones/altitud.py`)

The QNH-corrected altitude comes from the Project 2 decoder. There, an aircraft below 6000 ft that has
never sent a non-standard BP (a QNH) has no corrected altitude, because its QNH is not known. In the
04:00-08:00 data this happens to **9 departures**, which have no corrected altitude at all.

The QNH is an airport value, the same for every aircraft. So, for the departures with **no** corrected
altitude, the QNH used is the **median of the non-standard BP values sent by the other aircraft in the 10
minutes before the ATOT**. If there is none in those 10 minutes (at night there is little traffic), the
**last non-standard BP sent before the ATOT** is used, as long as it is not more than
`ANTIGUEDAD_MAXIMA_QNH_S` = **60 minutes** old: the QNH changes slowly and the airport publishes it every 30
minutes. If there is none either, the altitude stays empty. Then the Project 2 formula is applied:

```
Altitude = FL × 100 + (QNH − 1013.25) × 30 ft        (only with FL × 100 below 6000 ft)
```

- Non-standard BP: the same criterion as in Project 2 (1013-1013.5 hPa is standard pressure, not a QNH).
- The median is used so that an odd BP from one aircraft does not change the result.
- The `ALT_ESTIMATED` column is `True` for the altitudes computed this way and `False` for the ones that
  came corrected in the radar CSV.
- The 9 departures of 04:00-08:00 are fixed with the 10-minute median (QNH 1014.0 or 1014.2 hPa); in the
  whole day, 12. Detections at FL 60 keep an empty altitude, as in Project 2 (6000 ft or more is not
  corrected).
- Two departures of the night need the last BP: SWT220 (24L, ATOT 03:24:57) with 1014.0 hPa sent at
  02:45:43, and RYR82GJ (06R, ATOT 03:58:38) with 1014.0 hPa sent at 03:41:18. SWT220 sends no BDS data at
  all (no IAS, roll angle, track angle or heading), so it is still NADP `NA` and has no start of the turn.

### Periods

The periods are chosen by the ATOT of the plan: **full_day** (00:00 to 24:00), the main period, and the six
4-hour slots of the radar files: **00-04**, **04-08**, **08-12**, **12-16**, **16-20** and **20-24** (for
example, 04-08 is ATOT from 04:00 to 08:00). The assignment asks for the results of the full day and of
04-08; the other slots can be seen in the dashboard. A pair of consecutive departures whose two departures
are in different slots only counts in the full day (5 pairs). With the radar of the whole day every
departure has radar detections. If
a period had plans with no detection at all, the summary would list them, they would be written in
`departures_without_radar.csv` and the computation would go on with the rest.

## Results

### `resultados/<period>/departure_trajectories.csv`

One row per radar detection of each departure (`;` separator and decimal comma):

| Column | Content |
| --- | --- |
| CALLSIGN, ATOT | callsign and ATOT of the flight plan |
| RUNWAY, SID, SID_DEDUCED, SID_METHOD, SAME_SID_GROUP | departure runway, SID, whether it has been deduced, how it was obtained (plan, route name, BL waypoint, most frequent) and same-SID group |
| ENGINE_CLASS, WAKE, AIRCRAFT_TYPE | engine class, ICAO wake category (Light, Medium, Heavy, Super Heavy) and aircraft type |
| TIME, TIME_S | time of the detection, as `hh:mm:ss.sss` and in seconds since midnight |
| LAT, LON | WGS84 position (degrees) |
| X_NM, Y_NM | position in the stereographic plane (NM) |
| ALT_CORRECTED_FT, ALT_ESTIMATED | QNH-corrected altitude and whether it has been estimated (see above) |
| IAS_KT, HDG_DEG, IVV_FT_MIN | IAS, magnetic heading and IVV (BDS 6.0) |
| RA_DEG, TTA_DEG, GS_KT | roll angle, true track angle and ground speed (BDS 5.0) |

With the 04:00-08:00 data there are 94 departures on 24L and 26 on 06R; in the whole day, 497 on 24L and 27 on
06R. All of them have radar detections.

The analyses below use these detections (with x, y and the corrected altitude, estimated ones included).
In all the files, the first columns are CALLSIGN, ATOT, RUNWAY (only in the threshold file), SID, WAKE and
AIRCRAFT_TYPE, and every computed time is written with milliseconds, `hh:mm:ss.sss` (the ATOT of the plans
comes as `hh:mm:ss`). The thresholds chosen from the data are named constants at the beginning of each module.

### Interpolation to 1 s · `funciones/interpolacion.py`

Detections arrive every 4 s (BDS 5.0 every 16 s). The threshold, the NADP and the start of the turn work on
samples every second (`PASO_S` = 1) between the detections of each flight; the separations use the
detections themselves (unchanged).

| Data | Value at each 1 s sample |
| --- | --- |
| X_NM, Y_NM, LAT, LON | linear between the two detections around it |
| Altitude | altitude of the last detection + IVV × seconds elapsed / 60 (as in the example of the assignment) |
| HDG, IAS, IVV | constant: those of the last detection (they are updated every 4 s) |
| RA, TTA, GS, TAR | only at the real detections (empty in the interpolated samples) |

### `thr_altitude_speed.csv`: altitude and IAS over the threshold (24L and 06R) · `funciones/umbral.py`

The threshold of the analysis is the end of the departure runway (DER): THR 24L = DER 06R =
41°17'31.99"N 2°06'11.81"E and THR 06R = DER 24L = 41°16'56.32"N 2°04'27.66"E.

| Step | Criterion |
| --- | --- |
| Geographic filter | a polygon of `SEMIANCHO_POLIGONO_M` = **60 m** on each side of the runway axis (the runway, 45 m wide, with its shoulders) and `LARGO_POLIGONO_M` = **150 m** before and after the DER. Its four corners are named constants in latitude and longitude (`POLIGONO_THR`, table below) and are projected to the stereographic plane, where the test is done (ray casting) |
| PASSES_THR | `True` if any 1 s sample of the flight falls inside the polygon. Each aircraft counts once |
| Sample taken | the sample inside the polygon closest to the DER line: its time, altitude (last detection + IVV × time) and IAS (or the next valid IAS) |
| Never inside | the departure does not fly over the threshold (it moves away from the axis before the end of the runway). The THR_* columns are filled with the better of the two samples around the first crossing of the DER line, to see where it crosses, and PASSES_THR is `False` |

Why this size (the compromise between unique aircraft and repetitions of the same callsign inside the filter
that the assignment mentions): the width decides which aircraft enter. In the full day, 488 of the 497 24L
departures cross the DER line less than 60 m from the axis and the rest are scattered further out, up to about
140 m: 60 m is where the distribution breaks and also the runway with its shoulders. The length decides the
repetitions: at 160 kt an aircraft flies about 80 m per second, so 300 m give 3 to 5 samples per aircraft
(4.3 on average); a longer polygon would add samples far from the DER (higher). Result: 24L 490 of 497 inside
(7 never inside, 1.4 %) and 06R 27 of 27 (0 %) in the full day; 24L 91 of 94 (3.2 %) and 06R 26 of 26 in
04:00-08:00.

| Runway | Corner | Latitude (°) | Longitude (°) |
| --- | --- | --- | --- |
| 24L | before the DER, left | 41.2823778 | 2.0762764 |
| 24L | after the DER, left | 41.2812606 | 2.0730161 |
| 24L | after the DER, right | 41.2822444 | 2.0724236 |
| 24L | before the DER, right | 41.2833616 | 2.0756839 |
| 06R | before the DER, left | 41.2921532 | 2.1013539 |
| 06R | after the DER, left | 41.2932696 | 2.1046152 |
| 06R | after the DER, right | 41.2922857 | 2.1052072 |
| 06R | before the DER, right | 41.2911693 | 2.1019459 |

Columns: CALLSIGN, ATOT, RUNWAY, SID, WAKE, AIRCRAFT_TYPE, THR_TIME, THR_ALT_FT, THR_IAS_KT,
THR_LATERAL_OFFSET_M (absolute value), THR_DIST_TO_DER_LINE_M, THR_LAT, THR_LON (position of the sample, to
draw it on the dashboard), THR_SAMPLES_INSIDE, PASSES_THR, ALT_ESTIMATED, THR_MIN_LATERAL_M (the smallest
lateral distance to the axis among the 1 s samples that are less than 150 m before or after the DER line; it does
not change any result, it lets the Threshold page try other widths of the polygon: a departure would be inside a
polygon of half-width W if THR_MIN_LATERAL_M <= W).

### `nadp_24L.csv`: noise abatement procedure (24L) · `funciones/nadp.py`

| Step | Criterion |
| --- | --- |
| IAS at 800 ft and at 3000 ft | first 1 s sample with altitude ≥ 800 ft (≥ 3000 ft); its time and altitude (the "altitude taken") and its IAS or, if it has none, the next valid IAS |
| IAS_DIFF_KT | IAS at 3000 ft − IAS at 800 ft |
| NADP | `NADP 1` if the difference is less than `UMBRAL_NADP_KT` = **15 kt**, otherwise `NADP 2`. Why 15 kt: with NADP 1 the IAS is kept between V2 + 10 and V2 + 20 kt up to 3000 ft, so it changes at most about 10 kt; a margin of 5 kt is added because the IAS taken may come from a later detection (it is updated every 4 s) and the aircraft may have started to accelerate. With NADP 2 the aircraft accelerates from about 800 ft. In 04:00-08:00 the two groups are separated by an empty gap from 5 to 20 kt; in the whole day some departures fall in between (6 in 5-10 kt, 4 in 10-15 kt and 2 in each 5 kt step from 15 to 30 kt), see `nadp_sensitivity.csv`. If there is no altitude of 800 or 3000 ft in the data (it leaves the data first) or no IAS (it sends no BDS 6.0, as SWT220 in the whole day): empty columns and `NA` |

Columns: CALLSIGN, ATOT, SID, WAKE, AIRCRAFT_TYPE, IAS_800_KT, TIME_800, ALT_800_FT, IAS_3000_KT, TIME_3000,
ALT_3000_FT, IAS_DIFF_KT, THRESHOLD_KT, NADP.

### `nadp_sensitivity.csv`: sensitivity of the NADP to the threshold

For a threshold of 10, 15 and 20 kt (`UMBRALES_SENSIBILIDAD_KT`), how many 24L departures would be NADP 1,
NADP 2 and NA, from the IAS differences of `nadp_24L.csv`. It only informs: the result uses 15 kt. Columns:
THRESHOLD_KT, NADP_1, NADP_2, NA. In 04:00-08:00 the three thresholds give 8 / 86 / 0 (nobody is between 10
and 20 kt); in the whole day, 94 / 402, 98 / 398 and 100 / 396 (1 NA).

### `turn_24L.csv` and `turn_24L.kml`: start of the turn (24L) · `funciones/viraje.py`

Start of the turn, in the order the assignment gives:

| Method | Criterion |
| --- | --- |
| RA | comparing RA and TTA at the time t and at t + 16 s, as the assignment says: first BDS 5.0 sample (one every 16 s) with \|RA\| ≥ `UMBRAL_RA_DEG` = **3°** whose TTA has also changed at least `UMBRAL_TTA_DEG` = **3°** from the previous sample, in the same direction as the RA (`tta_confirma_giro`). A roll that only corrects the drift with crosswind (the nose turns 2-4° but the track stays on the runway heading) does not count. The sample is also valid if the whole turn fits before the next one: in the next sample the wings are almost level (\|RA\| below the threshold) and the TTA has changed at least 3°. Last case, only when a sample is missing: if more than `HUECO_MAXIMO_ENTRE_MUESTRAS_S` = **20 s** pass between two BDS 5.0 samples (16 s plus one antenna turn: the sample in between has been lost), both have \|RA\| below the threshold and the TTA has changed at least 3° from one to the other, the whole turn happened inside the gap; it is confirmed at the second sample, to the side of the TTA change. Without a gap it does not apply (a roll below 3° every 16 s is only a small heading correction). Only VLG234R needs it: it turns left just past the DER, loses four detections (20 s) and reappears with the turn finished (heading 193°, RA −2.8°, TTA −51°); without this case the method would take its later correction to the right at 4,436 ft. Its RA_DEG and TTA_DEG in `turn_24L.csv` are those of the sample after the gap. If the flight sends no TTA, the RA alone is enough. The sign of RA gives the direction of the turn (negative = left, heading decreasing; the 24L SID turns left towards 229°). Then the time is refined with the heading, which arrives every 4 s: between the previous RA sample and the one that confirms the turn, the first detection from which the heading stays changed at least `UMBRAL_HDG_DEG` = **2°** from the heading of that previous sample, **in the same direction as the RA**, in every detection up to the RA sample. A change to the other side or an isolated peak that comes back (heading corrections at lift-off) does not count; if there is no such detection, the RA detection itself |
| TTA | if RA does not find it (no RA, or it never reaches the threshold): the same with the change of TTA from the first TTA of the flight (`UMBRAL_TTA_DEG` = 3°); its sign gives the direction |
| HDG | if TTA does not find it either: first detection whose heading differs more than `UMBRAL_HDG_DEG` from the first one |
| To the second | between the detection found and the previous one, the heading is interpolated linearly second by second; the start of the turn is the first 1 s sample whose heading has changed `UMBRAL_HDG_DEG` from the reference in the direction of the turn, with the time, position and altitude of that sample (`inicio_al_segundo`). If the heading of the detection itself does not reach it (the start is then the RA detection), that detection is kept |

Why these thresholds: in the straight part of the 04:00-08:00 departures, \|RA\| has a median of 0.5° and a
P95 of 2.1°, so above 3° the aircraft is already banking; the heading changes a median of 0.5° (P95 1.9°)
between two consecutive detections, so a change of 2° means the turn has started. TTA uses the same value
as RA. With the whole day the noise is the same or lower (\|RA\| median 0.35°, P95 2.1°; heading change
median 0.35°, P95 1.6°), so the thresholds are kept. `turn_sensitivity.csv` shows how the result changes
with other values.

- At the start of the turn: time, position, altitude and HDG (the interpolated heading). `RA_DEG` and `TTA_DEG` are those of the BDS 5.0
  sample that confirms the turn, and `RA_SAMPLE_TIME` is its time: when the point is refined with the
  heading, there is no RA or TTA at the point itself, because they only arrive every 16 s. With the HDG
  method there is no sample and they are those of the point. `TURN_BELOW_500FT`: altitude < 500 ft (note of
  the AIP).
- `TURN_WINDOW`: the 24L SID chart asks to keep the runway heading (244°) up to 402 ft (394 ft of height on
  the chart plus the 8 ft of elevation of the threshold, `ALTITUD_MINIMA_INICIO_VIRAJE_FT`) and to start the
  turn below 500 ft. `Early` if the altitude is below 402 ft, `In window` from 402 to less than 500 ft and
  `Late` at 500 ft or above. Full day: 25 Early, 64 In window and 407 Late (1 without turn; median 613 ft);
  04:00-08:00: 5, 17 and 72 (median 588 ft).
- `TURN_RADIAL_DEG`: radial of the BCN DVOR (41°18'25.6"N 2°06'28.1"E) where the start of the turn is: true
  bearing from the DVOR (initial bearing on the sphere) minus the magnetic variation, 1° E (SID chart). Check:
  the coast point of the SID note (41°16'05.4"N 2°02'00.0"E) gives 234.2°.
- `CROSSES_R234`: `True` if any segment between two consecutive detections of the whole trajectory cuts the
  half-line that starts at the DVOR and passes through the coast point (in the x, y plane).
- `turn_24L.kml` (for Google Earth): one placemark per start of turn, named with the callsign, plus the BCN
  DVOR and the R-234 line up to the coast point. It is written as plain text.

Columns: CALLSIGN, ATOT, SID, WAKE, AIRCRAFT_TYPE, TURN_TIME, TURN_LAT, TURN_LON, TURN_X_NM, TURN_Y_NM,
TURN_ALT_FT, RA_DEG, HDG_DEG, TTA_DEG, RA_SAMPLE_TIME, METHOD, TURN_BELOW_500FT, TURN_WINDOW, TURN_RADIAL_DEG,
CROSSES_R234.

### `turn_sensitivity.csv`: sensitivity of the start of turn to the thresholds

Only for the report: it does not change the thresholds used in `turn_24L.csv`. It repeats the start of turn
with `UMBRAL_HDG_DEG` = 1, 2 and 3° (RA 3°) and with `UMBRAL_RA_DEG` = 2, 3 and 5° (HDG 2°), and gives, for each
combination, the number of starts of turn with altitude, the median altitude, how many are below 500 ft and
how many are in the 402-500 ft window.

Columns: VARIED_THRESHOLD, RA_THRESHOLD_DEG, HDG_THRESHOLD_DEG, TURNS_WITH_ALTITUDE, MEDIAN_TURN_ALT_FT,
TURNS_BELOW_500FT, TURNS_IN_WINDOW.

### `separations.csv` and `separation_samples.csv`: separations between consecutive departures · `funciones/separaciones.py`

| Step | Criterion |
| --- | --- |
| Pairs | all the departures of 24L and 06R of the period sorted by ATOT, whatever the runway; each one with the next one (leader and follower). In the full day: 495 pairs 24L → 24L, 26 06R → 06R, 1 24L → 06R and 1 06R → 24L. If one of the two has no radar data, the pair is not computed (the summary counts them) |
| TWR zone | the first detection of the follower that is past the DER of **its** runway (distance along the axis > 0), at 0.5 NM or more from that DER and with the distance to the DER increasing from the previous detection |
| Leader at that time | position interpolated linearly (2D) between its detections before and after; altitude = altitude of its previous detection + IVV × time elapsed (as in the example of the assignment) |
| Distance and altitude difference | 2D distance in the stereographic plane (NM) and absolute altitude difference (ft) |
| Leader without a later detection | if the leader has no detection after the TWR time but its last one is at most one antenna turn old (`MAXIMA_ANTIGUEDAD_PRECEDENTE_S` = **5 s**), the position and altitude of that last detection are used as they are (no extrapolation) |
| Leader without data | if its last detection is older (it has left the zone or climbed above 6000 ft): `LEADER_OUT_TWR` = `True`, empty distances, no distance infringement and empty TMA zone |
| TMA zone | every detection of the follower after the TWR one, while the leader has data (interpolated in the same way, with the same 5 s rule). Only the minimum distance of the pair is kept (time, distance and altitude difference at that time), as the assignment says |
| Radar (TWR and TMA) | infringement if the distance < 3 NM; operational loss of separation if, in addition, the altitude difference < 1000 ft (in TMA, at the time of the minimum) |
| Wake | minimum distance from the wake table, leader → follower (WAKE column). TWR: infringement by distance and by time separately (time between departures = ATOT difference; Heavy → Heavy has no time) and overall if either fails. TMA: distance only. Combination not in the table: `NA`. Operational loss as in radar |
| LoA (TWR only) | minimum from the LoA table with the ENGINE_CLASS of the two. "Same SID" = same runway and same non-empty SAME_SID_GROUP or exactly the same SID; otherwise different SID (two different runways, no SID, or a SID outside the tables that is not the same). Infringement if the TWR distance < minimum |

If the altitude of one of the two is not known, the altitude difference is empty and there is no operational
loss.

Percentages are computed over all the pairs with data of both aircraft (523 in the full day, 119 in
04:00-08:00). The pairs whose leader had already left the zone at the TWR detection (`LEADER_OUT_TWR`) are
well separated and count as "no infringement". The summary also says in how many pairs the TWR distance could
be measured (407 in the full day, 101 in 04:00-08:00) and in how many the wake separation applies (40 in the
full day). Full day: radar TWR 2 and TMA 3 infringements, wake TWR 2 (by time), LoA 48 (9.2 %); 04:00-08:00:
LoA 7 (5.9 %) and nothing else. The statistics of the distances (mean, variance, standard deviation, P95,
minimum and maximum) and their grouping are in the dashboard and in the report.

Wake table (TWR distance and time; TMA the same distances, no time):

| Leader → follower | Heavy | Medium | Light |
| --- | --- | --- | --- |
| Super Heavy | 6 NM (2 min) | 7 NM (3 min) | 8 NM (3 min) |
| Heavy | 4 NM (no time) | 5 NM (2 min) | 6 NM (2 min) |
| Medium | n/a | n/a | 5 NM (2 min) |

LoA table, same SID / different SID (NM):

| Leader → follower | HP | R | LP | NR+ | NR- | NR |
| --- | --- | --- | --- | --- | --- | --- |
| HP | 5 / 3 | 5 / 3 | 5 / 3 | 3 / 3 | 3 / 3 | 3 / 3 |
| R | 7 / 5 | 5 / 3 | 5 / 3 | 3 / 3 | 3 / 3 | 3 / 3 |
| LP | 8 / 6 | 6 / 4 | 5 / 3 | 3 / 3 | 3 / 3 | 3 / 3 |
| NR+ | 11 / 8 | 9 / 6 | 9 / 6 | 5 / 3 | 3 / 3 | 3 / 3 |
| NR- | 9 / 9 | 9 / 9 | 9 / 9 | 9 / 6 | 5 / 3 | 3 / 3 |
| NR | 9 / 9 | 9 / 9 | 9 / 9 | 9 / 9 | 9 / 9 | 5 / 3 |

`separations.csv`, one row per pair. Columns: LEADER_CALLSIGN, FOLLOWER_CALLSIGN, RUNWAY (that of the
follower, where the TWR zone is measured), LEADER_RUNWAY, FOLLOWER_RUNWAY, LEADER_ATOT,
FOLLOWER_ATOT, TWR_TIME, TWR_DIST_NM, TWR_ALT_DIFF_FT, TMA_MIN_TIME, TMA_MIN_DIST_NM, TMA_ALT_DIFF_FT,
INC_RADAR_TWR, LOSS_RADAR_TWR, INC_RADAR_TMA, LOSS_RADAR_TMA, TIME_BETWEEN_DEP_S, WAKE_MIN_TIME_S,
WAKE_MIN_DIST_NM, INC_WAKE_TWR_DIST, INC_WAKE_TWR_TIME, INC_WAKE_TWR, LOSS_WAKE_TWR, INC_WAKE_TMA, LOSS_WAKE_TMA,
LOA_MIN_DIST_NM, SAME_SID, INC_LOA, LEADER_WAKE, FOLLOWER_WAKE, LEADER_ENGINE, FOLLOWER_ENGINE, LEADER_SID,
FOLLOWER_SID, LEADER_TYPE, FOLLOWER_TYPE, LEADER_OUT_TWR. The wake columns are `True`, `False` or `NA`.

`separation_samples.csv` (for the dashboard), one row per distance sample of each pair: LEADER_CALLSIGN,
FOLLOWER_CALLSIGN, RUNWAY, ZONE (TWR or TMA), TIME, DIST_NM, ALT_DIFF_FT.

### `departures_without_radar.csv`

The flight plans of the period that have no radar detection at all (CALLSIGN, ATOT, RUNWAY). They cannot
be analysed and the dashboard cannot see them, so it uses this file to warn how many are missing. With the
radar of the whole day it only has the header in every period.

## Dashboard

Interactive dashboard made with Dash and Plotly. It **only reads** the CSV files of `resultados/<period>/`:
it does not compute anything. All its texts are in English; the code is in Spanish like the rest.

```
python -m dashboard.app
```

### Layout

- **Header:** a small radar scope as logo, title, period selector (a list with Full day, the main period and
  the one selected at the start, and the six 4-hour slots, 00:00-04:00 to 20:00-24:00; a period without
  results is disabled and a warning says so), the UTC hours of the selected period and the source of the
  data, with the hours covered by the radar detections of the period. Only if some departures of the period
  have no radar data (`departures_without_radar.csv` has rows) it adds how many are not shown; with the data
  of the test day it never happens.
- **Filters** (left panel, they affect every page): runway (RWY 24L and RWY 06R tick boxes; with both
  unticked no departure matches), ATOT time range (UTC), "Airline (callsign prefix)" (first 3 letters of the
  callsign), aircraft type, wake category and SID (an empty list means all), with a "Reset filters" button
  and the number of departures that match. The time range of each period is the one of its definition
  (04:00-08:00 for the 04-08 period, as in `main.py`). Tables of one departure keep the departures that
  match; a pair of consecutive departures is kept when its **follower** matches, because the separation is
  measured on the follower. Every figure of every page comes from the same filtered tables, so the numbers
  agree between pages (in the full day: 524 departures and 523 pairs; in 04:00-08:00: 120 and 119). When no
  departure matches, every page says so and asks to reset the filters.
- **Counts:** every relevant count is shown with its percentage, in the indicators, the tables and the
  tooltips of the bar charts.
- **Tabs:** Overview, Live replay, Be the controller, 3D view, Separations, Turn 24L, NADP 24L, Threshold,
  Flight explorer and Methodology.

### Pages

| Page | Content |
| --- | --- |
| Overview | four large indicators (departures, pairs analysed, LoA infringements, closest pair) and a row with the rest (radar and wake infringements, operational losses, NADP 1 / 2, turns in the 402-500 ft window, R-234 (DVOR BCN) crossings, median altitude at the DER); "Briefing": up to four numbered sentences that sum up the period with the current filters (busiest hour and 10 minutes, most infringed minimum, closest pair, turns in the window); map of all the trajectories by runway; "Timeline": departures every 10 minutes with a mark for each infringing pair (clicking a mark opens Live replay at that moment); departures per hour, infringements by separation type, donuts of the departures by runway and of the pairs that comply with each minimum |
| Live replay | replay of the period, with a large UTC clock. On the map each departure moves with its callsign, altitude and the tail of its last 2 minutes, and every pair of consecutive departures in the air at the same time is joined by a line with its live distance (green: separated, amber: below its wake minimum, red: below 3 NM). The "Map" / "Radar scope" buttons change the map for a radar scope (`assets/radar.js`): range rings around DVOR BCN, the runway and R-234, a rotating beam and an echo of each aircraft with its label (callsign, altitude in hundreds of feet and IAS), with the same clock as the map. Play / pause, speed (1× to 120×), time bar, "previous / next event" and a list of events to jump to (infringements, the closest pair, turns before 402 ft); live indicators (aircraft in the air, departures so far, closest pair, events passed). "Flight strips": one strip per aircraft in the air, newest on top, with callsign, type, wake, SID, runway, ATOT, altitude, IAS, phase and a bar that fills up to 6000 ft; clicking a strip, an aircraft or an echo makes the camera follow it. "Pairs in the air": live distance, altitude difference, minimum and status of each pair, closest first. A pop-up alert shows when a pair goes below its minimum after 0.5 NM from the DER. Vertical profile (distance from the DER against altitude, with 402, 500, 800, 3000 and 6000 ft). Keyboard shortcuts, listed below the controls: Space play / pause, ← → previous / next event, 1-5 speed, V map / radar scope, F follow the latest departure, Esc stop following. The animation runs in the browser (`assets/replay.js`): positions are interpolated linearly between detections, as in `interpolacion.py`. The official infringements are those of the Separations page |
| Be the controller | mini-game with the real pairs of the period measured in the TWR zone: the leader and the follower are shown as flight strips (type, wake category, engine class, SID, ATOT, runway), with the time between take-offs and whether they fly the same SID group, but not the distance. Two questions: which minimum applies in the TWR zone (3 to 9 NM, the largest of radar, wake and LoA) and whether any minimum was infringed. "Check" reveals the answer with its explanation (each minimum and the measured distance) and adds one point per right answer; the round is then closed (answers and Check disabled) until "Next pair". Half of the rounds are infringing pairs. Score board with points, rounds, accuracy, streak and best streak (kept while the dashboard is open; "Reset score" sets it to zero) and a button to watch the pair in Live replay |
| 3D view | every trajectory in 3D (east, north and altitude, in the stereographic plane of the analysis), coloured by runway, NADP, start of the turn or wake category, with the runway, DVOR BCN and R-234 (DVOR BCN) on the ground; with the start of the turn, the 402 and 500 ft planes over the end of the 24L and the point where each turn starts; a flight can be highlighted |
| Separations | pairs analysed, LoA infringements, closest distance and pairs with wake separation; summary table (radar / wake / LoA × TWR and TMA infringements and operational losses, "x of N (p %)", green if 0, red if not, n/a where it does not apply); donuts of compliance with each minimum; TWR and TMA distance histograms with the 3 NM line; time between departures against TWR distance; LoA compliance by engine class and SID (horizontal bars, "x of N"); statistics of the TWR distance and of the minimum TMA distance (mean, variance, standard deviation, P95, minimum and maximum) and infringing pairs, for all the pairs and by group, with a selector: wake pair, same / different SID, follower airline, follower aircraft type, SID pair or runways (the 10 groups with more pairs and the rest in "Others"); table of pairs with the runway of each aircraft; map and distance over time of the pair clicked in the table, with a button that opens the Live replay just before the pair |
| Turn 24L | turns detected, % in the 402-500 ft window of the SID chart (with the early and late ones), % started below 500 ft, median altitude, R-234 (DVOR BCN) crossings, median radial; map of the starts of turn (Early / In window / Late) with DVOR BCN and R-234 (DVOR BCN); histograms of the altitude (402 and 500 ft lines) and of the radial (234 line); donuts of the window and of the detection method; altitude by SID (one box per SID); sensitivity table (why 3° and 2°); table of departures |
| NADP 24L | % NADP 1 / NADP 2, threshold (15 kt), median IAS at 800 and 3000 ft, NA; histogram of the IAS difference with the threshold and the two zones; IAS at 800 ft against IAS at 3000 ft with the diagonal; NADP by airline, by aircraft type and by SID (the 10 with most departures and the rest in "Others"; "x of N" = departures flying NADP 1 of the total); donut NADP 1 / NADP 2 / NA; "Try another threshold": a slider that classifies the departures again with another threshold (0 to 40 kt), with the histogram and the share of NADP 1 for every threshold; sensitivity table; table |
| Threshold | statistics table of both runways (departures, aircraft inside the polygon / total, median, P95, P99, mean, number and percentage never inside, mean 1 s samples inside); altitude and IAS by SID, airline or aircraft type (median, P95, mean; selector); runway selector; indicators, altitude histogram (80 ft steps) and IAS histogram; altitude by SID (one box per SID); close-up map of the DER with the THR polygon, the DER line and the sample taken of each departure; "Try another polygon width": a slider with the half-width of the polygon (10 to 150 m) that gives the departures of each runway never inside, with the curve of % never inside for every width and the histogram of THR_MIN_LATERAL_M; table |
| Flight explorer | searchable list of flights; flight data (type, wake, engine class, SID and whether it was deduced, ATOT, NADP, threshold, start of turn, R-234, pairs with infringement); map of the trajectory with the key points (threshold, start of turn, 800 ft, 3000 ft); altitude and IAS profiles with the same points; "How the start of the turn is found": RA, change of TTA and heading against time with the ±3° bands and the start found; a button opens the Live replay just before the departure |
| Methodology | data used with the table of the decoding of each `.ast` file (decoding_summary.csv), preparation (callsign, SID, altitude, projection, interpolation to 1 s), separations (with the wake and LoA tables), start of turn, NADP, threshold (with the corners of the polygon) and limitations |

In the charts by SID (altitude at the start of the turn and over the threshold), each box joins the SIDs with the same
name, without number and letter (`OLOXO1C` and `OLOXO` are `OLOXO`), when the name is one of the 16 known SID names
listed above. Any other SID keeps its full name (for example `LEBL1W`, written in two flight plans).

Every chart has a clear title, axes with units and a one-line subtitle on how to read it; the reference
lines (3 NM, LoA minimum, wake minimum, 402 and 500 ft, NADP threshold, R-234) are drawn and labelled.
Technical terms (TWR, TMA, DER, LoA, NADP, R-234 and others) are underlined with dots and show their
definition when the mouse is over them. The indicator cards count up to their value when they appear; an
indicator of an infringement has a red border (and a badge "Infringement" or "OK" when its label does not
already say it). Tables can be
sorted, filtered and exported to CSV; long texts wrap and the whole text shows on hover. A table that is
wider than its card (only with many columns on a small screen) shows a horizontal scroll bar below it.

### Look

- Dark control-room theme, close to the Project 2 application (cyan accent #3FD0DC), with Bahnschrift for
  titles and a monospaced font for the figures.
- Fixed colours with meaning everywhere: RWY 24L blue and RWY 06R orange; compliant green and infringement
  red, always with a text or a shape as well (OK / Infringement, circle / cross); NADP 1 lilac and NADP 2
  yellow. All texts have a WCAG contrast of at least 4.5:1.
- Maps: CARTO tiles (no token needed), centred on LEBL with the runway drawn. Without internet the map
  background cannot be loaded: the page shows a warning and draws the data on a plain background.
- Checked at 1366×768 and 1920×1080.
