/*
 * efectos.js
 *
 * Contadores de todo el dashboard (Dash lo carga solo, como todo lo de assets/): cada cifra con la clase
 * "contador" (las tarjetas KPI de comun.py) sube de 0 a su valor cuando aparece en la página. Sirve para
 * cualquier texto: "524", "9.2 %", "366 / 398 ft" o "2.73 NM"; se animan todos los números que tenga, con
 * sus mismos decimales, y el resto del texto se deja igual.
 *
 * Las páginas las crea Dash en cualquier momento (al cambiar de pestaña o de filtros), así que en vez de
 * buscar las cifras una vez se vigila la página con un MutationObserver y se anima cada cifra nueva.
 *
 * Ojo con React: no se puede sustituir el nodo de texto de una cifra, porque React lo sigue usando para sus
 * cambios. Por eso solo se cambia su valor (nodeValue), que es lo mismo que hace React al actualizarlo.
 */

(function () {
    "use strict";

    var NUMERO = /\d+(?:\.\d+)?/g;      // números del texto: enteros o con decimales

    // Duración de la animación: variable CSS que escribe estilo.py (DURACION_CONTADOR_MS)
    function duracion() {
        var valor = getComputedStyle(document.documentElement).getPropertyValue("--duracion-contador");
        return Number(valor) || 1000;
    }

    // Curva "ease-out" cúbica: rápida al principio y frenando al final
    function frenada(x) {
        return 1 - Math.pow(1 - x, 3);
    }

    // Texto con todos sus números multiplicados por 'fraccion' (con los mismos decimales que el original)
    function textoParcial(original, fraccion) {
        return original.replace(NUMERO, function (numero) {
            var decimales = 0;
            var punto = numero.indexOf(".");
            if (punto !== -1) {
                decimales = numero.length - punto - 1;
            }
            return (Number(numero) * fraccion).toFixed(decimales);
        });
    }

    // Sube la cifra de un elemento de 0 a su valor. Mientras dura, el elemento lleva data-animando = "1" y
    // data-contado guarda el valor final; si Dash cambia la cifra a mitad (el texto ya no es el último que se ha
    // escrito aquí), se deja de animar y revisar() la vuelve a contar desde 0 con el valor nuevo.
    function animar(elemento) {
        var nodo = elemento.firstChild;
        var final = nodo.nodeValue;
        elemento.dataset.contado = final;
        if (final.search(NUMERO) === -1) {
            return;            // "-" u otro texto sin cifras: no hay nada que contar
        }
        elemento.dataset.animando = "1";
        var inicio = performance.now();
        var total = duracion();
        var escrito = textoParcial(final, 0);
        nodo.nodeValue = escrito;
        function paso(ahora) {
            if (elemento.firstChild !== nodo || nodo.nodeValue !== escrito) {
                elemento.dataset.animando = "0";
                delete elemento.dataset.contado;
                return;
            }
            var fraccion = Math.min(1, (ahora - inicio) / total);
            escrito = textoParcial(final, frenada(fraccion));
            if (fraccion >= 1) {
                escrito = final;
            }
            nodo.nodeValue = escrito;
            if (fraccion < 1) {
                requestAnimationFrame(paso);
            } else {
                elemento.dataset.animando = "0";
            }
        }
        requestAnimationFrame(paso);
    }

    // Anima las cifras nuevas y las que Dash ha cambiado desde la última vez que se contaron
    function revisar() {
        var cifras = document.querySelectorAll(".contador");
        cifras.forEach(function (elemento) {
            var nodo = elemento.firstChild;
            if (!nodo || nodo.nodeType !== Node.TEXT_NODE || elemento.dataset.animando === "1") {
                return;
            }
            if (elemento.dataset.contado !== nodo.nodeValue) {
                animar(elemento);
            }
        });
    }

    // Se mira la página cada vez que Dash añade o cambia algo (agrupado en una imagen para no repetir trabajo)
    var pendiente = false;
    var vigilante = new MutationObserver(function () {
        if (pendiente) {
            return;
        }
        pendiente = true;
        requestAnimationFrame(function () {
            pendiente = false;
            revisar();
        });
    });

    function empezar() {
        vigilante.observe(document.body, {childList: true, characterData: true, subtree: true});
        revisar();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", empezar);
    } else {
        empezar();
    }
})();
