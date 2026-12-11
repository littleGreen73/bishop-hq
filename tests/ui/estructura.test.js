'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { cargarApp, leerIndex, MALAS_CADENAS } = require('./harness.js');

const ORDEN_DOCK = ['inicio', 'tareas', 'correo', 'foco', 'prompt', 'sistema', 'musica', 'configuracion'];
const ETIQUETA = {
  hoy: 'Hoy', trabajo: 'Trabajo', informacion: 'Información', ia: 'IA', sistema: 'Sistema', ajustes: 'Ajustes', foco: 'Foco', musica: 'Música'
};
const VISTAS_ESPERADAS = ['inicio', 'tareas', 'calendario', 'correo', 'proyectos', 'areas', 'conocimiento', 'decidir', 'revision', 'ia', 'prompt', 'foco', 'notas', 'mapa', 'mappy', 'personas', 'sistema', 'salud', 'terminal', 'configuracion'];

const hrefs = lista => lista.map(a => a.attrs.href.slice(1));
const actuales = a => a.$$('#dock [aria-current="page"]');

/* ---------- Dock ---------- */
test('el dock agrupa las vistas por área y conserva los accesos centrales', () => {
  const a = cargarApp();
  const controles = a.$$('#dock a');
  assert.equal(controles.length, 8);
  assert.deepEqual(hrefs(controles), ORDEN_DOCK);
  assert.equal(a.$$('#dock button').length, 0, 'los controles del dock son enlaces');

  const forma = a.$('#dock').children.map(h => h.localName + (h.attrs.class ? '.' + h.attrs.class.split(' ')[0] : ''));
  assert.deepEqual(forma, ['a', 'a', 'a', 'span.vsep', 'div.now', 'span.vsep', 'a', 'a', 'span.vsep', 'a', 'a']);

  const capsula = a.$('#dock .now');
  assert.equal(capsula.attrs.role, 'group');
  assert.ok(capsula.attrs['aria-label']);
  assert.deepEqual(capsula.querySelectorAll('a').map(x => x.attrs.href), ['#foco']);

  for (const c of controles) {
    const v = c.dataset.grupo || (c.dataset.act === 'musica' ? 'musica' : c.attrs.href.slice(1));
    if (c.dataset.grupo) assert.equal(c.attrs['aria-label'], ETIQUETA[v], `etiqueta accesible de ${v}`);
    else assert.ok(c.textContent.trim().startsWith(ETIQUETA[v]), `etiqueta de ${v}`);
    assert.ok(c.querySelector('svg[aria-hidden="true"]'), `icono decorativo de ${v}`);
  }
  const musica = controles[6];
  assert.equal(musica.attrs.role, 'button');
  assert.equal(musica.dataset.act, 'musica');
  assert.equal(musica.attrs['aria-pressed'], 'false');
  assert.deepEqual(a.$$('#dock a[data-grupo]').map(x => x.dataset.grupo), ['hoy', 'trabajo', 'informacion', 'ia', 'sistema', 'ajustes']);
});

test('ningún elemento del dock se llama «¿Qué hago?» y la función sigue en su sitio', () => {
  const a = cargarApp();
  const dock = a.$('#dock');
  assert.doesNotMatch(dock.innerHTML, /Qué hago/i);
  assert.equal(a.$$('#dock [data-act="ahora"]').length, 0);
  assert.equal(a.$('#app .b-now'), null);
  assert.doesNotMatch(a.$('#app').textContent, /¿Qué hago/);
  a.ir('tareas');
  assert.ok(a.$('#app [data-act="ahora"]'), 'el botón de la cabecera de Tareas se conserva');
});

