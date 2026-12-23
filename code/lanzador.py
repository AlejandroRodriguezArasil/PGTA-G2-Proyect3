"""
lanzador.py

Programa del ejecutable LEBLDeparturesAnalysis.exe (crear_exe.bat lo genera a partir de este fichero).
Abre una ventana sencilla (tkinter, biblioteca estándar de Python) con el mismo tema oscuro del dashboard:
    1. Primer paso, en un recuadro resaltado con el color de acento: la carpeta de los ficheros ASTERIX (.ast),
       que en la entrega están en "Asterix files - Radar data", al lado del .exe. Si esa carpeta
       está, se usa esa; si no, no hay ninguna carpeta elegida ("No folder selected"). Con el botón
       "Choose folder…" se elige la carpeta: la ventana enseña su ruta y cuántos .ast tiene (en verde) o, si no
       tiene ninguno, un aviso en ámbar. Así la ventana nunca enseña una ruta que no existe. Sin .ast el
       análisis se puede hacer igual con los datos de radar que lleva el programa (decodificados con este
       mismo software a partir de los seis .ast del día de prueba), y el texto de debajo de "Run analysis" lo
       dice antes de empezar.
    2. Botón "Run analysis": en segundo plano (para que la ventana no se quede congelada) decodifica los .ast
       (main.decodificar_asterix), lee los datos y calcula cada periodo (main.cargar_datos y
       main.calcular_periodo), con una barra de progreso y el paso actual (cada fichero y cada periodo).
    3. Botón "Open dashboard": se activa al acabar; arranca el servidor del dashboard y lo abre en el navegador.
La ventana de la consola sigue detrás con el detalle de los cálculos y los errores. Al cerrar la ventana se
para todo (también el dashboard). Los textos de la ventana están en inglés.

También se puede ejecutar sin el .exe: python lanzador.py (desde la carpeta code).
"""

import logging
import os
import queue
import sys
import threading
import traceback
import tkinter as tk
from tkinter import filedialog
from tkinter import ttk

import main
from dashboard import estilo
from funciones import asterix

NOMBRE_CARPETA_AST = "Asterix files - Radar data"

# Carpeta en la que se busca la de los .ast: la del .exe o, al ejecutar el código, la de encima de code
# (la carpeta de la entrega, donde está el .exe)
if getattr(sys, "frozen", False):
    CARPETA_PROGRAMA = os.path.dirname(sys.executable)
else:
    CARPETA_PROGRAMA = os.path.dirname(main.CARPETA_CODIGO)

# Registro del servidor web del dashboard: por defecto escribe en la consola una línea por cada petición del
# navegador; así solo escribe los errores
REGISTRO_SERVIDOR = "werkzeug"

# Cada cuánto mira la ventana los mensajes del cálculo en segundo plano (ms) y cuánto espera a abrir el
# navegador después de arrancar el servidor (ms)
INTERVALO_MENSAJES_MS = 100
ESPERA_NAVEGADOR_MS = 1500

# Tipos de mensaje del cálculo a la ventana
MENSAJE_PASO = "paso"
MENSAJE_FIN = "fin"
MENSAJE_ERROR = "error"

# Pasos que no son ni ficheros ni periodos: leer los datos y preparar el dashboard
PASOS_EXTRA = 2


