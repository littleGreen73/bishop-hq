'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, abrirSinServidor, toast, etiqueta, casilla, casillaHabito, marcar, texto, sinErrores, modeloCon, limpia, crearServidor, modeloDemo, cargarApp } = require('./servidor_ayuda.js');

const VISTAS = ['inicio', 'tareas', 'calendario', 'correo', 'proyectos', 'areas', 'conocimiento', 'decidir', 'revision', 'ia', 'prompt', 'foco', 'notas', 'mapa', 'mappy', 'personas', 'sistema', 'salud', 'terminal', 'configuracion'];
const COLORES_ANTIGUOS = ['#7C9CFF', '#9DB4FF', '#5EEAD4', '#A78BFA', '#6FB3E0', '#B894E0', '#E8735A'];
const AVISO = 'Datos de ejemplo: no hay servidor conectado, el cambio no se guarda';
const insignias = a => Object.fromEntries(a.$$('#dock a[data-grupo]').map(x => [x.dataset.grupo, x.querySelector('.dock-badge')]).filter(([, b]) => b).map(([k, b]) => [k, b.textContent]));
const peticionesEscritura = a => a.llamadasFetch.filter(l => /\/api\/(foco|habito|tarea|decidir|apunte|ollama|claude|panel)/.test(l.url));

/* ---------- Carga inicial con servidor ---------- */
test('con servidor: una sola petición GET /api/panel, aplica el modelo y rotula los datos de demostración', async () => {
  const a = await abrir();
  assert.deepEqual(a.servidor.llamadas.map(l => `${l.metodo} ${l.ruta}`), ['GET /api/panel']);
  assert.equal(a.llamadasFetch[0].url, '/api/panel', 'mismo origen, ruta relativa');
  assert.equal(a.llamadasFetch[0].init.cache, 'no-store');
  assert.equal(a.leer('SERVIDOR'), true);
  assert.equal(a.leer('FUENTE'), 'demo');
  assert.equal(etiqueta(a), 'Datos de demostración');
  assert.equal(a.$('.pie').textContent, 'BISHOP · datos de demostración');
  assert.doesNotMatch(texto(a), /Datos de ejemplo|Conectando/);
  assert.deepEqual(sinErrores(a), []);
});

test('con un modelo real no se rotula nada y el pie es solo «BISHOP»', async () => {
  const a = await abrir({ modelo: modeloCon(m => { m.fuente = 'real'; }) });
  assert.equal(a.leer('FUENTE'), 'real');
  assert.equal(a.$('#src').hidden, true);
  assert.equal(a.$('#src').textContent, '');
  assert.equal(a.$('.pie').textContent, 'BISHOP');
  assert.equal(a.doc.title, 'BISHOP');
});

test('la etiqueta de origen está en la cabecera de todas las vistas', async () => {
  const a = await abrir();
  for (const v of VISTAS) {
    a.ir(v);
    assert.equal(etiqueta(a), 'Datos de demostración', v);
    assert.equal(a.$('#src').getAttribute('role'), 'status', v);
  }
});

