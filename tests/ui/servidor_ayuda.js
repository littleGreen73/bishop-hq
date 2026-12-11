'use strict';
/*
 * Ayudas comunes de las pruebas con servidor (servidor*.test.js): abrir la página contra el servidor falso y leer lo que se ve.
 * Este fichero no se llama *.test.js para que `node --test tests/ui` no lo ejecute como prueba.
 */
const assert = require('node:assert/strict');
const { cargarApp, MALAS_CADENAS } = require('./harness.js');
const { crearServidor, modeloDemo, copia } = require('./servidor_falso.js');

/** Abre la página contra el servidor falso (op.servidor o uno nuevo; op.modelo lo sustituye) y espera a que termine la carga inicial. */
async function abrir(op = {}) {
  const servidor = op.servidor || crearServidor(op.modelo ? { modelo: op.modelo } : {});
  const a = cargarApp({ ...op, servidor });
  a.servidor = servidor;
  await a.arranque;
  await a.asentar();
  return a;
}

/** Abre la página como file:// (sin servidor): son los datos de ejemplo de siempre. */
async function abrirSinServidor(op = {}) {
  const a = cargarApp(op);
  await a.arranque;
  await a.asentar();
  return a;
}

const toast = a => a.$('#toast').textContent;
const etiqueta = a => { const e = a.$('#src'); return e && !e.hidden ? e.textContent : ''; };
const casilla = (a, id) => a.$$('[data-task]').find(x => x.dataset.task === id) || null;
const casillaHabito = (a, id) => a.$$('[data-hab]').find(x => x.dataset.hab === String(id)) || null;
const marcar = (a, el, valor) => { el.checked = valor; return a.cambiar(el); };
const texto = a => a.$('#app').textContent;
const sinErrores = a => a.consola.filter(c => c[0] === 'error').map(c => c[1].map(String).join(' '));

/** Peticiones de escritura al servidor falso (todo lo que no es GET /api/panel ni música). */
const escrituras = a => a.servidor.llamadas.filter(l => l.metodo === 'POST' && l.ruta !== '/api/music');

/** Modelo del servidor (copia del demo) con cambios a medida. */
function modeloCon(fn) {
  const m = copia(modeloDemo());
  fn(m);
  return m;
}

/** Comprueba que una vista no pinta cadenas de datos rotos. */
function limpia(html, donde) {
  const m = MALAS_CADENAS.exec(html);
  assert.equal(m, null, `${donde}: aparece «${m && html.slice(Math.max(0, m.index - 60), m.index + 60)}»`);
}

module.exports = { abrir, abrirSinServidor, toast, etiqueta, casilla, casillaHabito, marcar, texto, sinErrores, escrituras, modeloCon, limpia, crearServidor, modeloDemo, copia, cargarApp };
