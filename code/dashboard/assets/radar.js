/*
 * radar.js
 *
 * Pantalla radar (PPI, "plan position indicator") de la página Live replay. Dibuja en un <canvas> lo mismo
 * que el mapa, pero como en la consola de un controlador:
 *   - centro en el DVOR BCN, anillos de distancia cada pocas millas y marcas de rumbo alrededor;
 *   - la pista 24L/06R y la radial 234 (del DVOR al punto de costa) de referencia;
 *   - un haz que da una vuelta cada PERIODO_BARRIDO_MS milisegundos, con una estela que se va apagando;
 *   - cada avión es un eco: solo se "pinta" cuando el haz pasa por su rumbo, y después se va apagando hasta la
 *     vuelta siguiente. Los ecos de las vueltas anteriores quedan detrás como un rastro cada vez más tenue;
 *   - junto al último eco, la etiqueta del avión (callsign, altitud en centenares de pies e IAS), y entre las
 *     parejas en el aire una línea del color de su estado (verde, ámbar o rojo, como en el mapa).
 *
 * No tiene reloj propio: replay.js le pasa en cada fotograma (cada 200 ms) la hora de la repetición, si está
 * en marcha y a qué velocidad (sincronizar), y aquí se dibuja a 60 imágenes por segundo extrapolando la hora
 * entre fotograma y fotograma. Así el radar y el mapa enseñan siempre el mismo instante.
 *
 * Las posiciones se pasan de grados a millas respecto al DVOR tratando la Tierra como plana (en 40 NM la
 * diferencia con la proyección estereográfica es despreciable para dibujar).
 */

