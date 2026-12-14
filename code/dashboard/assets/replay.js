/*
 * replay.js
 *
 * Motor de la página Live replay. Lo carga Dash solo (todo lo que hay en assets/ se carga en la página).
 *
 * Python (dashboard/repeticion.py) deja en un dcc.Store las detecciones de cada despegue, las parejas de
 * despegues consecutivos y los eventos del día. Este fichero, en el navegador, cada 200 ms:
 *   1. avanza el reloj de la repetición (tiempo real x velocidad elegida);
 *   2. calcula dónde está cada avión a esa hora, interpolando en línea recta entre sus dos detecciones
 *      (como interpolacion.py: posición lineal, altitud lineal, IAS la de la detección anterior);
 *   3. mide la distancia entre las parejas que están en el aire a la vez y la compara con su mínima;
 *   4. mueve los puntos del mapa y del perfil vertical y devuelve el reloj y los paneles.
 * Se hace aquí y no en Python porque así no hay una petición al servidor en cada fotograma.
 *
 * Las figuras (mapa y perfil) las crea Python una sola vez, con todas sus trazas ya preparadas pero vacías
 * (TRAZAS_MAPA y TRAZAS_PERFIL dicen en qué orden). En cada fotograma aquí solo se cambian los puntos de
 * esas trazas con Plotly.restyle, sin volver a dibujar el resto (la pista, el fondo, las trayectorias del
 * día). Devolver la figura entera a Dash en cada fotograma obliga al mapa a rehacerlo todo y se queda atrás.
 *
 * Todo el estado (hora, si está en marcha, velocidad) va en otro dcc.Store, así que si se cambia de
 * pestaña y se vuelve, la repetición sigue donde estaba.
 */

