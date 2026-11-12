'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { cargarApp, leerIndex } = require('./harness.js');
const { crearServidor } = require('./servidor_falso.js');

const ESPERADOS = [
  ['gris', '#E5E7EB', 'Gris'],
  ['limon', '#E6F06A', 'Limón · Onyx'],
  ['verde', '#3DDC84', 'Verde'],
  ['rosa', '#FF5CA8', 'Rosa'],
  ['naranja', '#FF8A3D', 'Naranja']
];
const CLAVES = ESPERADOS.map(e => e[0]);

/* ---------- Utilidades de contraste (WCAG 2.x) ---------- */
const luminancia = hex => {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [n >> 16 & 255, n >> 8 & 255, n & 255].map(v => {
    v /= 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contraste = (a, b) => {
  const [x, y] = [luminancia(a), luminancia(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};
function tokensCss() {
  const raiz = /:root\s*\{([^}]*)\}/.exec(leerIndex());
  assert.ok(raiz, 'existe el bloque :root');
  const tokens = {};
  for (const m of raiz[1].matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) tokens[m[1]] = m[2].trim();
  return tokens;
}
const variables = a => Object.fromEntries(a.doc.documentElement.style._v);
const guardado = a => a.almacen.leer('madre-ac');
const activo = a => a.leer('S.ac');

/* ---------- ACCENTS ---------- */
test('ACCENTS tiene exactamente 5 acentos con las claves, hex y nombres pedidos', () => {
  const a = cargarApp();
  const lista = a.eval('ACCENTS');
  assert.equal(lista.length, 5);
  assert.deepEqual(lista.map(x => [x[0], x[1], x[2]]), ESPERADOS);
  assert.deepEqual(a.leer('ACENTO_DEFECTO'), 'limon');
  assert.ok(lista.every(x => x.length === 4 && /^#[0-9A-F]{6}$/.test(x[3])), 'cada acento lleva su tinta');
  assert.doesNotMatch(JSON.stringify(lista), /Azul|Turquesa|Lila/);
  assert.equal(new Set(lista.map(x => x[1])).size, 5, 'hex distintos');
});

test('hay una sola lista de acentos: el CSS solo conoce el acento por defecto', () => {
  const fuente = leerIndex();
  assert.equal((fuente.match(/let ACCENTS\s*=/g) || []).length, 1);
  for (const hex of ['#E5E7EB', '#FF5CA8', '#FF8A3D', '#3DDC84']) {
    const usos = fuente.toUpperCase().split(hex).length - 1;
    assert.ok(usos >= 1);
  }
  for (const hex of ['#E5E7EB', '#FF5CA8', '#FF8A3D']) {
    assert.equal(fuente.toUpperCase().split(hex).length - 1, 1, `${hex} solo aparece en ACCENTS`);
  }
  const t = tokensCss();
  assert.equal(t['--ac'].toUpperCase(), '#E6F06A');
  assert.equal(t['--ink'].toUpperCase(), '#0B0B0B');
});

test('el acento por defecto es Limón, se aplica al arrancar y se guarda como clave', () => {
  const a = cargarApp();
  assert.equal(activo(a), 'limon');
  const v = variables(a);
  assert.equal(v['--ac'], '#E6F06A');
  assert.equal(v['--ink'], '#0B0B0B');
  assert.equal(guardado(a), 'limon');
  assert.equal(a.almacen.leer('roboti-ac'), null);
  assert.equal(a.$('.acc[data-ac="limon"]').attrs['aria-pressed'], 'true');
  assert.equal(v['--glow'].toUpperCase(), tokensCss()['--glow'].toUpperCase(), 'el halo del CSS coincide con el calculado');
});

/* ---------- Selector ---------- */
test('el selector tiene 5 botones accesibles y solo el activo está pulsado', () => {
  const a = cargarApp();
  const botones = a.$$('#app .accents button.acc');
  assert.equal(botones.length, 5);
  assert.deepEqual(botones.map(b => b.dataset.ac), CLAVES);
  assert.equal(a.$('#app .accents').attrs.role, 'group');
  assert.ok(a.$('#app .accents').attrs['aria-label']);
  ESPERADOS.forEach(([k, hex, nombre], i) => {
    const b = botones[i];
    assert.equal(b.attrs['aria-label'], nombre);
    assert.equal(b.attrs.title, nombre);
    assert.match(b.attrs.style, new RegExp(`--c:\\s*${hex}`, 'i'));
    assert.equal(b.attrs['aria-pressed'], String(k === 'limon'));
  });
  assert.equal(a.$$('#app .accents [aria-pressed="true"]').length, 1);
});

test('cada acento fija --ac, --ink y --glow, solo esas variables, y guarda la clave', () => {
  const a = cargarApp();
  for (const [k, hex] of ESPERADOS) {
    a.click(`#app .acc[data-ac="${k}"]`);
    assert.equal(activo(a), k);
    const v = variables(a);
    assert.equal(v['--ac'], hex);
    assert.equal(v['--ink'], '#0B0B0B');
    assert.match(v['--glow'], /^#[0-9a-f]{6}$/);
    assert.deepEqual(Object.keys(v).sort(), ['--ac', '--glow', '--ink'], 'las superficies Graphite no cambian con el acento');
    assert.equal(guardado(a), k);
    assert.equal(a.$$('#app .accents [aria-pressed="true"]').length, 1);
    assert.equal(a.$(`#app .acc[data-ac="${k}"]`).attrs['aria-pressed'], 'true');
    assert.equal(a.doc.documentElement.classList.contains('onyx'), false);
    assert.equal(a.doc.documentElement.className || '', '');
  }
});

test('el selector es el mismo en todas las vistas y el acento sobrevive al cambiar de vista', () => {
  const a = cargarApp();
  a.click('#app .acc[data-ac="rosa"]');
  for (const v of a.eval('VISTAS.map(x=>x[0])')) {
    a.ir(v);
    assert.equal(a.$$('#app .acc').length, 5, v);
    assert.equal(a.$('#app .acc[aria-pressed="true"]').dataset.ac, 'rosa', v);
  }
  assert.equal(variables(a)['--ac'], '#FF5CA8');
});

test('un acento desconocido recibe el valor por defecto', () => {
  const a = cargarApp();
  a.eval("aplicarAcento('nada')");
  assert.equal(activo(a), 'limon');
  assert.equal(guardado(a), 'limon');
  assert.equal(variables(a)['--ac'], '#E6F06A');
});

/* ---------- Paleta ⌘K ---------- */
test('el ⌘K ofrece las cinco órdenes «Tema …» derivadas de ACCENTS y las aplica', () => {
  const a = cargarApp();
  const temas = a.eval("indice().filter(r=>r.k==='Tema').map(r=>r.t)");
  assert.deepEqual(temas, ESPERADOS.map(e => 'Tema ' + e[2]));
  assert.ok(!temas.some(t => /Azul|Turquesa|Lila/.test(t)));

  a.teclear(undefined, 'k', { ctrlKey: true });
  assert.ok(a.$('#ov').classList.contains('on'));
  a.escribir('#q', 'tema ro');
  const filas = a.$$('#res button[data-pal]');
  assert.equal(filas.length, 1);
  assert.match(filas[0].textContent, /Tema Rosa/);
  a.click(filas[0]);
  assert.equal(activo(a), 'rosa');
  assert.equal(guardado(a), 'rosa');
  assert.equal(a.$('#ov').classList.contains('on'), false);
  assert.equal(a.$('#app .acc[aria-pressed="true"]').dataset.ac, 'rosa');

  a.teclear(undefined, 'k', { metaKey: true });
  a.escribir('#q', 'tema');
  assert.equal(a.$$('#res li').filter(li => li.querySelector('.k').textContent === 'Tema').length, 5);
  a.teclear(undefined, 'ArrowDown');
  a.teclear(undefined, 'ArrowDown');
  a.teclear(undefined, 'Enter');
  assert.equal(activo(a), 'verde', 'la tercera entrada Tema es Verde');
});

test('el ⌘K incluye Notas, Mapa, «Nota rápida…», «Empezar foco» y «¿Qué hago ahora?»', () => {
  const a = cargarApp();
  const titulos = a.eval('indice().map(r=>r.k+"|"+r.t)');
  for (const esperado of ['Pantalla|Notas', 'Pantalla|Mapa', 'Orden|Nota rápida…', 'Orden|Empezar foco', 'Orden|¿Qué hago ahora?']) {
    assert.ok(titulos.includes(esperado), esperado);
  }
  a.teclear(undefined, 'k', { ctrlKey: true });
  a.escribir('#q', 'mapa');
  a.click('#res button[data-pal="0"]');
  assert.equal(a.leer('ACTUAL'), 'mapa');
  a.teclear(undefined, 'k', { ctrlKey: true });
  a.escribir('#q', 'nota rapida');
  a.click('#res button[data-pal="0"]');
  assert.equal(a.leer('ACTUAL'), 'notas');
  assert.equal(a.doc.activeElement.id, 'nt');
});

/* ---------- Migración ---------- */
const CASOS_NUEVA_CLAVE = [
  ['onyx', 'limon'],
  ['#E6F06A', 'limon'],
  ['#e6f06a', 'limon'],
  ['#7C9CFF', 'limon'],
  ['#5EEAD4', 'limon'],
  ['#A78BFA', 'limon'],
  ['#123456', 'limon'],
  ['#FFF', 'limon'],
  ['#3DDC84', 'verde'],
  ['#E5E7EB', 'gris'],
  ['#e5e7eb', 'gris'],
  ['gris', 'gris'],
  ['limon', 'limon'],
  ['verde', 'verde'],
  ['rosa', 'rosa'],
  ['naranja', 'naranja'],
  ['rojo', 'limon'],
  ['azul', 'limon'],
  ['turquesa', 'limon'],
  ['lila', 'limon'],
  ['rgb(1,2,3)', 'limon'],
  ['#ZZZZZZ', 'limon'],
  ['{"x":1}', 'limon'],
  ['', 'limon']
];
for (const [valor, clave] of CASOS_NUEVA_CLAVE) {
  test(`migración de madre-ac = ${JSON.stringify(valor)} → ${clave}`, () => {
    const a = cargarApp({ almacen: { 'madre-ac': valor } });
    assert.equal(activo(a), clave);
    assert.equal(guardado(a), clave, 'tras migrar se vuelve a guardar la clave nueva');
    assert.equal(variables(a)['--ac'], ESPERADOS.find(e => e[0] === clave)[1]);
    assert.equal(a.$('#app .acc[aria-pressed="true"]').dataset.ac, clave);
  });
}

const CASOS_HEREDADOS = [
  ['onyx', 'limon'],
  ['#E6F06A', 'limon'],
  ['#7C9CFF', 'limon'],
  ['#5EEAD4', 'limon'],
  ['#A78BFA', 'limon'],
  ['#123456', 'limon'],
  ['#E5E7EB', 'gris'],
  ['desconocido', 'limon']
];
for (const [valor, clave] of CASOS_HEREDADOS) {
  test(`migración de la clave heredada roboti-ac = ${JSON.stringify(valor)} → ${clave}`, () => {
    const a = cargarApp({ almacen: { 'roboti-ac': valor } });
    assert.equal(activo(a), clave);
    assert.equal(guardado(a), clave, 'se guarda la clave nueva en madre-ac');
    assert.equal(variables(a)['--ac'], ESPERADOS.find(e => e[0] === clave)[1]);
  });
}

test('si existen madre-ac y roboti-ac manda madre-ac; sin ninguno se usa Limón', () => {
  let a = cargarApp({ almacen: { 'madre-ac': 'verde', 'roboti-ac': '#7C9CFF' } });
  assert.equal(activo(a), 'verde');
  assert.equal(guardado(a), 'verde');
  a = cargarApp({ almacen: {} });
  assert.equal(activo(a), 'limon');
  assert.equal(guardado(a), 'limon');
  a = cargarApp({ almacen: { 'madre-ac': 'naranja' } });
  assert.equal(activo(a), 'naranja');
  assert.equal(variables(a)['--ac'], '#FF8A3D');
});

test('la preferencia elegida se conserva al recargar la página', () => {
  const primera = cargarApp();
  primera.click('#app .acc[data-ac="gris"]');
  const segunda = cargarApp({ almacen: primera.almacen.volcado() });
  assert.equal(activo(segunda), 'gris');
  assert.equal(variables(segunda)['--ac'], '#E5E7EB');
  assert.equal(segunda.$('#app .acc[aria-pressed="true"]').dataset.ac, 'gris');
});

test('si localStorage falla no se rompe nada y se usa Limón', () => {
  const a = cargarApp({ almacenFalla: true });
  assert.equal(activo(a), 'limon');
  assert.equal(variables(a)['--ac'], '#E6F06A');
  assert.deepEqual(a.consola.filter(c => c[0] === 'error'), []);
  a.click('#app .acc[data-ac="verde"]');
  assert.equal(activo(a), 'verde', 'el cambio funciona en memoria');
  assert.equal(variables(a)['--ac'], '#3DDC84');
  a.eval('guardarNotas()');
});

test('acentoGuardado ignora lo que no es texto', () => {
  const a = cargarApp();
  for (const v of ['null', 'undefined', '42', '{}', '[]', 'true']) assert.equal(a.eval(`acentoGuardado(${v})`), null, v);
});

/* ---------- Contraste ---------- */
test('contraste ≥ 4,5:1 de la tinta sobre el acento y del acento sobre --card en los 5 acentos', () => {
  const a = cargarApp();
  const card = tokensCss()['--card'];
  assert.equal(card.toUpperCase(), '#0E0E10');
  for (const [clave, hex, , tinta] of a.eval('ACCENTS')) {
    const tintaSobreAcento = contraste(tinta, hex);
    const acentoSobreCard = contraste(hex, card);
    assert.ok(tintaSobreAcento >= 4.5, `${clave}: tinta ${tinta} sobre ${hex} = ${tintaSobreAcento.toFixed(2)}`);
    assert.ok(acentoSobreCard >= 4.5, `${clave}: ${hex} sobre ${card} = ${acentoSobreCard.toFixed(2)}`);
  }
});

test('contraste de los tokens de texto y de estado sobre las superficies', () => {
  const t = tokensCss();
  for (const sup of ['--bg', '--card', '--card2']) {
    for (const txt of ['--fg', '--mu', '--ok', '--warn', '--bad']) {
      const c = contraste(t[txt], t[sup]);
      assert.ok(c >= 4.5, `${txt} sobre ${sup} = ${c.toFixed(2)}`);
    }
  }
  for (const [, hex] of ESPERADOS) assert.ok(contraste(hex, t['--bg']) >= 3, `punto del selector ${hex} sobre --bg`);
});

test('los colores de datos distinguen áreas y tipos de Decidir y se ven sobre --card', () => {
  const a = cargarApp();
  const card = tokensCss()['--card'];
  const areas = a.eval('Object.entries(AREAS).map(([k,v])=>[k,v[1]])');
  assert.equal(areas.length, 6);
  const tipos = a.eval('Object.entries(TIPOS_DECIDIR)');
  assert.equal(tipos.length, 7, 'los seis tipos de Decidir de la maqueta más «Revisar»');
  for (const [k, hex] of [...areas, ...tipos]) {
    assert.match(hex, /^#[0-9A-Fa-f]{6}$/, k);
    assert.ok(contraste(hex, card) >= 4.5, `${k} ${hex} sobre --card = ${contraste(hex, card).toFixed(2)}`);
  }
});

/* ---------- Configuración de la paleta ---------- */
test('Configuración muestra la paleta con selección accesible y navegación desde el dock', () => {
  const a = cargarApp();
  a.click('#dock a[href="#configuracion"]');
  assert.equal(a.leer('ACTUAL'), 'configuracion');
  assert.match(a.$('#app').textContent, /Personaliza la interfaz oscura/);
  assert.equal(a.$$('#app [data-config-tab]').length, 2);
  assert.equal(a.$$('#app .trio-card').length, 3);
  assert.equal(a.$$('#app .palette-row').length, 5);
  assert.equal(a.$$('#app .palette-row [data-acselect]').length, 5);
  assert.equal(a.$$('#app [data-acdelete]').length, 5);
  assert.equal(a.$('#app [data-acselect][aria-pressed="true"]').dataset.acselect, 'limon');
  assert.equal(a.$('#ac-nombre').attrs.maxlength, '24');
  assert.equal(a.$('#ac-color').attrs.type, 'color');
  a.click('#app [data-acselect="rosa"]');
  assert.equal(activo(a), 'rosa');
  assert.equal(a.$('#app [data-acselect][aria-pressed="true"]').dataset.acselect, 'rosa');
  assert.equal(variables(a)['--ac'], '#FF5CA8');
});

test('el icono de inicio abre Configuración y elegir un trío actualiza y persiste la paleta', () => {
  const a = cargarApp();
  assert.ok(a.$('#app a.config-home[href="#configuracion"]'));
  a.click('#app a.config-home');
  a.click('#app [data-trio="b"]');
  assert.deepEqual(a.eval('ACCENTS.map(x=>x[0])'), ['gris', 'limon', 'verde', 'rosa', 'arena']);
  assert.equal(a.eval('TRIO_ACENTO'), 'b');
  assert.equal(a.almacen.leer('madre-trio'), 'b');
  assert.equal(a.$('#app [data-trio="b"]').attrs['aria-pressed'], 'true');
  assert.equal(a.$$('#app .accents .acc').length, 5);
  const recargada = cargarApp({ almacen: a.almacen.volcado() });
  assert.equal(recargada.leer('TRIO_ACENTO'), 'b');
  assert.deepEqual(recargada.eval('ACCENTS.map(x=>x[0])'), ['gris', 'limon', 'verde', 'rosa', 'arena']);
});

test('Aplicación carga las capas y guarda desde la interfaz, señalando el reinicio', async () => {
  const servidor = crearServidor();
  const capas = {
    comun: {
      raiz: '', puerto: 8770, bovedas: ['Knowledge-vault'], conocimiento: 'Knowledge-vault',
      ollama: { activo: true, url: 'http://localhost:11434', modelo: 'qwen2.5:7b' },
      claude: { activo: false, comando: 'claude', carpeta: 'Knowledge-vault', segundos: 180 },
      gmail: { activo: false, usuario: '', carpeta: 'INBOX', max: 15, archivo: '' },
      calendario: { activo: false, ics: '', dias: 45 }, compilar: { segundos: 1800 },
      telegram: { activo: false, chat_ids: [] }
    },
    equipo: {
      raiz: '', puerto: 8770, bovedas: ['Knowledge-vault'], conocimiento: 'Knowledge-vault',
      ollama: { activo: true, url: 'http://localhost:11434', modelo: 'qwen2.5:7b' },
      claude: { activo: false, comando: 'claude', carpeta: 'Knowledge-vault', segundos: 180 },
      gmail: { activo: false, usuario: '', carpeta: 'INBOX', max: 15, archivo: '' },
      calendario: { activo: false, ics: '', dias: 45 }, compilar: { segundos: 1800 },
      telegram: { activo: false, chat_ids: [] }
    }
  };
  let guardado = null;
  const revisiones = { comun: 'rev-comun', equipo: 'rev-equipo' };
  const respuesta = cuerpo => ({ ok: true, status: 200, json: async () => cuerpo });
  const fetch = (url, init={}) => {
    if (url === '/api/configuracion') {
      if (init.method === 'POST') {
        guardado = JSON.parse(init.body);
        return Promise.resolve(respuesta({ ok: true, reiniciar: true, editor: { capas, revisiones, ics: { comun: false, equipo: false, efectivo: false } } }));
      }
      return Promise.resolve(respuesta({ capas, revisiones, ics: { comun: false, equipo: false, efectivo: false } }));
    }
    return servidor.fetch(url, init);
  };
  const a = cargarApp({ servidor, fetch });
  await a.arranque;
  a.click('#app a.config-home');
  a.click('#app [data-config-tab="aplicacion"]');
  await a.asentar();
  assert.ok(a.$('#app #config-form'));
  assert.match(a.$('#app').textContent, /mother_hq\.local\.json/);
  assert.equal(a.$('#conf-puerto').value, '8770');
  a.cambiar('[data-config-layer]', 'comun');
  a.escribir('#conf-puerto', '8781');
  a.enviar('#config-form');
  await a.asentar();
  assert.equal(guardado.capa, 'comun');
  assert.equal(guardado.revision, 'rev-comun');
  assert.equal(guardado.valores.puerto, 8781);
  assert.equal(a.$('#app .config-alert[role="status"]').textContent.includes('requieren reiniciar'), true);
});

test('añadir un color personalizado lo aplica y persiste la paleta y la selección', () => {
  const a = cargarApp();
  a.ir('configuracion');
  a.escribir('#ac-nombre', 'Coral');
  a.cambiar('#ac-color', '#FF9966');
  a.enviar('#acform');
  assert.equal(activo(a), 'custom-coral');
  assert.deepEqual(a.eval("ACCENTS.find(x=>x[0]==='custom-coral').slice(0,3)"), ['custom-coral', '#FF9966', 'Coral']);
  assert.equal(variables(a)['--ac'], '#FF9966');
  assert.equal(a.$('#app [data-acselect="custom-coral"][aria-pressed="true"]').attrs['aria-pressed'], 'true');
  const persistidos = JSON.parse(a.almacen.leer('madre-acentos'));
  assert.equal(persistidos.length, 6);
  assert.equal(a.almacen.leer('madre-ac'), 'custom-coral');
  const recargada = cargarApp({ almacen: a.almacen.volcado() });
  assert.equal(activo(recargada), 'custom-coral');
  assert.equal(recargada.eval('ACCENTS.length'), 6);
  assert.equal(variables(recargada)['--ac'], '#FF9966');
});

test('la paleta rechaza nombres vacíos y colores duplicados, y permite borrar con fallback', () => {
  const a = cargarApp();
  a.ir('configuracion');
  a.escribir('#ac-nombre', ' ');
  a.enviar('#acform');
  assert.equal(a.eval('ACCENTS.length'), 5);
  assert.equal(a.$('#toast').textContent, 'Escribe un nombre para el color');

  a.escribir('#ac-nombre', 'Copia');
  a.cambiar('#ac-color', '#E6F06A');
  a.enviar('#acform');
  assert.equal(a.eval('ACCENTS.length'), 5);
  assert.equal(a.$('#toast').textContent, 'Ese color ya está en la paleta');

  a.escribir('#ac-nombre', 'Coral');
  a.cambiar('#ac-color', '#FF9966');
  a.enviar('#acform');
  a.click('#app [data-acdelete="custom-coral"]');
  assert.equal(a.eval('ACCENTS.length'), 5);
  assert.equal(activo(a), 'limon');
  assert.equal(a.almacen.leer('madre-ac'), 'limon');
  assert.equal(JSON.parse(a.almacen.leer('madre-acentos')).some(x => x[0] === 'custom-coral'), false);
});

test('no se puede dejar la paleta vacía y restaurar recupera los cinco acentos originales', () => {
  const a = cargarApp();
  a.eval('ACCENTS=ACCENTS.slice(0,1); aplicarAcento(ACCENTS[0][0]); render()');
  a.eval('eliminarAcento(ACCENTS[0][0])');
  assert.equal(a.eval('ACCENTS.length'), 1);
  assert.equal(a.$('#toast').textContent, 'Mantén al menos un color en la paleta');
  a.ir('configuracion');
  a.escribir('#ac-nombre', 'Coral');
  a.cambiar('#ac-color', '#FF9966');
  a.enviar('#acform');
  a.click('#app [data-acrestart]');
  assert.deepEqual(a.eval('ACCENTS.map(x=>x[0])'), CLAVES);
  assert.deepEqual(JSON.parse(a.almacen.leer('madre-acentos')).map(x => x[0]), CLAVES);
  assert.equal(a.$$('#app .palette-row').length, 5);
});

test('la paleta almacenada se sanea y conserva al menos una opción válida', () => {
  const guardada = JSON.stringify([
    ['custom-teal', '#10B981', 'Verde agua'],
    ['custom-teal', '#F97316', 'Duplicado de clave'],
    ['custom-red', '#10b981', 'Duplicado de color'],
    ['bad', 'rgb(1,2,3)', 'Inválido'],
    ['custom-blue', '#3366FF', 'Azul']
  ]);
  const a = cargarApp({ almacen: { 'madre-acentos': guardada, 'madre-ac': 'custom-teal' } });
  assert.deepEqual(a.eval('ACCENTS.map(x=>x[0])'), ['custom-teal', 'custom-blue']);
  assert.equal(activo(a), 'custom-teal');
  assert.equal(JSON.parse(a.almacen.leer('madre-acentos')).length, 5, 'la carga no reescribe almacenamiento hasta que el usuario modifica la paleta');
});

test('si falla localStorage la acción queda clara y no se presenta como guardada', () => {
  const a = cargarApp({ almacenFalla: true });
  a.ir('configuracion');
  a.escribir('#ac-nombre', 'Coral');
  a.cambiar('#ac-color', '#FF9966');
  a.enviar('#acform');
  assert.equal(activo(a), 'custom-coral');
  assert.match(a.$('#toast').textContent, /no se pudo guardar en este navegador/);
  assert.equal(a.almacen.leer('madre-acentos'), null);
});