(function () {
    "use strict";

    var PERIODO_BARRIDO_MS = 4000;    // una vuelta de la antena cada 4 s, como un radar de aproximación
    var ESTELA_HAZ = Math.PI / 4;     // ángulo de la estela luminosa que deja el haz (45°)
    var VUELTAS_VIDA_ECO = 2.5;       // un eco tarda dos vueltas y media en apagarse del todo
    var ECOS_POR_AVION = 6;           // ecos que se guardan de cada avión (el rastro)
    var ALCANCES_NM = [10, 20, 30, 45];
    var ANILLO_CADA_NM = {10: 2, 20: 5, 30: 5, 45: 10};
    var ALCANCE_INICIAL = 1;          // posición en ALCANCES_NM: 20 NM
    var MARGEN_PX = 26;               // hueco entre el último anillo y el borde (para los rumbos)
    var RADIO_ECO = 3.2;
    var RADIO_ECO_ULTIMO = 4.6;
    var DISTANCIA_CLIC_PX = 16;       // un clic a menos de esto de un eco sigue a ese avión
    var NM_POR_GRADO = 60;
    var PIES_POR_CENTENAR = 100;
    var DESFASE_ETIQUETA_PX = 14;     // distancia del eco al centro de su etiqueta
    var LETRA_PX = 13;                // tamaño de todos los textos (que se lean bien en un proyector)
    var ALTO_ETIQUETA_PX = 32;        // dos líneas: callsign y altitud / IAS
    var HUECO_ETIQUETAS_PX = 2;       // separación mínima entre dos etiquetas
    var ALTO_AYUDA_PX = 30;           // franja de abajo para el texto de ayuda (el "180" no llega a ella)
    // Sitios donde se prueba a poner la etiqueta, por orden: [derecha (1) o izquierda (-1), arriba (-) o abajo
    // (+) en múltiplos de DESFASE_ETIQUETA_PX]. Se queda la primera que no pisa a otra etiqueta ni a otro eco.
    var POSICIONES_ETIQUETA = [[1, -1], [1, 1], [-1, -1], [-1, 1], [1, -2], [1, 2], [-1, -2], [-1, 2]];

    // Estado
    var lienzo = null;
    var datos = null;
    var reloj = null;                 // {t, jugando, velocidad, marca}: la hora de la repetición en 'marca'
    var resultado = null;             // último fotograma de replay.js (para el estado de las parejas)
    var ecos = {};                    // número de vuelo -> lista de ecos {x, y, alt, ias, momento}
    var anguloAnterior = null;
    var posicionEtiqueta = {};        // número de vuelo -> sitio de su etiqueta (se repite si sigue libre)
    var alcance = ALCANCE_INICIAL;
    var enMarcha = false;
    var esVisible = false;
    var colores = null;

    // Utilidades

    function variable(nombre) {
        return getComputedStyle(document.documentElement).getPropertyValue("--" + nombre).trim();
    }

    function leerColores() {
        if (colores === null) {
            var base = window.repeticionLEBL.colores();
            colores = {
                pista: base.pista, estado: base.estado, texto: base.texto, principal: base.principal,
                fondo: variable("radar-fondo"), anillo: variable("radar-anillo"), haz: variable("radar-haz"),
                suave: variable("texto-suave"), cifras: variable("familia-cifras"), titulos: variable("familia-titulos")
            };
        }
        return colores;
    }

    // Millas (este, norte) de un punto respecto al centro de la pantalla
    function aMillas(lat, lon) {
        var centro = datos.escena.centro;
        var x = (lon - centro[1]) * NM_POR_GRADO * Math.cos(centro[0] * Math.PI / 180);
        var y = (lat - centro[0]) * NM_POR_GRADO;
        return {x: x, y: y};
    }

    // Rumbo (0 = norte, en sentido horario, de 0 a 2π) de un punto visto desde el centro
    function rumbo(x, y) {
        var angulo = Math.atan2(x, y);
        if (angulo < 0) {
            angulo = angulo + 2 * Math.PI;
        }
        return angulo;
    }

    // ¿Ha pasado el haz por 'angulo' entre el fotograma anterior y este? (con la vuelta de 2π a 0)
    function haBarrido(angulo, desde, hasta) {
        if (desde <= hasta) {
            return angulo > desde && angulo <= hasta;
        }
        return angulo > desde || angulo <= hasta;
    }

    // Hora de la repetición ahora mismo: la del último fotograma más lo que ha pasado desde entonces
    function horaActual(ahora) {
        if (!reloj.jugando) {
            return reloj.t;
        }
        var t = reloj.t + ((ahora - reloj.marca) / 1000) * reloj.velocidad;
        return Math.min(t, datos.fin);
    }

    // Lo que llama replay.js

    function sincronizar(nuevosDatos, estado, nuevoResultado, salto) {
        // Página nueva o salto del reloj: se borra el rastro y en la siguiente imagen se pintan todos los aviones
        // de golpe (sin esperar a que pase el haz), para no dejar la pantalla vacía durante una vuelta
        if (nuevosDatos !== datos || salto) {
            ecos = {};
            anguloAnterior = null;
        }
        datos = nuevosDatos;
        resultado = nuevoResultado;
        reloj = {t: estado.t, jugando: estado.jugando, velocidad: estado.velocidad, marca: performance.now()};
        arrancar();
    }

    function visible(siONo) {
        esVisible = siONo;
        arrancar();
    }

    // Empieza el bucle de dibujo si hay lienzo en la página y no estaba ya en marcha
    function arrancar() {
        if (enMarcha || datos === null) {
            return;
        }
        lienzo = document.getElementById("rep-radar");
        if (!lienzo) {
            return;
        }
        prepararLienzo(lienzo);
        enMarcha = true;
        requestAnimationFrame(dibujar);
    }

    // Ratón sobre el lienzo: la rueda cambia el alcance y un clic sigue al avión del eco más cercano
    function prepararLienzo(elemento) {
        if (elemento.radarPreparado) {
            return;
        }
        elemento.radarPreparado = true;
        elemento.addEventListener("wheel", function (evento) {
            evento.preventDefault();
            if (evento.deltaY > 0) {
                alcance = Math.min(alcance + 1, ALCANCES_NM.length - 1);
            } else {
                alcance = Math.max(alcance - 1, 0);
            }
        }, {passive: false});
        elemento.addEventListener("click", function (evento) {
            var caja = elemento.getBoundingClientRect();
            var px = evento.clientX - caja.left;
            var py = evento.clientY - caja.top;
            var mejor = null;
            var mejorDistancia = DISTANCIA_CLIC_PX;
            Object.keys(ecos).forEach(function (clave) {
                var lista = ecos[clave];
                var ultimo = lista[lista.length - 1];
                var pantalla = aPantalla(ultimo.x, ultimo.y, elemento.clientWidth, elemento.clientHeight);
                var distancia = Math.hypot(pantalla.x - px, pantalla.y - py);
                if (distancia < mejorDistancia) {
                    mejor = Number(clave);
                    mejorDistancia = distancia;
                }
            });
            if (mejor !== null) {
                window.repeticionLEBL.seguir(mejor);
            }
        });
    }

    // Geometría de la pantalla

    // El círculo del radar ocupa el lienzo menos la franja de abajo, que es para el texto de ayuda
    function radioPantalla(ancho, alto) {
        return Math.min(ancho, alto - ALTO_AYUDA_PX) / 2 - MARGEN_PX;
    }

    function centroPantalla(ancho, alto) {
        return {x: ancho / 2, y: (alto - ALTO_AYUDA_PX) / 2};
    }

    // Píxeles de un punto en millas (respecto al centro del círculo)
    function aPantalla(x, y, ancho, alto) {
        var escala = radioPantalla(ancho, alto) / ALCANCES_NM[alcance];
        var centro = centroPantalla(ancho, alto);
        return {x: centro.x + x * escala, y: centro.y - y * escala};
    }

    // Dibujo

    function dibujarFondo(ctx, ancho, alto, color) {
        var centro = centroPantalla(ancho, alto);
        var cx = centro.x;
        var cy = centro.y;
        var radio = radioPantalla(ancho, alto);
        ctx.fillStyle = color.fondo;
        ctx.fillRect(0, 0, ancho, alto);

        // Brillo muy suave en el centro, como el fósforo de una pantalla de tubo
        var brillo = ctx.createRadialGradient(cx, cy, 0, cx, cy, radio);
        brillo.addColorStop(0, color.haz);
        brillo.addColorStop(1, "rgba(0, 0, 0, 0)");
        ctx.globalAlpha = 0.25;
        ctx.fillStyle = brillo;
        ctx.beginPath();
        ctx.arc(cx, cy, radio, 0, 2 * Math.PI);
        ctx.fill();
        ctx.globalAlpha = 1;

        // Anillos de distancia con su número
        var maximo = ALCANCES_NM[alcance];
        var paso = ANILLO_CADA_NM[maximo];
        ctx.strokeStyle = color.anillo;
        ctx.fillStyle = color.suave;
        ctx.lineWidth = 1;
        ctx.font = LETRA_PX + "px " + color.cifras;
        ctx.textAlign = "left";
        ctx.textBaseline = "bottom";
        for (var nm = paso; nm <= maximo; nm = nm + paso) {
            var r = radio * nm / maximo;
            ctx.beginPath();
            ctx.arc(cx, cy, r, 0, 2 * Math.PI);
            ctx.stroke();
            ctx.fillText(nm + "", cx + 3, cy - r - 1);
        }

        // Marcas de rumbo cada 10° y números cada 30° alrededor del último anillo
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        for (var grados = 0; grados < 360; grados = grados + 10) {
            var angulo = grados * Math.PI / 180;
            var largo = (grados % 30 === 0) ? 9 : 4;
            var sx = Math.sin(angulo);
            var sy = -Math.cos(angulo);
            ctx.beginPath();
            ctx.moveTo(cx + sx * radio, cy + sy * radio);
            ctx.lineTo(cx + sx * (radio + largo), cy + sy * (radio + largo));
            ctx.stroke();
            if (grados % 30 === 0) {
                ctx.fillText(String(grados).padStart(3, "0"), cx + sx * (radio + 18), cy + sy * (radio + 18));
            }
        }

        // Cruz del centro (el DVOR) y la radial 234 hasta el borde, discontinua
        ctx.strokeStyle = color.anillo;
        ctx.beginPath();
        ctx.moveTo(cx - 6, cy);
        ctx.lineTo(cx + 6, cy);
        ctx.moveTo(cx, cy - 6);
        ctx.lineTo(cx, cy + 6);
        ctx.stroke();
        var costa = aMillas(datos.escena.costa[0], datos.escena.costa[1]);
        var largoCosta = Math.hypot(costa.x, costa.y);
        var borde = aPantalla(costa.x / largoCosta * maximo, costa.y / largoCosta * maximo, ancho, alto);
        ctx.setLineDash([4, 6]);
        ctx.strokeStyle = color.suave;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(borde.x, borde.y);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = color.suave;
        ctx.fillText("R-234", (cx + borde.x) / 2 - 18, (cy + borde.y) / 2 + 8);

        // La pista
        var pista = datos.escena.pista;
        var a = aMillas(pista[0], pista[1]);
        var b = aMillas(pista[2], pista[3]);
        var pa = aPantalla(a.x, a.y, ancho, alto);
        var pb = aPantalla(b.x, b.y, ancho, alto);
        ctx.strokeStyle = color.texto;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(pa.x, pa.y);
        ctx.lineTo(pb.x, pb.y);
        ctx.stroke();
        ctx.lineWidth = 1;
    }

    // El haz: una línea brillante y, detrás, una estela que se apaga (degradado cónico)
    function dibujarHaz(ctx, ancho, alto, angulo, color) {
        var centro = centroPantalla(ancho, alto);
        var cx = centro.x;
        var cy = centro.y;
        var radio = radioPantalla(ancho, alto);
        var anguloLienzo = angulo - Math.PI / 2;     // en el lienzo el ángulo 0 apunta al este
        if (ctx.createConicGradient) {
            var degradado = ctx.createConicGradient(anguloLienzo - ESTELA_HAZ, cx, cy);
            degradado.addColorStop(0, "rgba(0, 0, 0, 0)");
            degradado.addColorStop(ESTELA_HAZ / (2 * Math.PI), color.haz);
            degradado.addColorStop(ESTELA_HAZ / (2 * Math.PI) + 0.001, "rgba(0, 0, 0, 0)");
            ctx.fillStyle = degradado;
            ctx.beginPath();
            ctx.moveTo(cx, cy);
            ctx.arc(cx, cy, radio, anguloLienzo - ESTELA_HAZ, anguloLienzo);
            ctx.closePath();
            ctx.fill();
        }
        ctx.strokeStyle = color.principal;
        ctx.lineWidth = 1.5;
        ctx.shadowColor = color.principal;
        ctx.shadowBlur = 8;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + Math.cos(anguloLienzo) * radio, cy + Math.sin(anguloLienzo) * radio);
        ctx.stroke();
        ctx.shadowBlur = 0;
        ctx.lineWidth = 1;
    }

    // Guarda un eco nuevo de cada avión por el que acaba de pasar el haz
    function pintarEcos(t, angulo, ahora) {
        var vuelos = datos.vuelos;
        for (var v = 0; v < vuelos.length; v++) {
            var vuelo = vuelos[v];
            if (t < vuelo.t[0] || t > vuelo.t[vuelo.t.length - 1]) {
                continue;
            }
            var p = window.repeticionLEBL.posicion(vuelo, t);
            if (p === null) {
                continue;
            }
            var m = aMillas(p.lat, p.lon);
            if (anguloAnterior !== null && !haBarrido(rumbo(m.x, m.y), anguloAnterior, angulo)) {
                continue;
            }
            // Sin ángulo anterior (primera imagen) se pinta todo una vez, para no empezar con la pantalla vacía
            if (ecos[v] === undefined) {
                ecos[v] = [];
            }
            ecos[v].push({x: m.x, y: m.y, alt: p.alt, ias: p.ias, momento: ahora});
            if (ecos[v].length > ECOS_POR_AVION) {
                ecos[v].shift();
            }
        }
    }

    // Brillo de un eco según las vueltas que han pasado desde que se pintó (1 recién pintado, 0 apagado)
    function brilloEco(eco, ahora) {
        var vueltas = (ahora - eco.momento) / PERIODO_BARRIDO_MS;
        return Math.max(0, 1 - vueltas / VUELTAS_VIDA_ECO);
    }

    function dibujarEcos(ctx, ancho, alto, ahora, color) {
        var ultimos = {};
        Object.keys(ecos).forEach(function (clave) {
            var lista = ecos[clave];
            var vuelo = datos.vuelos[clave];
            var colorPista = color.pista[vuelo.pista] || color.texto;
            // Si el último eco ya está apagado, el avión ha salido: se olvida
            if (brilloEco(lista[lista.length - 1], ahora) <= 0) {
                delete ecos[clave];
                delete posicionEtiqueta[clave];
                return;
            }
            for (var i = 0; i < lista.length; i++) {
                var eco = lista[i];
                var brillo = brilloEco(eco, ahora);
                if (brillo <= 0) {
                    continue;
                }
                var esUltimo = (i === lista.length - 1);
                var pantalla = aPantalla(eco.x, eco.y, ancho, alto);
                ctx.globalAlpha = esUltimo ? brillo : brillo * 0.45;
                ctx.fillStyle = colorPista;
                if (esUltimo) {
                    ctx.shadowColor = colorPista;
                    ctx.shadowBlur = 12 * brillo;
                }
                ctx.beginPath();
                ctx.arc(pantalla.x, pantalla.y, esUltimo ? RADIO_ECO_ULTIMO : RADIO_ECO, 0, 2 * Math.PI);
                ctx.fill();
                ctx.shadowBlur = 0;
                if (esUltimo) {
                    ultimos[clave] = {x: pantalla.x, y: pantalla.y, eco: eco, brillo: brillo, vuelo: vuelo,
                                      color: colorPista};
                }
            }
        });
        ctx.globalAlpha = 1;
        return ultimos;
    }

    // Líneas entre las parejas que están en el aire, entre sus últimos ecos, con su distancia
    function dibujarParejas(ctx, ultimos, color) {
        if (resultado === null) {
            return;
        }
        ctx.font = LETRA_PX + "px " + color.cifras;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        resultado.parejas.forEach(function (fila) {
            var a = ultimos[fila.pareja.precedente];
            var b = ultimos[fila.pareja.sucesivo];
            if (a === undefined || b === undefined) {
                return;
            }
            var colorPareja = color.estado[fila.estado];
            ctx.globalAlpha = 0.75 * Math.min(a.brillo, b.brillo) + 0.25;
            ctx.strokeStyle = colorPareja;
            ctx.lineWidth = (fila.estado === "bien") ? 1 : 2;
            ctx.setLineDash([3, 4]);
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();
            ctx.setLineDash([]);
            ctx.fillStyle = colorPareja;
            ctx.fillText(fila.distancia.toFixed(1), (a.x + b.x) / 2, (a.y + b.y) / 2 - 8);
        });
        ctx.globalAlpha = 1;
        ctx.lineWidth = 1;
    }

    // Caja de la etiqueta de un eco en uno de los sitios de POSICIONES_ETIQUETA (x, y es la esquina de arriba
    // a la izquierda)
    function cajaEtiqueta(u, posicion, anchoTexto) {
        var x = u.x + DESFASE_ETIQUETA_PX;
        if (posicion[0] < 0) {
            x = u.x - DESFASE_ETIQUETA_PX - anchoTexto;
        }
        var centroY = u.y + posicion[1] * DESFASE_ETIQUETA_PX;
        return {x: x, y: centroY - ALTO_ETIQUETA_PX / 2, ancho: anchoTexto, alto: ALTO_ETIQUETA_PX};
    }

    function seSolapan(a, b) {
        return a.x < b.x + b.ancho + HUECO_ETIQUETAS_PX && b.x < a.x + a.ancho + HUECO_ETIQUETAS_PX
            && a.y < b.y + b.alto + HUECO_ETIQUETAS_PX && b.y < a.y + a.alto + HUECO_ETIQUETAS_PX;
    }

    function estaLibre(caja, ocupadas) {
        for (var i = 0; i < ocupadas.length; i++) {
            if (seSolapan(caja, ocupadas[i])) {
                return false;
            }
        }
        return true;
    }

    // Elige el sitio de la etiqueta: el de la imagen anterior si sigue libre (así no salta de un lado a otro)
    // y si no, el primero libre de POSICIONES_ETIQUETA. Si no queda ninguno libre, el primero.
    function colocarEtiqueta(clave, u, anchoTexto, ocupadas) {
        var candidatas = [];
        if (posicionEtiqueta[clave] !== undefined) {
            candidatas.push(posicionEtiqueta[clave]);
        }
        POSICIONES_ETIQUETA.forEach(function (posicion) {
            candidatas.push(posicion);
        });
        for (var i = 0; i < candidatas.length; i++) {
            var caja = cajaEtiqueta(u, candidatas[i], anchoTexto);
            if (estaLibre(caja, ocupadas)) {
                posicionEtiqueta[clave] = candidatas[i];
                return caja;
            }
        }
        posicionEtiqueta[clave] = POSICIONES_ETIQUETA[0];
        return cajaEtiqueta(u, POSICIONES_ETIQUETA[0], anchoTexto);
    }

    // Etiqueta de cada avión junto a su último eco: callsign y, debajo, altitud (centenares de ft) e IAS.
    // Las etiquetas se colocan una a una sin pisar las ya puestas ni los ecos (primero la del avión seguido).
    function dibujarEtiquetas(ctx, ultimos, color) {
        var seguido = window.repeticionLEBL.seguido();
        var orden = [];
        var ocupadas = [];
        Object.keys(ultimos).forEach(function (clave) {
            if (Number(clave) === seguido) {
                orden.unshift(clave);
            } else {
                orden.push(clave);
            }
            var u = ultimos[clave];
            ocupadas.push({x: u.x - RADIO_ECO_ULTIMO, y: u.y - RADIO_ECO_ULTIMO,
                           ancho: 2 * RADIO_ECO_ULTIMO, alto: 2 * RADIO_ECO_ULTIMO});
        });
        ctx.textAlign = "left";
        ctx.textBaseline = "alphabetic";
        orden.forEach(function (clave) {
            var u = ultimos[clave];
            var altitud = String(Math.max(0, Math.round(u.eco.alt / PIES_POR_CENTENAR))).padStart(3, "0");
            var ias = (u.eco.ias === null) ? "---" : String(Math.round(u.eco.ias));
            var segundaLinea = altitud + "  " + ias;
            ctx.font = "bold " + LETRA_PX + "px " + color.cifras;
            var anchoTexto = ctx.measureText(u.vuelo.callsign).width;
            ctx.font = LETRA_PX + "px " + color.cifras;
            anchoTexto = Math.max(anchoTexto, ctx.measureText(segundaLinea).width);
            var caja = colocarEtiqueta(clave, u, anchoTexto, ocupadas);
            ocupadas.push(caja);

            // Rayita del eco al lado de la etiqueta que le toca
            var finX = caja.x - 2;
            if (caja.x < u.x) {
                finX = caja.x + caja.ancho + 2;
            }
            var finY = caja.y + caja.alto / 2;
            var largo = Math.hypot(finX - u.x, finY - u.y);
            ctx.globalAlpha = Math.max(0.35, u.brillo);
            ctx.strokeStyle = u.color;
            ctx.beginPath();
            ctx.moveTo(u.x + (finX - u.x) / largo * RADIO_ECO_ULTIMO, u.y + (finY - u.y) / largo * RADIO_ECO_ULTIMO);
            ctx.lineTo(finX, finY);
            ctx.stroke();

            ctx.fillStyle = color.texto;
            ctx.font = "bold " + LETRA_PX + "px " + color.cifras;
            ctx.fillText(u.vuelo.callsign, caja.x, caja.y + LETRA_PX);
            ctx.fillStyle = u.color;
            ctx.font = LETRA_PX + "px " + color.cifras;
            ctx.fillText(segundaLinea, caja.x, caja.y + 2 * LETRA_PX + 2);
            if (Number(clave) === seguido) {
                ctx.strokeStyle = color.texto;
                ctx.lineWidth = 1.5;
                ctx.strokeRect(u.x - 9, u.y - 9, 18, 18);
                ctx.lineWidth = 1;
            }
        });
        ctx.globalAlpha = 1;
    }

    // Rótulos fijos de las esquinas: alcance, hora y cómo usarlo
    function dibujarRotulos(ctx, ancho, alto, t, color) {
        ctx.fillStyle = color.principal;
        ctx.font = LETRA_PX + "px " + color.titulos;
        ctx.textAlign = "left";
        ctx.textBaseline = "top";
        ctx.fillText("LEBL  PPI  ·  RANGE " + ALCANCES_NM[alcance] + " NM", 12, 10);
        ctx.textAlign = "right";
        ctx.font = "bold 14px " + color.cifras;
        ctx.fillText(window.repeticionLEBL.textoHora(t) + " UTC", ancho - 12, 10);
        ctx.fillStyle = color.suave;
        ctx.font = LETRA_PX + "px " + color.titulos;
        ctx.textAlign = "left";
        ctx.textBaseline = "bottom";
        ctx.fillText("Scroll: range  ·  click an echo to follow it  ·  label: callsign, altitude (100 ft), IAS",
                     12, alto - 10);
    }

    function dibujar() {
        // Si la página ya no está (otra pestaña o se ha vuelto a montar), el bucle se para
        if (!document.body.contains(lienzo)) {
            enMarcha = false;
            lienzo = null;
            arrancar();
            return;
        }
        requestAnimationFrame(dibujar);
        var ahora = performance.now();
        var angulo = ((ahora % PERIODO_BARRIDO_MS) / PERIODO_BARRIDO_MS) * 2 * Math.PI;
        var t = horaActual(ahora);
        // Los ecos se pintan aunque no se vea la pantalla, para que al cambiar a ella ya haya rastro
        pintarEcos(t, angulo, ahora);
        anguloAnterior = angulo;
        if (!esVisible) {
            return;
        }

        // Tamaño real en píxeles de la pantalla (nítido en pantallas de alta densidad)
        var densidad = window.devicePixelRatio || 1;
        var ancho = lienzo.clientWidth;
        var alto = lienzo.clientHeight;
        if (lienzo.width !== Math.round(ancho * densidad) || lienzo.height !== Math.round(alto * densidad)) {
            lienzo.width = Math.round(ancho * densidad);
            lienzo.height = Math.round(alto * densidad);
        }
        var ctx = lienzo.getContext("2d");
        ctx.setTransform(densidad, 0, 0, densidad, 0, 0);
        var color = leerColores();
        dibujarFondo(ctx, ancho, alto, color);
        dibujarHaz(ctx, ancho, alto, angulo, color);
        var ultimos = dibujarEcos(ctx, ancho, alto, ahora, color);
        dibujarParejas(ctx, ultimos, color);
        dibujarEtiquetas(ctx, ultimos, color);
        dibujarRotulos(ctx, ancho, alto, t, color);
    }

    window.radarLEBL = {sincronizar: sincronizar, visible: visible};
})();
