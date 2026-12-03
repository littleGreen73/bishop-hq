'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { cargarApp, leerIndex } = require('./harness.js');

const AREAS_ID = ['trabajo', 'cliente', 'salud', 'estudio', 'personal', 'finanzas'];
const AREAS_NOMBRE = ['Trabajo', 'Clientes', 'Salud', 'Estudio', 'Personal', 'Finanzas'];
const AHORA_ISO = '2026-11-04T10:30';

const guardadas = a => JSON.parse(a.almacen.leer('bishop-notas'));
const ids = a => a.eval('D.notas.map(n=>n.id)');
const idsLista = a => a.$$('#nlist article.nota').map(x => x.dataset.nid);

function crearNota(a, texto, area) {
  a.ir('notas');
  a.escribir('#nt', texto);
  if (area) a.cambiar('#nar', area);
  a.click('[data-act="guardarnota"]');
  return a.eval('D.notas[0]');
}

const PROHIBIDOS = new Set(['script', 'iframe', 'object', 'embed', 'img', 'link', 'meta', 'base']);
function sinInyeccion(a, contexto) {
  for (const raiz of ['#app', '#dock', '#res', '#mini', '#nowcard', '#toast']) {
    const el = a.$(raiz);
    for (const x of [el, ...el.querySelectorAll('*')]) {
      assert.equal(PROHIBIDOS.has(x.localName), false, `${contexto}: <${x.localName}> inesperado en ${raiz}`);
      for (const [nombre, valor] of Object.entries(x.attrs)) {
        assert.doesNotMatch(nombre, /^on/i, `${contexto}: atributo ${nombre} en <${x.localName}> de ${raiz}`);
        assert.doesNotMatch(String(valor), /^\s*javascript:/i, `${contexto}: ${nombre}="${valor}"`);
      }
    }
  }
}

