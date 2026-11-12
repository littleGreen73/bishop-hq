'use strict';
/*
 * Foco contra /api/foco: empezar, terminar y descartar (éxito, `{error}` 400 y red caída), sin botón «pausar».
 * La cuenta atrás, las sesiones de Telegram, el refresco y el «no repintar al escribir» están en servidor_foco_tiempo.test.js.
 */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, abrirSinServidor, toast, etiqueta, escrituras, sinErrores, modeloCon } = require('./servidor_ayuda.js');

const ERROR_RED = 'Sin conexión con el servidor: el cambio no se guardó';
const YA_HAY = 'Ya hay una sesión de foco en marcha. Para la actual antes de empezar otra.';
const ID_PRIMERA = 'Knowledge-vault/personal/tareas.md:5';

const cuerpos = a => a.servidor.de('/api/foco', 'POST').map(l => l.cuerpo);
const pedidosModelo = a => a.servidor.de('/api/madre', 'GET').length;
const enlaceFoco = a => a.$('#dock .now a[href="#foco"]');
const relojDock = a => { const e = a.$('#dockfoco'); return e ? e.textContent : null; };
const botones = (a, clave, zona) => a.$$(`${zona} [data-${clave}]`).map(b => b.dataset[clave]);
const histServidor = a => a.servidor.actual().foco.hist_hoy;
const peticionesDatos = a => a.llamadasFetch.filter(l => /\/api\/(foco|habito|tarea|decidir|apunte|ollama|claude|madre)/.test(l.url));

/** Abre la vista Foco, elige (si se pide) una duración y pulsa Empezar. */
async function empezar(a, preset) {
  a.ir('foco');
  if (preset !== undefined) a.click(`[data-preset="${preset}"]`);
  a.click('[data-foco="empezar"]');
  await a.asentar();
}

/* ---------- Empezar ---------- */
test('Empezar sin tarea elegida manda {accion, minutos}: la cuenta atrás arranca al instante y el servidor lo confirma', async () => {
  const a = await abrir();
  a.ir('foco');
  a.click('[data-foco="empezar"]');
  assert.equal(relojDock(a), '25:00', 'optimista: no espera la respuesta');
  assert.equal(a.eval('F.activa.origen'), 'panel');
  assert.deepEqual(escrituras(a), [], 'la petición sale cuando se resuelve la cola');
  await a.asentar();
  assert.deepEqual(cuerpos(a), [{ accion: 'iniciar', minutos: 25 }]);
  assert.equal(toast(a), 'Foco de 25 min: sesión libre');
  const s = a.servidor.activa();
  assert.deepEqual([s.t, s.ar, s.min, s.origen], ['Sesión libre', 'trabajo', 25, 'panel']);
  assert.equal(relojDock(a), '25:00');
  assert.equal(a.doc.title, '25:00 · Madre CG');
  assert.deepEqual(botones(a, 'foco', '#app'), ['terminar', 'descartar']);
  assert.match(a.$('#app .fstage').textContent, /En marcha · sesión 2 de hoy/);
  assert.deepEqual(sinErrores(a), []);
});

test('la duración elegida (50 min) viaja al servidor y no se puede cambiar con la sesión en marcha', async () => {
  const a = await abrir();
  await empezar(a, 2);
  assert.deepEqual(cuerpos(a), [{ accion: 'iniciar', minutos: 50 }]);
  assert.equal(a.servidor.activa().min, 50);
  assert.equal(relojDock(a), '50:00');
  assert.equal(toast(a), 'Foco de 50 min: sesión libre');
  a.click('[data-preset="0"]');
  assert.equal(toast(a), 'La duración se elige antes de empezar');
  assert.equal(a.leer('F.minutos'), 50);
  assert.equal(relojDock(a), '50:00');
});

test('con una tarea elegida se manda su texto y su área, y el dock lo dice', async () => {
  const a = await abrir();
  a.ir('foco');
  const t = a.eval("D.tareas.find(x => x.id === 'u-demo-01')");
  a.click(a.$$('[data-focotask]').find(b => b.dataset.focotask === 'u-demo-01'));
  assert.equal(a.eval('F.task.id'), 'u-demo-01');
  a.click('[data-foco="empezar"]');
  await a.asentar();
  assert.deepEqual(cuerpos(a), [{ accion: 'iniciar', texto: t.x, area: t.ar, minutos: 25 }]);
  assert.equal(toast(a), `Foco de 25 min: ${t.x}`);
  assert.equal(enlaceFoco(a).attrs.title, `Foco en marcha · ${t.x}`);
  assert.equal(a.eval('F.task.id'), 'u-demo-01', 'sigue siendo la tarea real, no una sintética');
  a.click(a.$$('[data-focotask]').find(b => b.dataset.focotask !== 'u-demo-01'));
  assert.equal(toast(a), 'Termina o descarta la sesión en marcha antes de cambiar de tarea');
  assert.equal(a.eval('F.task.id'), 'u-demo-01');
});