test('las insignias del dock salen de los datos', () => {
  const a = cargarApp();
  const badge = g => { const el = a.$(`#dock a[data-grupo="${g}"] .dock-badge`); return el ? Number(el.textContent) : 0; };
  assert.equal(badge('hoy'), a.eval("badge('tareas')"));
  assert.equal(badge('trabajo'), a.eval("badge('decidir')+badge('proyectos')"));
  assert.equal(badge('informacion'), a.eval("badge('correo')+badge('conocimiento')"));
  assert.equal(badge('ia'), a.eval("badge('ia')"));
  assert.equal(badge('sistema'), 0);
  assert.equal(badge('ajustes'), 0);
  assert.ok(a.$('#dock a[data-grupo="trabajo"] .dock-badge.warn'));
  assert.equal(a.$('#dock a[data-grupo="sistema"] .dock-badge'), null);
  a.eval('CONOCIMIENTO_STATS.pendientes=7; D.decidir=D.decidir.slice(0,2)');
  a.render();
  assert.equal(badge('informacion'), a.eval("badge('correo')+7"));
  assert.equal(badge('trabajo'), a.eval("badge('proyectos')+2"));
});

test('dock y pestañas marcan el grupo y la vista activa', () => {
  const a = cargarApp();
  for (const v of VISTAS_ESPERADAS) {
    a.ir(v);
    const marcados = actuales(a);
    assert.equal(marcados.length, 1, `una sola marca en ${v}`);
    const grupo = a.eval(`(grupoDeVista(${JSON.stringify(v)})||{id:'foco'}).id`);
    assert.equal(marcados[0].dataset.grupo || marcados[0].attrs.href.slice(1), grupo === 'ajustes' ? 'ajustes' : grupo);
    assert.equal(a.location.hash, '#' + v);
    const tab = a.$(`.group-tabs a[href="#${v}"]`);
    if (tab) assert.equal(tab.attrs['aria-current'], 'page');
  }
  a.ir('correo');
  a.click('.group-tabs a[href="#notas"]');
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.equal(a.$('.group-tabs a[href="#notas"]').attrs['aria-current'], 'page');
  a.click('.group-tabs a[href="#mapa"]');
  assert.equal(a.leer('ACTUAL'), 'mapa');
  a.click('#dock a[data-grupo="informacion"]');
  assert.equal(a.leer('ACTUAL'), 'mapa', 'el dock recuerda la última vista del grupo');
  a.click('#dock .now a[href="#foco"]');
  assert.equal(a.leer('ACTUAL'), 'foco');
  assert.equal(a.$('#dock .now a[aria-current="page"]').attrs.href, '#foco');
  a.cambiarHash('#inicio');
  assert.equal(a.leer('ACTUAL'), 'inicio');
  assert.equal(a.$$('#dock .now [aria-current]').length, 0);
});

test('cada grupo recuerda su última vista y restaura el acceso del dock', () => {
  const a = cargarApp();
  a.ir('mapa');
  assert.equal(JSON.parse(a.almacen.leer('bishop-vistas-grupo')).informacion, 'mapa');

  const b = cargarApp({ almacen: { 'bishop-vistas-grupo': JSON.stringify({ informacion: 'notas' }) } });
  assert.equal(b.$('#dock a[data-grupo="informacion"]').attrs.href, '#notas');
  b.click('#dock a[data-grupo="informacion"]');
  assert.equal(b.leer('ACTUAL'), 'notas');
});

test('Música abre el minirreproductor sin cambiar de vista', () => {
  const a = cargarApp();
  a.click('#dock a[data-act="musica"]');
  assert.equal(a.leer('ACTUAL'), 'inicio');
  assert.equal(a.leer('M.abierto'), true);
  assert.equal(a.$('#dock a[data-act="musica"]').attrs['aria-pressed'], 'true');
  assert.ok(a.$('#mini').classList.contains('on'));
  assert.match(a.$('#mini').innerHTML, /Apple Music/);
});

test('con una sesión en marcha la cápsula muestra mm:ss y el title de la sesión', () => {
  const a = cargarApp();
  assert.equal(a.$('#dock .now a[href="#foco"]').textContent.trim(), 'Foco');
  assert.equal(a.$('#dock .now a[href="#foco"]').attrs.title, 'Foco (pomodoro)');
  assert.equal(a.$('#dockfoco'), null);

  a.click('[data-hubact="empezar"]');
  assert.equal(a.leer('F.corre'), true);
  assert.equal(a.leer('ACTUAL'), 'inicio', 'Empezar desde la tarjeta no salta a #foco');
  const foco = () => a.$('#dock .now a[href="#foco"]');
  assert.match(foco().textContent, /\d\d:\d\d/);
  assert.equal(a.$('#dockfoco').textContent, '25:00');
  assert.match(foco().attrs.title, /^Foco en marcha · /);
  assert.ok(foco().attrs.title.includes(a.eval('F.task.x')));
  assert.equal(a.$('#dock .now').classList.contains('rest'), false);

  a.avanzar(3000);
  assert.equal(a.$('#dockfoco').textContent, '24:57');
  assert.equal(a.$('#hubtime').textContent, '24:57');
  assert.match(a.doc.title, /^24:57 · /);
  a.avanzar(1000);
  assert.equal(a.$('#dockfoco').textContent, '24:56');
});

