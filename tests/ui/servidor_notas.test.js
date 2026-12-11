'use strict';
/* Notas y mapa contra el servidor: /api/apunte y /api/apunte/borrar. Alta, borrado, errores, escape de HTML y refresco. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, etiqueta, escrituras, sinErrores, modeloCon, modeloDemo } = require('./servidor_ayuda.js');

const ERROR_RED = 'Sin conexión con el servidor: el cambio no se guardó';
const DEMO = modeloDemo().notas.map(n => n.id);      // vienen ordenadas por fecha, la más reciente primero
const cuerpos = (a, ruta) => a.servidor.de(ruta, 'POST').map(l => l.cuerpo);
const ids = a => a.eval('D.notas.map(n=>n.id)');
const idsLista = a => a.$$('#nlist article.nota').map(x => x.dataset.nid);
const idsMapa = a => a.$$('g[data-mnodo="nota"]').map(g => g.dataset.id);
const idsHub = a => a.$$('#hub-panel button[data-nota]').map(b => b.dataset.nota);
const delServidor = a => a.servidor.actual().notas.map(n => n.id);
const rotulo = (a, area) => a.$(`g[data-mnodo="area"][data-id="${area}"]`).attrs['aria-label'];

function escribirNota(a, texto, area) {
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

/* ---------- Lectura ---------- */
test('las notas del servidor salen en la lista, en la tarjeta de Inicio y en el mapa, y no se toca el almacenamiento', async () => {
  const a = await abrir();
  assert.equal(a.leer('SERVIDOR'), true);
  assert.deepEqual(ids(a), DEMO);
  a.ir('notas');
  assert.deepEqual(idsLista(a), DEMO);
  assert.match(a.$('.top .rt').textContent, /6 notas · 0 de hoy/);
  a.ir('inicio');
  a.click('#tab-notas');
  assert.deepEqual(idsHub(a), DEMO.slice(0, 3));
  assert.match(a.$('#hub-panel .hub-links').textContent, /6 notas/);
  a.ir('mapa');
  assert.deepEqual([...idsMapa(a)].sort(), [...DEMO].sort());
  assert.equal(a.almacen.leer('bishop-notas'), null);
  assert.deepEqual(sinErrores(a), []);
});

test('las notas que quedaron en este navegador (modo ejemplo) no se mezclan con las del servidor ni se tocan', async () => {
  const viejas = JSON.stringify([{ id: 'nlocal1', t: 'Nota local de otra sesión', ar: 'salud', c: '2026-11-01T10:00' }]);
  const a = await abrir({ almacen: { 'bishop-notas': viejas } });
  assert.deepEqual(ids(a), DEMO);
  escribirNota(a, 'Nueva con servidor', 'trabajo');
  await a.asentar();
  a.click('[data-nborrar="ndemo06"]');
  await a.asentar();
  assert.equal(a.almacen.leer('bishop-notas'), viejas, 'sigue como estaba');
  assert.ok(!ids(a).includes('nlocal1'));
});

/* ---------- Alta ---------- */
test('alta: aparece al instante, viaja a /api/apunte con {texto, area} y se confirma con el id y la hora del servidor', async () => {
  const a = await abrir();
  const n = escribirNota(a, 'Llamar a Faro mañana', 'cliente');
  assert.match(n.id, /^n[0-9a-z]+$/, 'id provisional');
  assert.equal(n.ar, 'cliente');
  assert.equal(idsLista(a)[0], n.id, 'optimista: ya está en la lista');
  assert.equal(a.leer('S.nota'), n.id);
  assert.equal(a.$('#nt').value, '');
  assert.deepEqual(escrituras(a), [], 'la petición sale al resolver la cola, no de forma síncrona');
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte'), [{ texto: 'Llamar a Faro mañana', area: 'cliente' }]);
  assert.deepEqual(delServidor(a)[0], 'nsrv1');
  assert.deepEqual(ids(a), ['nsrv1', ...DEMO], 'el id provisional se sustituye por el del servidor');
  assert.equal(a.eval('D.notas[0].c'), '2026-11-04T10:30');
  assert.equal(a.leer('S.nota'), 'nsrv1', 'la nota resaltada sigue siendo la recién creada');
  assert.deepEqual(a.$$('#nlist article.nota.hl').map(x => x.dataset.nid), ['nsrv1']);
  assert.equal(toast(a), 'Nota guardada en Clientes');
  assert.equal(a.doc.activeElement.id, 'nt', 'el foco sigue en la captura');
  assert.equal(a.$('#nt').value, '');
  assert.equal(a.almacen.leer('bishop-notas'), null, 'con servidor no se escribe en localStorage');
  assert.equal(a.leer('CONECTADO'), true);
  assert.equal(etiqueta(a), 'Datos de demostración');
  assert.deepEqual(sinErrores(a), []);
});