test('«Empezar» de la tarjeta de Inicio usa la tarea sugerida y no cambia de vista', async () => {
  const a = await abrir();
  const t = a.eval('siguiente()');
  a.click('[data-hubact="empezar"]');
  assert.equal(a.leer('ACTUAL'), 'inicio');
  await a.asentar();
  assert.deepEqual(cuerpos(a), [{ accion: 'iniciar', texto: t.x, area: t.ar, minutos: 25 }]);
  assert.equal(a.leer('ACTUAL'), 'inicio');
  assert.deepEqual(botones(a, 'hubact', '#hub-panel'), ['terminar', 'descartar']);
  assert.match(a.$('#hub-panel .eb').textContent, /^En marcha · 25 min$/);
  assert.equal(a.$('#hubtime').textContent, '25:00');
  assert.equal(enlaceFoco(a).attrs.title, `Foco en marcha · ${t.x}`);
});

test('un texto de más de 200 caracteres se recorta a 200 antes de enviarlo y la tarea se sigue reconociendo', async () => {
  const a = await abrir({ modelo: modeloCon(m => { m.tareas.find(t => t.id === ID_PRIMERA).x = 'A'.repeat(250); }) });
  assert.equal(a.eval('siguiente().id'), ID_PRIMERA);
  a.click('[data-hubact="empezar"]');
  await a.asentar();
  assert.equal(cuerpos(a)[0].texto, 'A'.repeat(200));
  assert.equal(a.servidor.activa().t, 'A'.repeat(200));
  assert.equal(a.eval('F.task.id'), ID_PRIMERA);
  assert.equal(a.eval('!!F.task.sintetica'), false);
});

test('no hay botón de pausa: solo Empezar · Terminar · Descartar, y ningún texto de simulación', async () => {
  const a = await abrir();
  const mudo = donde => assert.doesNotMatch(a.$(donde).textContent, /pausa|reanuda|simulad/i, donde);
  assert.deepEqual(botones(a, 'hubact', '#hub-panel'), ['empezar', 'otra', 'porque']);
  mudo('#hub-panel');
  mudo('#dock');
  a.ir('foco');
  assert.deepEqual(botones(a, 'foco', '#app'), ['empezar']);
  mudo('.fstage');
  a.click('[data-foco="empezar"]');
  await a.asentar();
  assert.deepEqual(botones(a, 'foco', '#app'), ['terminar', 'descartar']);
  mudo('.fstage');
  mudo('#dock');
  a.ir('inicio');
  assert.deepEqual(botones(a, 'hubact', '#hub-panel'), ['terminar', 'descartar']);
  mudo('#hub-panel');
});

test('la tecla Espacio empieza la sesión en #foco; con una en marcha no hace nada', async () => {
  const a = await abrir();
  a.ir('foco');
  a.teclear(undefined, ' ');
  await a.asentar();
  assert.deepEqual(cuerpos(a), [{ accion: 'iniciar', minutos: 25 }]);
  a.teclear(undefined, ' ');
  await a.asentar();
  assert.equal(cuerpos(a).length, 1);
});

test('«Empezar foco» del ⌘K con una sesión en marcha avisa y no manda otra petición', async () => {
  const a = await abrir();
  a.click('[data-hubact="empezar"]');
  await a.asentar();
  assert.equal(cuerpos(a).length, 1);
  a.teclear(undefined, 'k', { metaKey: true });
  a.escribir('#q', 'empezar foco');
  a.click('#res button[data-pal="0"]');
  await a.asentar();
  assert.equal(toast(a), 'Ya hay una sesión en marcha: termínala o descártala antes de empezar otra');
  assert.equal(a.leer('ACTUAL'), 'foco');
  assert.equal(cuerpos(a).length, 1);
});

