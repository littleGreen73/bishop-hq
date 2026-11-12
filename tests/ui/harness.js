'use strict';
/*
 * Carga index.html en un contexto `vm` con un DOM mínimo (tests/ui/dom.js), almacenamiento en memoria,
 * temporizadores y fecha controlados y un fetch espía. No usa jsdom ni dependencias externas.
 * Este fichero no se llama *.test.js para que `node --test tests/ui` no lo ejecute como prueba.
 */
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { Documento, crearEvento, despachar } = require('./dom.js');

const RAIZ = path.resolve(__dirname, '..', '..');
const RUTA_INDEX = path.join(RAIZ, 'index.html');

const leerIndex = () => fs.readFileSync(RUTA_INDEX, 'utf8');

function partirIndex(html) {
  const ini = html.indexOf('<script>');
  const fin = html.lastIndexOf('</script>');
  const cuerpo = /<body[^>]*>([\s\S]*)$/.exec(html.slice(0, ini));
  if (ini < 0 || fin < ini || !cuerpo) throw new Error('index.html: no se encuentra el <body> o el <script> principal');
  return {
    cuerpo: cuerpo[1],
    script: html.slice(ini + '<script>'.length, fin),
    lineaInicial: html.slice(0, ini).split('\n').length - 1
  };
}

function crearAlmacen(inicial, falla) {
  const datos = new Map(Object.entries(inicial || {}));
  const error = () => { throw new Error('localStorage no disponible (pruebas)'); };
  return {
    getItem: k => { if (falla) error(); return datos.has(k) ? datos.get(k) : null; },
    setItem: (k, v) => { if (falla) error(); datos.set(k, String(v)); },
    removeItem: k => { if (falla) error(); datos.delete(k); },
    clear: () => { if (falla) error(); datos.clear(); },
    get length() { return datos.size; },
    key: i => [...datos.keys()][i] ?? null,
    leer: k => (datos.has(k) ? datos.get(k) : null),
    claves: () => [...datos.keys()],
    volcado: () => Object.fromEntries(datos)
  };
}

const CODIGO_FECHA = `(function (Real, ahora) {
  class FechaFalsa extends Real {
    constructor(...a) { if (a.length) super(...a); else super(ahora()); }
    static now() { return ahora(); }
  }
  return FechaFalsa;
})`;

/* AbortController mínimo: basta con `signal.aborted`, `addEventListener('abort')` y `abort()` */
class AbortControllerFalso {
  constructor() {
    const oyentes = [];
    this.signal = {
      aborted: false,
      addEventListener: (t, f) => { if (t === 'abort') oyentes.push(f); },
      removeEventListener: (t, f) => { const i = oyentes.indexOf(f); if (i >= 0) oyentes.splice(i, 1); },
      avisar: () => oyentes.slice().forEach(f => f({ type: 'abort' }))
    };
  }
  abort() {
    if (this.signal.aborted) return;
    this.signal.aborted = true;
    this.signal.avisar();
  }
}

const ORIGEN_SERVIDOR = 'http://127.0.0.1:8765';
const soltar = () => new Promise(r => setImmediate(r));

/**
 * Opciones: hash, almacen ({clave: valor}), almacenFalla, fetch (función espía), ahora (ms o Date),
 * html (código fuente alternativo), antes (código que se ejecuta en el contexto antes del script principal),
 * servidor (objeto de tests/ui/servidor_falso.js: la página se abre por http y su fetch habla con él),
 * location (campos que sustituyen a los de `location`), abortController (false: el navegador no lo tiene).
 * Sin `servidor` la página se abre como file://, es decir, en modo «Datos de ejemplo».
 */