test('una nota confirmada está en la lista (grupo «Hoy»), la tarjeta de Inicio, el mapa y el ⌘K', async () => {
  const a = await abrir();
  escribirNota(a, 'Revisar el informe de Faro', 'cliente');
  await a.asentar();
  assert.match(a.$$('#nlist h2.ndia')[0].textContent, /^Hoy · /);
  assert.equal(a.$('#nlist article[data-nid="nsrv1"] time').textContent, '10:30');
  assert.match(a.$('.top .rt').textContent, /7 notas · 1 de hoy/);
  a.ir('inicio');
  a.click('#tab-notas');
  assert.deepEqual(idsHub(a), ['nsrv1', 'ndemo05', 'ndemo03']);
  assert.match(a.$('#hub-panel .hub-links').textContent, /7 notas/);
  a.ir('mapa');
  assert.ok(a.$('g[data-mnodo="nota"][data-id="nsrv1"]'));
  assert.match(rotulo(a, 'cliente'), /^Clientes: 2 notas\./);
  a.eval('abrirPal()');
  a.escribir('#q', 'informe de Faro');
  assert.match(a.$('#res').textContent, /ApunteRevisar el informe de Faro/);
});

test('dos altas seguidas salen en orden y cada una conserva su id, con la más reciente primero', async () => {
  const a = await abrir();
  const n1 = escribirNota(a, 'Primera nota', 'trabajo');
  const n2 = escribirNota(a, 'Segunda nota', 'trabajo');
  assert.notEqual(n1.id, n2.id);
  assert.deepEqual(idsLista(a).slice(0, 2), [n2.id, n1.id], 'optimista');
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte'), [{ texto: 'Primera nota', area: 'trabajo' }, { texto: 'Segunda nota', area: 'trabajo' }]);
  assert.deepEqual(idsLista(a).slice(0, 2), ['nsrv2', 'nsrv1'], 'a la misma hora la más reciente va primero, como antes de confirmarse');
  assert.equal(a.leer('S.nota'), 'nsrv2');
  assert.equal(a.eval('D.notas.length'), 8);
  assert.deepEqual(a.eval('D.notas.map(n=>n.t)').filter(t => /nota$/.test(t)).sort(), ['Primera nota', 'Segunda nota']);
});