test('si el servidor ya tenía otra sesión (la empezó Telegram), el panel enseña la real en vez de la suya', async () => {
  const a = await abrir();
  a.servidor.iniciarDesdeTelegram({ t: 'Preparar la demo', ar: 'cliente', min: 50 });
  await empezar(a);
  assert.equal(cuerpos(a).length, 1, 'no reintenta');
  assert.equal(toast(a), YA_HAY);
  assert.equal(a.eval('F.activa.origen'), 'telegram');
  assert.equal(a.eval('F.activa.t'), 'Preparar la demo');
  assert.equal(enlaceFoco(a).attrs.title, 'Foco en marcha (desde Telegram) · Preparar la demo');
  assert.equal(relojDock(a), '50:00');
  assert.equal(a.leer('CONECTADO'), true);
  assert.match(a.$('#app .fstage').textContent, /desde Telegram/);
  assert.deepEqual(botones(a, 'foco', '#app'), ['terminar', 'descartar']);
});

test('iniciar rechazado ({error} 400): se revierte, se enseña el error y se vuelve a pedir el modelo', async () => {
  const a = await abrir();
  a.servidor.limpiar();
  a.servidor.fallar('POST /api/foco', { status: 400, error: 'Los minutos deben estar entre 1 y 240.' }, 1);
  await empezar(a);
  assert.equal(a.eval('F.activa'), null);
  assert.equal(relojDock(a), null);
  assert.equal(enlaceFoco(a).textContent.trim(), 'Foco');
  assert.equal(toast(a), 'Los minutos deben estar entre 1 y 240.');
  assert.equal(a.leer('CONECTADO'), true);
  assert.equal(a.servidor.activa(), null);
  assert.equal(pedidosModelo(a), 1, 'tras el rechazo comprueba qué hay de verdad en el servidor');
  assert.deepEqual(botones(a, 'foco', '#app'), ['empezar']);
});

test('iniciar con la red caída: se revierte, avisa y marca «Sin conexión»', async () => {
  const a = await abrir();
  a.servidor.fallar('POST /api/foco', { red: true }, 1);
  await empezar(a);
  assert.equal(a.eval('F.activa'), null);
  assert.equal(enlaceFoco(a).textContent.trim(), 'Foco');
  assert.equal(toast(a), ERROR_RED);
  assert.equal(a.leer('CONECTADO'), false);
  assert.equal(etiqueta(a), 'Sin conexión');
  assert.equal(a.doc.title, 'Madre CG');
  assert.equal(a.servidor.activa(), null);
});

/* ---------- Terminar y descartar ---------- */
test('terminar antes de 30 s no apunta nada y lo dice', async () => {
  const a = await abrir();
  await empezar(a);
  await a.asentar(29000, 1000);
  assert.match(a.$('#fapunta').textContent, /^Si terminas ahora no se apunta nada/);
  const antes = histServidor(a).length;
  a.click('[data-foco="terminar"]');
  assert.equal(relojDock(a), null, 'optimista: la sesión desaparece al instante');
  await a.asentar();
  assert.deepEqual(cuerpos(a), [{ accion: 'iniciar', minutos: 25 }, { accion: 'terminar' }]);
  assert.equal(toast(a), 'Terminada antes de 30 s: no se apunta nada');
  assert.equal(histServidor(a).length, antes);
  assert.equal(a.servidor.activa(), null);
  assert.equal(a.eval('F.hist.length'), antes);
  assert.equal(a.doc.title, 'Madre CG');
});

test('terminar apunta los minutos transcurridos, redondeados al más cercano', async () => {
  for (const [segundos, minutos] of [[740, 12], [760, 13]]) {
    const a = await abrir();
    await empezar(a);
    await a.asentar(segundos * 1000, 1000);
    assert.equal(a.$('#fapunta').textContent, `Terminar apunta ${minutos} min en el historial`, `${segundos} s`);
    a.click('[data-foco="terminar"]');
    await a.asentar();
    assert.equal(toast(a), `${minutos} min apuntados en el historial`, `${segundos} s`);
    const h = histServidor(a);
    assert.equal(h.length, 2);
    assert.deepEqual([h[1].t, h[1].min], ['Sesión libre', minutos]);
    assert.equal(a.eval('F.hist.length'), 2);
    assert.equal(a.eval('focoMinHoy()'), 25 + minutos);
    assert.equal(relojDock(a), null);
  }
});

test('nunca se apuntan más minutos de los previstos', async () => {
  const a = await abrir();
  a.servidor.sinConsolidar = true;
  await empezar(a, 0);
  await a.asentar(16 * 60000, 1000);
  assert.equal(a.$('#fapunta').textContent, 'Terminar apunta 15 min en el historial');
  a.click('[data-foco="terminar"]');
  await a.asentar();
  assert.equal(toast(a), '15 min apuntados en el historial');
  assert.equal(histServidor(a).at(-1).min, 15);
});

