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
 *   4. mueve los aviones del mapa y del perfil vertical y devuelve el reloj y los paneles.
 * Se hace aquí y no en Python porque así no hay una petición al servidor en cada fotograma.
 *
 * Las dos figuras las crea Python una sola vez con lo que no se mueve (la pista, las trayectorias del día, las
 * altitudes de referencia). Lo que se mueve se dibuja así:
 *   - Mapa: Plotly dibuja sus mapas con MapLibre, y aquí se le añaden al mapa de MapLibre dos fuentes GeoJSON
 *     propias (líneas y puntos) que se cambian en cada fotograma con setData. Primero se hizo con
 *     Plotly.restyle, pero cada restyle hace que Plotly vuelva a procesar todas las trazas del mapa y es
 *     lento: a 30x el mapa se quedaba unos segundos de repetición por detrás de las tablas.
 *     Con setData solo se vuelve a pintar lo que se mueve y llega a tiempo de sobra.
 *   - Perfil: es una gráfica normal (SVG), así que basta con Plotly.restyle de sus tres trazas vacías.
 *
 * Todo el estado (hora, si está en marcha, velocidad) va en otro dcc.Store que entra y sale del callback,
 * así que aquí no hace falta guardar nada entre un fotograma y el siguiente (salvo lo del dibujo del perfil).
 */