(function () {
    "use strict";

    // --- Constantes (las mismas que en estilo.py y replay.py) ---
    var COLOR_PISTA = {"24L": "#4D9CFF", "06R": "#FFA23A"};
    var COLOR_TEXTO = "#E2E9F2";

    var MINIMA_RADAR_NM = 3;
    var ESTELA_S = 120;            // segundos de cola que se dibujan detrás de cada avión
    var LARGO_MORRO_NM = 0.7;      // largo de la rayita que marca hacia dónde va cada avión
    var NM_POR_GRADO = 60;         // 1 minuto de arco de latitud = 1 NM
    var PASO_MS_MAXIMO = 1000;     // si la pestaña se queda en segundo plano, no se da un salto enorme
    var SEGUNDOS_EVENTO_VISIBLE = 90;   // el último evento se enseña debajo del reloj durante 90 s

    // Orden de las trazas que se mueven, tal como las crea replay.py (van después de las fijas). Hay que
    // mantenerlo igual en los dos ficheros.
    var TRAZAS_MAPA = ["cola_24L", "cola_06R", "linea_bien", "linea_estela", "linea_mal", "morros",
                       "aviones_24L", "aviones_06R", "rotulo_bien", "rotulo_estela", "rotulo_mal"];
    var TRAZAS_PERFIL = ["cola_24L", "cola_06R", "puntos"];

    // Mientras el navegador está dibujando un fotograma no se le manda otro: se guarda el último que ha
    // llegado y se dibuja al acabar. Así, en un ordenador lento la animación va a saltos pero nunca se
    // queda atrás, y al pausar siempre se ve el último fotograma.
    var dibujando = {"rep-mapa": false, "rep-perfil": false};
    var pendiente = {"rep-mapa": null, "rep-perfil": null};

    // ---------------------------------------------------------------------
    // Utilidades
    // ---------------------------------------------------------------------

    // "hh:mm:ss" de unos segundos desde medianoche
    function textoHora(segundos) {
        var total = Math.max(0, Math.floor(segundos));
        var h = Math.floor(total / 3600);
        var m = Math.floor((total % 3600) / 60);
        var s = total % 60;
        return String(h).padStart(2, "0") + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
    }

    // Búsqueda binaria de la última detección con hora <= t (las horas de un vuelo están ordenadas)
    function anterior(horas, t) {
        var bajo = 0;
        var alto = horas.length - 1;
        while (bajo < alto) {
            var medio = Math.ceil((bajo + alto) / 2);
            if (horas[medio] <= t) {
                bajo = medio;
            } else {
                alto = medio - 1;
            }
        }
        return bajo;
    }

    // Último valor no vacío hasta la posición i (la IAS se mantiene constante entre detecciones)
    function ultimoValido(valores, i) {
        for (var j = i; j >= 0; j--) {
            if (valores[j] !== null) {
                return valores[j];
            }
        }
        return null;
    }

    // Dónde está un vuelo a la hora t, o null si a esa hora no está en el aire (antes de su primera
    // detección o después de la última)
    function posicion(vuelo, t) {
        var horas = vuelo.t;
        var n = horas.length;
        if (t < horas[0] || t > horas[n - 1]) {
            return null;
        }
        var i = anterior(horas, t);
        var j = Math.min(i + 1, n - 1);
        var f = 0;
        if (j > i) {
            f = (t - horas[i]) / (horas[j] - horas[i]);
        }
        function mezcla(lista) {
            if (lista[i] === null || lista[j] === null) {
                return lista[i];
            }
            return lista[i] + f * (lista[j] - lista[i]);
        }
        // Rumbo de la trayectoria (no el HDG del BDS): el del tramo entre las dos detecciones. En el plano
        // estereográfico x va hacia el este e y hacia el norte, así que el rumbo es atan2(dx, dy).
        var k = (j > i) ? i : Math.max(0, i - 1);
        var rumbo = Math.atan2(vuelo.x[k + 1] - vuelo.x[k], vuelo.y[k + 1] - vuelo.y[k]);
        return {
            lat: mezcla(vuelo.lat), lon: mezcla(vuelo.lon), x: mezcla(vuelo.x), y: mezcla(vuelo.y),
            alt: mezcla(vuelo.alt), dist: mezcla(vuelo.dist), ias: ultimoValido(vuelo.ias, i),
            rumbo: rumbo, indice: i
        };
    }

    // Punto a 'nm' millas en la dirección 'rumbo' (radianes) desde (lat, lon). En distancias tan cortas
    // basta con tratar la Tierra como plana.
    function desplazar(lat, lon, rumbo, nm) {
        var dLat = (nm * Math.cos(rumbo)) / NM_POR_GRADO;
        var dLon = (nm * Math.sin(rumbo)) / (NM_POR_GRADO * Math.cos(lat * Math.PI / 180));
        return [lat + dLat, lon + dLon];
    }

    // Estado de una pareja según su distancia: por debajo de 3 NM (radar), por debajo de su mínima de
    // estela o separada
    function estadoPareja(distancia, estela) {
        if (distancia < MINIMA_RADAR_NM) {
            return "mal";
        }
        if (estela !== null && distancia < estela) {
            return "estela";
        }
        return "bien";
    }

    // Puntos vacíos de una traza (lo que se le cambia en cada fotograma)
    function puntosVacios(geografica) {
        if (geografica) {
            return {lat: [], lon: [], text: [], hovertext: []};
        }
        return {x: [], y: [], text: [], hovertext: [], colores: []};
    }

    // ---------------------------------------------------------------------
    // Un fotograma: dónde está todo a la hora t
    // ---------------------------------------------------------------------

    function fotograma(datos, t) {
        var vuelos = datos.vuelos;
        var mapa = {};
        TRAZAS_MAPA.forEach(function (nombre) { mapa[nombre] = puntosVacios(true); });
        var perfil = {};
        TRAZAS_PERFIL.forEach(function (nombre) { perfil[nombre] = puntosVacios(false); });

        var porIndice = {};
        var filasAviones = [];
        var despegados = 0;

        for (var v = 0; v < vuelos.length; v++) {
            var vuelo = vuelos[v];
            if (vuelo.t[0] <= t) {
                despegados++;
            }
            var p = posicion(vuelo, t);
            if (p === null) {
                continue;
            }
            porIndice[v] = p;
            var pista = (vuelo.pista === "06R") ? "06R" : "24L";

            // Cola: las detecciones de los últimos ESTELA_S segundos y la posición actual. Entre un avión y
            // otro se pone null para que la línea se corte.
            var cola = mapa["cola_" + pista];
            var colaPerfil = perfil["cola_" + pista];
            for (var i = 0; i <= p.indice; i++) {
                if (vuelo.t[i] >= t - ESTELA_S) {
                    cola.lat.push(vuelo.lat[i]);
                    cola.lon.push(vuelo.lon[i]);
                    colaPerfil.x.push(vuelo.dist[i]);
                    colaPerfil.y.push(vuelo.alt[i]);
                }
            }
            cola.lat.push(p.lat, null);
            cola.lon.push(p.lon, null);
            colaPerfil.x.push(p.dist, null);
            colaPerfil.y.push(p.alt, null);

            // Morro: una rayita en la dirección en la que va
            var punta = desplazar(p.lat, p.lon, p.rumbo, LARGO_MORRO_NM);
            mapa.morros.lat.push(p.lat, punta[0], null);
            mapa.morros.lon.push(p.lon, punta[1], null);

            var altitud = Math.round(p.alt);
            var ias = (p.ias === null) ? "-" : Math.round(p.ias) + " kt";
            var avion = mapa["aviones_" + pista];
            avion.lat.push(p.lat);
            avion.lon.push(p.lon);
            avion.text.push(vuelo.callsign + "  " + altitud + " ft");
            avion.hovertext.push("<b>" + vuelo.callsign + "</b> · " + vuelo.tipo + " · " + vuelo.estela
                                 + "<br>RWY " + vuelo.pista + " · " + vuelo.sid + "<br>" + altitud + " ft · "
                                 + ias + " · " + p.dist.toFixed(1) + " NM from DER");

            perfil.puntos.x.push(p.dist);
            perfil.puntos.y.push(p.alt);
            perfil.puntos.text.push(vuelo.callsign);
            perfil.puntos.hovertext.push(vuelo.callsign + " · " + altitud + " ft · " + ias);
            perfil.puntos.colores.push(COLOR_PISTA[pista]);

            filasAviones.push({vuelo: vuelo, altitud: altitud, ias: ias});
        }

        // Parejas en el aire a la vez: línea entre los dos y la distancia escrita en el medio
        var filasParejas = [];
        var masCercana = null;
        datos.parejas.forEach(function (pareja) {
            var a = porIndice[pareja.precedente];
            var b = porIndice[pareja.sucesivo];
            if (a === undefined || b === undefined) {
                return;
            }
            var distancia = Math.hypot(a.x - b.x, a.y - b.y);
            var estado = estadoPareja(distancia, pareja.estela);
            mapa["linea_" + estado].lat.push(a.lat, b.lat, null);
            mapa["linea_" + estado].lon.push(a.lon, b.lon, null);
            mapa["rotulo_" + estado].lat.push((a.lat + b.lat) / 2);
            mapa["rotulo_" + estado].lon.push((a.lon + b.lon) / 2);
            mapa["rotulo_" + estado].text.push(distancia.toFixed(1) + " NM");
            filasParejas.push({pareja: pareja, distancia: distancia, estado: estado, dif: Math.abs(a.alt - b.alt)});
            if (masCercana === null || distancia < masCercana.distancia) {
                masCercana = {distancia: distancia, estado: estado};
            }
        });

        return {mapa: mapa, perfil: perfil, aviones: filasAviones, parejas: filasParejas,
                masCercana: masCercana, despegados: despegados, total: vuelos.length};
    }

    // ---------------------------------------------------------------------
    // Dibujo: Plotly.restyle de las trazas que se mueven
    // ---------------------------------------------------------------------

    // Gráfica de Plotly que hay dentro de un dcc.Graph (o null si aún no está dibujada)
    function grafica(identificador) {
        var contenedor = document.getElementById(identificador);
        if (!contenedor) {
            return null;
        }
        var div = contenedor.querySelector(".js-plotly-plot");
        if (!div || !div.data || !window.Plotly) {
            return null;
        }
        // Mapa que aún está cargando su estilo (las teselas): todavía no se le pueden cambiar las trazas
        var capa = div._fullLayout && div._fullLayout.map && div._fullLayout.map._subplot;
        if (capa && capa.map && capa.map.isStyleLoaded && !capa.map.isStyleLoaded()) {
            return null;
        }
        return div;
    }

    // Cambia los puntos de las trazas 'nombres' (que empiezan en la posición 'primera' de la figura)
    function mover(identificador, nombres, puntos, geografica) {
        var div = grafica(identificador);
        if (div === null) {
            return;
        }
        if (dibujando[identificador]) {
            pendiente[identificador] = [nombres, puntos, geografica];
            return;
        }
        var primera = div.data.length - nombres.length;
        var indices = [];
        var cambios = geografica ? {lat: [], lon: [], text: [], hovertext: []}
                                 : {x: [], y: [], text: [], hovertext: [], "marker.color": []};
        nombres.forEach(function (nombre, n) {
            var traza = puntos[nombre];
            indices.push(primera + n);
            if (geografica) {
                cambios.lat.push(traza.lat);
                cambios.lon.push(traza.lon);
            } else {
                cambios.x.push(traza.x);
                cambios.y.push(traza.y);
                cambios["marker.color"].push(traza.colores);
            }
            cambios.text.push(traza.text);
            cambios.hovertext.push(traza.hovertext);
        });
        dibujando[identificador] = true;
        function terminado() {
            dibujando[identificador] = false;
            var siguiente = pendiente[identificador];
            if (siguiente !== null) {
                pendiente[identificador] = null;
                mover(identificador, siguiente[0], siguiente[1], siguiente[2]);
            }
        }
        // Al abrir la página, el mapa puede tardar un momento en cargar su estilo (las teselas): si aún no
        // está listo, restyle falla. No pasa nada: se deja este fotograma y se dibuja el siguiente.
        try {
            window.Plotly.restyle(div, cambios, indices).then(terminado, terminado);
        } catch (error) {
            dibujando[identificador] = false;
        }
    }

    // ---------------------------------------------------------------------
    // Paneles (HTML que va dentro de un dcc.Markdown)
    // ---------------------------------------------------------------------

    var TEXTO_ESTADO = {mal: "Below 3 NM", estela: "Below wake min.", bien: "OK"};

    function panelAviones(filas) {
        if (filas.length === 0) {
            return "<p class='rep-vacio'>No departure in the air at this moment.</p>";
        }
        var html = "<table class='rep-tabla'><tr><th>Callsign</th><th>RWY</th><th>SID</th><th>Type</th>"
                 + "<th class='n'>Alt (ft)</th><th class='n'>IAS</th></tr>";
        filas.forEach(function (fila) {
            var color = COLOR_PISTA[fila.vuelo.pista] || COLOR_TEXTO;
            html += "<tr><td><span class='rep-punto' style='background:" + color + "'></span><b>"
                  + fila.vuelo.callsign + "</b></td><td>" + fila.vuelo.pista + "</td><td>" + fila.vuelo.sid
                  + "</td><td>" + fila.vuelo.tipo + "</td><td class='n'>" + fila.altitud + "</td><td class='n'>"
                  + fila.ias + "</td></tr>";
        });
        return html + "</table>";
    }

    function panelParejas(filas, vuelos) {
        if (filas.length === 0) {
            return "<p class='rep-vacio'>No pair of consecutive departures in the air at the same time.</p>";
        }
        filas.sort(function (a, b) { return a.distancia - b.distancia; });
        var html = "<table class='rep-tabla'><tr><th>Leader → follower</th><th class='n'>Distance</th>"
                 + "<th class='n'>Alt. diff.</th><th>Minimum</th><th>Status</th></tr>";
        filas.forEach(function (fila) {
            var pareja = fila.pareja;
            var minima = "3 NM";
            if (pareja.estela !== null) {
                minima += " · wake " + pareja.estela + " NM";
            }
            html += "<tr><td>" + vuelos[pareja.precedente].callsign + " → " + vuelos[pareja.sucesivo].callsign
                  + "</td><td class='n'><b>" + fila.distancia.toFixed(2) + " NM</b></td><td class='n'>"
                  + Math.round(fila.dif) + " ft</td><td>" + minima + "</td><td><span class='rep-chip rep-chip-"
                  + fila.estado + "'>" + TEXTO_ESTADO[fila.estado] + "</span></td></tr>";
        });
        return html + "</table>";
    }

    function indicadores(resultado, t, eventos) {
        var cercana = "-";
        var claseCercana = "";
        if (resultado.masCercana !== null) {
            cercana = resultado.masCercana.distancia.toFixed(2) + " NM";
            claseCercana = " rep-ind-" + resultado.masCercana.estado;
        }
        var pasados = 0;
        eventos.forEach(function (evento) {
            if (evento.t <= t) {
                pasados++;
            }
        });
        function caja(valor, etiqueta, clase) {
            return "<div class='rep-ind" + (clase || "") + "'><div class='rep-ind-valor'>" + valor
                 + "</div><div class='rep-ind-etiqueta'>" + etiqueta + "</div></div>";
        }
        return "<div class='rep-indicadores'>"
             + caja(resultado.aviones.length, "in the air now")
             + caja(resultado.despegados + " / " + resultado.total, "departures so far")
             + caja(cercana, "closest pair now", claseCercana)
             + caja(pasados + " / " + eventos.length, "events so far")
             + "</div>";
    }

    // Evento más reciente (si ha pasado hace poco), para el rótulo de debajo del reloj
    function ultimoEvento(eventos, t) {
        var ultimo = null;
        eventos.forEach(function (evento) {
            if (evento.t <= t && t - evento.t < SEGUNDOS_EVENTO_VISIBLE) {
                ultimo = evento;
            }
        });
        if (ultimo === null) {
            return "";
        }
        return "<span class='rep-evento rep-evento-" + ultimo.tipo + "'>" + textoHora(ultimo.t) + " · "
             + ultimo.texto + "</span>";
    }

    // ---------------------------------------------------------------------
    // Callback de Dash
    // ---------------------------------------------------------------------

    // Nueva hora y estado según lo que haya pulsado el usuario (o el paso del tiempo)
    function nuevoEstado(disparo, estado, datos, valorBarra, velocidad, eventoElegido) {
        var nuevo = Object.assign({}, estado);
        var ahora = performance.now();

        if (disparo === "rep-intervalo" && nuevo.jugando) {
            // Tiempo real transcurrido desde el fotograma anterior, por la velocidad
            var paso = Math.min(ahora - (nuevo.ultimo || ahora), PASO_MS_MAXIMO);
            nuevo.t = nuevo.t + (paso / 1000) * nuevo.velocidad;
            if (nuevo.t >= datos.fin) {
                nuevo.t = datos.fin;
                nuevo.jugando = false;
            }
        } else if (disparo === "rep-tiempo") {
            nuevo.t = valorBarra;
        } else if (disparo === "rep-play") {
            nuevo.jugando = !nuevo.jugando;
            if (nuevo.jugando && nuevo.t >= datos.fin) {
                nuevo.t = datos.inicio;
            }
        } else if (disparo === "rep-velocidad") {
            nuevo.velocidad = velocidad;
        } else if (disparo === "rep-siguiente" || disparo === "rep-anterior") {
            // Siguiente (o anterior) evento respecto a la hora actual; se empieza un poco antes de él
            var elegido = null;
            datos.eventos.forEach(function (evento) {
                if (disparo === "rep-siguiente" && evento.salto > nuevo.t + 1 && elegido === null) {
                    elegido = evento;
                }
                if (disparo === "rep-anterior" && evento.salto < nuevo.t - 1) {
                    elegido = evento;
                }
            });
            if (elegido !== null) {
                nuevo.t = elegido.salto;
                nuevo.jugando = true;
            }
        } else if (disparo === "rep-evento" && eventoElegido !== null && eventoElegido !== undefined) {
            nuevo.t = datos.eventos[eventoElegido].salto;
            nuevo.jugando = true;
        }
        nuevo.ultimo = ahora;
        return nuevo;
    }

    function avanzar(nIntervalos, valorBarra, pulsacionesPlay, velocidad, pulsacionesSiguiente,
                     pulsacionesAnterior, eventoElegido, datos, estado) {
        var nada = window.dash_clientside.no_update;
        if (!datos || !estado) {
            return [nada, nada, nada, nada, nada, nada, nada, nada];
        }
        var disparo = "";
        var contexto = window.dash_clientside.callback_context;
        if (contexto && contexto.triggered && contexto.triggered.length > 0) {
            disparo = contexto.triggered[0].prop_id.split(".")[0];
        }
        var nuevo = nuevoEstado(disparo, estado, datos, valorBarra, velocidad, eventoElegido);

        var resultado = fotograma(datos, nuevo.t);
        mover("rep-mapa", TRAZAS_MAPA, resultado.mapa, true);
        mover("rep-perfil", TRAZAS_PERFIL, resultado.perfil, false);

        var reloj = "<div class='rep-reloj-hora'>" + textoHora(nuevo.t) + "<small> UTC</small></div>"
                  + "<div class='rep-reloj-velocidad'>" + (nuevo.jugando ? "▶ playing" : "❚❚ paused") + " · "
                  + nuevo.velocidad + "× speed</div>" + ultimoEvento(datos.eventos, nuevo.t);

        // La barra de tiempo solo se mueve si no es ella la que ha cambiado (si no, se pelearía con el ratón)
        var barra = (disparo === "rep-tiempo") ? nada : Math.round(nuevo.t);
        return [
            reloj,
            barra,
            !nuevo.jugando,
            nuevo.jugando ? "❚❚  Pause" : "▶  Play",
            panelAviones(resultado.aviones),
            panelParejas(resultado.parejas, datos.vuelos),
            indicadores(resultado, nuevo.t, datos.eventos),
            nuevo
        ];
    }

    window.dash_clientside = Object.assign({}, window.dash_clientside, {
        repeticion: {avanzar: avanzar}
    });
})();
