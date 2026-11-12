'use strict';
/*
 * DOM mínimo para ejecutar index.html dentro de un contexto `vm` (sin jsdom ni dependencias).
 * Analiza el HTML que genera la aplicación y admite lo que ella usa: selectores sencillos
 * (etiqueta, #id, .clase, [attr], [attr=v], [attr^=v], combinador descendiente y ">", listas con comas),
 * dataset, classList, foco y eventos con fase de captura y de burbujeo. No pretende ser un navegador.
 */

const VACIAS = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr']);
const FOCALIZABLES = new Set(['BUTTON', 'INPUT', 'TEXTAREA', 'SELECT']);

const decodificar = s => s.replace(/&(#x[0-9a-f]+|#\d+|amp|lt|gt|quot|apos|nbsp);/gi, (m, e) => {
  const k = e.toLowerCase();
  if (k[0] === '#') return String.fromCodePoint(k[1] === 'x' ? parseInt(k.slice(2), 16) : parseInt(k.slice(1), 10));
  return { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: '\u00a0' }[k];
});

/* ---------- Selectores ---------- */
const cacheSelectores = new Map();

function compuesto(txt) {
  const m = /^([a-zA-Z][\w-]*|\*)?(.*)$/.exec(txt);
  const c = { tag: m[1] && m[1] !== '*' ? m[1].toLowerCase() : null, id: null, clases: [], attrs: [] };
  const re = /#([\w-]+)|\.([\w-]+)|\[\s*([\w-]+)\s*(?:([~^$*|]?=)\s*(?:"([^"]*)"|'([^']*)'|([^\]\s]*)))?\s*\]/y;
  let resto = m[2];
  while (resto) {
    re.lastIndex = 0;
    const p = re.exec(resto);
    if (!p) throw new Error('Selector no soportado por el DOM de pruebas: ' + txt);
    if (p[1]) c.id = p[1];
    else if (p[2]) c.clases.push(p[2]);
    else c.attrs.push({ n: p[3], op: p[4] || null, v: p[5] !== undefined ? p[5] : p[6] !== undefined ? p[6] : p[7] });
    resto = resto.slice(p[0].length);
  }
  return c;
}

function analizarSelector(sel) {
  if (cacheSelectores.has(sel)) return cacheSelectores.get(sel);
  const lista = [];
  let actual = [], comb = ' ';
  const re = /\s*(,)\s*|\s*(>)\s*|(\s+)|((?:[^\s,>\[]|\[[^\]]*\])+)/g;
  let m;
  while ((m = re.exec(sel))) {
    if (m[1]) { lista.push(actual); actual = []; comb = ' '; }
    else if (m[2]) comb = '>';
    else if (m[4]) { actual.push({ c: compuesto(m[4]), comb }); comb = ' '; }
  }
  if (actual.length) lista.push(actual);
  cacheSelectores.set(sel, lista);
  return lista;
}

function coincideCompuesto(el, c) {
  if (c.tag && el.localName.toLowerCase() !== c.tag) return false;
  if (c.id && el.attrs.id !== c.id) return false;
  if (c.clases.length) {
    const cl = (el.attrs.class || '').split(/\s+/);
    if (!c.clases.every(x => cl.includes(x))) return false;
  }
  return c.attrs.every(({ n, op, v }) => {
    const val = el.attrs[n];
    if (val === undefined) return false;
    switch (op) {
      case null: return true;
      case '=': return val === v;
      case '^=': return val.startsWith(v);
      case '$=': return val.endsWith(v);
      case '*=': return val.includes(v);
      case '~=': return val.split(/\s+/).includes(v);
      case '|=': return val === v || val.startsWith(v + '-');
      default: return false;
    }
  });
}

function coincideComplejo(el, partes) {
  let i = partes.length - 1;
  if (!coincideCompuesto(el, partes[i].c)) return false;
  let actual = el;
  while (i > 0) {
    const comb = partes[i].comb;
    i--;
    actual = actual.padre;
    if (comb === '>') {
      if (!actual || actual.nodeType !== 1 || !coincideCompuesto(actual, partes[i].c)) return false;
    } else {
      while (actual && actual.nodeType === 1 && !coincideCompuesto(actual, partes[i].c)) actual = actual.padre;
      if (!actual || actual.nodeType !== 1) return false;
    }
  }
  return true;
}

const coincide = (el, sel) => analizarSelector(sel).some(partes => partes.length && coincideComplejo(el, partes));

/* ---------- Nodos ---------- */
class Texto {
  constructor(t) { this.nodeType = 3; this.padre = null; this.textContent = t; }
}