(function () {
    "use strict";

    // --- Constantes (las mismas que en estilo.py y replay.py) ---
    var COLOR_PISTA = {"24L": "#4D9CFF", "06R": "#FFA23A"};
    var COLOR_TEXTO = "#E2E9F2";
    var COLOR_FONDO = "#0E1621";
    // Color de cada pareja según su estado (verde: separada, ámbar: por debajo de su estela, rojo: < 3 NM)
    var COLOR_ESTADO = {bien: "#4CC98A", estela: "#F0C27A", mal: "#FF6B6B"};
    var LETRA_MAPA = ["Open Sans Regular", "Arial Unicode MS Regular"];   // la que usa Plotly en sus mapas
    // Capas propias del mapa de la repetición, en el orden en que se pintan (la última queda encima)
    var CAPAS_REPETICION = ["rep-lineas", "rep-aviones", "rep-rotulos"];

    var MINIMA_RADAR_NM = 3;
    var ESTELA_S = 120;            // segundos de cola que se dibujan detrás de cada avión
    var LARGO_MORRO_NM = 0.7;      // largo de la rayita que marca hacia dónde va cada avión
    var NM_POR_GRADO = 60;         // 1 minuto de arco de latitud = 1 NM
    var PASO_MS_MAXIMO = 1000;     // si la pestaña se queda en segundo plano, no se da un salto enorme
    var SEGUNDOS_EVENTO_VISIBLE = 90;   // el último evento se enseña debajo del reloj durante 90 s

    // Orden de las trazas que se mueven en el perfil, tal como las crea replay.py (van después de las fijas)
    var TRAZAS_PERFIL = ["cola_24L", "cola_06R", "puntos"];

    // Mientras Plotly está dibujando un fotograma del perfil no se le manda otro: se guarda el último que ha
    // llegado y se dibuja al acabar. Así nunca se queda atrás y al pausar siempre se ve el último fotograma.
    var dibujandoPerfil = false;
    var perfilPendiente = null;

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

    // Elementos GeoJSON para el mapa. GeoJSON va en (longitud, latitud), al revés que Plotly.
    function linea(coordenadas, color, ancho, opacidad) {
        return {type: "Feature", geometry: {type: "LineString", coordinates: coordenadas},
                properties: {color: color, ancho: ancho, opacidad: opacidad}};
    }

    function punto(lat, lon, propiedades) {
        return {type: "Feature", geometry: {type: "Point", coordinates: [lon, lat]}, properties: propiedades};
    }

    // ---------------------------------------------------------------------
    // Un fotograma: dónde está todo a la hora t
    // ---------------------------------------------------------------------

    function fotograma(datos, t) {
        var vuelos = datos.vuelos;
        var lineas = [];          // colas, rayitas del morro y líneas entre parejas
        var puntos = [];          // aviones y rótulos con la distancia de cada pareja
        var perfil = {};
        TRAZAS_PERFIL.forEach(function (nombre) {
            perfil[nombre] = {x: [], y: [], text: [], hovertext: [], colores: []};
        });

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

            // Cola: las detecciones de los últimos ESTELA_S segundos y la posición actual. En el perfil van
            // todas en la misma traza y entre un avión y otro se pone null para que la línea se corte.
            var cola = [];
            var colaPerfil = perfil["cola_" + pista];
            for (var i = 0; i <= p.indice; i++) {
                if (vuelo.t[i] >= t - ESTELA_S) {
                    cola.push([vuelo.lon[i], vuelo.lat[i]]);
                    colaPerfil.x.push(vuelo.dist[i]);
                    colaPerfil.y.push(vuelo.alt[i]);
                }
            }
            cola.push([p.lon, p.lat]);
            if (cola.length > 1) {
                lineas.push(linea(cola, COLOR_PISTA[pista], 2, 0.55));
            }
            colaPerfil.x.push(p.dist, null);
            colaPerfil.y.push(p.alt, null);

            // Morro: una rayita en la dirección en la que va
            var punta = desplazar(p.lat, p.lon, p.rumbo, LARGO_MORRO_NM);
            lineas.push(linea([[p.lon, p.lat], [punta[1], punta[0]]], COLOR_TEXTO, 2, 0.9));

            var altitud = Math.round(p.alt);
            var ias = (p.ias === null) ? "-" : Math.round(p.ias) + " kt";
            puntos.push(punto(p.lat, p.lon, {
                tipo: "avion", color: COLOR_PISTA[pista], colorTexto: COLOR_TEXTO,
                texto: vuelo.callsign + "  " + altitud + " ft",
                info: "<b>" + vuelo.callsign + "</b> · " + vuelo.tipo + " · " + vuelo.estela + "<br>RWY "
                      + vuelo.pista + " · " + vuelo.sid + "<br>" + altitud + " ft · " + ias + " · "
                      + p.dist.toFixed(1) + " NM from DER"
            }));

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
            var color = COLOR_ESTADO[estado];
            var separada = (estado === "bien");
            lineas.push(linea([[a.lon, a.lat], [b.lon, b.lat]], color, separada ? 2 : 3, separada ? 0.85 : 0.95));
            puntos.push(punto((a.lat + b.lat) / 2, (a.lon + b.lon) / 2,
                              {tipo: "rotulo", color: color, colorTexto: color, texto: distancia.toFixed(1) + " NM"}));
            filasParejas.push({pareja: pareja, distancia: distancia, estado: estado, dif: Math.abs(a.alt - b.alt)});
            if (masCercana === null || distancia < masCercana.distancia) {
                masCercana = {distancia: distancia, estado: estado};
            }
        });

        var mapa = {lineas: {type: "FeatureCollection", features: lineas},
                    puntos: {type: "FeatureCollection", features: puntos}};
        return {mapa: mapa, perfil: perfil, aviones: filasAviones, parejas: filasParejas,
                masCercana: masCercana, despegados: despegados, total: vuelos.length};
    }

    // ---------------------------------------------------------------------
    // Dibujo del mapa: capas propias dentro del mapa de MapLibre de Plotly
    // ---------------------------------------------------------------------

    // Mapa de MapLibre que hay dentro del dcc.Graph del mapa (o null si aún no está dibujado). Plotly lo
    // guarda en _fullLayout.map._subplot.map.
    function mapaMapLibre() {
        var contenedor = document.getElementById("rep-mapa");
        var div = contenedor ? contenedor.querySelector(".js-plotly-plot") : null;
        var capa = div && div._fullLayout && div._fullLayout.map && div._fullLayout.map._subplot;
        return (capa && capa.map) ? capa.map : null;
    }

    // Recuadro con los datos del avión que hay debajo del ratón (lo que en Plotly sería el hover)
    function anadirGlobo(mapa) {
        var globo = document.createElement("div");
        globo.className = "rep-globo";
        mapa.getContainer().appendChild(globo);
        mapa.on("mousemove", "rep-aviones", function (evento) {
            globo.innerHTML = evento.features[0].properties.info;
            globo.style.left = (evento.point.x + 14) + "px";
            globo.style.top = (evento.point.y + 14) + "px";
            globo.style.display = "block";
            mapa.getCanvas().style.cursor = "pointer";
        });
        mapa.on("mouseleave", "rep-aviones", function () {
            globo.style.display = "none";
            mapa.getCanvas().style.cursor = "";
        });
        mapa.repGlobo = true;
    }

    // Añade las dos fuentes y las capas la primera vez (y otra vez si Plotly vuelve a crear el mapa o le
    // cambia el estilo, porque entonces se pierden). El color, el grosor y el texto de cada elemento van en
    // sus propiedades y las capas los leen de ahí con ["get", ...], así cada fuente es una sola capa.
    function prepararMapa(mapa) {
        if (mapa.getSource("rep-lineas")) {
            subirCapas(mapa);
            return;
        }
        var vacio = {type: "FeatureCollection", features: []};
        mapa.addSource("rep-lineas", {type: "geojson", data: vacio});
        mapa.addSource("rep-puntos", {type: "geojson", data: vacio});
        mapa.addLayer({
            id: "rep-lineas", type: "line", source: "rep-lineas", layout: {"line-cap": "round"},
            paint: {"line-color": ["get", "color"], "line-width": ["get", "ancho"],
                    "line-opacity": ["get", "opacidad"]}
        });
        mapa.addLayer({
            id: "rep-aviones", type: "circle", source: "rep-puntos", filter: ["==", ["get", "tipo"], "avion"],
            paint: {"circle-radius": 6, "circle-color": ["get", "color"], "circle-stroke-width": 1,
                    "circle-stroke-color": COLOR_FONDO}
        });
        // Los textos necesitan las letras del estilo del mapa; sin internet el fondo liso no las tiene y los
        // callsigns solo salen en la tabla. Rótulo de un avión: arriba a la derecha del punto; distancia de
        // una pareja: centrada en el medio de la línea.
        if (mapa.getStyle().glyphs) {
            mapa.addLayer({
                id: "rep-rotulos", type: "symbol", source: "rep-puntos",
                layout: {
                    "text-field": ["get", "texto"], "text-font": LETRA_MAPA,
                    "text-size": ["match", ["get", "tipo"], "avion", 12, 13],
                    "text-anchor": ["match", ["get", "tipo"], "avion", "bottom-left", "center"],
                    "text-offset": ["match", ["get", "tipo"], "avion", ["literal", [0.5, -0.2]], ["literal", [0, 0]]],
                    "text-allow-overlap": true, "text-ignore-placement": true
                },
                paint: {"text-color": ["get", "colorTexto"], "text-halo-color": COLOR_FONDO, "text-halo-width": 1.2}
            });
        }
        if (!mapa.repGlobo) {
            anadirGlobo(mapa);
        }
        subirCapas(mapa);
    }

    // Plotly añade la capa gris de trayectorias del día (map_layers de replay.py) después de las nuestras, y
    // otra vez si vuelve a montar el mapa: si no se suben, tapa los aviones, las colas y las líneas. Solo se
    // mueven cuando otra capa ha quedado encima, para no reordenar el mapa en cada fotograma.
    function subirCapas(mapa) {
        var orden = mapa.getLayersOrder();
        var ultima = orden[orden.length - 1];
        if (CAPAS_REPETICION.indexOf(ultima) !== -1) {
            return;
        }
        CAPAS_REPETICION.forEach(function (capa) {
            if (mapa.getLayer(capa)) {
                mapa.moveLayer(capa);
            }
        });
    }

    var ultimasCapas = null;
    var reintento = null;

    function dibujarMapa(capas) {
        ultimasCapas = capas;
        try {
            var mapa = mapaMapLibre();
            prepararMapa(mapa);
            mapa.getSource("rep-lineas").setData(capas.lineas);
            mapa.getSource("rep-puntos").setData(capas.puntos);
            return;
        } catch (error) {
            // Al abrir la página Plotly puede no haber creado aún el mapa, o el mapa estar cargando su estilo
            // (y entonces addSource falla). Se vuelve a probar en un momento con el último fotograma, para que
            // los aviones salgan también con la repetición en pausa. Si ya no se está en la página, se deja.
        }
        if (reintento === null && document.getElementById("rep-mapa")) {
            reintento = setTimeout(function () {
                reintento = null;
                dibujarMapa(ultimasCapas);
            }, 300);
        }
    }

    // ---------------------------------------------------------------------
    // Dibujo del perfil: Plotly.restyle de sus tres trazas que se mueven
    // ---------------------------------------------------------------------

    function dibujarPerfil(perfil) {
        var contenedor = document.getElementById("rep-perfil");
        var div = contenedor ? contenedor.querySelector(".js-plotly-plot") : null;
        if (!div || !div.data || !window.Plotly) {
            return;
        }
        if (dibujandoPerfil) {
            perfilPendiente = perfil;
            return;
        }
        var primera = div.data.length - TRAZAS_PERFIL.length;
        var indices = [];
        var cambios = {x: [], y: [], text: [], hovertext: [], "marker.color": []};
        TRAZAS_PERFIL.forEach(function (nombre, n) {
            var traza = perfil[nombre];
            indices.push(primera + n);
            cambios.x.push(traza.x);
            cambios.y.push(traza.y);
            cambios.text.push(traza.text);
            cambios.hovertext.push(traza.hovertext);
            cambios["marker.color"].push(traza.colores);
        });
        dibujandoPerfil = true;
        function terminado() {
            dibujandoPerfil = false;
            if (perfilPendiente !== null) {
                var siguiente = perfilPendiente;
                perfilPendiente = null;
                dibujarPerfil(siguiente);
            }
        }
        window.Plotly.restyle(div, cambios, indices).then(terminado, terminado);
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
        dibujarMapa(resultado.mapa);
        dibujarPerfil(resultado.perfil);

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