/* ---------- Datos de ejemplo ---------- */
test('D.notas trae entre 6 y 8 notas de ejemplo con la forma {id, t, ar, c}', () => {
  const a = cargarApp();
  const notas = a.eval('D.notas');
  assert.ok(notas.length >= 6 && notas.length <= 8, `hay ${notas.length}`);
  for (const n of notas) {
    assert.deepEqual(Object.keys(n).sort(), ['ar', 'c', 'id', 't']);
    assert.equal(typeof n.id, 'string');
    assert.ok(n.t.trim().length > 10);
    assert.ok(AREAS_ID.includes(n.ar), n.ar);
    assert.match(n.c, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
  }
  assert.equal(new Set(notas.map(n => n.id)).size, notas.length, 'ids únicos');
  assert.ok(new Set(notas.map(n => n.ar)).size >= 5, 'cubren varias áreas');
  assert.equal(a.almacen.leer('bishop-notas'), null, 'cargar los ejemplos no escribe en el almacenamiento');
});

test('los datos de ejemplo de las notas viven en D, junto al resto de valores falsos', () => {
  const fuente = leerIndex();
  const bloque = fuente.indexOf('const D = {');
  const notas = fuente.indexOf('notas: [', bloque);
  const av = fuente.indexOf('let AV = [');
  assert.ok(bloque > 0 && notas > bloque && notas < av, 'D.notas está dentro de const D');
  assert.equal((fuente.match(/localStorage\.setItem\('bishop-notas'/g) || []).length, 1, 'una sola escritura');
  assert.equal((fuente.match(/localStorage\.getItem\('bishop-notas'/g) || []).length, 1, 'una sola lectura');
  assert.match(fuente, /function guardarNotas\(cambio\)\{[^\n]*\n\s*if\(sinServidor\(\)\)\{\s*try\{\s*localStorage\.setItem\('bishop-notas'/);
});

/* ---------- Carga desde el almacenamiento ---------- */
test('al arrancar se cargan las notas guardadas y se sanean las entradas inválidas', () => {
  const guardado = [
    { id: 'a1', t: 'Nota buena', ar: 'salud', c: '2026-11-03T09:05' },
    { id: 'a2', t: 'Área desconocida', ar: 'marte', c: '2026-11-03T09:06' },
    { id: 'a3', t: 'Fecha mala', ar: 'estudio', c: 'ayer' },
    { id: 7, t: 'Id numérico' },
    { id: 'a5' },
    null,
    'texto suelto'
  ];
  const a = cargarApp({ almacen: { 'bishop-notas': JSON.stringify(guardado) } });
  const notas = a.eval('D.notas');
  assert.deepEqual(notas.map(n => n.id), ['a1', 'a2', 'a3']);
  assert.deepEqual(notas[0], { id: 'a1', t: 'Nota buena', ar: 'salud', c: '2026-11-03T09:05' });
  assert.equal(notas[1].ar, 'trabajo');
  assert.equal(notas[2].c, AHORA_ISO);
  a.ir('notas');
  assert.deepEqual(idsLista(a), ['a3', 'a2', 'a1']);
});

test('un almacenamiento con JSON roto o sin notas conserva los ejemplos; una lista vacía se respeta', () => {
  assert.equal(cargarApp({ almacen: { 'bishop-notas': '{no es json' } }).eval('D.notas.length'), 8);
  assert.equal(cargarApp({ almacen: { 'bishop-notas': '"hola"' } }).eval('D.notas.length'), 8);
  const vacia = cargarApp({ almacen: { 'bishop-notas': '[]' } });
  assert.equal(vacia.eval('D.notas.length'), 0);
  vacia.ir('notas');
  assert.match(vacia.$('#nlist').textContent, /Aún no hay notas/);
});

test('si localStorage falla las notas se quedan en memoria sin romper nada', () => {
  const a = cargarApp({ almacenFalla: true });
  assert.equal(a.eval('D.notas.length'), 8);
  const n = crearNota(a, 'Nota solo en memoria', 'estudio');
  assert.equal(n.t, 'Nota solo en memoria');
  assert.equal(a.eval('D.notas.length'), 9);
  assert.ok(idsLista(a).includes(n.id));
  a.click(`[data-nborrar="${n.id}"]`);
  assert.equal(a.eval('D.notas.length'), 8);
  assert.deepEqual(a.consola.filter(c => c[0] === 'error'), []);
});

/* ---------- guardarNotas es la única vía de persistencia ---------- */
test('toda la persistencia pasa por guardarNotas()', () => {
  const a = cargarApp();
  a.eval('globalThis.__g=0; guardarNotas=function(){ globalThis.__g++ }');
  const n = crearNota(a, 'Probar la función única', 'trabajo');
  assert.equal(a.leer('__g'), 1);
  a.click(`[data-nborrar="${n.id}"]`);
  assert.equal(a.leer('__g'), 2);
  a.ir('inicio');
  a.click('#tab-notas');
  a.escribir('#qn', 'Captura desde la tarjeta');
  a.teclear('#qn', 'Enter');
  assert.equal(a.leer('__g'), 3);
  a.ir('mapa');
  a.escribir('#qn', 'Captura desde el mapa');
  a.click('[data-act="qnmapa"]');
  assert.equal(a.leer('__g'), 4);
  assert.equal(a.almacen.leer('bishop-notas'), null, 'sin guardarNotas no se escribe nada en el almacenamiento');
});

/* ---------- Alta de nota ---------- */
test('alta de nota: aparece en la lista, en la tarjeta de Inicio y en el mapa, y persiste', () => {
  const a = cargarApp();
  const antes = a.eval('D.notas.length');
  a.ir('notas');
  assert.equal(a.$('#nt').attrs.maxlength, '2000');
  assert.deepEqual(a.$$('#nar option').map(o => o.attrs.value), AREAS_ID);
  assert.deepEqual(a.$$('#nar option').map(o => o.textContent), AREAS_NOMBRE);
  a.escribir('#nt', '  Llamar al dentista mañana  ');
  a.cambiar('#nar', 'salud');
  a.click('[data-act="guardarnota"]');

  const nota = a.eval('D.notas[0]');
  assert.equal(a.eval('D.notas.length'), antes + 1);
  assert.deepEqual(Object.keys(nota).sort(), ['ar', 'c', 'id', 't']);
  assert.match(nota.id, /^n[0-9a-z]+$/);
  assert.equal(nota.t, 'Llamar al dentista mañana');
  assert.equal(nota.ar, 'salud');
  assert.equal(nota.c, AHORA_ISO);

  // lista agrupada por día: primera de «Hoy»
  assert.equal(idsLista(a)[0], nota.id);
  const articulo = a.$(`#nlist article[data-nid="${nota.id}"]`);
  assert.match(articulo.querySelector('.nt').textContent, /^Llamar al dentista mañanaSalud$/);
  assert.equal(articulo.querySelector('time').textContent, '10:30');
  assert.equal(articulo.querySelector('time').attrs.datetime, AHORA_ISO);
  assert.ok(articulo.querySelector('i.dot').attrs.style.includes('#3DDC84'), 'punto con el color del área');
  assert.equal(a.$('#nt').value, '', 'el campo queda vacío');
  assert.equal(a.doc.activeElement.id, 'nt', 'el foco vuelve a la captura');
  assert.match(a.$('#toast').textContent, /Nota guardada en Salud/);
  assert.equal(a.$('#nar').value, 'salud', 'la área elegida se mantiene para la siguiente nota');
  assert.match(a.$('.top .rt').textContent, new RegExp(`${antes + 1} notas · 3 de hoy`));

  // persistencia
  const volcado = guardadas(a);
  assert.equal(volcado.length, antes + 1);
  assert.deepEqual(volcado[0], nota);

  // tarjeta de Inicio
  a.ir('inicio');
  a.click('#tab-notas');
  const botones = a.$$('#hub-panel button[data-nota]');
  assert.equal(botones[0].dataset.nota, nota.id);
  assert.match(botones[0].textContent, /Llamar al dentista mañana/);
  assert.match(a.$('#hub-panel .hub-links').textContent, new RegExp(`${antes + 1} notas`));

  // mapa
  a.ir('mapa');
  const nodo = a.$(`g[data-mnodo="nota"][data-id="${nota.id}"]`);
  assert.ok(nodo, 'nodo de la nota en el mapa');
  assert.match(nodo.attrs['aria-label'], /Nota de Salud: Llamar al dentista mañana/);
  assert.match(a.$('g[data-mnodo="area"][data-id="salud"]').attrs['aria-label'], /^Salud: 2 notas/);

  // ⌘K
  a.eval('abrirPal()');
  a.escribir('#q', 'dentista');
  assert.match(a.$('#res').textContent, /ApunteLlamar al dentista mañana/);
});

test('el alta funciona con ⌘/Ctrl + Enter y no con Enter a secas', () => {
  const a = cargarApp();
  a.ir('notas');
  a.escribir('#nt', 'Primera');
  a.teclear('#nt', 'Enter');
  assert.equal(a.eval('D.notas.length'), 8, 'Enter solo añade un salto de línea');
  assert.equal(a.$('#nt').value, 'Primera');
  a.teclear('#nt', 'Enter', { ctrlKey: true });
  assert.equal(a.eval('D.notas.length'), 9);
  assert.equal(a.eval('D.notas[0].t'), 'Primera');
  a.escribir('#nt', 'Segunda');
  a.teclear('#nt', 'Enter', { metaKey: true });
  assert.equal(a.eval('D.notas.length'), 10);
  assert.equal(a.eval('D.notas[0].t'), 'Segunda');
});

test('un texto vacío o en blanco no crea nota, avisa y no escribe en el almacenamiento', () => {
  const a = cargarApp();
  a.ir('notas');
  a.click('[data-act="guardarnota"]');
  a.escribir('#nt', '   \n  ');
  a.click('[data-act="guardarnota"]');
  assert.equal(a.eval('D.notas.length'), 8);
  assert.match(a.$('#toast').textContent, /Escribe algo/);
  assert.equal(a.almacen.leer('bishop-notas'), null);
  a.ir('inicio');
  a.click('#tab-notas');
  a.escribir('#qn', '   ');
  a.teclear('#qn', 'Enter');
  assert.equal(a.eval('D.notas.length'), 8);
});

test('dos altas en el mismo milisegundo reciben ids distintos', () => {
  const a = cargarApp();
  const n1 = crearNota(a, 'Uno', 'trabajo');
  const n2 = crearNota(a, 'Dos', 'trabajo');
  assert.notEqual(n1.id, n2.id);
  assert.match(n2.id, /^n[0-9a-z]+$/);
  assert.equal(new Set(ids(a)).size, 10);
});

test('si la nota nueva no cumple el filtro activo, se quitan los filtros para que se vea', () => {
  const a = cargarApp();
  a.ir('notas');
  a.click('.pill[data-v="Salud"]');
  a.escribir('#nq', 'entreno');
  assert.equal(idsLista(a).length, 1);
  const n = crearNota(a, 'Algo de trabajo', 'trabajo');
  assert.equal(a.leer('S.filtroN'), 'Todas');
  assert.equal(a.leer('S.qN'), '');
  assert.equal(a.$('#nq').value, '');
  assert.equal(idsLista(a)[0], n.id);
});

test('el borrador de la nota sobrevive a un repintado de la misma vista', () => {
  const a = cargarApp();
  a.ir('notas');
  a.escribir('#nt', 'Todavía sin guardar');
  a.click('.pill[data-v="Salud"]');
  assert.equal(a.$('#nt').value, 'Todavía sin guardar');
  a.click('#app .acc[data-ac="rosa"]');
  assert.equal(a.$('#nt').value, 'Todavía sin guardar');
  a.ir('tareas');
  a.ir('notas');
  assert.equal(a.$('#nt').value, '', 'al cambiar de vista el borrador no se arrastra');
});

test('con una tarea en foco, el área por defecto de las notas es la de la tarea', () => {
  const a = cargarApp();
  a.eval("F.task=D.tareas.find(t=>t.ar==='salud')");
  a.ir('notas');
  assert.equal(a.$('#nar').value, 'salud');
  a.ir('inicio');
  a.click('#tab-notas');
  a.escribir('#qn', 'Captura con tarea en foco');
  a.teclear('#qn', 'Enter');
  assert.equal(a.eval('D.notas[0].ar'), 'salud');
});

/* ---------- Captura rápida (tarjeta de Inicio y mapa) ---------- */
test('captura rápida de la tarjeta: Enter guarda, vacía el campo, mantiene el foco y actualiza las 3 últimas', () => {
  const a = cargarApp();
  a.click('#tab-notas');
  const campo = a.$('#qn');
  assert.equal(campo.dataset.qn, 'hub');
  assert.ok(campo.attrs['aria-label']);
  a.escribir('#qn', 'Idea suelta');
  a.teclear('#qn', 'Enter');
  assert.equal(a.eval('D.notas[0].t'), 'Idea suelta');
  assert.equal(a.eval('D.notas[0].ar'), 'trabajo');
  assert.equal(a.$('#qn').value, '');
  assert.equal(a.doc.activeElement.id, 'qn');
  assert.equal(a.leer('S.hub'), 'notas');
  assert.equal(a.leer('ACTUAL'), 'inicio');
  assert.deepEqual(a.$$('#hub-panel button[data-nota]').map(b => b.dataset.nota).slice(1), ['n1', 'n2']);
  assert.equal(a.$$('#hub-panel button[data-nota]').length, 3);
  assert.equal(guardadas(a).length, 9);
});

test('un clic en una nota de la tarjeta abre Notas con esa nota resaltada y enfocada', () => {
  const a = cargarApp();
  a.click('#tab-notas');
  a.click('#hub-panel button[data-nota="n2"]');
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.equal(a.leer('S.nota'), 'n2');
  const hl = a.$$('#nlist article.nota.hl');
  assert.deepEqual(hl.map(x => x.dataset.nid), ['n2']);
  assert.equal(a.doc.activeElement.dataset.nid, 'n2');
  assert.equal(a.location.hash, '#notas');
  a.ir('inicio');
  assert.equal(a.leer('S.nota'), null, 'salir de Notas/Mapa limpia el resaltado');
});

test('la tarjeta sin notas lo dice y el enlace «Todas →» lleva a #notas', () => {
  const a = cargarApp();
  a.eval('D.notas=[]');
  a.click('#tab-notas');
  assert.match(a.$('#hub-panel').textContent, /Aún no hay notas/);
  assert.match(a.$('#hub-panel .hub-links').textContent, /0 notas/);
  a.click('#hub-panel a[href="#notas"]');
  assert.equal(a.leer('ACTUAL'), 'notas');
});

test('captura rápida del mapa: usa la rama elegida, resalta la nota y mantiene el foco', () => {
  const a = cargarApp();
  a.ir('mapa');
  assert.match(a.$('#qn').attrs.placeholder, /Añadir una nota a Trabajo/);
  a.click('g[data-mnodo="area"][data-id="cliente"]');
  assert.equal(a.leer('S.rama'), 'cliente');
  assert.match(a.$('#qn').attrs.placeholder, /Añadir una nota a Clientes/);
  assert.match(a.$('label[for="qn"]').textContent, /Clientes/);
  a.escribir('#qn', 'Pedir acceso al repositorio');
  a.teclear('#qn', 'Enter');
  const n = a.eval('D.notas[0]');
  assert.equal(n.ar, 'cliente');
  assert.equal(a.leer('S.nota'), n.id);
  assert.ok(a.$(`g[data-mnodo="nota"][data-id="${n.id}"] circle.hl`), 'la nota nueva está resaltada');
  assert.equal(a.$('#qn').value, '');
  assert.equal(a.doc.activeElement.id, 'qn');
  a.escribir('#qn', 'Segunda con el botón');
  a.click('[data-act="qnmapa"]');
  assert.equal(a.eval('D.notas[0].t'), 'Segunda con el botón');
  assert.equal(a.eval('D.notas[0].ar'), 'cliente');
});

/* ---------- Escape de texto ---------- */
const TEXTOS_PELIGROSOS = [
  '<script>alert(1)</script> "comillas" & <b>negrita</b>',
  '" onmouseover="alert(1)" x="',
  "'><img src=x onerror=alert(1)>",
  '</textarea></article><script>alert(2)</script>',
  '&lt;ya escapado&gt; &amp; &#60;b&#62;'
];
TEXTOS_PELIGROSOS.forEach((texto, i) => {
  test(`un texto peligroso queda escapado en la lista, la tarjeta, el mapa y el ⌘K (caso ${i + 1})`, () => {
    const a = cargarApp();
    const n = crearNota(a, texto, 'salud');
    assert.equal(n.t, texto, 'se guarda tal cual, el escape es de salida');
    assert.equal(guardadas(a)[0].t, texto);
    const bruto = a.$('#nlist').innerHTML;
    assert.ok(!bruto.includes(texto) || !/[<>"]/.test(texto), 'el texto crudo no entra en el HTML');
    assert.doesNotMatch(bruto, /<script|<img|<b>/i);
    assert.equal(a.$(`#nlist article[data-nid="${n.id}"] .nt`).textContent.startsWith(texto), true, 'se muestra como texto');
    assert.match(a.$(`[data-nborrar="${n.id}"]`).attrs['aria-label'], /^Borrar la nota: /);
    sinInyeccion(a, 'lista');

    a.ir('inicio');
    a.click('#tab-notas');
    const boton = a.$(`#hub-panel button[data-nota="${n.id}"]`);
    assert.equal(boton.attrs.title, texto);
    assert.equal(boton.querySelector('.t').textContent, texto);
    sinInyeccion(a, 'tarjeta');

    a.ir('mapa');
    const nodo = a.$(`g[data-mnodo="nota"][data-id="${n.id}"]`);
    assert.ok(nodo.attrs['aria-label'].includes(texto), 'aria-label del nodo');
    assert.equal(nodo.querySelector('title').textContent, texto);
    sinInyeccion(a, 'mapa radial');
    a.click('g[data-mnodo="area"][data-id="salud"]');
    assert.ok(a.$(`g[data-mnodo="nota"][data-id="${n.id}"]`));
    sinInyeccion(a, 'mapa en rama');

    a.eval('abrirPal()');
    a.escribir('#q', 'a');
    sinInyeccion(a, '⌘K');
    a.escribir('#q', texto.slice(0, 6));
    sinInyeccion(a, '⌘K filtrado');
    a.eval('cerrarPal()');

    a.ir('notas');
    a.escribir('#nq', texto.slice(0, 5));
    sinInyeccion(a, 'búsqueda');
    assert.equal(a.$('#nq').value, texto.slice(0, 5));
  });
});

test('un id, un área o una fecha hostiles guardados no inyectan atributos ni elementos', () => {
  const hostiles = [
    { id: 'x" onclick="alert(1)', t: 'Id hostil', ar: 'salud', c: '2026-11-04T09:00' },
    { id: 'x2', t: 'Fecha hostil', ar: 'estudio', c: '2026-11-04T09:00" onmouseover="alert(1)' },
    { id: 'x3', t: 'Área hostil', ar: '"><script>alert(1)</script>', c: '2026-11-04T09:00' }
  ];
  const a = cargarApp({ almacen: { 'bishop-notas': JSON.stringify(hostiles) } });
  for (const vista of ['inicio', 'notas', 'mapa']) {
    a.ir(vista);
    if (vista === 'inicio') a.click('#tab-notas');
    sinInyeccion(a, vista);
  }
  a.ir('notas');
  assert.equal(a.$$('#nlist article.nota').length, 3);
  const borrar = a.$$('[data-nborrar]').find(b => b.dataset.nborrar === 'x" onclick="alert(1)');
  assert.ok(borrar, 'el id se conserva íntegro en el atributo escapado');
  a.click(borrar);
  assert.equal(a.eval('D.notas.length'), 2);
  a.eval('abrirPal()');
  a.escribir('#q', 'hostil');
  sinInyeccion(a, '⌘K');
});

/* ---------- Borrar ---------- */
test('borrar una nota la quita de la lista, de la tarjeta, del mapa y del almacenamiento', () => {
  const a = cargarApp();
  const n = crearNota(a, 'Nota que se va a borrar', 'personal');
  assert.equal(a.leer('S.nota'), n.id);
  const botonBorrar = a.$(`[data-nborrar="${n.id}"]`);
  assert.equal(botonBorrar.attrs['aria-label'], 'Borrar la nota: Nota que se va a borrar');
  a.click(botonBorrar);
  assert.equal(a.eval('D.notas.length'), 8);
  assert.ok(!ids(a).includes(n.id));
  assert.equal(a.$(`#nlist article[data-nid="${n.id}"]`), null);
  assert.equal(a.leer('S.nota'), null, 'se limpia la nota resaltada');
  assert.equal(guardadas(a).length, 8);
  assert.ok(!guardadas(a).some(x => x.id === n.id));
  assert.match(a.$('#toast').textContent, /Nota borrada/);
  assert.match(a.$('.top .rt').textContent, /8 notas/);
  a.ir('inicio');
  a.click('#tab-notas');
  assert.ok(!a.$$('#hub-panel button[data-nota]').some(b => b.dataset.nota === n.id));
  a.ir('mapa');
  assert.equal(a.$(`g[data-mnodo="nota"][data-id="${n.id}"]`), null);
  assert.match(a.$('g[data-mnodo="area"][data-id="personal"]').attrs['aria-label'], /^Personal: 1 nota\./);
});

test('borrar una nota que no existe no hace nada', () => {
  const a = cargarApp();
  a.eval("borrarNota('no-existe')");
  assert.equal(a.eval('D.notas.length'), 8);
  assert.equal(a.almacen.leer('bishop-notas'), null);
});

test('borrar todas las notas deja estados vacíos legibles en la lista, la tarjeta y el mapa', () => {
  const a = cargarApp();
  a.ir('notas');
  for (const id of ids(a)) a.click(`[data-nborrar="${id}"]`);
  assert.equal(a.eval('D.notas.length'), 0);
  assert.equal(a.almacen.leer('bishop-notas'), '[]');
  assert.match(a.$('#nlist').textContent, /Aún no hay notas/);
  assert.match(a.$('.top .rt').textContent, /0 notas/);
  a.ir('mapa');
  assert.equal(a.$$('g[data-mnodo="nota"]').length, 0);
  assert.equal(a.$$('g[data-mnodo="area"]').length, 6);
  assert.ok(a.$$('g[data-mnodo="area"]').every(g => /: 0 notas\./.test(g.attrs['aria-label'])));
  a.ir('inicio');
  a.click('#tab-notas');
  assert.match(a.$('#hub-panel').textContent, /Aún no hay notas/);
  a.click('#tab-mapa');
  assert.deepEqual(a.$$('svg.mmini text.mc').slice(0, 6).map(t => t.textContent), ['0', '0', '0', '0', '0', '0']);
  const recarga = cargarApp({ almacen: a.almacen.volcado() });
  assert.equal(recarga.eval('D.notas.length'), 0, 'la lista vacía persiste');
});

/* ---------- Vista Notas: agrupación, filtros y búsqueda ---------- */
test('la lista se agrupa por día, con «Hoy» primero y las horas de más reciente a más antigua', () => {
  const a = cargarApp();
  a.ir('notas');
  assert.equal(a.$('.vh a[href="#mapa"]'), null, 'el mapa se navega desde su pestaña hermana, no con un segundo CTA en Notas');
  assert.deepEqual(a.$$('#nlist h2.ndia').map(h => h.textContent), ['Hoy · Miércoles, 4 de noviembre', 'Martes, 3 de noviembre', 'Lunes, 2 de noviembre']);
  assert.deepEqual(a.$$('#nlist article.nota').map(x => x.dataset.nid), ['n1', 'n2', 'n3', 'n4', 'n5', 'n6', 'n7', 'n8']);
  assert.deepEqual(a.$$('#nlist article.nota time').map(t => t.textContent), ['08:20', '07:45', '22:10', '18:40', '12:15', '19:30', '11:45', '08:10']);
  const orden = a.$$('#nlist > *').map(x => x.localName);
  assert.deepEqual(orden, ['h2', 'article', 'article', 'h2', 'article', 'article', 'article', 'h2', 'article', 'article', 'article']);
  assert.equal(a.$('#nlist').attrs['aria-label'], 'Notas por día');
});

test('cada nota muestra el punto del color de su área, la hora, el texto y las acciones', () => {
  const a = cargarApp();
  a.ir('notas');
  const colores = { trabajo: '#4E89F3', cliente: '#4DC0EE', salud: '#3DDC84', estudio: '#A46AE5', personal: '#E9B930', finanzas: '#F0A36B' };
  for (const n of a.eval('D.notas')) {
    const art = a.$(`#nlist article[data-nid="${n.id}"]`);
    assert.ok(art.querySelector('i.dot').attrs.style.toUpperCase().includes(colores[n.ar].toUpperCase()), `${n.id} ${n.ar}`);
    assert.equal(art.querySelector('i.dot').attrs['aria-hidden'], 'true');
    assert.ok(art.querySelector('.nt').textContent.startsWith(n.t));
    assert.equal(art.querySelector('[data-nmapa]').textContent, 'Ver en el mapa');
    assert.equal(art.querySelector('[data-nborrar]').textContent, 'Borrar');
    assert.ok(art.querySelector('[data-nborrar]').attrs['aria-label'].includes(n.t.slice(0, 40)));
  }
});

test('los filtros por área con pills reducen la lista y marcan la pulsada', () => {
  const a = cargarApp();
  a.ir('notas');
  const pills = a.$$('.nbar .pill');
  assert.deepEqual(pills.map(p => p.dataset.v), ['Todas', ...AREAS_NOMBRE]);
  assert.ok(pills.every(p => p.dataset.f === 'N'));
  assert.deepEqual(pills.map(p => p.querySelector('.c').textContent), ['8', '2', '2', '1', '1', '1', '1']);
  assert.deepEqual(pills.map(p => p.attrs['aria-pressed']), ['true', 'false', 'false', 'false', 'false', 'false', 'false']);
  a.click('.pill[data-v="Clientes"]');
  assert.equal(a.leer('S.filtroN'), 'Clientes');
  assert.deepEqual(idsLista(a), ['n1', 'n7']);
  assert.equal(a.$('.pill[data-v="Clientes"]').attrs['aria-pressed'], 'true');
  assert.equal(a.$('.pill[data-v="Todas"]').attrs['aria-pressed'], 'false');
  a.click('.pill[data-v="Finanzas"]');
  assert.deepEqual(idsLista(a), ['n5']);
  a.click('.pill[data-v="Todas"]');
  assert.equal(idsLista(a).length, 8);
});

test('la búsqueda filtra al teclear sin repintar la vista y no distingue mayúsculas ni tildes', () => {
  const a = cargarApp();
  a.ir('notas');
  const campo = a.$('#nq');
  campo.focus();
  a.escribir('#nq', 'CAPITULO');
  assert.equal(a.$('#nq'), campo, 'el campo no se recrea (no pierde el foco ni el cursor)');
  assert.equal(a.doc.activeElement, campo);
  assert.equal(a.leer('S.qN'), 'CAPITULO');
  assert.deepEqual(idsLista(a), ['n3']);
  a.escribir('#nq', 'whisper');
  assert.deepEqual(idsLista(a), ['n2']);
  a.escribir('#nq', 'clientes');
  assert.deepEqual(idsLista(a), ['n1', 'n7'], 'también busca en el nombre del área');
  a.click('.pill[data-v="Trabajo"]');
  assert.match(a.$('#nlist').textContent, /Ninguna nota coincide con el filtro/);
  assert.equal(a.$('#nq').value, 'clientes', 'la búsqueda se conserva al cambiar el filtro');
  a.escribir('#nq', '');
  assert.deepEqual(idsLista(a), ['n2', 'n8']);
  a.escribir('#nq', 'zzzz');
  assert.equal(idsLista(a).length, 0);
  assert.equal(a.$$('#nlist h2').length, 0);
});

test('las etiquetas del campo de búsqueda y de la captura son accesibles', () => {
  const a = cargarApp();
  a.ir('notas');
  for (const id of ['nt', 'nar', 'nq']) assert.ok(a.$(`label[for="${id}"]`), `etiqueta de #${id}`);
  assert.equal(a.$('#nq').attrs.type, 'search');
  assert.equal(a.$$('h1').length, 1);
  assert.equal(a.$('h1').textContent, 'Notas');
});

test('«Ver en el mapa» abre el mapa en la rama del área con la nota resaltada', () => {
  const a = cargarApp();
  a.ir('notas');
  a.click('[data-nmapa="n4"]');
  assert.equal(a.leer('ACTUAL'), 'mapa');
  assert.equal(a.leer('S.rama'), 'salud');
  assert.equal(a.leer('S.nota'), 'n4');
  assert.ok(a.$('g[data-mnodo="nota"][data-id="n4"] circle.hl'));
  assert.equal(a.$('g[data-mnodo="area"][data-id="salud"]').attrs['aria-pressed'], 'true');
  assert.equal(a.$('g[data-mnodo="area"][data-id="trabajo"]').attrs['aria-pressed'], 'false');
  assert.match(a.$('.mhint').textContent, /Rama «Salud»/);
  assert.ok(a.$('[data-mapa="todo"]'));
});

/* ---------- Mapa ---------- */
const nodos = a => a.$$('.mstage g[data-mnodo]');

test('el mapa radial tiene un nodo central, uno por área y una hoja por nota', () => {
  const a = cargarApp();
  a.ir('mapa');
  const svg = a.$('.mstage svg');
  assert.equal(svg.attrs.viewBox || svg.attrs.viewbox, '0 0 1000 520');
  assert.equal(svg.attrs.width, undefined, 'sin tamaño fijo: escala con el contenedor');
  assert.equal(svg.attrs.height, undefined);
  assert.equal(svg.attrs.role, 'group');
  assert.match(svg.attrs['aria-label'], /Mapa mental: 8 notas en 6 áreas/);

  const por = tipo => nodos(a).filter(g => g.dataset.mnodo === tipo);
  assert.equal(por('centro').length, 1);
  assert.deepEqual(por('area').map(g => g.dataset.id), AREAS_ID);
  assert.equal(por('nota').length, 8);
  assert.equal(por('mas').length, 0);
  assert.equal(nodos(a).length, 1 + 6 + 8);
  for (const g of a.eval('AV.map(x=>x.id)')) {
    const n = a.eval(`D.notas.filter(x=>x.ar==='${g}').length`);
    assert.equal(por('nota').filter(x => a.eval(`D.notas.find(n=>n.id==='${x.dataset.id}').ar==='${g}'`)).length, n, g);
  }
  assert.ok(por('centro')[0].textContent.includes('Hoy'));
  assert.match(por('centro')[0].attrs['aria-label'], /^Hoy\. Abrir el foco$/);
  const etiquetas = por('area').map(g => g.attrs['aria-label']);
  assert.deepEqual(etiquetas.map(t => t.split(':')[0]), AREAS_NOMBRE);
  assert.deepEqual(etiquetas.map(t => /: (\d+) nota/.exec(t)[1]), ['2', '2', '1', '1', '1', '1']);
});

test('las aristas son curvas con el color de cada área', () => {
  const a = cargarApp();
  a.ir('mapa');
  const aristas = a.$$('.mstage path.medge');
  assert.equal(aristas.length, 6 + 8, 'una por área y una por nota');
  assert.ok(aristas.every(p => /[QC]/.test(p.attrs.d) && /^M/.test(p.attrs.d)), 'curvas de Bézier');
  const colores = [...new Set(aristas.map(p => /stroke:\s*(#[0-9A-Fa-f]{6})/.exec(p.attrs.style)[1].toUpperCase()))].sort();
  assert.deepEqual(colores, ['#3DDC84', '#4DC0EE', '#4E89F3', '#A46AE5', '#E9B930', '#F0A36B']);
  const rellenos = a.$$('g[data-mnodo="area"] rect.nd').map(r => /fill:\s*(#[0-9A-Fa-f]{6})/.exec(r.attrs.style)[1].toUpperCase());
  assert.deepEqual(rellenos, ['#4E89F3', '#4DC0EE', '#3DDC84', '#A46AE5', '#E9B930', '#F0A36B'], 'colores de AREAS');
});

test('el nodo central muestra la tarea en foco o «Hoy»', () => {
  const a = cargarApp();
  a.ir('mapa');
  assert.ok(a.$('g[data-mnodo="centro"]').textContent.includes('Hoy'));
  a.eval('iniciarFoco(siguiente(),true)');
  a.ir('mapa');
  const tarea = a.eval('F.task.x');
  const centro = a.$('g[data-mnodo="centro"]');
  assert.ok(centro.textContent.length > 0 && tarea.startsWith(centro.textContent.replace('…', '').slice(0, 10)));
  assert.equal(centro.attrs['aria-label'], `Tarea en foco: ${tarea}. Abrir el foco`);
});

test('todos los nodos son botones accesibles con teclado', () => {
  const a = cargarApp();
  for (const rama of [null, 'salud']) {
    a.eval(`S.rama=${JSON.stringify(rama)}`);
    a.ir('mapa');
    assert.ok(nodos(a).length >= (rama ? 7 : 15));
    for (const g of nodos(a)) {
      assert.equal(g.attrs.role, 'button');
      assert.equal(g.attrs.tabindex, '0');
      assert.ok(g.attrs['aria-label'] && g.attrs['aria-label'].length > 5);
      assert.ok(g.querySelector('rect.fr, circle.fr'), 'anillo de foco visible');
      if (g.dataset.mnodo === 'area') assert.ok(['true', 'false'].includes(g.attrs['aria-pressed']));
    }
  }
});

test('con más de 6 notas en un área se muestran 6 y un nodo «+N»', () => {
  const a = cargarApp();
  a.eval("for(let i=0;i<10;i++) D.notas.push({id:'m'+i,t:'Nota de prueba '+i,ar:'trabajo',c:'2026-11-01T0'+i+':00'})");
  a.ir('mapa');
  const delArea = id => nodos(a).filter(g => g.dataset.mnodo === 'nota' && a.eval(`D.notas.find(n=>n.id==='${g.dataset.id}').ar==='${id}'`));
  assert.equal(delArea('trabajo').length, 6);
  const mas = nodos(a).filter(g => g.dataset.mnodo === 'mas');
  assert.equal(mas.length, 1);
  assert.equal(mas[0].dataset.id, 'trabajo');
  assert.equal(mas[0].querySelector('text.mp').textContent, '+6', '12 notas en el área: 6 visibles y 6 más');
  assert.match(mas[0].attrs['aria-label'], /^6 notas más en Trabajo/);
  assert.match(a.$('g[data-mnodo="area"][data-id="trabajo"]').attrs['aria-label'], /^Trabajo: 12 notas/);
  assert.equal(a.$$('.mstage path.medge').length, 6 + (6 + 1) + 6, 'aristas: áreas + hojas de trabajo con «+N» + resto de notas');

  a.click(mas[0]);
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.equal(a.leer('S.filtroN'), 'Trabajo');
  assert.equal(idsLista(a).length, 12);
  assert.equal(a.$('.pill[data-v="Trabajo"]').attrs['aria-pressed'], 'true');
});

test('una nota resaltada fuera de las 6 primeras entra siempre en el mapa', () => {
  const a = cargarApp();
  a.eval("for(let i=0;i<9;i++) D.notas.push({id:'m'+i,t:'Antigua '+i,ar:'estudio',c:'2026-10-0'+(1+i)+'T09:00'})");
  a.eval("S.nota='m0'");
  a.ir('mapa');
  assert.ok(a.$('g[data-mnodo="nota"][data-id="m0"]'), 'la más antigua (m0 es de las últimas) se ve por estar resaltada');
  assert.ok(a.$('g[data-mnodo="nota"][data-id="m0"] circle.hl'));
  assert.equal(a.$$('g[data-mnodo="nota"]').filter(g => a.eval(`D.notas.find(n=>n.id==='${g.dataset.id}').ar==='estudio'`)).length, 6);
});

test('al elegir un área el mapa pasa a esa rama y las demás se atenúan', () => {
  const a = cargarApp();
  a.ir('mapa');
  a.click('g[data-mnodo="area"][data-id="cliente"]');
  assert.equal(a.leer('S.rama'), 'cliente');
  assert.equal(a.$('g[data-mnodo="area"][data-id="cliente"]').attrs['aria-pressed'], 'true');
  assert.match(a.$('g[data-mnodo="area"][data-id="cliente"]').attrs['aria-label'], /Ver todas las áreas$/);
  assert.match(a.$('g[data-mnodo="area"][data-id="salud"]').attrs['aria-label'], /Ver solo esta rama$/);
  assert.ok(a.$('g[data-mnodo="area"][data-id="salud"]').classList.contains('dim'));
  assert.deepEqual(a.$$('g[data-mnodo="nota"]').map(g => g.dataset.id), ['n1', 'n7'], 'solo las notas de la rama');
  assert.match(a.$('.mstage svg').attrs['aria-label'], /Rama de Clientes/);
  assert.ok(a.$('[data-mapa="todo"]'));
  a.click('[data-mapa="todo"]');
  assert.equal(a.leer('S.rama'), null);
  assert.equal(a.$$('g[data-mnodo="nota"]').length, 8);
  a.click('g[data-mnodo="area"][data-id="cliente"]');
  a.click('g[data-mnodo="area"][data-id="cliente"]');
  assert.equal(a.leer('S.rama'), null, 'un segundo clic en la rama la cierra');
  a.click('g[data-mnodo="area"][data-id="salud"]');
  a.click('g[data-mnodo="centro"]');
  assert.equal(a.leer('S.rama'), null, 'el nodo central vuelve a todas las áreas');
  assert.equal(a.leer('ACTUAL'), 'mapa');
  a.click('g[data-mnodo="centro"]');
  assert.equal(a.leer('ACTUAL'), 'foco', 'sin rama, el nodo central abre el foco');
});

test('una rama sin notas lo explica y deja añadir la primera', () => {
  const a = cargarApp();
  a.eval("D.notas=D.notas.filter(n=>n.ar!=='finanzas')");
  a.ir('mapa');
  a.click('g[data-mnodo="area"][data-id="finanzas"]');
  assert.match(a.$('.mstage svg').textContent, /Sin notas en esta área/);
  assert.match(a.$('#qn').attrs.placeholder, /Finanzas/);
  a.escribir('#qn', 'Primera nota de finanzas');
  a.teclear('#qn', 'Enter');
  assert.equal(a.eval('D.notas[0].ar'), 'finanzas');
  assert.doesNotMatch(a.$('.mstage svg').textContent, /Sin notas en esta área/);
});

test('un clic en una nota del mapa abre #notas con esa nota resaltada', () => {
  const a = cargarApp();
  a.ir('mapa');
  a.click('g[data-mnodo="nota"][data-id="n5"]');
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.equal(a.leer('S.nota'), 'n5');
  assert.deepEqual(a.$$('#nlist article.hl').map(x => x.dataset.nid), ['n5']);
  assert.equal(a.location.hash, '#notas');
});

test('el mapa se maneja con el teclado: Enter y Espacio activan, las flechas mueven el foco', () => {
  const a = cargarApp();
  a.ir('mapa');
  const todos = () => nodos(a).map(g => g.dataset.mnodo + ':' + g.dataset.id);
  const orden = todos();
  assert.equal(orden[0], 'centro:');
  assert.equal(orden[1], 'area:trabajo');

  a.$('g[data-mnodo="centro"]').focus();
  a.teclear(undefined, 'ArrowRight');
  assert.equal(a.doc.activeElement.dataset.mnodo + ':' + a.doc.activeElement.dataset.id, 'area:trabajo');
  a.teclear(undefined, 'ArrowDown');
  assert.equal(a.doc.activeElement.dataset.mnodo, 'nota');
  a.teclear(undefined, 'ArrowLeft');
  a.teclear(undefined, 'ArrowUp');
  assert.equal(a.doc.activeElement.dataset.mnodo, 'centro');
  a.teclear(undefined, 'ArrowLeft');
  assert.equal(a.doc.activeElement.dataset.mnodo + ':' + a.doc.activeElement.dataset.id, orden[orden.length - 1], 'las flechas dan la vuelta');
  a.teclear(undefined, 'ArrowRight');
  assert.equal(a.doc.activeElement.dataset.mnodo, 'centro');

  // Enter sobre un área: abre la rama y conserva el foco en ese nodo
  a.$('g[data-mnodo="area"][data-id="salud"]').focus();
  a.teclear(undefined, 'Enter');
  assert.equal(a.leer('S.rama'), 'salud');
  assert.equal(a.doc.activeElement.dataset.id, 'salud');
  assert.equal(a.doc.activeElement.dataset.mnodo, 'area');
  // Espacio sobre la misma área: la cierra
  a.teclear(undefined, ' ');
  assert.equal(a.leer('S.rama'), null);
  assert.equal(a.doc.activeElement.dataset.id, 'salud');

  // Esc cierra la rama desde cualquier nodo
  a.teclear(undefined, 'Enter');
  assert.equal(a.leer('S.rama'), 'salud');
  a.teclear(undefined, 'Escape');
  assert.equal(a.leer('S.rama'), null);

  // Enter sobre una nota: abre Notas con esa nota resaltada y enfocada
  a.$('g[data-mnodo="nota"][data-id="n3"]').focus();
  a.teclear(undefined, 'Enter');
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.equal(a.leer('S.nota'), 'n3');
  assert.equal(a.doc.activeElement.dataset.nid, 'n3');
});

test('Esc no cierra la rama mientras se escribe en la captura del mapa', () => {
  const a = cargarApp();
  a.ir('mapa');
  a.click('g[data-mnodo="area"][data-id="salud"]');
  a.$('#qn').focus();
  a.teclear('#qn', 'Escape');
  assert.equal(a.leer('S.rama'), 'salud');
});

test('el mapa respeta las notas nuevas y la rama al repintar y la rama no sobrevive fuera de la vista', () => {
  const a = cargarApp();
  a.ir('mapa');
  a.click('g[data-mnodo="area"][data-id="estudio"]');
  a.click('#app .acc[data-ac="verde"]');
  assert.equal(a.leer('S.rama'), 'estudio', 'cambiar de acento no cierra la rama');
  a.ir('tareas');
  a.ir('mapa');
  assert.equal(a.leer('S.rama'), 'estudio', 'la rama se recuerda al volver');
});

test('sustituir D.notas desde fuera (como hará el servidor) se refleja en todas las vistas', () => {
  const a = cargarApp();
  a.eval("D.notas=[{id:'s1',t:'Nota del servidor',ar:'salud',c:'2026-11-04T09:00'},{id:'s2',t:'Otra nota',ar:'finanzas',c:'2026-11-03T09:00'}]");
  a.ir('notas');
  assert.deepEqual(idsLista(a), ['s1', 's2']);
  a.ir('mapa');
  assert.deepEqual(a.$$('g[data-mnodo="nota"]').map(g => g.dataset.id), ['s1', 's2']);
  a.ir('inicio');
  a.click('#tab-notas');
  assert.deepEqual(a.$$('#hub-panel button[data-nota]').map(b => b.dataset.nota), ['s1', 's2']);
  a.eval('guardarNotas()');
  assert.deepEqual(guardadas(a).map(n => n.id), ['s1', 's2']);
  a.eval('abrirPal()');
  a.escribir('#q', 'servidor');
  assert.match(a.$('#res').textContent, /ApunteNota del servidor/);
});

test('las rutas #notas y #mapa se abren por hash, pestañas y grupo del dock', () => {
  let a = cargarApp({ hash: '#mapa' });
  assert.equal(a.leer('ACTUAL'), 'mapa');
  assert.ok(a.$('.mstage svg'));
  a = cargarApp({ hash: '#notas' });
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.ok(a.$('#nlist'));
  a = cargarApp({ hash: '#nada' });
  assert.equal(a.leer('ACTUAL'), 'inicio');
  a.cambiarHash('#mapa');
  assert.equal(a.leer('ACTUAL'), 'mapa');
  a.cambiarHash('#notas');
  assert.equal(a.leer('ACTUAL'), 'notas');
  a.click('#dock a[data-grupo="informacion"]');
  assert.equal(a.leer('ACTUAL'), 'notas');
  a.click('.group-tabs a[href="#mapa"]');
  assert.equal(a.leer('ACTUAL'), 'mapa');
  a.click('.group-tabs a[href="#notas"]');
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.equal(a.$('.group-tabs a[href="#notas"]').attrs['aria-current'], 'page');
});

test('«Nota rápida…» del ⌘K lleva al campo de captura de Notas', () => {
  const a = cargarApp();
  a.teclear(undefined, 'k', { ctrlKey: true });
  a.escribir('#q', 'nota rapida');
  const fila = a.$$('#res li').find(li => /Nota rápida…/.test(li.textContent));
  assert.ok(fila);
  a.click(fila.querySelector('button'));
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.equal(a.doc.activeElement.id, 'nt');
  assert.equal(a.$('#ov').classList.contains('on'), false);
});