test('⌘/Ctrl + Enter guarda en el servidor y Enter a secas no', async () => {
  const a = await abrir();
  a.ir('notas');
  a.escribir('#nt', 'Con atajo');
  a.teclear('#nt', 'Enter');
  await a.asentar();
  assert.deepEqual(escrituras(a), []);
  assert.equal(a.$('#nt').value, 'Con atajo');
  a.teclear('#nt', 'Enter', { ctrlKey: true });
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte'), [{ texto: 'Con atajo', area: 'trabajo' }]);
  assert.equal(a.eval('D.notas[0].id'), 'nsrv1');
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
  test(`un texto peligroso queda escapado antes y después de que el servidor lo confirme (caso ${i + 1})`, async () => {
    const a = await abrir();
    const n = escribirNota(a, texto, 'salud');
    assert.equal(n.t, texto, 'se guarda tal cual: el escape es de salida');
    sinInyeccion(a, 'lista provisional');
    await a.asentar();
    assert.deepEqual(cuerpos(a, '/api/apunte'), [{ texto, area: 'salud' }]);
    assert.equal(a.eval('D.notas[0].id'), 'nsrv1');
    assert.equal(a.eval('D.notas[0].t'), texto);
    const bruto = a.$('#nlist').innerHTML;
    assert.doesNotMatch(bruto, /<script|<img|<b>/i);
    assert.equal(a.$('#nlist article[data-nid="nsrv1"] .nt').textContent.startsWith(texto), true, 'se muestra como texto');
    assert.match(a.$('[data-nborrar="nsrv1"]').attrs['aria-label'], /^Borrar la nota: /);
    sinInyeccion(a, 'lista');

    a.ir('inicio');
    a.click('#tab-notas');
    const boton = a.$('#hub-panel button[data-nota="nsrv1"]');
    assert.equal(boton.attrs.title, texto);
    assert.equal(boton.querySelector('.t').textContent, texto);
    sinInyeccion(a, 'tarjeta');

    a.ir('mapa');
    const nodo = a.$('g[data-mnodo="nota"][data-id="nsrv1"]');
    assert.ok(nodo.attrs['aria-label'].includes(texto), 'aria-label del nodo');
    assert.equal(nodo.querySelector('title').textContent, texto);
    sinInyeccion(a, 'mapa radial');
    a.click('g[data-mnodo="area"][data-id="salud"]');
    assert.ok(a.$('g[data-mnodo="nota"][data-id="nsrv1"]'));
    sinInyeccion(a, 'mapa en rama');

    a.eval('abrirPal()');
    a.escribir('#q', texto.slice(0, 6));
    sinInyeccion(a, '⌘K');
    a.eval('cerrarPal()');
    assert.deepEqual(sinErrores(a), []);
  });
});

test('un id, un área o una fecha hostiles que llegan del servidor no inyectan atributos ni elementos', async () => {
  const hostiles = [
    { id: 'x" onclick="alert(1)', t: 'Id hostil', ar: 'salud', c: '2026-11-04T09:00' },
    { id: 'x2', t: 'Fecha hostil', ar: 'estudio', c: '2026-11-04T09:00" onmouseover="alert(1)' },
    { id: 'x3', t: 'Área hostil', ar: '"><script>alert(1)</script>', c: '2026-11-04T09:00' }
  ];
  const a = await abrir({ modelo: modeloCon(m => { m.notas = hostiles; }) });
  for (const vista of ['inicio', 'notas', 'mapa']) {
    a.ir(vista);
    if (vista === 'inicio') a.click('#tab-notas');
    sinInyeccion(a, vista);
  }
  a.ir('notas');
  assert.equal(a.$$('#nlist article.nota').length, 3);
  assert.equal(a.eval("D.notas.find(n=>n.id==='x3').ar"), 'personal', 'un área desconocida se normaliza');
  const borrar = a.$$('[data-nborrar]').find(b => b.dataset.nborrar === 'x" onclick="alert(1)');
  assert.ok(borrar, 'el id se conserva íntegro en el atributo escapado');
  a.click(borrar);
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte/borrar'), [{ id: 'x" onclick="alert(1)' }]);
  assert.equal(a.eval('D.notas.length'), 2);
  a.eval('abrirPal()');
  a.escribir('#q', 'hostil');
  sinInyeccion(a, '⌘K');
});

/* ---------- Alta rechazada o sin red ---------- */
test('alta rechazada ({error} 400): la nota desaparece, el texto vuelve al campo y se enseña el error del servidor', async () => {
  const a = await abrir();
  a.servidor.fallar('POST /api/apunte', { status: 400, error: 'Máximo 500 caracteres.' }, 1);
  const n = escribirNota(a, 'Nota que el servidor rechaza', 'salud');
  assert.ok(ids(a).includes(n.id), 'al instante parece guardada');
  await a.asentar();
  assert.deepEqual(ids(a), DEMO, 'revertida');
  assert.deepEqual(idsLista(a), DEMO);
  assert.deepEqual(delServidor(a), DEMO, 'el servidor no guardó nada');
  assert.equal(toast(a), 'Máximo 500 caracteres.');
  assert.equal(a.$('#nt').value, 'Nota que el servidor rechaza', 'el texto no se pierde');
  assert.equal(a.leer('S.nota'), null);
  assert.equal(a.leer('CONECTADO'), true, 'un 400 no es una caída del servidor');
  assert.equal(etiqueta(a), 'Datos de demostración');
  assert.equal(a.almacen.leer('bishop-notas'), null);
  assert.deepEqual(sinErrores(a), []);
});