function cargarApp(op = {}) {
  const html = op.html || leerIndex();
  const { cuerpo, script, lineaInicial } = partirIndex(html);
  const doc = new Documento(cuerpo);
  const localStorage = crearAlmacen(op.almacen, op.almacenFalla);
  const consola = [];
  const llamadasFetch = [];
  const location = op.servidor
    ? { hash: op.hash || '', protocol: 'http:', host: '127.0.0.1:8765', hostname: '127.0.0.1', port: '8765', origin: ORIGEN_SERVIDOR, href: ORIGEN_SERVIDOR + '/', pathname: '/', search: '' }
    : { hash: op.hash || '', protocol: 'file:', href: 'file:///index.html', pathname: '/index.html', search: '' };
  Object.assign(location, op.location || {});
  const history = {
    replaceState: (_s, _t, url) => { if (typeof url === 'string' && url[0] === '#') location.hash = url; },
    pushState: (_s, _t, url) => { if (typeof url === 'string' && url[0] === '#') location.hash = url; }
  };

  const reloj = { ms: op.ahora !== undefined ? new Date(op.ahora).getTime() : new Date(2026, 10, 4, 10, 30, 0).getTime() };
  const temporizadores = [];
  let siguienteId = 1;
  const crearTemporizador = (fn, ms, cada) => {
    const id = siguienteId++;
    const espera = Math.max(0, Math.trunc(Number(ms)) || 0);
    temporizadores.push({ id, fn, due: reloj.ms + espera, cada: cada ? Math.max(1, espera) : 0 });
    return id;
  };
  const quitarTemporizador = id => {
    const i = temporizadores.findIndex(t => t.id === id);
    if (i >= 0) temporizadores.splice(i, 1);
  };

  const oyentesVentana = {};
  const sandbox = {
    document: doc,
    localStorage,
    location,
    history,
    console: { log: (...a) => consola.push(['log', a]), warn: (...a) => consola.push(['warn', a]), error: (...a) => consola.push(['error', a]) },
    scrollTo: () => {},
    setTimeout: (fn, ms, ...a) => crearTemporizador(() => fn(...a), ms, false),
    setInterval: (fn, ms, ...a) => crearTemporizador(() => fn(...a), ms, true),
    clearTimeout: quitarTemporizador,
    clearInterval: quitarTemporizador,
    addEventListener: (tipo, fn) => { (oyentesVentana[tipo] = oyentesVentana[tipo] || []).push(fn); },
    removeEventListener: () => {},
    fetch: (url, init) => {
      llamadasFetch.push({ url: String(url), init });
      const f = op.fetch || (op.servidor && op.servidor.fetch);
      return f ? f(url, init) : Promise.reject(new Error('sin red (pruebas)'));
    }
  };
  if ((op.servidor && op.abortController !== false) || op.abortController === true) sandbox.AbortController = AbortControllerFalso;
  if (op.servidor) op.servidor.reloj = () => reloj.ms;
  sandbox.window = sandbox;
  const ctx = vm.createContext(sandbox);
  ctx.Date = vm.runInContext(CODIGO_FECHA, ctx)(vm.runInContext('Date', ctx), () => reloj.ms);

  const ejecutar = (codigo, nombre = 'prueba.js') => vm.runInContext(codigo, ctx, { filename: nombre });
  // Arrays y objetos literales creados dentro del contexto tienen otros prototipos: se copian al realm de la prueba
  // para que assert.deepStrictEqual los compare bien. `crudo` devuelve el valor original.
  const protoObjeto = ejecutar('Object.prototype');
  const traer = (v, vistos = new WeakMap()) => {
    if (v === null || typeof v !== 'object') return v;
    if (vistos.has(v)) return vistos.get(v);
    if (Array.isArray(v)) {
      const copia = [];
      vistos.set(v, copia);
      for (let i = 0; i < v.length; i++) copia[i] = traer(v[i], vistos);
      return copia;
    }
    if (Object.getPrototypeOf(v) === protoObjeto) {
      const copia = {};
      vistos.set(v, copia);
      for (const k of Object.keys(v)) copia[k] = traer(v[k], vistos);
      return copia;
    }
    return v;
  };
  if (op.antes) ejecutar(op.antes, 'antes.js');
  const arranque = new vm.Script(script, { filename: 'index.html', lineOffset: lineaInicial }).runInContext(ctx);

  const buscar = x => (typeof x === 'string' ? doc.querySelector(x) : x);
  const obligatorio = x => {
    const el = buscar(x);
    if (!el) throw new Error('No existe el elemento ' + x);
    return el;
  };
  const evento = (objetivo, tipo, init) => despachar(objetivo, crearEvento(tipo, init));

  function avanzar(ms) {
    const fin = reloj.ms + ms;
    for (let guardia = 0; ; guardia++) {
      if (guardia > 200000) throw new Error('Demasiados temporizadores al avanzar el reloj');
      const proximo = temporizadores.filter(t => t.due <= fin).sort((a, b) => a.due - b.due || a.id - b.id)[0];
      if (!proximo) break;
      reloj.ms = Math.max(reloj.ms, proximo.due);
      if (proximo.cada) proximo.due += proximo.cada;
      else quitarTemporizador(proximo.id);
      proximo.fn();
    }
    reloj.ms = fin;
  }

  // Deja correr las promesas pendientes y, si se pide, avanza el reloj falso `ms` en pasos de `paso` ms (las esperas de la página
  // usan el reloj falso, así que sin esto un reintento con espera nunca llegaría a ejecutarse).
  async function asentar(ms = 0, paso = 100) {
    await soltar();
    for (let resto = ms; resto > 0;) {
      const d = Math.min(paso, resto);
      avanzar(d);
      resto -= d;
      await soltar();
    }
  }

  return {
    ctx,
    doc,
    arranque,
    almacen: localStorage,
    consola,
    llamadasFetch,
    location,
    eval: (codigo, nombre) => traer(ejecutar(codigo, nombre)),
    crudo: ejecutar,
    leer: nombre => traer(ejecutar(nombre)),
    vista: nombre => ejecutar(`V[${JSON.stringify(nombre)}]()`),
    render: () => ejecutar('render()'),
    ir: v => ejecutar(`ir(${JSON.stringify(v)})`),
    $: sel => doc.querySelector(sel),
    $$: sel => doc.querySelectorAll(sel),
    click: (x, init) => evento(obligatorio(x), 'click', init),
    teclear: (x, tecla, mods = {}) => evento(x === undefined ? doc.activeElement : obligatorio(x), 'keydown', Object.assign({ key: tecla }, mods)),
    escribir: (x, valor) => { const el = obligatorio(x); el.value = valor; return evento(el, 'input'); },
    cambiar: (x, valor) => { const el = obligatorio(x); if (valor !== undefined) el.value = valor; return evento(el, 'change'); },
    enviar: x => evento(obligatorio(x), 'submit'),
    cambiarHash: hash => { location.hash = hash; (oyentesVentana.hashchange || []).forEach(fn => fn({ type: 'hashchange' })); },
    visibilidad: oculta => {
      doc.hidden = !!oculta;
      doc.visibilityState = oculta ? 'hidden' : 'visible';
      evento(doc, 'visibilitychange');
    },
    avanzar,
    asentar,
    ahoraMs: () => reloj.ms,
    temporizadoresActivos: () => temporizadores.length
  };
}

const MALAS_CADENAS = /\bundefined\b|\bNaN\b|\[object Object\]/;

module.exports = { cargarApp, leerIndex, partirIndex, crearAlmacen, RAIZ, RUTA_INDEX, MALAS_CADENAS, AbortControllerFalso, ORIGEN_SERVIDOR };