class Estilo {
  constructor() { Object.defineProperty(this, '_v', { value: new Map(), enumerable: false }); }
  setProperty(k, v) { this._v.set(k, String(v)); }
  getPropertyValue(k) { return this._v.get(k) || ''; }
  removeProperty(k) { this._v.delete(k); }
}

class Objetivo {
  constructor() { this.oyentes = {}; }
  addEventListener(tipo, fn, op) {
    (this.oyentes[tipo] = this.oyentes[tipo] || []).push({ fn, captura: op === true || !!(op && op.capture) });
  }
  removeEventListener(tipo, fn) { this.oyentes[tipo] = (this.oyentes[tipo] || []).filter(l => l.fn !== fn); }
}

const conectado = n => { while (n) { if (n.nodeType === 9) return true; n = n.padre; } return false; };

function* descendientes(n) {
  for (const h of n.hijos) if (h.nodeType === 1) { yield h; yield* descendientes(h); }
}

class Elemento extends Objetivo {
  constructor(doc, tag, attrs = {}, enSvg = false) {
    super();
    this.doc = doc;
    this.nodeType = 1;
    this.localName = tag;
    this.enSvg = enSvg;
    this.tagName = enSvg ? tag : tag.toUpperCase();
    this.attrs = Object.assign(Object.create(null), attrs);
    this.hijos = [];
    this.padre = null;
    this.style = new Estilo();
    this.dataset = {};
    this.focos = 0;
    this.desplazamientos = 0;
    this.scrollTop = 0;
    this._html = '';
    this._texto = null;
    this._valor = null;
    this._marcado = null;
    for (const [k, v] of Object.entries(attrs)) this._dato(k, v);
  }
  _dato(k, v) {
    if (k.startsWith('data-')) this.dataset[k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = v;
  }
  get id() { return this.attrs.id || ''; }
  set id(v) { this.attrs.id = String(v); }
  get className() { return this.attrs.class || ''; }
  set className(v) { this.attrs.class = String(v); }
  get hidden() { return 'hidden' in this.attrs; }
  set hidden(v) { if (v) this.attrs.hidden = ''; else delete this.attrs.hidden; }
  get type() { return this.attrs.type || (this.tagName === 'INPUT' ? 'text' : ''); }
  set type(v) { this.attrs.type = String(v); }
  get classList() {
    const el = this;
    const lista = () => (el.attrs.class || '').split(/\s+/).filter(Boolean);
    const api = {
      add(...c) { const a = lista(); c.forEach(x => { if (!a.includes(x)) a.push(x); }); el.attrs.class = a.join(' '); },
      remove(...c) { el.attrs.class = lista().filter(x => !c.includes(x)).join(' '); },
      contains(c) { return lista().includes(c); },
      toggle(c, forzar) {
        const poner = forzar === undefined ? !lista().includes(c) : !!forzar;
        if (poner) api.add(c); else api.remove(c);
        return poner;
      }
    };
    return api;
  }
  get children() { return this.hijos.filter(h => h.nodeType === 1); }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  setAttribute(n, v) { this.attrs[n] = String(v); this._dato(n, String(v)); }
  hasAttribute(n) { return n in this.attrs; }
  removeAttribute(n) { delete this.attrs[n]; }
  get innerHTML() { return this._html; }
  set innerHTML(h) {
    this.hijos.forEach(x => { x.padre = null; });
    this.hijos = [];
    this._html = String(h);
    this._texto = null;
    analizar(this.doc, this._html, this);
    const ae = this.doc.activeElement;
    if (ae && !conectado(ae)) this.doc.activeElement = this.doc.body;
  }
  get textContent() {
    if (this._texto !== null) return this._texto;
    return this.hijos.map(h => h.textContent).join('');
  }
  set textContent(t) {
    this.hijos.forEach(x => { x.padre = null; });
    this.hijos = [];
    this._texto = String(t);
    this._html = this._texto.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  }
  get value() {
    if (this._valor !== null) return this._valor;
    if (this.tagName === 'TEXTAREA') return this.textContent;
    if (this.tagName === 'SELECT') {
      const ops = [...descendientes(this)].filter(o => o.localName === 'option');
      const sel = ops.find(o => 'selected' in o.attrs) || ops[0];
      return sel ? (sel.attrs.value !== undefined ? sel.attrs.value : sel.textContent) : '';
    }
    return this.attrs.value || '';
  }
  set value(v) { this._valor = String(v); }
  get checked() { return this._marcado !== null ? this._marcado : 'checked' in this.attrs; }
  set checked(v) { this._marcado = !!v; }
  get focalizable() {
    return FOCALIZABLES.has(this.tagName) || (this.tagName === 'A' && 'href' in this.attrs) || 'tabindex' in this.attrs;
  }
  focus() {
    if (!this.focalizable || !conectado(this)) return;
    this.doc.activeElement = this;
    this.focos++;
  }
  blur() { if (this.doc.activeElement === this) this.doc.activeElement = this.doc.body; }
  scrollIntoView() { this.desplazamientos++; }
  contains(n) { for (; n; n = n.padre) if (n === this) return true; return false; }
  matches(sel) { return coincide(this, sel); }
  closest(sel) {
    for (let n = this; n && n.nodeType === 1; n = n.padre) if (coincide(n, sel)) return n;
    return null;
  }
  querySelectorAll(sel) { return [...descendientes(this)].filter(e => coincide(e, sel)); }
  querySelector(sel) { for (const e of descendientes(this)) if (coincide(e, sel)) return e; return null; }
}

class Documento extends Objetivo {
  constructor(htmlCuerpo) {
    super();
    this.nodeType = 9;
    this.padre = null;
    this.documentElement = new Elemento(this, 'html');
    this.body = new Elemento(this, 'body');
    this.documentElement.padre = this;
    this.documentElement.hijos = [this.body];
    this.body.padre = this.documentElement;
    this.hijos = [this.documentElement];
    this.activeElement = this.body;
    this.title = '';
    this.hidden = false;
    this.visibilityState = 'visible';
    analizar(this, htmlCuerpo, this.body);
  }
  querySelector(sel) {
    return coincide(this.documentElement, sel) ? this.documentElement : this.documentElement.querySelector(sel);
  }
  querySelectorAll(sel) {
    return (coincide(this.documentElement, sel) ? [this.documentElement] : []).concat(this.documentElement.querySelectorAll(sel));
  }
  getElementById(id) { return this.querySelector('#' + id); }
}

/* ---------- Analizador de HTML ---------- */
const reToken = /<!--[\s\S]*?-->|<(\/?)([a-zA-Z][\w:-]*)((?:\s+[^\s"'<>\/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'<>=`]+))?)*)\s*(\/?)>|([^<]+|<)/g;
const reAttr = /([^\s"'<>\/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'<>=`]+)))?/g;

function analizar(doc, html, raiz) {
  const pila = [raiz];
  const re = new RegExp(reToken.source, 'g');
  let m;
  while ((m = re.exec(html))) {
    const actual = pila[pila.length - 1];
    if (m[0].startsWith('<!--')) continue;
    if (m[5] !== undefined) {
      const t = new Texto(decodificar(m[5]));
      t.padre = actual;
      actual.hijos.push(t);
      continue;
    }
    const tag = m[2];
    if (m[1] === '/') {
      for (let i = pila.length - 1; i > 0; i--) {
        if (pila[i].localName.toLowerCase() === tag.toLowerCase()) { pila.length = i; break; }
      }
      continue;
    }
    const attrs = {};
    const ra = new RegExp(reAttr.source, 'g');
    let a;
    while ((a = ra.exec(m[3] || ''))) attrs[a[1]] = decodificar(a[2] !== undefined ? a[2] : a[3] !== undefined ? a[3] : a[4] !== undefined ? a[4] : '');
    const el = new Elemento(doc, tag, attrs, actual.enSvg || tag.toLowerCase() === 'svg');
    el.padre = actual;
    actual.hijos.push(el);
    if (m[4] !== '/' && !VACIAS.has(tag.toLowerCase())) pila.push(el);
  }
}

/* ---------- Eventos ---------- */
function crearEvento(tipo, init = {}) {
  const e = Object.assign({ type: tipo, defaultPrevented: false, propagationStopped: false }, init);
  e.preventDefault = () => { e.defaultPrevented = true; };
  e.stopPropagation = () => { e.propagationStopped = true; };
  return e;
}

function despachar(objetivo, e) {
  e.target = objetivo;
  const ruta = [];
  for (let n = objetivo; n; n = n.padre) ruta.push(n);
  const llamar = (n, captura) => {
    for (const l of (n.oyentes && n.oyentes[e.type] || []).slice()) {
      if (l.captura === captura) { e.currentTarget = n; l.fn.call(n, e); }
    }
  };
  for (let i = ruta.length - 1; i >= 0 && !e.propagationStopped; i--) llamar(ruta[i], true);
  for (let i = 0; i < ruta.length && !e.propagationStopped; i++) llamar(ruta[i], false);
  return !e.defaultPrevented;
}

module.exports = { Documento, Elemento, Objetivo, crearEvento, despachar, decodificar, coincide, analizar };