test('aplicarModelo vuelca el modelo demo en D y en los valores de ejemplo', async () => {
  const m = modeloDemo(), a = await abrir();
  const tareas = a.eval('D.tareas');
  assert.equal(tareas.length, 23);
  assert.deepEqual(tareas.map(t => t.id), m.tareas.map(t => t.id));
  assert.ok(tareas.every(t => typeof t.id === 'string' && t.id), 'ids de tarea como texto');
  assert.deepEqual(tareas.filter(t => t.id.endsWith('~2')).map(t => t.id), ['Hodie-vault/00_STATUS_CLIENTE.md#Tú~2', 'Criba-vault/00_STATUS_CLIENTE.md#Tú~2'], 'ids repetidos con ~2');
  assert.deepEqual(tareas.filter(t => t.propia).map(t => t.id), m.tareas.filter(t => t.propia).map(t => t.id));
  assert.equal(tareas.filter(t => t.ro).length, 9);
  assert.equal(tareas.find(t => t.archivo === 'Knowledge-vault/personal/tareas.md' && t.linea === 5).texto, '- [ ] Renovar el carné de la biblioteca 📅 2026-10-30');
  assert.deepEqual(a.eval('[...S.hecho]'), ['u-demo-06']);
  assert.equal(a.eval('D.tareas.find(t => t.id === "u-demo-06").hecha'), true);

  assert.deepEqual(a.eval('HAB.map(h => h.id)'), ['1', '2', '3', '4', '5', '6'], 'ids de hábito como texto');
  assert.deepEqual(a.eval('HAB.map(h => h.hoy)'), [false, false, false, true, false, false]);
  assert.equal(a.eval('HAB[0].entreno'), true);
  assert.deepEqual(a.eval('AV.map(x => x.id)'), m.areas.map(x => x.id));

  assert.deepEqual(a.eval('D.notas.map(n => n.id)'), m.notas.map(n => n.id));
  assert.deepEqual(a.eval('D.decidir.map(d => d.id)'), m.decidir.map(d => d.id));
  assert.equal(a.eval('D.bandeja.length'), m.bandeja.length);
  for (const c of a.eval('D.bandeja.map(b => b[1])')) {
    assert.match(c, /^(#[0-9A-F]{6}|var\(--mu\))$/i);
    assert.equal(COLORES_ANTIGUOS.includes(c.toUpperCase()), false, `la bandeja trae el color antiguo ${c}`);
  }
  assert.equal(a.eval('D.correo.length'), 6);
  assert.deepEqual(a.eval('CORREO'), { ok: true, no_leidos: 9, motivo: '', triado: false });
  assert.equal(a.eval('D.biblia.length'), m.biblia.length);
  assert.equal(a.eval('D.conocimiento.length') > 0, true);
  assert.deepEqual(a.eval('PROY.filter(estancado).map(p => p.n)'), ['Proyecto Ámbar']);
  assert.deepEqual(a.eval('PROY.map(p => p.dias)'), [1, 2, 9]);
  assert.deepEqual(a.eval('Object.keys(EV).length > 0'), true);

  assert.equal(a.leer('HOY'), '2026-11-04');
  assert.equal(a.eval('puntuacion().total'), 20);
  assert.deepEqual(a.eval('puntuacion()'), { total: 20, tareas: 8, foco: 8, hab: 4, ent: 0 });
  assert.equal(a.leer('SEMANA_TITULO'), 'Semana 45 · desde el 02/11');
  assert.equal(a.leer('SEMANA_HEAT').length, 112);
  assert.equal(a.leer('SEMANA_HEAT_DETALLE').length, 112);
  assert.deepEqual(Object.keys(a.leer('SEMANA_HEAT_DETALLE')[0]), ['trabajo', 'personal', 'tareas', 'entrenos', 'foco']);
  assert.deepEqual(a.leer('SCORE_PREV'), [63, 63]);
  assert.equal(a.leer('FOCO_PREV').length, 13);
  assert.deepEqual(a.leer('TAREAS_PREV'), [[1, 1], [2, 1]]);
  assert.equal(a.leer('TAREAS_SEMANA_ANT'), 1);
  assert.deepEqual(a.leer('SEMANA_PREV'), { focoMin: 150, sesiones: 4, entrenos: 2, entrenosMeta: 4, entrenosFalta: 2 });
  assert.deepEqual(a.leer('SEMANA_RESUMEN').cerrado.length, m.semana.resumen.cerrado.length);
  assert.equal(a.eval('CONOCIMIENTO_STATS.captado'), 17);
  assert.equal(a.eval('CONOCIMIENTO_STATS.pendientes'), 6);
  assert.deepEqual(a.leer('BANDEJA_STATS'), { captados: 17, utiles: 10, porRevisar: 6, descartados: 1 });
  assert.deepEqual(a.leer('FUENTES'), m.fuentes);
  assert.equal(a.leer('MOTORES').length, 5);
  assert.deepEqual(a.eval('F.hist'), [{ t: 'Planificar el día', ar: 'trabajo', min: 25, h: '07:45' }]);
  assert.equal(a.eval('F.activa'), null);
});

test('el desglose de constancia del servidor se pinta con el día y la actividad recibidos', async () => {
  const a = await abrir({ modelo: modeloCon(m => {
    m.semana.heat_detail[107] = { trabajo: 2, personal: 1, tareas: 3, entrenos: 1, foco: 50 };
  }) });
  a.ir('revision');
  const celda = a.$$('.heat-day')[107];
  assert.match(celda.attrs['aria-label'], /Trabajo: 2 · Personal: 1 · Tareas: 3 · Entrenos: 1 · Foco: 50 min/);
  assert.equal(celda.querySelectorAll('i[data-level]').filter(x => x.attrs['data-level'] !== '0').length, 5);
});

test('aplicarModelo cambia «hoy» cuando el servidor trae otra fecha', async () => {
  const a = await abrir({ modelo: modeloCon(m => { m.hoy = '2026-11-05'; }) });
  assert.equal(a.leer('HOY'), '2026-11-05');
  assert.equal(a.eval('S.dia'), 3, 'jueves');
  assert.match(a.$('.date').textContent, /5 de noviembre/);
});

test('aplicarModelo ignora lo que no es un modelo y tolera uno mínimo sin romper ninguna vista', async () => {
  const a = await abrir();
  for (const malo of ['null', 'undefined', '{}', '{tareas: 3}', '[]', '"x"']) assert.equal(a.eval(`aplicarModelo(${malo})`), false, malo);
  assert.equal(a.eval('D.tareas.length'), 23, 'lo que no es un modelo no cambia nada');
  assert.equal(a.eval('aplicarModelo({tareas: []}, true)'), true);
  assert.equal(a.eval('D.tareas.length'), 0);
  assert.equal(a.eval('D.notas.length'), 0);
  for (const v of VISTAS) {
    a.ir(v);
    limpia(a.$('#app').innerHTML, `modelo mínimo · ${v}`);
  }
  assert.deepEqual(sinErrores(a), []);
});

test('con el modelo demo ninguna de las 19 vistas pinta undefined, NaN ni [object Object]', async () => {
  const a = await abrir();
  assert.deepEqual(a.eval('Object.keys(V)').sort(), [...VISTAS].sort());
  for (const v of VISTAS) {
    a.ir(v);
    limpia(a.$('#app').innerHTML, v);
    limpia(a.$('#dock').innerHTML, `dock en ${v}`);
    assert.ok(texto(a).length > 60, `${v} no está vacía`);
  }
  for (const hub of ['pomodoro', 'notas', 'mapa']) {
    a.eval(`S.hub = ${JSON.stringify(hub)}`);
    a.ir('inicio');
    limpia(a.$('#app').innerHTML, `inicio · hub ${hub}`);
  }
  for (const area of ['trabajo', 'cliente', 'salud', 'estudio', 'personal', 'finanzas']) {
    a.eval(`S.rama = ${JSON.stringify(area)}`);
    a.ir('mapa');
    limpia(a.$('#app').innerHTML, `mapa · rama ${area}`);
  }
  assert.deepEqual(sinErrores(a), []);
});

test('el dock agrupa sus enlaces y las insignias salen del modelo', async () => {
  const a = await abrir();
  assert.equal(a.$$('#dock a').length, 8);
  assert.deepEqual(insignias(a), { hoy: '4', trabajo: '7', informacion: '15' });
  assert.equal(a.$('#dock a[data-grupo="ia"]').querySelector('.dock-badge'), null, 'con servidor no hay sesiones de Claude Code de ejemplo');
});

test('las insignias siguen al modelo cuando cambia', async () => {
  const a = await abrir();
  a.servidor.cambiar(m => { m.decidir.length = 2; m.correo.no_leidos = 0; m.stats.conocimiento.pendientes = 0; m.proyectos.forEach(p => { p.dias = 0; }); });
  a.avanzar(20000);
  await a.asentar();
  assert.deepEqual(insignias(a), { hoy: '4', trabajo: '2' });
  a.servidor.cambiar(m => { m.decidir.length = 0; });
  a.avanzar(20000);
  await a.asentar();
  assert.deepEqual(insignias(a), { hoy: '4' });
});

/* ---------- «¿Qué hago ahora?» con la regla del servidor ---------- */
test('«qué hago ahora» sigue la regla del servidor: vencidas primero (la más antigua antes) y luego lo de hoy', async () => {
  const m = modeloDemo(), a = await abrir();
  assert.deepEqual(a.eval('candidatas().map(t => t.id)'), ['Knowledge-vault/personal/tareas.md:5', 'Hodie-vault/diario/semana-actual.md:4', 'Knowledge-vault/personal/tareas.md:2', 'u-demo-01']);
  assert.equal(a.eval('candidatas().length'), m.ahora.pendientes);
  assert.equal(a.eval('siguiente().id'), m.ahora.tarea.id);
  assert.equal(a.eval('motivo(siguiente())'), m.ahora.motivo, 'el motivo es el del servidor');
  a.eval('S.ahora = 1');
  assert.equal(a.eval('motivo(siguiente())'), 'Está vencida desde el 3 nov. Quitártela ahora libera el resto del día.');
  a.eval('S.ahora = 2');
  assert.equal(a.eval('siguiente().id'), 'Knowledge-vault/personal/tareas.md:2');
  assert.equal(a.eval('motivo(siguiente())'), 'Es para hoy y es lo siguiente de tu plan.');
  a.eval('S.ahora = 4');
  assert.equal(a.eval('siguiente().id'), m.ahora.tarea.id, 'da la vuelta');
});

test('«qué hago ahora»: la tarjeta de Inicio y el overlay enseñan la tarea del servidor', async () => {
  const m = modeloDemo(), a = await abrir();
  a.ir('inicio');
  assert.match(a.$('.b-foco').textContent, /Renovar el carné de la biblioteca/);
  assert.match(a.$('.b-foco').textContent, /≈ 25 min · Personal/);
  a.click('[data-hubact="porque"]');
  assert.equal(a.$('#ovnow').classList.contains('on'), true);
  assert.match(a.$('#nowcard').textContent, /Renovar el carné de la biblioteca/);
  assert.ok(a.$('#nowcard').textContent.includes(m.ahora.motivo));
  a.click('[data-now="otra"]');
  assert.match(a.$('#nowcard').textContent, /Enviar el informe de horas del mes al cliente/);
  assert.match(a.$('#nowcard').textContent, /Está vencida desde el 3 nov/);
  a.click('#ovnow');
  assert.equal(a.$('#ovnow').classList.contains('on'), false, 'pulsar fuera de la tarjeta cierra el overlay');
});

test('«qué hago ahora» sin nada pendiente: mensaje del servidor y tarjeta despejada', async () => {
  const a = await abrir({ modelo: modeloCon(m => { m.tareas.forEach(t => { if (!t.ro) t.hecha = true; }); }) });
  assert.equal(a.eval('siguiente()'), null);
  assert.equal(a.eval('candidatas().length'), 0);
  a.ir('inicio');
  assert.match(a.$('.b-foco').textContent, /Nada pendiente para hoy/);
  assert.match(a.$('.b-foco').textContent, /Día despejado/);
  a.eval('abrirAhora()');
  assert.match(a.$('#nowcard').textContent, /Nada pendiente para hoy\. Buen momento para avanzar en la factoría o revisar Decidir\./);
  assert.deepEqual(sinErrores(a), []);
});

/* ---------- Decidir ---------- */
test('Decidir: «Revisar» tiene color propio y con servidor solo se ofrecen los tipos que hay', async () => {
  const a = await abrir();
  assert.equal(a.eval('TIPOS_DECIDIR.Revisar'), '#F0A36B');
  assert.equal(a.eval('colorTipo({tipo: "Revisar"})'), '#F0A36B');
  assert.equal(a.eval('colorTipo({tipo: "Wiki"})'), '#A46AE5');
  assert.equal(a.eval('colorTipo({tipo: "Inventado"})'), 'var(--mu)');
  a.ir('decidir');
  assert.deepEqual(a.$$('.pill').map(x => x.dataset.v), ['Todo', 'Wiki', 'Revisar']);
  assert.match(a.$('.dec').getAttribute('style'), /#F0A36B/i);
  assert.equal(a.$$('.dec').length, 6);
});

/* ---------- Sin servidor ---------- */
test('sin servidor (file://): datos de ejemplo, etiqueta visible y ninguna petición al servidor', async () => {
  const a = await abrirSinServidor();
  assert.equal(a.leer('SERVIDOR'), false);
  assert.equal(a.leer('FUENTE'), '');
  assert.equal(etiqueta(a), 'Datos de ejemplo');
  assert.ok(a.$('#src').classList.contains('warn'));
  assert.equal(a.$('.pie').textContent, 'BISHOP · datos de ejemplo');
  assert.equal(a.doc.title, 'BISHOP · datos de ejemplo');
  assert.equal(a.llamadasFetch.length, 0);
  assert.equal(a.eval('D.tareas.length'), 13);
  assert.equal(a.$$('#dock a').length, 8);
  assert.deepEqual(sinErrores(a), []);
  a.avanzar(60000);
  await a.asentar();
  assert.equal(a.llamadasFetch.length, 0, 'sin servidor tampoco se pregunta cada 20 s');
});

test('sin servidor: cada control que escribe avisa con un toast y no hace ninguna petición', async () => {
  const a = await abrirSinServidor();
  a.ir('tareas');
  marcar(a, casilla(a, '3'), true);
  assert.equal(toast(a), AVISO, 'tarea');
  a.ir('areas');
  marcar(a, casillaHabito(a, '1'), true);
  assert.equal(toast(a), AVISO, 'hábito');
  a.ir('decidir');
  a.click(a.$$('[data-dec]').find(x => x.dataset.dec === '5' && x.dataset.ok === '1'));
  assert.equal(toast(a), AVISO, 'decidir');
  a.ir('tareas');
  a.escribir('#tn', 'Comprar pan');
  a.enviar('#ntform');
  assert.equal(toast(a), AVISO, 'crear tarea');
  assert.equal(a.$('#tn').value, 'Comprar pan', 'no se vacía el campo: no se ha guardado nada');
  a.ir('foco');
  a.click('[data-foco="empezar"]');
  assert.match(toast(a), /^Foco de 25 min: .* · datos de ejemplo: la sesión no se guarda$/);
  a.click('[data-foco="descartar"]');
  assert.equal(toast(a), 'Sesión descartada: no se apunta nada');
  assert.deepEqual(peticionesEscritura(a), []);
  assert.deepEqual(sinErrores(a), []);
});

test('sin servidor las notas solo quedan en este navegador y se dice', async () => {
  const a = await abrirSinServidor();
  a.ir('notas');
  a.escribir('#nt', 'Una nota de prueba');
  a.click('[data-act="guardarnota"]');
  assert.match(toast(a), /^Nota guardada en .* · solo en este navegador \(datos de ejemplo\)$/);
  assert.equal(JSON.parse(a.almacen.leer('bishop-notas')).some(n => n.t === 'Una nota de prueba'), true);
  assert.deepEqual(peticionesEscritura(a), []);
});

test('sin servidor la IA no inventa que hay servidor y los botones de ejemplo avisan', async () => {
  const a = await abrirSinServidor();
  a.ir('ia');
  assert.match(texto(a), /Vista de ejemplo/);
  a.ir('correo');
  assert.match(texto(a), /Ningún borrador sale sin tu aprobación/);
  a.ir('calendario');
  a.click('[data-act="evento"]');
  assert.equal(toast(a), 'Datos de ejemplo: no se añade nada a Google Calendar');
  a.ir('tareas');
  a.click('[data-act="rollover"]');
  assert.deepEqual(peticionesEscritura(a), []);
});

/* ---------- Arranque y reintentos ---------- */
test('mientras conecta se ve «Conectando con el servidor…» y el dock está vacío', async () => {
  const servidor = crearServidor();
  const a = cargarApp({ servidor });
  assert.match(a.$('#app').textContent, /Conectando con el servidor…/);
  assert.equal(a.$('#app').querySelector('[role="status"]').textContent, 'Conectando con el servidor…');
  assert.equal(a.$('#dock').innerHTML, '');
  assert.equal(a.leer('SERVIDOR'), null);
  await a.arranque;
  assert.equal(a.leer('SERVIDOR'), true);
  assert.doesNotMatch(texto(a), /Conectando/);
  assert.equal(a.$$('#dock a').length, 8);
});

test('con la red caída reintenta 3 veces y arranca con los datos de ejemplo, avisando', async () => {
  const servidor = crearServidor();
  servidor.fallar('GET /api/panel', { red: true });
  const a = cargarApp({ servidor });
  await a.asentar(3000);
  await a.arranque;
  assert.equal(servidor.de('/api/panel').length, 4, '1 intento + 3 reintentos');
  assert.equal(a.leer('SERVIDOR'), false);
  assert.equal(a.leer('REINTENTA'), true);
  assert.equal(etiqueta(a), 'Datos de ejemplo');
  assert.equal(a.eval('D.tareas.length'), 13);
  a.ir('tareas');
  marcar(a, casilla(a, '3'), true);
  assert.equal(toast(a), AVISO, 'sin servidor no finge que guarda');
  assert.deepEqual(servidor.de('/api/tarea/propia'), []);
});

test('un error 5xx se reintenta y un 4xx no', async () => {
  const s5 = crearServidor();
  s5.fallar('GET /api/panel', { status: 503, error: 'Servidor ocupado' }, 2);
  const a5 = cargarApp({ servidor: s5 });
  await a5.asentar(3000);
  await a5.arranque;
  assert.equal(s5.de('/api/panel').length, 3);
  assert.equal(a5.leer('SERVIDOR'), true);
  assert.equal(etiqueta(a5), 'Datos de demostración');

  const s4 = crearServidor();
  s4.fallar('GET /api/panel', { status: 404, error: 'no encuentro /api/panel' });
  const a4 = cargarApp({ servidor: s4 });
  await a4.asentar(3000);
  await a4.arranque;
  assert.equal(s4.de('/api/panel').length, 1, 'un 404 no se reintenta');
  assert.equal(a4.leer('SERVIDOR'), false);
  assert.equal(a4.leer('REINTENTA'), false);
  assert.equal(etiqueta(a4), 'Datos de ejemplo');
  a4.avanzar(60000);
  await a4.asentar();
  assert.equal(s4.de('/api/panel').length, 1, 'si contestó otra cosa no se vuelve a preguntar');
});

test('si algo que no es BISHOP contesta 200 sin modelo, se queda en datos de ejemplo', async () => {
  const servidor = crearServidor();
  servidor.fallar('GET /api/panel', { status: 200, texto: '<html>otra cosa</html>' });
  const a = cargarApp({ servidor });
  await a.asentar(3000);
  await a.arranque;
  assert.equal(servidor.de('/api/panel').length, 1);
  assert.equal(a.leer('SERVIDOR'), false);
  assert.equal(a.leer('REINTENTA'), false);
  assert.equal(etiqueta(a), 'Datos de ejemplo');
});

test('si el servidor aparece más tarde, el refresco lo conecta y avisa', async () => {
  const servidor = crearServidor();
  servidor.fallar('GET /api/panel', { red: true });
  const a = cargarApp({ servidor });
  await a.asentar(3000);
  await a.arranque;
  assert.equal(a.leer('SERVIDOR'), false);
  servidor.fallar('GET /api/panel', null);
  a.avanzar(20000);
  await a.asentar();
  assert.equal(a.leer('SERVIDOR'), true);
  assert.equal(toast(a), 'Conectado con el servidor');
  assert.equal(etiqueta(a), 'Datos de demostración');
  assert.equal(a.eval('D.tareas.length'), 23);
  assert.deepEqual(a.eval('[...S.hecho]'), ['u-demo-06']);
  assert.equal(a.eval('D.ctx.includes("Cliente piloto")'), false, 'se descartan los contextos de ejemplo');
});

test('si el servidor se cae después de conectar, se siguen viendo los últimos datos y se avisa', async () => {
  const a = await abrir();
  a.servidor.fallar('GET /api/panel', { red: true });
  a.avanzar(20000);
  await a.asentar();
  assert.equal(a.leer('SERVIDOR'), true);
  assert.equal(a.leer('CONECTADO'), false);
  assert.equal(etiqueta(a), 'Sin conexión');
  assert.ok(a.$('#src').classList.contains('bad'));
  assert.equal(a.eval('D.tareas.length'), 23, 'los últimos datos siguen ahí');
  a.servidor.fallar('GET /api/panel', null);
  a.avanzar(20000);
  await a.asentar();
  assert.equal(a.leer('CONECTADO'), true);
  assert.equal(etiqueta(a), 'Datos de demostración');
  assert.equal(a.$('#toast').classList.contains('on') && /Conectado/.test(toast(a)), false, 'volver de un fallo breve no es una reconexión');
});

test('la página no depende de ninguna dirección fija: todas las peticiones son rutas relativas /api/…', async () => {
  const a = await abrir();
  a.ir('foco');
  a.click('[data-foco="empezar"]');
  await a.asentar();
  a.click('[data-foco="descartar"]');
  await a.asentar();
  for (const l of a.llamadasFetch) assert.match(l.url, /^\/api\/[a-z/]+$/, l.url);
});