test('descartar manda {accion:"descartar"}, no apunta nada y deja el dock en «Foco»', async () => {
  const a = await abrir();
  await empezar(a);
  a.avanzar(10000);
  const antes = histServidor(a).length;
  a.click('[data-foco="descartar"]');
  await a.asentar();
  assert.deepEqual(cuerpos(a).at(-1), { accion: 'descartar' });
  assert.equal(toast(a), 'Sesión descartada: no se apunta nada');
  assert.equal(a.servidor.activa(), null);
  assert.equal(histServidor(a).length, antes);
  assert.equal(enlaceFoco(a).textContent.trim(), 'Foco');
  assert.equal(enlaceFoco(a).attrs.title, 'Foco (pomodoro)');
  assert.equal(a.doc.title, 'Madre CG');
  assert.equal(a.$('#ftime').textContent, '25:00');
});

test('terminar rechazado ({error} 400): la sesión vuelve con su cuenta atrás real y se enseña el error', async () => {
  const a = await abrir();
  await empezar(a);
  a.servidor.fallar('POST /api/foco', { status: 400, error: 'No se pudo guardar la sesión.' }, 1);
  a.avanzar(10000);
  a.click('[data-foco="terminar"]');
  assert.equal(relojDock(a), null);
  await a.asentar();
  assert.equal(toast(a), 'No se pudo guardar la sesión.');
  assert.equal(relojDock(a), '24:50', 'la cuenta atrás no se reinicia');
  assert.equal(a.$('#ftime').textContent, '24:50');
  assert.deepEqual(botones(a, 'foco', '#app'), ['terminar', 'descartar']);
  assert.notEqual(a.servidor.activa(), null);
  assert.equal(a.leer('CONECTADO'), true);
  assert.equal(etiqueta(a), 'Datos de demostración');
  a.click('[data-foco="terminar"]');
  await a.asentar();
  assert.equal(a.servidor.activa(), null, 'al reintentar sí se guarda');
  assert.equal(relojDock(a), null);
});

test('terminar con la red caída: la sesión vuelve, avisa y se recupera cuando el servidor responde de nuevo', async () => {
  const a = await abrir();
  await empezar(a);
  a.servidor.fallar('POST /api/foco', { red: true }, 1);
  a.avanzar(10000);
  a.click('[data-foco="terminar"]');
  await a.asentar();
  assert.equal(toast(a), ERROR_RED);
  assert.equal(relojDock(a), '24:50');
  assert.notEqual(a.servidor.activa(), null);
  assert.equal(a.leer('CONECTADO'), false);
  assert.equal(etiqueta(a), 'Sin conexión');
  await a.asentar(20000, 1000);
  assert.equal(a.leer('CONECTADO'), true);
  assert.equal(etiqueta(a), 'Datos de demostración');
  assert.equal(relojDock(a), '24:30');
});

test('la puntuación que se enseña es la del servidor después de terminar una sesión', async () => {
  const a = await abrir();
  const antes = a.eval('puntuacion().total');
  await empezar(a);
  await a.asentar(740000, 1000);
  a.click('[data-foco="terminar"]');
  await a.asentar();
  const servidor = a.servidor.actual().puntuacion;
  assert.deepEqual(a.eval('puntuacion()'), servidor);
  assert.ok(servidor.total > antes, `${servidor.total} > ${antes}`);
});

/* ---------- Sin servidor ---------- */
test('sin servidor «Terminar» apunta en el historial local y dice que son datos de ejemplo', async () => {
  const a = await abrirSinServidor();
  const antes = a.eval('F.hist.length');
  a.click('[data-hubact="empezar"]');
  a.avanzar(180000);
  a.click('[data-hubact="terminar"]');
  assert.equal(toast(a), '3 min apuntados · datos de ejemplo: no se guardan');
  assert.equal(a.eval('F.hist.length'), antes + 1);
  assert.deepEqual(peticionesDatos(a), []);
});

test('sin servidor la cuenta atrás termina sola y avisa de que no se guarda', async () => {
  const a = await abrirSinServidor();
  a.click('[data-hubact="empezar"]');
  a.avanzar(25 * 60000);
  assert.equal(toast(a), 'Sesión terminada · datos de ejemplo: no se guarda');
  assert.equal(a.eval('F.activa'), null);
  assert.deepEqual(peticionesDatos(a), []);
});