test('una sesión empezada desde Telegram se ve en la cápsula y en la tarjeta, y el panel puede terminarla', () => {
  const a = cargarApp();
  a.eval("F.activa={t:'Revisar el PR', ar:'trabajo', min:25, ini:'', fin:'', origen:'telegram'}; F.corre=true; F.total=F.restante=1500; F.fin=Date.now()+1500000");
  a.render();
  assert.match(a.$('#dock .now a[href="#foco"]').attrs.title, /^Foco en marcha \(desde Telegram\) · Revisar el PR$/);
  assert.match(a.$('#hub-panel .eb').textContent, /En marcha · 25 min · desde Telegram/);
  assert.deepEqual(a.$$('#hub-panel button[data-hubact]').map(b => b.dataset.hubact), ['terminar', 'descartar']);
  a.ir('foco');
  assert.match(a.$('#app .fstage').textContent, /desde Telegram/);
  assert.deepEqual(a.$$('#app [data-foco]').map(b => b.dataset.foco), ['terminar', 'descartar']);
  a.click('[data-foco="descartar"]');
  assert.equal(a.leer('F.activa'), null);
  assert.deepEqual(a.$$('#app [data-foco]').map(b => b.dataset.foco), ['empezar']);
});

test('al acabar la sesión de ejemplo se apunta en el historial y la cápsula vuelve a «Foco»', () => {
  const a = cargarApp();
  const antes = a.eval('F.hist.length');
  a.click('[data-hubact="empezar"]');
  a.avanzar(25 * 60 * 1000);
  assert.equal(a.leer('F.activa'), null);
  assert.equal(a.leer('F.corre'), false);
  assert.equal(a.$('#dock .now a[href="#foco"]').textContent.trim(), 'Foco');
  assert.equal(a.eval('F.hist.length'), antes + 1);
  assert.equal(a.eval('F.hist[F.hist.length-1].min'), 25);
});

/* ---------- Tarjeta Foco de Inicio ---------- */
test('la tarjeta de Inicio tiene tres pestañas accesibles y Pomodoro por defecto', () => {
  const a = cargarApp();
  assert.equal(a.leer('S.hub'), 'pomodoro');
  const tarjeta = a.$('#app .b-foco');
  assert.ok(tarjeta, 'existe .b-foco');
  assert.equal(tarjeta.closest('.bento') !== null, true, 'ocupa una celda del bento');
  const lista = tarjeta.querySelector('[role="tablist"]');
  assert.ok(lista && lista.attrs['aria-label']);
  const pestanas = lista.querySelectorAll('[role="tab"]');
  assert.deepEqual(pestanas.map(p => p.textContent), ['Pomodoro', 'Notas', 'Mapa']);
  assert.deepEqual(pestanas.map(p => p.attrs['aria-selected']), ['true', 'false', 'false']);
  assert.deepEqual(pestanas.map(p => p.attrs.tabindex), ['0', '-1', '-1']);
  const panel = tarjeta.querySelector('[role="tabpanel"]');
  assert.equal(panel.attrs['aria-labelledby'], 'tab-pomodoro');
  assert.ok(pestanas.every(p => p.attrs['aria-controls'] === panel.attrs.id));
  assert.equal(tarjeta.querySelector('h2').textContent, 'Foco');
});