test('el error que manda el servidor se enseña como texto, nunca como HTML', async () => {
  const a = await abrir();
  const hostil = '<img src=x onerror=alert(1)> "Área no válida."';
  a.servidor.fallar('POST /api/apunte', { status: 400, error: hostil }, 1);
  escribirNota(a, 'Cualquier cosa', 'salud');
  await a.asentar();
  assert.equal(toast(a), hostil);
  assert.equal(a.$('#toast').querySelectorAll('*').length, 0);
  sinInyeccion(a, 'toast');
});

test('alta con la red caída: se revierte, el texto vuelve al campo, avisa y marca «Sin conexión» hasta que vuelve', async () => {
  const a = await abrir();
  a.servidor.fallar('POST /api/apunte', { red: true }, 1);
  const n = escribirNota(a, 'Nota sin red', 'estudio');
  assert.ok(ids(a).includes(n.id));
  await a.asentar();
  assert.deepEqual(ids(a), DEMO);
  assert.equal(toast(a), ERROR_RED);
  assert.equal(a.$('#nt').value, 'Nota sin red');
  assert.equal(a.leer('CONECTADO'), false);
  assert.equal(etiqueta(a), 'Sin conexión');
  assert.equal(a.eval('D.tareas.length'), 23, 'los datos siguen a la vista');
  a.avanzar(20000);
  await a.asentar();
  assert.equal(a.leer('CONECTADO'), true);
  assert.equal(etiqueta(a), 'Datos de demostración');
  assert.equal(a.$('#nt').value, 'Nota sin red', 'el borrador sigue ahí');
  a.click('[data-act="guardarnota"]');
  await a.asentar();
  assert.equal(a.eval('D.notas[0].id'), 'nsrv1', 'al reintentar, ya se guarda');
  assert.equal(a.$('#nt').value, '');
});

test('alta rechazada desde la tarjeta de Inicio: el texto vuelve a la captura rápida', async () => {
  const a = await abrir();
  a.servidor.fallar('POST /api/apunte', { status: 500, error: 'No se pudo guardar el apunte.' }, 1);
  a.click('#tab-notas');
  a.escribir('#qn', 'Idea que no se guarda');
  a.teclear('#qn', 'Enter');
  assert.equal(a.$('#qn').value, '', 'al instante se vacía');
  await a.asentar();
  assert.equal(toast(a), 'No se pudo guardar el apunte.');
  assert.deepEqual(ids(a), DEMO);
  assert.equal(a.$('#qn').value, 'Idea que no se guarda');
  assert.equal(a.leer('S.hub'), 'notas');
});

/* ---------- Texto vacío o demasiado largo ---------- */
test('una nota de más de 500 caracteres no sale: avisa con el límite del servidor y conserva el texto', async () => {
  const a = await abrir();
  const aviso = 'La nota es demasiado larga: el máximo son 500 caracteres y llevas 501.';
  a.ir('notas');
  a.escribir('#nt', 'x'.repeat(501));
  a.click('[data-act="guardarnota"]');
  await a.asentar();
  assert.equal(toast(a), aviso);
  assert.deepEqual(escrituras(a), []);
  assert.deepEqual(ids(a), DEMO);
  assert.equal(a.$('#nt').value.length, 501, 'no se pierde lo escrito');

  a.ir('inicio');
  a.click('#tab-notas');
  a.escribir('#qn', 'z'.repeat(501));
  a.teclear('#qn', 'Enter');
  await a.asentar();
  assert.equal(toast(a), aviso);
  assert.deepEqual(escrituras(a), []);
  assert.equal(a.$('#qn').value.length, 501);

  a.escribir('#qn', 'y'.repeat(500));
  a.teclear('#qn', 'Enter');
  await a.asentar();
  assert.equal(cuerpos(a, '/api/apunte')[0].texto.length, 500, '500 justos sí salen');
  assert.equal(a.eval('D.notas[0].id'), 'nsrv1');
});

