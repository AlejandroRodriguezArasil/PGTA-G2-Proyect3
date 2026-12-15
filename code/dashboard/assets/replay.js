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
 *   4. mueve los aviones del mapa y del perfil vertical, actualiza las fichas de progresión, lanza los avisos
 *      y devuelve el reloj y los paneles. La pantalla radar (radar.js) dibuja con el mismo reloj.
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
 * Lo que es de la página y no pasa por Dash (fichas, avisos, a quién sigue la cámara, mapa o radar) lo maneja
 * este fichero directamente en el HTML, con elementos que Python deja vacíos (ver paginas/replay.py).
 * Los colores se leen de las variables CSS que escribe estilo.py, así que tampoco se repiten aquí.
 */

(function () {
    "use strict";

    // Constantes (las mismas que en repeticion.py y replay.py)
    var LETRA_MAPA = ["Open Sans Regular", "Arial Unicode MS Regular"];   // la que usa Plotly en sus mapas
    // Capas propias del mapa de la repetición, en el orden en que se pintan (la última queda encima)
    var CAPAS_REPETICION = ["rep-lineas", "rep-aviones", "rep-rotulos"];

    var MINIMA_RADAR_NM = 3;
    var DISTANCIA_TWR_NM = 0.5;    // las separaciones se miden desde 0,5 NM después del DER: antes no hay aviso
    var ESTELA_S = 120;            // segundos de cola que se dibujan detrás de cada avión
    var LARGO_MORRO_NM = 0.7;      // largo de la rayita que marca hacia dónde va cada avión
    var NM_POR_GRADO = 60;         // 1 minuto de arco de latitud = 1 NM
    var PASO_MS_MAXIMO = 1000;     // si la pestaña se queda en segundo plano, no se da un salto enorme
    var SEGUNDOS_EVENTO_VISIBLE = 90;   // el último evento se enseña debajo del reloj durante 90 s
    // Si el reloj cambia más que esto entre dos fotogramas es un salto (evento, barra de tiempo), no el paso
    // normal del tiempo: con 120x y un fotograma de 1 s se avanzan 120 s, así que tiene que ser algo más
    var SALTO_S = 150;

    // Fichas de progresión y fases del vuelo
    var ALTITUD_TECHO_FT = 6000;          // la barra de la ficha se llena hasta el techo del análisis
    var ALTITUD_SUBIDA_INICIAL_FT = 1500;
    var LETRA_ESTELA = {"Light": "L", "Medium": "M", "Heavy": "H", "Super Heavy": "J"};
    var MS_SALIDA_FICHA = 350;            // lo que dura la animación de salida de una ficha (estilo.css)

    // Avisos emergentes
    var MS_AVISO = 6000;
    var MAXIMO_AVISOS = 4;
    var MS_DESTELLO = 1200;               // borde rojo/ámbar de la escena al saltar un aviso

    // Cámara que sigue a un avión
    var ZOOM_SEGUIR = 10.6;
    var MS_CAMARA = 400;

    // Velocidades de las teclas 1 a 5 (las mismas que VELOCIDADES de replay.py, en el mismo orden)
    var NUMERO_VELOCIDADES = 5;

    // Orden de las trazas que se mueven en el perfil, tal como las crea replay.py (van después de las fijas)
    var TRAZAS_PERFIL = ["cola_24L", "cola_06R", "puntos"];

    // Mientras Plotly está dibujando un fotograma del perfil no se le manda otro: se guarda el último que ha
    // llegado y se dibuja al acabar. Así nunca se queda atrás y al pausar siempre se ve el último fotograma.
    var dibujandoPerfil = false;
    var perfilPendiente = null;

    // Estado de la página que no va en el dcc.Store (no hace falta que lo vea Python)
    var seguido = null;          // número del vuelo que sigue la cámara, o null
    var empezarASeguir = false;  // true en el primer fotograma después de elegir avión (la cámara hace zoom)
    var vista = "mapa";          // "mapa" o "radar"
    var estadoParejas = {};      // último estado de cada pareja (para lanzar el aviso solo al empeorar)
    var tAnterior = null;        // hora del fotograma anterior (para distinguir un salto del paso normal)
    var datosAnteriores = null;  // datos del fotograma anterior (si cambian, se ha vuelto a montar la página)
    var fichas = {};             // ficha de progresión (elemento HTML) de cada vuelo en el aire
    var ultimoResultado = null;  // último fotograma, para la tecla F

    // Colores: variables CSS de estilo.py

    var colores = null;

    function leerColores() {
        if (colores !== null) {
            return colores;
        }
        var css = getComputedStyle(document.documentElement);
        function variable(nombre) {
            return css.getPropertyValue("--" + nombre).trim();
        }
        colores = {
            pista: {"24L": variable("pista-24l"), "06R": variable("pista-06r")},
            texto: variable("texto"),
            fondo: variable("fondo"),
            principal: variable("principal"),
            // Color de cada pareja según su estado (verde: separada, ámbar: por debajo de su estela, rojo: < 3 NM)
            estado: {bien: variable("cumple"), estela: variable("bajo-estela"), mal: variable("incumple")}
        };
        return colores;
    }

    // Utilidades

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
    // detección o después de la última). La usa también radar.js.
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

    // Lo grave que es un estado (para saber si una pareja ha empeorado)
    var GRAVEDAD = {bien: 0, estela: 1, mal: 2};

    // Elementos GeoJSON para el mapa. GeoJSON va en (longitud, latitud), al revés que Plotly.
    function linea(coordenadas, color, ancho, opacidad) {
        return {type: "Feature", geometry: {type: "LineString", coordinates: coordenadas},
                properties: {color: color, ancho: ancho, opacidad: opacidad}};
    }

    function punto(lat, lon, propiedades) {
        return {type: "Feature", geometry: {type: "Point", coordinates: [lon, lat]}, properties: propiedades};
    }

    // Un fotograma: dónde está todo a la hora t

    function fotograma(datos, t) {
        var color = leerColores();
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
                lineas.push(linea(cola, color.pista[pista], 2, 0.55));
            }
            colaPerfil.x.push(p.dist, null);
            colaPerfil.y.push(p.alt, null);

            // Morro: una rayita en la dirección en la que va
            var punta = desplazar(p.lat, p.lon, p.rumbo, LARGO_MORRO_NM);
            lineas.push(linea([[p.lon, p.lat], [punta[1], punta[0]]], color.texto, 2, 0.9));

            var altitud = Math.round(p.alt);
            var ias = (p.ias === null) ? "-" : Math.round(p.ias) + " kt";
            puntos.push(punto(p.lat, p.lon, {
                tipo: "avion", color: color.pista[pista], colorTexto: color.texto, vuelo: v,
                seguido: (v === seguido),
                texto: vuelo.callsign + "  " + altitud + " ft",
                info: "<b>" + vuelo.callsign + "</b> · " + vuelo.tipo + " · " + vuelo.estela + "<br>RWY "
                      + vuelo.pista + " · " + vuelo.sid + "<br>" + altitud + " ft · " + ias + " · "
                      + p.dist.toFixed(1) + " NM from DER<br><i>Click to follow</i>"
            }));

            perfil.puntos.x.push(p.dist);
            perfil.puntos.y.push(p.alt);
            perfil.puntos.text.push(vuelo.callsign);
            perfil.puntos.hovertext.push(vuelo.callsign + " · " + altitud + " ft · " + ias);
            perfil.puntos.colores.push(color.pista[pista]);

            filasAviones.push({numero: v, vuelo: vuelo, altitud: altitud, ias: ias, p: p, alerta: "bien"});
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
            var colorPareja = color.estado[estado];
            var separada = (estado === "bien");
            lineas.push(linea([[a.lon, a.lat], [b.lon, b.lat]], colorPareja, separada ? 2 : 3, separada ? 0.85 : 0.95));
            puntos.push(punto((a.lat + b.lat) / 2, (a.lon + b.lon) / 2,
                              {tipo: "rotulo", color: colorPareja, colorTexto: colorPareja,
                               texto: distancia.toFixed(1) + " NM"}));
            filasParejas.push({pareja: pareja, distancia: distancia, estado: estado, dif: Math.abs(a.alt - b.alt),
                               medible: (b.dist >= DISTANCIA_TWR_NM)});
            if (masCercana === null || distancia < masCercana.distancia) {
                masCercana = {distancia: distancia, estado: estado};
            }
        });

        // Cada avión de una pareja con problemas lleva el estado más grave en su ficha (solo cuando ya cuenta)
        filasParejas.forEach(function (fila) {
            if (!fila.medible || fila.estado === "bien") {
                return;
            }
            filasAviones.forEach(function (avion) {
                if (avion.numero === fila.pareja.precedente || avion.numero === fila.pareja.sucesivo) {
                    if (GRAVEDAD[fila.estado] > GRAVEDAD[avion.alerta]) {
                        avion.alerta = fila.estado;
                    }
                }
            });
        });

        var mapa = {lineas: {type: "FeatureCollection", features: lineas},
                    puntos: {type: "FeatureCollection", features: puntos}};
        return {mapa: mapa, perfil: perfil, aviones: filasAviones, parejas: filasParejas,
                masCercana: masCercana, despegados: despegados, total: vuelos.length, porIndice: porIndice};
    }

    // Dibujo del mapa: capas propias dentro del mapa de MapLibre de Plotly

    // Mapa de MapLibre que hay dentro del dcc.Graph del mapa (o null si aún no está dibujado). Plotly lo
    // guarda en _fullLayout.map._subplot.map.
    function mapaMapLibre() {
        var contenedor = document.getElementById("rep-mapa");
        var div = contenedor ? contenedor.querySelector(".js-plotly-plot") : null;
        var capa = div && div._fullLayout && div._fullLayout.map && div._fullLayout.map._subplot;
        return (capa && capa.map) ? capa.map : null;
    }

    // Recuadro con los datos del avión que hay debajo del ratón (lo que en Plotly sería el hover) y clic
    // sobre un avión para seguirlo con la cámara
    function anadirRaton(mapa) {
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
        mapa.on("click", "rep-aviones", function (evento) {
            seguir(Number(evento.features[0].properties.vuelo));
        });
        mapa.repRaton = true;
    }

    // Añade las dos fuentes y las capas la primera vez (y otra vez si Plotly vuelve a crear el mapa o le
    // cambia el estilo, porque entonces se pierden). El color, el grosor y el texto de cada elemento van en
    // sus propiedades y las capas los leen de ahí con ["get", ...], así cada fuente es una sola capa.
    function prepararMapa(mapa) {
        if (mapa.getSource("rep-lineas")) {
            subirCapas(mapa);
            return;
        }
        var color = leerColores();
        var vacio = {type: "FeatureCollection", features: []};
        mapa.addSource("rep-lineas", {type: "geojson", data: vacio});
        mapa.addSource("rep-puntos", {type: "geojson", data: vacio});
        mapa.addLayer({
            id: "rep-lineas", type: "line", source: "rep-lineas", layout: {"line-cap": "round"},
            paint: {"line-color": ["get", "color"], "line-width": ["get", "ancho"],
                    "line-opacity": ["get", "opacidad"]}
        });
        // El avión que sigue la cámara va más grande y con borde blanco
        mapa.addLayer({
            id: "rep-aviones", type: "circle", source: "rep-puntos", filter: ["==", ["get", "tipo"], "avion"],
            paint: {"circle-radius": ["case", ["get", "seguido"], 9, 6], "circle-color": ["get", "color"],
                    "circle-stroke-width": ["case", ["get", "seguido"], 3, 1],
                    "circle-stroke-color": ["case", ["get", "seguido"], color.texto, color.fondo]}
        });
        // Los textos necesitan las letras del estilo del mapa; sin internet el fondo liso no las tiene y los
        // callsigns solo salen en las fichas. Rótulo de un avión: arriba a la derecha del punto; distancia de
        // una pareja: debajo del medio de la línea, para que no pise el rótulo del avión que acaba de despegar
        // (con los dos aviones cerca, el medio de la línea cae justo al lado de ese rótulo).
        if (mapa.getStyle().glyphs) {
            mapa.addLayer({
                id: "rep-rotulos", type: "symbol", source: "rep-puntos",
                layout: {
                    "text-field": ["get", "texto"], "text-font": LETRA_MAPA,
                    "text-size": 13,
                    "text-anchor": ["match", ["get", "tipo"], "avion", "bottom-left", "top"],
                    "text-offset": ["match", ["get", "tipo"], "avion", ["literal", [0.5, -0.2]], ["literal", [0, 0.6]]],
                    "text-allow-overlap": true, "text-ignore-placement": true
                },
                paint: {"text-color": ["get", "colorTexto"], "text-halo-color": color.fondo, "text-halo-width": 1.2}
            });
        }
        if (!mapa.repRaton) {
            anadirRaton(mapa);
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
    var ultimoCentro = null;
    var reintento = null;

    function dibujarMapa(capas, centro) {
        ultimasCapas = capas;
        ultimoCentro = centro;
        try {
            var mapa = mapaMapLibre();
            prepararMapa(mapa);
            mapa.getSource("rep-lineas").setData(capas.lineas);
            mapa.getSource("rep-puntos").setData(capas.puntos);
            moverCamara(mapa, centro);
            return;
        } catch (error) {
            // Al abrir la página Plotly puede no haber creado aún el mapa, o el mapa estar cargando su estilo
            // (y entonces addSource falla). Se vuelve a probar en un momento con el último fotograma, para que
            // los aviones salgan también con la repetición en pausa. Si ya no se está en la página, se deja.
        }
        if (reintento === null && document.getElementById("rep-mapa")) {
            reintento = setTimeout(function () {
                reintento = null;
                dibujarMapa(ultimasCapas, ultimoCentro);
            }, 300);
        }
    }

    // La cámara sigue al avión elegido: se desliza hasta él en lo que dura un fotograma, así parece continua
    function moverCamara(mapa, centro) {
        if (centro === null) {
            return;
        }
        var opciones = {center: [centro.lon, centro.lat], duration: MS_CAMARA, easing: function (x) { return x; }};
        if (empezarASeguir) {
            opciones.zoom = Math.max(mapa.getZoom(), ZOOM_SEGUIR);
            empezarASeguir = false;
        }
        mapa.easeTo(opciones);
    }

    // Dibujo del perfil: Plotly.restyle de sus tres trazas que se mueven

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

    // Fichas de progresión de vuelo (flight strips)

    // Fase del vuelo para la ficha: carrera de despegue (antes del DER), subida inicial o subida
    function fase(avion) {
        if (avion.p.dist < 0) {
            return "T/O ROLL";
        }
        if (avion.altitud < ALTITUD_SUBIDA_INICIAL_FT) {
            return "INITIAL CLIMB";
        }
        return "CLIMB";
    }

    // Ficha nueva: la estructura se crea una vez y en cada fotograma solo se cambian sus textos
    function crearFicha(avion) {
        var vuelo = avion.vuelo;
        var ficha = document.createElement("div");
        ficha.className = "fpv fpv-" + vuelo.pista.toLowerCase();
        ficha.title = "Click to follow " + vuelo.callsign;
        var estela = LETRA_ESTELA[vuelo.estela] || "?";
        ficha.innerHTML =
            "<div class='fpv-franja'></div>" +
            "<div class='fpv-col fpv-col-id'><div class='fpv-callsign'>" + vuelo.callsign + "</div>" +
            "<div class='fpv-sub'>" + vuelo.tipo + " · " + estela + "</div></div>" +
            "<div class='fpv-col'><div class='fpv-sid'>" + vuelo.sid + "</div>" +
            "<div class='fpv-sub'>RWY&nbsp;" + vuelo.pista + " · ATOT&nbsp;" + vuelo.atot.substring(0, 5) + "</div></div>" +
            "<div class='fpv-col fpv-col-num'><div class='fpv-alt'><span class='fpv-alt-valor'></span>" +
            "<small> ft</small></div><div class='fpv-sub fpv-ias'></div></div>" +
            "<div class='fpv-pie'><div class='fpv-barra'><span></span></div><div class='fpv-fase'></div></div>";
        ficha.partes = {
            alt: ficha.querySelector(".fpv-alt-valor"), ias: ficha.querySelector(".fpv-ias"),
            barra: ficha.querySelector(".fpv-barra span"), fase: ficha.querySelector(".fpv-fase")
        };
        ficha.addEventListener("click", function () {
            seguir(avion.numero);
        });
        return ficha;
    }

    function actualizarFichas(aviones, salto) {
        var contenedor = document.getElementById("rep-fichas");
        if (!contenedor) {
            return;
        }
        // Después de un salto se empieza de cero (si no, saldrían y entrarían decenas de fichas a la vez)
        if (salto) {
            contenedor.innerHTML = "";
            fichas = {};
        }
        var siguen = {};
        var nuevas = [];
        aviones.forEach(function (avion) {
            siguen[avion.numero] = true;
            var ficha = fichas[avion.numero];
            if (ficha === undefined) {
                ficha = crearFicha(avion);
                fichas[avion.numero] = ficha;
                nuevas.push(avion);
            }
            ficha.partes.alt.textContent = avion.altitud;
            ficha.partes.ias.textContent = avion.ias;
            var llenado = Math.max(0, Math.min(1, avion.altitud / ALTITUD_TECHO_FT));
            ficha.partes.barra.style.width = (llenado * 100).toFixed(1) + "%";
            ficha.partes.fase.textContent = fase(avion);
            ficha.classList.toggle("fpv-mal", avion.alerta === "mal");
            ficha.classList.toggle("fpv-estela", avion.alerta === "estela");
            ficha.classList.toggle("fpv-seguida", avion.numero === seguido);
        });
        // Las nuevas van arriba, la que ha despegado más tarde la primera (como se apilan en la torre)
        nuevas.sort(function (a, b) { return a.vuelo.t[0] - b.vuelo.t[0]; });
        nuevas.forEach(function (avion) {
            contenedor.insertBefore(fichas[avion.numero], contenedor.firstChild);
        });
        // Las de los aviones que ya no están en el aire salen con una animación y luego se quitan
        Object.keys(fichas).forEach(function (clave) {
            if (siguen[clave]) {
                return;
            }
            var ficha = fichas[clave];
            delete fichas[clave];
            ficha.classList.add("fpv-sale");
            setTimeout(function () { ficha.remove(); }, MS_SALIDA_FICHA);
        });
        var vacio = contenedor.querySelector(".rep-vacio");
        if (aviones.length === 0 && vacio === null) {
            contenedor.insertAdjacentHTML("beforeend", "<p class='rep-vacio'>No departure in the air at this moment.</p>");
        } else if (aviones.length > 0 && vacio !== null) {
            vacio.remove();
        }
    }

    // Avisos emergentes

    var TITULO_AVISO = {mal: "Below 3 NM radar minimum", estela: "Below wake minimum"};

    function lanzarAviso(fila, vuelos, t) {
        var contenedor = document.getElementById("rep-avisos");
        if (!contenedor) {
            return;
        }
        var pareja = fila.pareja;
        var minima = (fila.estado === "mal") ? "3 NM" : pareja.estela + " NM";
        var aviso = document.createElement("div");
        aviso.className = "aviso-emergente aviso-emergente-" + fila.estado;
        aviso.innerHTML = "<div class='aviso-emergente-titulo'>" + TITULO_AVISO[fila.estado] + "</div>"
                        + "<div class='aviso-emergente-texto'><b>" + vuelos[pareja.precedente].callsign + " → "
                        + vuelos[pareja.sucesivo].callsign + "</b></div>"
                        + "<div class='aviso-emergente-cifras'>" + fila.distancia.toFixed(2) + " NM (minimum " + minima
                        + ") · " + Math.round(fila.dif) + " ft apart · " + textoHora(t) + " UTC</div>";
        aviso.addEventListener("click", function () { aviso.remove(); });
        contenedor.appendChild(aviso);
        while (contenedor.children.length > MAXIMO_AVISOS) {
            contenedor.firstChild.remove();
        }
        setTimeout(function () {
            aviso.classList.add("aviso-emergente-sale");
            setTimeout(function () { aviso.remove(); }, MS_SALIDA_FICHA);
        }, MS_AVISO);

        // Destello del borde de la escena del color del aviso
        var escena = document.getElementById("rep-escena");
        if (escena) {
            escena.classList.remove("rep-escena-alerta-mal", "rep-escena-alerta-estela");
            void escena.offsetWidth;    // reinicia la animación aunque ya estuviera puesta
            escena.classList.add("rep-escena-alerta-" + fila.estado);
            setTimeout(function () {
                escena.classList.remove("rep-escena-alerta-" + fila.estado);
            }, MS_DESTELLO);
        }
    }

    // Lanza un aviso cuando una pareja llega a un estado peor que el peor que ha tenido hasta ahora (de separada
    // a estela o a radar, o de estela a radar) mientras el tiempo corre hacia delante. Se guarda el PEOR estado
    // de cada pareja mientras está en el aire, y no el último: si la distancia baila alrededor de 3 NM, el aviso
    // sale una sola vez. Después de un salto solo se guardan los estados, sin avisar.
    function comprobarAvisos(parejas, vuelos, t, salto) {
        var nuevos = {};
        parejas.forEach(function (fila) {
            if (!fila.medible) {
                return;
            }
            var clave = fila.pareja.precedente + "-" + fila.pareja.sucesivo;
            var peor = estadoParejas[clave] || "bien";
            if (GRAVEDAD[fila.estado] > GRAVEDAD[peor]) {
                if (!salto) {
                    lanzarAviso(fila, vuelos, t);
                }
                peor = fila.estado;
            }
            nuevos[clave] = peor;
        });
        estadoParejas = nuevos;
    }

    // Seguir a un avión con la cámara

    // Empieza a seguir a un vuelo (o deja de seguirlo si ya se seguía)
    function seguir(numero) {
        if (seguido === numero || numero === null) {
            seguido = null;
        } else {
            seguido = numero;
            empezarASeguir = true;
        }
        pintarSeguimiento();
        redibujarEnPausa();
    }

    // Rótulo "Following VLG123" con su botón para dejar de seguir
    function pintarSeguimiento() {
        var caja = document.getElementById("rep-seguimiento");
        if (!caja) {
            return;
        }
        if (seguido === null || datosAnteriores === null || !datosAnteriores.vuelos[seguido]) {
            caja.innerHTML = "";
            caja.classList.remove("rep-seguimiento-activo");
            return;
        }
        caja.innerHTML = "<span class='rep-seguimiento-punto'></span>Following <b>"
                       + datosAnteriores.vuelos[seguido].callsign + "</b><button class='rep-seguimiento-cerrar' "
                       + "title='Stop following (Esc)'>✕</button>";
        caja.classList.add("rep-seguimiento-activo");
        caja.querySelector("button").addEventListener("click", function () { seguir(null); });
    }

    // Con la repetición en pausa no llegan fotogramas: al cambiar de avión seguido se redibuja el último
    var ultimoDibujo = null;

    function redibujarEnPausa() {
        if (ultimoDibujo === null || datosAnteriores === null) {
            return;
        }
        var resultado = fotograma(datosAnteriores, ultimoDibujo);
        dibujarMapa(resultado.mapa, centroSeguido(resultado));
        actualizarFichas(resultado.aviones, false);
    }

    // Posición del avión seguido en este fotograma; si ya no está en el aire, se deja de seguir
    function centroSeguido(resultado) {
        if (seguido === null) {
            return null;
        }
        var p = resultado.porIndice[seguido];
        if (p === undefined) {
            seguido = null;
            pintarSeguimiento();
            return null;
        }
        return {lat: p.lat, lon: p.lon};
    }

    // Mapa o pantalla radar

    function ponerVista(nueva) {
        vista = nueva;
        aplicarVista();
    }

    // Pone en la escena la clase de la vista elegida (también después de volver a montar la página)
    function aplicarVista() {
        var escena = document.getElementById("rep-escena");
        if (!escena) {
            return;
        }
        var radar = (vista === "radar");
        escena.classList.toggle("rep-escena-radar", radar);
        escena.classList.toggle("rep-escena-mapa", !radar);
        var botonMapa = document.getElementById("rep-ver-mapa");
        var botonRadar = document.getElementById("rep-ver-radar");
        if (botonMapa && botonRadar) {
            botonMapa.classList.toggle("vista-boton-activo", !radar);
            botonRadar.classList.toggle("vista-boton-activo", radar);
        }
        if (window.radarLEBL) {
            window.radarLEBL.visible(radar);
        }
    }

    document.addEventListener("click", function (evento) {
        if (evento.target.closest("#rep-ver-mapa")) {
            ponerVista("mapa");
        } else if (evento.target.closest("#rep-ver-radar")) {
            ponerVista("radar");
        }
    });

    // Atajos de teclado

    function pulsar(id) {
        var boton = document.getElementById(id);
        if (boton) {
            boton.click();
        }
    }

    // Si el foco está en un campo de texto (un desplegable con búsqueda, un filtro de tabla) las teclas son
    // para escribir. En la barra de tiempo las flechas ya la mueven, así que tampoco se tocan.
    function esCampoDeTexto(elemento) {
        if (!elemento || !elemento.tagName) {
            return false;
        }
        var etiqueta = elemento.tagName.toLowerCase();
        if (etiqueta === "textarea" || etiqueta === "select" || elemento.isContentEditable) {
            return true;
        }
        if (elemento.getAttribute("role") === "slider") {
            return true;
        }
        return etiqueta === "input" && elemento.type !== "radio" && elemento.type !== "checkbox";
    }

    document.addEventListener("keydown", function (evento) {
        if (!document.getElementById("rep-play") || esCampoDeTexto(evento.target)) {
            return;
        }
        if (evento.ctrlKey || evento.altKey || evento.metaKey) {
            return;
        }
        var tecla = evento.key;
        var hecho = true;
        if (tecla === " ") {
            pulsar("rep-play");
        } else if (tecla === "ArrowRight") {
            pulsar("rep-siguiente");
        } else if (tecla === "ArrowLeft") {
            pulsar("rep-anterior");
        } else if (tecla >= "1" && tecla <= String(NUMERO_VELOCIDADES)) {
            var opciones = document.querySelectorAll("#rep-velocidad input");
            var opcion = opciones[Number(tecla) - 1];
            if (opcion) {
                opcion.click();
            }
        } else if (tecla === "v" || tecla === "V") {
            ponerVista(vista === "mapa" ? "radar" : "mapa");
        } else if (tecla === "f" || tecla === "F") {
            seguirUltimo();
        } else if (tecla === "Escape") {
            seguir(null);
        } else {
            hecho = false;
        }
        if (hecho) {
            // Sin esto, la barra espaciadora también "pulsaría" el último botón que se haya tocado con el ratón
            evento.preventDefault();
            if (document.activeElement && document.activeElement.blur) {
                document.activeElement.blur();
            }
        }
    });

    // Tecla F: sigue al último avión que ha despegado de los que están en el aire
    function seguirUltimo() {
        if (ultimoResultado === null || ultimoResultado.aviones.length === 0) {
            return;
        }
        var ultimo = ultimoResultado.aviones[0];
        ultimoResultado.aviones.forEach(function (avion) {
            if (avion.vuelo.t[0] > ultimo.vuelo.t[0]) {
                ultimo = avion;
            }
        });
        seguido = null;     // así seguir() no lo interpreta como "dejar de seguir"
        seguir(ultimo.numero);
    }

    // Paneles (HTML que va dentro de un dcc.Markdown)

    var TEXTO_ESTADO = {mal: "Below 3 NM", estela: "Below wake", bien: "OK"};

    function panelParejas(filas, vuelos) {
        if (filas.length === 0) {
            return "<p class='rep-vacio'>No pair in the air at this moment.</p>";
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
            html += "<tr><td>" + vuelos[pareja.precedente].callsign + "&nbsp;→ " + vuelos[pareja.sucesivo].callsign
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
             + caja(resultado.aviones.length, "in the air")
             + caja(resultado.despegados + " / " + resultado.total, "departed")
             + caja(cercana, "closest pair", claseCercana)
             + caja(pasados + " / " + eventos.length, "events passed")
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

    // Callback de Dash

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
            return [nada, nada, nada, nada, nada, nada, nada];
        }
        var disparo = "";
        var contexto = window.dash_clientside.callback_context;
        if (contexto && contexto.triggered && contexto.triggered.length > 0) {
            disparo = contexto.triggered[0].prop_id.split(".")[0];
        }
        var nuevo = nuevoEstado(disparo, estado, datos, valorBarra, velocidad, eventoElegido);

        // ¿Página recién montada (otros datos) o salto del reloj? Entonces fichas y avisos empiezan de cero
        var paginaNueva = (datos !== datosAnteriores);
        if (paginaNueva) {
            datosAnteriores = datos;
            fichas = {};
            estadoParejas = {};
            if (seguido !== null && !datos.vuelos[seguido]) {
                seguido = null;
            }
            aplicarVista();
            pintarSeguimiento();
        }
        var salto = paginaNueva || tAnterior === null || nuevo.t < tAnterior || nuevo.t - tAnterior > SALTO_S;
        tAnterior = nuevo.t;
        ultimoDibujo = nuevo.t;

        var resultado = fotograma(datos, nuevo.t);
        ultimoResultado = resultado;
        dibujarMapa(resultado.mapa, centroSeguido(resultado));
        dibujarPerfil(resultado.perfil);
        actualizarFichas(resultado.aviones, salto);
        comprobarAvisos(resultado.parejas, datos.vuelos, nuevo.t, salto);
        if (window.radarLEBL) {
            window.radarLEBL.sincronizar(datos, nuevo, resultado, salto);
        }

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
            panelParejas(resultado.parejas, datos.vuelos),
            indicadores(resultado, nuevo.t, datos.eventos),
            nuevo
        ];
    }

    // Lo que usa radar.js: la posición de un vuelo, a quién sigue la cámara y cómo seguir a otro
    window.repeticionLEBL = {
        posicion: posicion,
        seguido: function () { return seguido; },
        seguir: seguir,
        colores: leerColores,
        textoHora: textoHora
    };

    window.dash_clientside = Object.assign({}, window.dash_clientside, {
        repeticion: {avanzar: avanzar}
    });
})();