test('pestaña Pomodoro: anillo, fase, tarea sugerida y acciones', () => {
  const a = cargarApp();
  const t = a.eval('siguiente()');
  const panel = a.$('#hub-panel');
  assert.equal(a.$('#hubtime').textContent, '25:00');
  assert.ok(panel.querySelector('#hubring'));
  assert.match(panel.textContent, /Listo · 25 min/);
  assert.ok(panel.textContent.includes(t.x));
  assert.ok(panel.textContent.includes(`≈ ${t.min} min · ${t.p}`));
  assert.deepEqual(panel.querySelectorAll('button[data-hubact]').map(b => b.dataset.hubact), ['empezar', 'otra', 'porque']);
  assert.equal(panel.querySelector('a[href="#foco"]').textContent, 'Abrir foco →');

  a.click('[data-hubact="otra"]');
  assert.equal(a.leer('S.ahora'), 1);
  assert.ok(a.$('#hub-panel').textContent.includes(a.eval('siguiente()').x));
  assert.notEqual(a.eval('siguiente()').x, t.x);

  a.click('[data-hubact="porque"]');
  assert.ok(a.$('#ovnow').classList.contains('on'), '«¿Por qué esta?» abre el overlay ¿Qué hago ahora?');
  assert.match(a.$('#nowcard').textContent, /Siguiente acción/);
});

test('las pestañas cambian de contenido con clic y con el teclado', () => {
  const a = cargarApp();
  a.click('#tab-notas');
  assert.equal(a.leer('S.hub'), 'notas');
  assert.equal(a.$('#tab-notas').attrs['aria-selected'], 'true');
  assert.equal(a.$('#hub-panel').attrs['aria-labelledby'], 'tab-notas');
  assert.ok(a.$('#hub-panel #qn[data-qn="hub"]'));
  const esperadas = a.eval('notasOrdenadas().slice(0,3).map(n=>n.id)');
  assert.deepEqual(a.$$('#hub-panel button[data-nota]').map(b => b.dataset.nota), esperadas);
  assert.equal(a.$('#hub-panel a[href="#notas"]').textContent, 'Todas →');

  a.click('#tab-mapa');
  assert.equal(a.leer('S.hub'), 'mapa');
  assert.ok(a.$('#hub-panel svg.mmini'));
  assert.equal(a.$('#hub-panel a[href="#mapa"]').textContent, 'Abrir mapa →');

  a.teclear('#tab-mapa', 'ArrowRight');
  assert.equal(a.leer('S.hub'), 'pomodoro', 'las flechas dan la vuelta');
  assert.equal(a.doc.activeElement.id, 'tab-pomodoro', 'el foco sigue en la pestaña activa');
  a.teclear(undefined, 'ArrowRight');
  assert.equal(a.leer('S.hub'), 'notas');
  a.teclear(undefined, 'End');
  assert.equal(a.leer('S.hub'), 'mapa');
  a.teclear(undefined, 'Home');
  assert.equal(a.leer('S.hub'), 'pomodoro');
  a.teclear(undefined, 'ArrowLeft');
  assert.equal(a.leer('S.hub'), 'mapa');
});