test('una nota vacía no sale ni habla del límite', async () => {
  const a = await abrir();
  a.ir('notas');
  a.escribir('#nt', '   ');
  a.click('[data-act="guardarnota"]');
  await a.asentar();
  assert.equal(toast(a), 'Escribe algo para guardar la nota');
  assert.deepEqual(escrituras(a), []);
  assert.deepEqual(ids(a), DEMO);
  a.ir('inicio');
  a.click('#tab-notas');
  a.teclear('#qn', 'Enter');
  await a.asentar();
  assert.deepEqual(escrituras(a), []);
});

/* ---------- Borrar ---------- */
test('borrar: se quita al instante, viaja a /api/apunte/borrar con el id como texto y se confirma con el modelo', async () => {
  const a = await abrir();
  a.ir('notas');
  assert.equal(a.$('[data-nborrar="ndemo03"]').attrs['aria-label'], 'Borrar la nota: Revisar el temario del curso antes del viernes');
  a.click('[data-nborrar="ndemo03"]');
  assert.ok(!ids(a).includes('ndemo03'), 'optimista');
  assert.equal(a.$('#nlist article[data-nid="ndemo03"]'), null);
  assert.equal(toast(a), 'Nota borrada');
  assert.deepEqual(escrituras(a), []);
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte/borrar'), [{ id: 'ndemo03' }]);
  const quedan = DEMO.filter(id => id !== 'ndemo03');
  assert.deepEqual(delServidor(a), quedan);
  assert.deepEqual(ids(a), quedan);
  assert.deepEqual(idsLista(a), quedan);
  assert.match(a.$('.top .rt').textContent, /5 notas/);
  assert.equal(toast(a), 'Nota borrada', 'un éxito no añade más avisos');
  assert.equal(a.almacen.leer('bishop-notas'), null);
  a.ir('inicio');
  a.click('#tab-notas');
  assert.deepEqual(idsHub(a), ['ndemo05', 'ndemo04', 'ndemo02']);
  a.ir('mapa');
  assert.equal(a.$('g[data-mnodo="nota"][data-id="ndemo03"]'), null);
  assert.match(rotulo(a, 'estudio'), /^Estudio: 0 notas\./);
  assert.deepEqual(sinErrores(a), []);
});

test('borrar una nota rechazada ({error} 404): reaparece y se enseña el error del servidor', async () => {
  const a = await abrir();
  a.ir('notas');
  a.servidor.fallar('POST /api/apunte/borrar', { status: 404, error: 'Ese apunte no existe.' }, 1);
  a.click('[data-nborrar="ndemo05"]');
  assert.ok(!ids(a).includes('ndemo05'));
  await a.asentar();
  assert.deepEqual(ids(a), DEMO, 'revertido');
  assert.deepEqual(idsLista(a), DEMO);
  assert.equal(toast(a), 'Ese apunte no existe.');
  assert.deepEqual(delServidor(a), DEMO);
  assert.equal(a.leer('CONECTADO'), true);
});

test('borrar una nota con la red caída: reaparece, avisa y marca «Sin conexión»', async () => {
  const a = await abrir();
  a.ir('notas');
  a.servidor.fallar('POST /api/apunte/borrar', { red: true }, 1);
  a.click('[data-nborrar="ndemo05"]');
  await a.asentar();
  assert.deepEqual(idsLista(a), DEMO);
  assert.equal(toast(a), ERROR_RED);
  assert.equal(a.leer('CONECTADO'), false);
  assert.equal(etiqueta(a), 'Sin conexión');
  a.avanzar(20000);
  await a.asentar();
  assert.equal(etiqueta(a), 'Datos de demostración');
  a.click('[data-nborrar="ndemo05"]');
  await a.asentar();
  assert.deepEqual(delServidor(a), DEMO.filter(id => id !== 'ndemo05'), 'al reintentar, ya se borra');
});

test('borrar la nota resaltada limpia el resaltado y el borrado llega con el id del servidor', async () => {
  const a = await abrir();
  const n = escribirNota(a, 'Para borrar con el id real', 'personal');
  await a.asentar();
  assert.equal(a.leer('S.nota'), 'nsrv1');
  a.click('[data-nborrar="nsrv1"]');
  assert.equal(a.leer('S.nota'), null);
  await a.asentar();
  assert.notEqual(n.id, 'nsrv1');
  assert.deepEqual(cuerpos(a, '/api/apunte/borrar'), [{ id: 'nsrv1' }]);
  assert.deepEqual(delServidor(a), DEMO);
});