class Ventana:
    """Ventana del programa: carpeta de los .ast, botón de cálculo, progreso y botón del dashboard."""

    def __init__(self):
        """Crea la ventana con sus textos, botones y barra de progreso."""
        self.raiz = tk.Tk()
        self.raiz.title("LEBL departures analysis")
        self.raiz.configure(bg=estilo.FONDO, padx=estilo.MARGEN_VENTANA, pady=estilo.MARGEN_VENTANA)
        self.raiz.geometry(str(estilo.ANCHO_VENTANA) + "x" + str(estilo.ALTO_VENTANA))
        self.raiz.resizable(False, False)

        # Carpeta de los .ast: la de al lado del programa si existe; si no, ninguna (None) hasta que se elija
        carpeta_por_defecto = os.path.join(CARPETA_PROGRAMA, NOMBRE_CARPETA_AST)
        if os.path.isdir(carpeta_por_defecto):
            self.carpeta = carpeta_por_defecto
        else:
            self.carpeta = None
        self.cola = queue.Queue()
        self.dashboard = None             # el módulo dashboard.app, cuando ya está preparado
        self.servidor_en_marcha = False

        self.crear_estilos()
        self.crear_controles()
        self.mostrar_carpeta()

    # --- Aspecto ---------------------------------------------------------------

    def crear_estilos(self):
        """Estilo de la barra de progreso (ttk), con los colores del dashboard."""
        estilos = ttk.Style(self.raiz)
        estilos.theme_use("clam")
        estilos.configure("Barra.Horizontal.TProgressbar", troughcolor=estilo.TARJETA_ELEVADA,
                          background=estilo.PRINCIPAL, bordercolor=estilo.BORDE,
                          lightcolor=estilo.PRINCIPAL, darkcolor=estilo.PRINCIPAL)

    def etiqueta(self, texto, color, tamano, negrita=False, padre=None):
        """
        Etiqueta de texto. Sin 'padre' va sobre el fondo de la ventana; con 'padre' (el recuadro del primer
        paso) va sobre el fondo de ese recuadro y con el ancho de texto de dentro.
        """
        peso = "normal"
        if negrita:
            peso = "bold"
        fondo = estilo.FONDO
        ancho_texto = estilo.ANCHO_TEXTO_VENTANA
        if padre is None:
            padre = self.raiz
        else:
            fondo = estilo.TARJETA
            ancho_texto = estilo.ANCHO_TEXTO_RECUADRO
        return tk.Label(padre, text=texto, bg=fondo, fg=color, anchor="w", justify="left",
                        font=(estilo.FUENTE_VENTANA, tamano, peso), wraplength=ancho_texto)

    def boton(self, texto, orden, principal, padre=None):
        """Botón plano: el principal con el color de acento y los demás con el de las tarjetas."""
        fondo = estilo.TARJETA_ELEVADA
        letra = estilo.TEXTO
        if principal:
            fondo = estilo.PRINCIPAL
            letra = estilo.TEXTO_SOBRE_PRINCIPAL
        if padre is None:
            padre = self.raiz
        return tk.Button(padre, text=texto, command=orden, bg=fondo, fg=letra, activebackground=fondo,
                         activeforeground=letra, disabledforeground=estilo.TEXTO_SUAVE, relief="flat",
                         padx=estilo.ESPACIO_VENTANA, pady=estilo.ESPACIO_VENTANA // 2, cursor="hand2",
                         font=(estilo.FUENTE_VENTANA, estilo.TAMANO_TEXTO_VENTANA, "bold"))

    def crear_controles(self):
        """Coloca los textos, los botones y la barra de progreso, de arriba abajo."""
        separacion = (0, estilo.ESPACIO_VENTANA)
        self.etiqueta("Departures of LEBL, RWY 24L and 06R", estilo.TEXTO,
                      estilo.TAMANO_TITULO_VENTANA, True).pack(fill="x")
        self.etiqueta("Separations, start of the turn, NADP and threshold from ASTERIX CAT048 radar data.",
                      estilo.TEXTO_SECUNDARIO, estilo.TAMANO_TEXTO_VENTANA).pack(fill="x", pady=separacion)

        # Primer paso, que tiene que destacar: un recuadro con borde y título del color de acento, con la
        # explicación, el botón para elegir la carpeta y lo que se ha encontrado en ella
        recuadro = tk.Frame(self.raiz, bg=estilo.TARJETA, padx=estilo.ESPACIO_VENTANA, pady=estilo.ESPACIO_VENTANA,
                            highlightthickness=estilo.GROSOR_BORDE_RECUADRO, highlightbackground=estilo.PRINCIPAL,
                            highlightcolor=estilo.PRINCIPAL)
        recuadro.pack(fill="x", pady=separacion)
        self.etiqueta("Step 1 · Choose the folder with the ASTERIX data", estilo.PRINCIPAL,
                      estilo.TAMANO_PASO_VENTANA, True, recuadro).pack(fill="x")
        self.etiqueta("The folder must contain the six .ast files of the test day. The delivery has them in \""
                      + NOMBRE_CARPETA_AST + "\", next to this program.", estilo.TEXTO_SECUNDARIO,
                      estilo.TAMANO_TEXTO_VENTANA, False, recuadro).pack(fill="x", pady=separacion)
        self.boton_carpeta = self.boton("Choose folder…", self.elegir_carpeta, True, recuadro)
        self.boton_carpeta.pack(anchor="w", pady=separacion)
        self.texto_carpeta = self.etiqueta("", estilo.TEXTO_SECUNDARIO, estilo.TAMANO_TEXTO_VENTANA, False,
                                           recuadro)
        self.texto_carpeta.pack(fill="x")
        self.texto_ficheros = self.etiqueta("", estilo.TEXTO_SECUNDARIO, estilo.TAMANO_TEXTO_VENTANA, True,
                                            recuadro)
        self.texto_ficheros.pack(fill="x")

        self.boton_calcular = self.boton("Run analysis", self.empezar, True)
        self.boton_calcular.pack(anchor="w", pady=separacion)
        self.barra = ttk.Progressbar(self.raiz, style="Barra.Horizontal.TProgressbar", mode="determinate",
                                     length=estilo.LARGO_BARRA_PROGRESO)
        self.barra.pack(fill="x")
        self.texto_paso = self.etiqueta("", estilo.TEXTO_SECUNDARIO, estilo.TAMANO_TEXTO_VENTANA)
        self.texto_paso.pack(fill="x", pady=separacion)

        self.boton_dashboard = self.boton("Open dashboard", self.abrir_dashboard, True)
        self.boton_dashboard.configure(state="disabled", bg=estilo.TARJETA_ELEVADA)
        self.boton_dashboard.pack(anchor="w")

    # --- Carpeta de los .ast ---------------------------------------------------

    def mostrar_carpeta(self):
        """
        Escribe la carpeta elegida y cuántos .ast tiene (en verde) o, si no tiene ninguno, un aviso en ámbar.
        Debajo de "Run analysis" dice qué datos de radar se van a usar: si no hay .ast, que se usarán los ya
        decodificados que lleva el programa (así queda claro antes de empezar).
        """
        numero = 0
        if self.carpeta is None:
            self.texto_carpeta.configure(text="No folder selected")
            self.texto_ficheros.configure(text="")
        else:
            self.texto_carpeta.configure(text=self.carpeta)
            numero = len(asterix.ficheros_ast(self.carpeta))
            if numero > 0:
                self.texto_ficheros.configure(text=str(numero) + " .ast files found", fg=estilo.CUMPLE)
            else:
                self.texto_ficheros.configure(text="No .ast files in this folder. Choose the folder that "
                                                   "contains the ASTERIX files.", fg=estilo.ATENCION_TEXTO)
        if numero > 0:
            self.texto_paso.configure(text="Press Run analysis to decode the .ast files and compute the results.",
                                      fg=estilo.TEXTO_SECUNDARIO)
        else:
            self.texto_paso.configure(text="No .ast files selected: the radar data already decoded from the six "
                                           ".ast files will be used.", fg=estilo.AVISO_TEXTO)

    def elegir_carpeta(self):
        """Ventana de selección de carpeta; si se cancela, se queda la que había (o ninguna)."""
        elegida = filedialog.askdirectory(parent=self.raiz, title="Folder with the ASTERIX .ast files",
                                          initialdir=CARPETA_PROGRAMA)
        if elegida != "":
            self.carpeta = os.path.normpath(elegida)
            self.mostrar_carpeta()

    # --- Cálculo en segundo plano ----------------------------------------------

    def empezar(self):
        """Desactiva los botones y lanza el cálculo en otro hilo (la ventana sigue respondiendo)."""
        self.boton_calcular.configure(state="disabled", bg=estilo.TARJETA_ELEVADA)
        self.boton_carpeta.configure(state="disabled")
        self.texto_paso.configure(fg=estilo.TEXTO_SECUNDARIO)
        hilo = threading.Thread(target=self.calcular, daemon=True)
        hilo.start()
        self.raiz.after(INTERVALO_MENSAJES_MS, self.leer_mensajes)

    def avisar(self, tipo, texto, hechos=0, total=1):
        """Manda un mensaje del hilo del cálculo a la ventana (tkinter solo se puede tocar desde su hilo)."""
        self.cola.put((tipo, texto, hechos, total))

    def calcular(self):
        """
        Lo que hace el hilo del cálculo: decodificar (si hay .ast), leer los datos, calcular cada periodo y
        preparar el dashboard. Los errores se escriben en la consola y se avisan en la ventana.
        """
        try:
            rutas = asterix.ficheros_ast(self.carpeta)
            total = len(rutas) + len(main.PERIODOS) + PASOS_EXTRA
            carpeta_radar = main.CARPETA_RADAR
            if len(rutas) > 0:
                def informar(numero, total_ficheros, nombre):
                    """Enseña en la ventana qué fichero .ast se está decodificando."""
                    self.avisar(MENSAJE_PASO, "Decoding " + nombre + " (file " + str(numero + 1) + " of "
                                + str(total_ficheros) + ")", numero, total)
                main.decodificar_asterix(self.carpeta, main.CARPETA_RADAR_DECODIFICADO, informar)
                carpeta_radar = main.CARPETA_RADAR_DECODIFICADO
            elif self.carpeta is None:
                print("No folder selected: using the radar data included in the program "
                      "(decoded with this same software).")
            else:
                print("No .ast files in " + self.carpeta + ": using the radar data included in the program "
                      "(decoded with this same software).")
            hechos = len(rutas)

            self.avisar(MENSAJE_PASO, "Reading the radar data and the flight plans", hechos, total)
            print("Results folder: " + main.CARPETA_RESULTADOS)
            radar, planes = main.cargar_datos(carpeta_radar)
            if radar is None:
                self.avisar(MENSAJE_ERROR, "There is no radar data: the analysis cannot be computed.")
                return
            hechos = hechos + 1

            for nombre_periodo, inicio_s, fin_s in main.PERIODOS:
                self.avisar(MENSAJE_PASO, "Computing period " + nombre_periodo, hechos, total)
                main.calcular_periodo(nombre_periodo, inicio_s, fin_s, radar, planes)
                hechos = hechos + 1

            # El dashboard se importa aquí, después de calcular, porque al importarlo ya mira qué periodos
            # tienen resultados (la primera vez que se abre el .exe todavía no hay ninguno)
            self.avisar(MENSAJE_PASO, "Preparing the dashboard", hechos, total)
            from dashboard import app
            self.dashboard = app
            texto_fin = "Done. Results saved in " + main.CARPETA_RESULTADOS
            if len(rutas) == 0:
                texto_fin = texto_fin + " (with the radar data included in the program)"
            self.avisar(MENSAJE_FIN, texto_fin + ".", total, total)
        except Exception as error:
            traceback.print_exc()
            self.avisar(MENSAJE_ERROR, "Error: " + str(error) + " (details in the console window).")

    def leer_mensajes(self):
        """Lee los mensajes del cálculo y actualiza la barra y el texto; se vuelve a llamar hasta el final."""
        seguir = True
        while not self.cola.empty():
            tipo, texto, hechos, total = self.cola.get()
            if tipo == MENSAJE_ERROR:
                # Se vuelven a activar los botones para poder elegir otra carpeta y repetir el cálculo
                self.texto_paso.configure(text=texto, fg=estilo.INCUMPLE)
                self.boton_calcular.configure(state="normal", bg=estilo.PRINCIPAL)
                self.boton_carpeta.configure(state="normal")
                seguir = False
                continue
            self.barra.configure(maximum=total, value=hechos)
            self.texto_paso.configure(text=texto)
            if tipo == MENSAJE_FIN:
                self.texto_paso.configure(fg=estilo.CUMPLE)
                self.boton_dashboard.configure(state="normal", bg=estilo.PRINCIPAL)
                seguir = False
        if seguir:
            self.raiz.after(INTERVALO_MENSAJES_MS, self.leer_mensajes)

    # --- Dashboard ---------------------------------------------------------------

    def abrir_dashboard(self):
        """
        La primera vez arranca el servidor del dashboard en otro hilo y abre el navegador cuando ya escucha;
        las siguientes veces solo abre el navegador.
        """
        if not self.servidor_en_marcha:
            logging.getLogger(REGISTRO_SERVIDOR).setLevel(logging.ERROR)
            hilo = threading.Thread(target=self.dashboard.servir, daemon=True)
            hilo.start()
            self.servidor_en_marcha = True
            direccion = "http://" + self.dashboard.HOST + ":" + str(self.dashboard.PUERTO)
            print("Dashboard: " + direccion + " (close the program window to stop it)")
            self.texto_paso.configure(text="Dashboard running at " + direccion + ". Close this window to stop it.")
            self.raiz.after(ESPERA_NAVEGADOR_MS, self.dashboard.abrir_navegador)
        else:
            self.dashboard.abrir_navegador()

    def mostrar(self):
        """Abre la ventana; el programa sigue hasta que se cierra."""
        self.raiz.mainloop()


def lanzar():
    """Abre la ventana del programa."""
    Ventana().mostrar()


if __name__ == "__main__":
    lanzar()