test('pestaña Mapa de Inicio: centro, seis áreas con su número de notas y enlace', () => {
  const a = cargarApp();
  a.click('#tab-mapa');
  const mini = a.$('svg.mmini');
  assert.ok(mini.attrs['aria-label'] && mini.attrs.role === 'img');
  const colores = mini.querySelectorAll('circle[style]').map(c => /fill:(#[0-9A-Fa-f]{6}|var\(--ac\))/.exec(c.attrs.style)[1].toUpperCase());
  const areas = a.eval('AV.map(x=>colorArea(x.id).toUpperCase())');
  assert.deepEqual(colores.slice(0, 6), areas);
  const cuentas = mini.querySelectorAll('text.mc').map(t => t.textContent);
  const esperadas = a.eval('AV.map(x=>String(D.notas.filter(n=>n.ar===x.id).length))');
  assert.deepEqual(cuentas.slice(0, 6), esperadas);
  assert.equal(cuentas[6], 'Hoy');
});

test('Empezar, Terminar y Descartar desde la tarjeta cambian los botones y el anillo; no hay Pausar', () => {
  const a = cargarApp();
  a.click('[data-hubact="empezar"]');
  assert.deepEqual(a.$$('#hub-panel button[data-hubact]').map(b => b.dataset.hubact), ['terminar', 'descartar']);
  assert.deepEqual(a.$$('#hub-panel button[data-hubact]').map(b => b.textContent), ['Terminar', 'Descartar']);
  assert.equal(a.$$('#hub-panel [data-hubact="porque"]').length, 0);
  assert.doesNotMatch(a.$('#hub-panel').textContent, /Paus|Reanud/);
  a.avanzar(60 * 1000);
  assert.equal(a.$('#hubtime').textContent, '24:00');
  const antes = a.eval('F.hist.length');
  a.click('[data-hubact="terminar"]');
  assert.equal(a.leer('F.activa'), null);
  assert.equal(a.eval('F.hist.length'), antes + 1, 'apunta los minutos transcurridos');
  assert.equal(a.eval('F.hist[F.hist.length-1].min'), 1);
  assert.deepEqual(a.$$('#hub-panel button[data-hubact]').map(b => b.dataset.hubact), ['empezar', 'otra', 'porque']);

  a.click('[data-hubact="empezar"]');
  a.avanzar(10 * 60 * 1000);
  a.click('[data-hubact="descartar"]');
  assert.equal(a.leer('F.activa'), null);
  assert.equal(a.eval('F.hist.length'), antes + 1, 'descartar no apunta nada');
});

/* ---------- «¿Qué hago ahora?» se conserva ---------- */
test('la tecla A, el ⌘K y el botón de Tareas siguen abriendo «¿Qué hago ahora?»', () => {
  const a = cargarApp();
  a.teclear(undefined, 'a');
  assert.ok(a.$('#ovnow').classList.contains('on'));
  assert.match(a.$('#nowcard h1').textContent, /\S/);
  a.teclear(undefined, 'Escape');
  assert.equal(a.$('#ovnow').classList.contains('on'), false);

  a.ir('notas');
  a.teclear('#nt', 'a');
  assert.equal(a.$('#ovnow').classList.contains('on'), false, 'escribiendo una «a» no abre el overlay');
  a.teclear(undefined, 'a', { ctrlKey: true });
  assert.equal(a.$('#ovnow').classList.contains('on'), false);

  a.ir('tareas');
  a.click('#app [data-act="ahora"]');
  assert.ok(a.$('#ovnow').classList.contains('on'));
  a.click('#nowcard [data-now="otra"]');
  assert.equal(a.leer('S.ahora'), 1);
  a.click('#nowcard [data-now="empezar"]');
  assert.equal(a.$('#ovnow').classList.contains('on'), false);
  assert.equal(a.leer('ACTUAL'), 'foco');
  assert.equal(a.leer('F.corre'), true);

  const orden = a.eval("indice().find(r=>r.t==='¿Qué hago ahora?')");
  assert.ok(orden && orden.k === 'Orden');
});

/* ---------- Vistas ---------- */
test('las 19 vistas existen y V coincide con la lista de pantallas', () => {
  const a = cargarApp();
  assert.deepEqual(a.eval('Object.keys(V)').sort(), [...VISTAS_ESPERADAS].sort());
  assert.deepEqual(a.eval('VISTAS.map(v=>v[0])').sort(), [...VISTAS_ESPERADAS].sort());
  assert.deepEqual(a.eval('VISTAS.map(v=>v[0])'), ['inicio', 'tareas', 'calendario', 'correo', 'proyectos', 'areas', 'conocimiento', 'decidir', 'revision', 'ia', 'prompt', 'foco', 'notas', 'mapa', 'mappy', 'personas', 'sistema', 'salud', 'terminal', 'configuracion']);
});

test('Sistema, Salud y Terminal diferencian estados observados de integraciones pendientes', () => {
  const a = cargarApp();
  a.ir('sistema');
  assert.match(a.$('#app').textContent, /Tailscale, Syncthing, n8n y métricas.*todavía no forma parte/i);
  a.ir('salud');
  assert.match(a.$('#app').textContent, /no monitorizado/i);
  a.ir('terminal');
  assert.match(a.$('#app').textContent, /ni ejecuta comandos/i);
  assert.equal(a.$$('.terminal-placeholder [data-act]').length, 0, 'la terminal no ofrece acciones simuladas');
});

function sinBasura(a, contexto) {
  for (const v of VISTAS_ESPERADAS) {
    a.ir(v);
    for (const [zona, html] of [['#app', a.$('#app').innerHTML], ['#dock', a.$('#dock').innerHTML]]) {
      const m = MALAS_CADENAS.exec(html);
      assert.equal(m, null, `${contexto} · ${v} · ${zona}: «${m && m[0]}» en …${m && html.slice(Math.max(0, m.index - 70), m.index + 50)}…`);
    }
  }
  a.eval('pintarAhora()');
  a.eval('M.abierto=true; pintarMini()');
  a.eval('abrirPal()');
  for (const [zona, html] of [['#nowcard', a.$('#nowcard').innerHTML], ['#mini', a.$('#mini').innerHTML], ['#res', a.$('#res').innerHTML]]) {
    const m = MALAS_CADENAS.exec(html);
    assert.equal(m, null, `${contexto} · ${zona}: «${m && m[0]}»`);
  }
  a.escribir('#q', 'nota');
  assert.doesNotMatch(a.$('#res').innerHTML, MALAS_CADENAS, contexto + ' · ⌘K filtrado');
}

test('ninguna vista produce undefined, NaN ni [object Object] con los datos de ejemplo', () => {
  sinBasura(cargarApp(), 'ejemplo');
});

const VARIANTES = {
  'proyecto abierto': a => a.eval('S.proy=PROY[0].id'),
  'proyecto estancado abierto': a => a.eval('S.proy=PROY.find(estancado).id'),
  'calendario en semana': a => a.eval("S.cal.modo='Semana'"),
  'calendario otro mes': a => a.eval("S.cal.m=(S.cal.m+3)%12; S.cal.sel='2027-01-15'"),
  'correo abierto': a => a.eval('S.mail=D.correo[0].id'),
  'foco en marcha': a => a.eval('iniciarFoco(siguiente(),true)'),
  'foco empezado desde Telegram': a => a.eval("F.activa={t:'Revisar el PR',ar:'trabajo',min:25,ini:'',fin:'',origen:'telegram'}; F.corre=true; F.total=F.restante=1500; F.fin=Date.now()+1500000"),
  'sin tareas': a => a.eval('D.tareas=[]'),
  'todo hecho': a => a.eval('D.tareas.forEach(t=>S.hecho.add(t.id))'),
  'sin decidir': a => a.eval('D.decidir=[]'),
  'sin correo': a => a.eval('D.correo=[]'),
  'sin notas': a => a.eval('D.notas=[]'),
  'sin sesiones de Claude': a => a.eval('SES=[]'),
  'sin historial de foco': a => a.eval('F.hist=[]'),
  'otra pestaña del hub': a => a.eval("S.hub='mapa'"),
  'área en foco': a => a.eval("F.task=D.tareas.find(t=>t.ar==='salud')||D.tareas[0]"),
  'rama del mapa': a => a.eval("S.rama='cliente'"),
  'nota resaltada': a => a.eval('S.nota=D.notas[0].id'),
  'rango de 7 días': a => a.eval('S.rango=7'),
  'filtros sin resultados': a => a.eval("S.filtroN='Salud'; S.qN='zzzz'; S.filtroT='Por voz'; S.filtroD='Gasto'"),
  'mucha cantidad de notas en un área': a => a.eval("for(let i=0;i<15;i++) D.notas.push({id:'x'+i,t:'Nota de prueba número '+i,ar:'trabajo',c:'2026-11-0'+(1+i%4)+'T0'+(i%9)+':15'})")
};
for (const [nombre, preparar] of Object.entries(VARIANTES)) {
  test(`sin basura en las vistas · ${nombre}`, () => {
    const a = cargarApp();
    preparar(a);
    sinBasura(a, nombre);
  });
}

const RELOJES = {
  'lunes a las 00:05': [new Date(2026, 10, 2, 0, 5), '2026-11-02'],
  'domingo a las 23:58': [new Date(2026, 10, 8, 23, 58), '2026-11-08'],
  'fin de año': [new Date(2026, 11, 31, 12, 0), '2026-12-31'],
  'inicio de año': [new Date(2027, 0, 1, 9, 0), '2027-01-01'],
  'bisiesto': [new Date(2028, 1, 29, 18, 30), '2028-02-29']
};
for (const [nombre, [ahora, hoy]] of Object.entries(RELOJES)) {
  test(`sin basura cuando HOY cambia · ${nombre}`, () => {
    const fuente = leerIndex();
    const html = fuente.replace("let HOY = '2026-11-04';", `let HOY = '${hoy}';`);
    assert.notEqual(html, fuente, 'la constante HOY está aislada y se puede sustituir');
    const a = cargarApp({ html, ahora });
    assert.equal(a.leer('HOY'), hoy);
    sinBasura(a, nombre);
    a.ir('inicio');
    assert.match(a.$('#app').textContent, new RegExp(String(Number(hoy.slice(8)))));
  });
}

test('todas las vistas tienen cabecera con el selector de acento y un único h1', () => {
  const a = cargarApp();
  for (const v of VISTAS_ESPERADAS) {
    a.ir(v);
    assert.equal(a.$$('#app .top .accents button.acc').length, 5, `selector de acento en ${v}`);
    assert.equal(a.$$('#app .top .srch[data-act="buscar"]').length, 1, `búsqueda ⌘K en ${v}`);
    assert.equal(a.$$('#app h1').length, 1, `un solo h1 en ${v}`);
    assert.ok(a.$('#app .top .crumb a[href="#inicio"]'), `migas de pan en ${v}`);
  }
});

test('el esqueleto de la página tiene los landmarks y diálogos esperados', () => {
  const a = cargarApp();
  assert.equal(a.$('main#app').localName, 'main');
  assert.equal(a.$('nav#dock').attrs['aria-label'], 'Secciones');
  assert.equal(a.$('#toast').attrs.role, 'status');
  assert.equal(a.$('#toast').attrs['aria-live'], 'polite');
  for (const id of ['ov', 'ovnow']) {
    assert.equal(a.$('#' + id).attrs.role, 'dialog');
    assert.equal(a.$('#' + id).attrs['aria-modal'], 'true');
    assert.ok(a.$('#' + id).attrs['aria-label']);
  }
  assert.ok(a.$('label[for="q"]'));
  assert.ok(a.$('aside#mini[aria-label]'));
});

test('accesibilidad básica en todas las vistas: nombres, etiquetas, ids únicos y roles', () => {
  const a = cargarApp();
  const nombre = el => el.textContent.replace(/\s+/g, ' ').trim() || el.attrs['aria-label'] || el.attrs.title || '';
  const etiquetas = () => a.$$('label');
  for (const v of VISTAS_ESPERADAS) {
    a.ir(v);
    const ids = new Set();
    for (const el of [...a.$$('#app *'), ...a.$$('#dock *')]) {
      if (el.attrs.id) {
        assert.equal(ids.has(el.attrs.id), false, `id duplicado «${el.attrs.id}» en ${v}`);
        ids.add(el.attrs.id);
      }
      if (['button', 'a'].includes(el.localName)) assert.ok(nombre(el), `${v}: ${el.localName} sin nombre accesible ${JSON.stringify(el.attrs)}`);
      if (['input', 'textarea', 'select'].includes(el.localName)) {
        const conEtiqueta = el.attrs['aria-label'] || el.closest('label') || (el.attrs.id && etiquetas().some(l => l.attrs.for === el.attrs.id));
        assert.ok(conEtiqueta, `${v}: campo sin etiqueta ${JSON.stringify(el.attrs)}`);
      }
      if (el.attrs.role === 'button') assert.ok(el.attrs.tabindex !== undefined || ['button', 'a'].includes(el.localName), `${v}: role=button sin teclado`);
      if (el.localName === 'svg') {
        const oculto = el.attrs['aria-hidden'] === 'true' || el.closest('[aria-hidden="true"]');
        assert.ok(oculto || (el.attrs.role && el.attrs['aria-label']) || el.closest('[role="img"],[role="group"]'), `${v}: svg sin texto alternativo`);
      }
    }
  }
});