test('borrar una nota recién creada antes de que se confirme espera a su id real y no dice que «se guardó»', async () => {
  const a = await abrir();
  const liberar = a.servidor.retener('POST /api/apunte');
  const n = escribirNota(a, 'Se escribe y se borra enseguida', 'estudio');
  await a.asentar();
  assert.equal(cuerpos(a, '/api/apunte').length, 1);
  assert.equal(delServidor(a)[0], 'nsrv1', 'el servidor ya la tiene, aunque la respuesta no ha llegado');
  a.click(`[data-nborrar="${n.id}"]`);
  assert.ok(!ids(a).includes(n.id));
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte/borrar'), [], 'espera a conocer el id real');
  liberar();
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte/borrar'), [{ id: 'nsrv1' }]);
  assert.deepEqual(delServidor(a), DEMO);
  assert.deepEqual(ids(a), DEMO);
  assert.deepEqual(idsLista(a), DEMO);
  assert.equal(toast(a), 'Nota borrada', 'no sale «Nota guardada» después de «Nota borrada»');
  assert.deepEqual(sinErrores(a), []);
});

/* ---------- Captura rápida y mapa ---------- */
test('captura rápida de la tarjeta de Inicio: Enter manda {texto, area}, mantiene el foco y entra en las 3 últimas', async () => {
  const a = await abrir();
  a.click('#tab-notas');
  assert.equal(a.$('#qn').dataset.qn, 'hub');
  a.escribir('#qn', 'Idea suelta');
  a.teclear('#qn', 'Enter');
  assert.equal(a.$('#qn').value, '');
  assert.equal(a.doc.activeElement.id, 'qn');
  assert.deepEqual(idsHub(a).length, 3);
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte'), [{ texto: 'Idea suelta', area: 'trabajo' }]);
  assert.deepEqual(idsHub(a), ['nsrv1', 'ndemo05', 'ndemo03']);
  assert.equal(a.doc.activeElement.id, 'qn');
  assert.equal(a.leer('S.hub'), 'notas');
  assert.equal(a.leer('ACTUAL'), 'inicio');
  assert.equal(toast(a), 'Nota guardada en Trabajo');
});

test('captura rápida del mapa: va a la rama elegida y queda resaltada con su id real', async () => {
  const a = await abrir();
  a.ir('mapa');
  a.click('g[data-mnodo="area"][data-id="salud"]');
  assert.equal(a.leer('S.rama'), 'salud');
  a.escribir('#qn', 'Pedir cita con el fisio');
  a.teclear('#qn', 'Enter');
  assert.ok(a.$('g[data-mnodo="nota"] circle.hl'), 'resaltada ya con el id provisional');
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte'), [{ texto: 'Pedir cita con el fisio', area: 'salud' }]);
  assert.equal(a.leer('S.nota'), 'nsrv1');
  assert.ok(a.$('g[data-mnodo="nota"][data-id="nsrv1"] circle.hl'));
  assert.equal(a.$('#qn').value, '');
  assert.equal(a.doc.activeElement.id, 'qn');
  assert.equal(a.leer('S.rama'), 'salud', 'la rama sigue elegida');
  assert.match(rotulo(a, 'salud'), /^Salud: 2 notas\./);
  assert.equal(toast(a), 'Nota guardada en Salud');
  a.escribir('#qn', 'Otra con el botón');
  a.click('[data-act="qnmapa"]');
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/apunte')[1], { texto: 'Otra con el botón', area: 'salud' });
  assert.equal(a.leer('S.nota'), 'nsrv2');
});

test('mapa con notas del servidor: un nodo por área más sus notas y se recorre con el teclado', async () => {
  const a = await abrir();
  a.ir('mapa');
  const nodos = a.$$('.mstage g[data-mnodo]');
  assert.equal(nodos.length, 1 + 6 + 6, 'centro + 6 áreas + 6 notas');
  for (const g of nodos) {
    assert.equal(g.attrs.role, 'button');
    assert.equal(g.attrs.tabindex, '0');
    assert.ok(g.attrs['aria-label'].length > 5, g.attrs['aria-label']);
  }
  assert.deepEqual(a.$$('g[data-mnodo="area"]').map(g => g.dataset.id), ['trabajo', 'cliente', 'salud', 'estudio', 'personal', 'finanzas']);
  assert.match(rotulo(a, 'trabajo'), /^Trabajo: 2 notas\./);
  assert.match(rotulo(a, 'finanzas'), /^Finanzas: 0 notas\./);
  assert.match(a.$('g[data-mnodo="centro"]').textContent, /Hoy/);

  const centro = a.$('g[data-mnodo="centro"]');
  centro.focus();
  a.teclear(centro, 'ArrowRight');
  assert.equal(a.doc.activeElement.dataset.mnodo, 'area', 'las flechas pasan al siguiente nodo');

  a.teclear(a.$('g[data-mnodo="area"][data-id="salud"]'), ' ');
  assert.equal(a.leer('S.rama'), 'salud');
  assert.deepEqual(idsMapa(a), ['ndemo02']);
  assert.equal(a.$('g[data-mnodo="area"][data-id="salud"]').attrs['aria-pressed'], 'true');
  a.teclear(a.$('g[data-mnodo="centro"]'), 'Enter');
  assert.equal(a.leer('S.rama'), null);
  assert.equal(idsMapa(a).length, 6);

  const nota = a.$('g[data-mnodo="nota"][data-id="ndemo03"]');
  nota.focus();
  a.teclear(nota, 'Enter');
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.equal(a.leer('S.nota'), 'ndemo03');
  assert.deepEqual(a.$$('#nlist article.nota.hl').map(x => x.dataset.nid), ['ndemo03']);
  assert.equal(a.doc.activeElement.dataset.nid, 'ndemo03');
  assert.deepEqual(escrituras(a), [], 'recorrer el mapa no escribe nada');
});

test('«Ver en el mapa» lleva a la rama de la nota con el nodo resaltado', async () => {
  const a = await abrir();
  a.ir('notas');
  a.click('[data-nmapa="ndemo04"]');
  assert.equal(a.leer('ACTUAL'), 'mapa');
  assert.equal(a.leer('S.rama'), 'cliente');
  assert.equal(a.leer('S.nota'), 'ndemo04');
  assert.ok(a.$('g[data-mnodo="nota"][data-id="ndemo04"] circle.hl'));
  assert.deepEqual(idsMapa(a), ['ndemo04']);
});

/* ---------- Refresco ---------- */
test('una nota que llega desde otro sitio aparece al refrescar, pero no pisa lo que se está escribiendo', async () => {
  const a = await abrir();
  a.ir('notas');
  const campo = a.$('#nt');
  campo.focus();
  a.escribir('#nt', 'Esto lo estoy escribiendo');
  a.servidor.cambiar(m => { m.notas.unshift({ id: 'nbot1', t: 'Apuntada desde otro dispositivo', ar: 'personal', c: '2026-11-04T10:31' }); });
  a.avanzar(20000);
  await a.asentar();
  assert.ok(ids(a).includes('nbot1'), 'los datos se actualizan');
  assert.equal(idsLista(a).includes('nbot1'), false, 'la vista espera a que termines de escribir');
  assert.equal(a.$('#nt'), campo, 'el campo no se ha repintado');
  assert.equal(a.$('#nt').value, 'Esto lo estoy escribiendo');
  campo.blur();
  a.avanzar(1000);
  assert.deepEqual(idsLista(a).slice(0, 2), ['nbot1', 'ndemo05']);
  assert.equal(a.$('#nt').value, 'Esto lo estoy escribiendo', 'el borrador sobrevive al repintado');
  assert.deepEqual(sinErrores(a), []);
});

test('una nota borrada desde otro sitio desaparece al refrescar y limpia el resaltado si era la elegida', async () => {
  const a = await abrir();
  a.ir('notas');
  a.click('[data-nmapa="ndemo03"]');
  assert.equal(a.leer('S.nota'), 'ndemo03');
  a.servidor.cambiar(m => { m.notas = m.notas.filter(n => n.id !== 'ndemo03'); });
  a.avanzar(20000);
  await a.asentar();
  assert.equal(a.leer('S.nota'), null);
  assert.equal(idsMapa(a).includes('ndemo03'), false);
  assert.equal(ids(a).includes('ndemo03'), false);
});
