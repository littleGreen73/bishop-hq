'use strict';
/*
 * Comprobaciones sobre el propio fichero (colores, nombres, red, tokens, accesibilidad CSS)
 * y sobre el aislamiento de los valores inventados de la demo.
 */
const test = require('node:test');
const assert = require('node:assert/strict');
const { cargarApp, leerIndex, partirIndex } = require('./harness.js');

const INDEX = leerIndex();
const { script: SCRIPT } = partirIndex(INDEX);
const CSS = [...INDEX.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map(m => m[1]).join('\n');

const VISTAS = ['inicio', 'tareas', 'calendario', 'correo', 'proyectos', 'areas', 'conocimiento', 'decidir', 'revision', 'ia', 'prompt', 'foco', 'notas', 'mapa', 'mappy', 'personas', 'sistema', 'salud', 'terminal', 'configuracion'];

const linea = idx => INDEX.slice(0, idx).split('\n').length;
const hexAHsl = hex => {
  let h = hex.slice(1);
  if (h.length === 3) h = h.split('').map(c => c + c).join('');
  const [r, g, b] = [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
  const max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2, d = max - min;
  if (d === 0) return { h: 0, s: 0, l };
  const s = d / (1 - Math.abs(2 * l - 1));
  const t = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return { h: (t * 60 + 360) % 360, s, l };
};
const sustituir = (origen, destino) => {
  assert.ok(INDEX.includes(origen), 'no se encuentra en index.html: ' + origen);
  return INDEX.replace(origen, () => destino);
};
const tokensRaiz = () => {
  const raiz = /:root\s*\{([^}]*)\}/.exec(CSS);
  assert.ok(raiz, 'falta la regla :root');
  return Object.fromEntries([...raiz[1].matchAll(/--([\w-]+)\s*:\s*([^;]+);?/g)].map(m => [m[1], m[2].trim()]));
};

const AREAS_ESPERADAS = {
  trabajo: ['Trabajo', '#4E89F3'], cliente: ['Clientes', '#4DC0EE'], salud: ['Salud', '#3DDC84'],
  estudio: ['Estudio', '#A46AE5'], personal: ['Personal', '#E9B930'], finanzas: ['Finanzas', '#F0A36B']
};
const TIPOS_ESPERADOS = { Traspaso: '#FF5A5F', Requisito: '#4E89F3', PR: '#E9B930', Correo: '#4DC0EE', Wiki: '#A46AE5', Gasto: '#9097A1', Revisar: '#F0A36B' };
const TOKENS_ESPERADOS = {
  bg: '#050506', card: '#0E0E10', card2: '#151518', line: '#1D1D21', line2: '#2A2A30', fg: '#ECEEF1',
  mu: '#9097A1', mu2: '#5F6670', ok: '#3DDC84', warn: '#FBBF24', bad: '#FF5A5F', ink: '#0B0B0B'
};
const COLORES_ANTIGUOS = ['#7C9CFF', '#9DB4FF', '#5EEAD4', '#A78BFA', '#6FB3E0', '#B894E0', '#7CC4FF', '#5B5FEF', '#E8735A'];

/* ---------- Colores y nombres antiguos ---------- */
test('no queda ningún color del antiguo acento azul, turquesa o lila', () => {
  for (const color of COLORES_ANTIGUOS) {
    const i = INDEX.toUpperCase().indexOf(color);
    assert.equal(i, -1, `${color} sigue en index.html (línea ${linea(i)})`);
  }
});

test('ningún color suelto cae en la gama azul-turquesa-lila fuera de la paleta de datos', () => {
  const a = cargarApp();
  const permitidos = new Set([
    ...Object.values(a.eval('AREAS')).map(v => v[1]),
    ...Object.values(a.eval('TIPOS_DECIDIR'))
  ].map(c => c.toUpperCase()));
  const fallos = [];
  for (const m of INDEX.matchAll(/#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b/g)) {
    const hex = m[0].toUpperCase();
    if (permitidos.has(hex)) continue;
    const { h, s, l } = hexAHsl(hex);
    if (s >= 0.25 && l >= 0.2 && h >= 160 && h <= 300) fallos.push(`${hex} (línea ${linea(m.index)})`);
  }
  assert.deepEqual(fallos, [], 'colores azules, turquesas o lilas que no son de la paleta de datos');
});

test('html.onyx y su clase han desaparecido', () => {
  assert.doesNotMatch(INDEX, /html\.onyx|\.onyx\b|classList\.\w+\(\s*['"]onyx['"]/);
  assert.doesNotMatch(INDEX, /documentElement\.className|documentElement\.setAttribute\(\s*['"]class['"]/);
});

test('ACCENTS no contiene Azul, Turquesa ni Lila', () => {
  const a = cargarApp();
  const nombres = a.eval('ACCENTS.map(x=>x[2])');
  assert.deepEqual(nombres, ['Gris', 'Limón · Onyx', 'Verde', 'Rosa', 'Naranja']);
  const bloque = /const ACCENTS_INICIALES\s*=\s*\[[\s\S]*?\n\];/.exec(SCRIPT);
  assert.ok(bloque);
  assert.doesNotMatch(bloque[0], /Azul|Turquesa|Lila/i);
});

test('no aparecen los nombres antiguos del producto', () => {
  const prohibidos = [['bishop', '_cg'], ['bishop', '-cg'], ['BISHOP', ' CG'], ['BISHOP', '_'], ['.bishop', '-']].map(p => p.join(''));
  for (const p of prohibidos) assert.equal(INDEX.includes(p), false, `aparece «${p}»`);
});

test('los comentarios citan bishop y no el módulo antiguo', () => {
  assert.match(INDEX, /bishop/);
  assert.equal(INDEX.includes(['bishop', '_cg', '.py'].join('')), false);
});

test('el nombre visible es BISHOP y el asistente se sigue llamando BISHOP', () => {
  assert.match(INDEX, /<title>BISHOP/);
  // el mensaje de sistema lo pone el enrutador de bishop (todas las preguntas con servidor pasan por /api/ia)
  const enrutador = require('node:fs').readFileSync(require('node:path').join(__dirname, '..', '..', 'bishop', 'enrutador.py'), 'utf8');
  assert.match(enrutador, /Eres BISHOP/);
});

/* ---------- Red ---------- */
test('las únicas direcciones externas son las fuentes de Google y localhost', () => {
  const permitida = /^(https:\/\/fonts\.(googleapis|gstatic)\.com(\/|$|\?)|http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$))/;
  const urls = [...INDEX.matchAll(/https?:\/\/[^\s"'`)<>\\]+/g)];
  assert.ok(urls.length >= 2, 'se esperaban al menos las dos direcciones de las fuentes de Google');
  for (const u of urls) assert.match(u[0], permitida, `dirección no permitida en la línea ${linea(u.index)}: ${u[0]}`);
  assert.doesNotMatch(INDEX, /(?:src|href|action|poster|data)\s*=\s*["']\s*\/\//i, 'URL relativa al protocolo');
  assert.equal(INDEX.includes('www.w3.org'), false);
});

test('solo hay dos <link> y ambos son de Google Fonts; no se cargan scripts, imágenes ni marcos', () => {
  const links = [...INDEX.matchAll(/<link\b[^>]*>/g)].map(m => m[0]);
  assert.equal(links.length, 2);
  for (const l of links) assert.match(l, /href="https:\/\/fonts\.(googleapis|gstatic)\.com/);
  assert.equal([...INDEX.matchAll(/<script\b/g)].length, 1, 'un único <script>');
  assert.doesNotMatch(INDEX, /<script[^>]*\bsrc=/i);
  assert.doesNotMatch(INDEX, /<(img|iframe|audio|video|source|object|embed|picture)\b/i);
  assert.doesNotMatch(CSS, /@import/i);
  assert.doesNotMatch(CSS, /url\(\s*(?!#)/i, 'url() solo para referencias internas (#id)');
  assert.doesNotMatch(SCRIPT, /XMLHttpRequest|WebSocket|EventSource|sendBeacon|new\s+Image\b|new\s+Audio\b|importScripts|\bimport\s*\(/);
});

test('solo hay dos fetch (peticion y la música) y toda ruta es /api/… del mismo origen', () => {
  const llamadas = [...SCRIPT.matchAll(/\bfetch\s*\(([^,)]*)/g)].map(m => m[1].trim());
  assert.deepEqual(llamadas, ['CONFIG.musicBridge', 'ruta']);
  const a = cargarApp();
  const c = a.eval('CONFIG');
  for (const k of ['modeloApi', 'ollamaBridge', 'claudeBridge', 'iaBridge', 'musicBridge']) assert.match(c[k], /^\/api\/[\w/-]+$/, k);
  assert.equal(c.ollama, undefined, 'la llamada directa a Ollama la hace bishop: /api/ollama');
  assert.equal(c.mcp, '/mcp', 'solo se documenta: ningún fetch lo usa');
  assert.equal(llamadas.some(x => /CONFIG\.mcp/.test(x)), false);
  const rutas = [...SCRIPT.matchAll(/\b(?:escribir|peticion)\(\s*(?:'(?:GET|POST)'\s*,\s*)?([^,)]+)/g)].map(m => m[1].trim()).filter(r => !/^(ruta|metodo)$/.test(r));
  assert.ok(rutas.length >= 12, `se esperaban todas las escrituras y lecturas (hay ${rutas.length})`);
  for (const r of rutas) assert.match(r, /^('\/api\/[\w/-]+'|'\/api\/[\w/-]+\?forzar=1'|'\/api\/[\w/-]+\?(?:id|archivo)='\+encodeURIComponent\(\w+|CONFIG\.(modeloApi|ollamaBridge|claudeBridge|iaBridge))$/, `ruta inesperada: ${r}`);
});

test('al arrancar y recorrer las 19 vistas no se hace ninguna petición', () => {
  const a = cargarApp();
  for (const v of VISTAS) a.ir(v);
  assert.deepEqual(a.llamadasFetch, []);
});

test('sin servidor solo la música intenta una petición: la IA responde con datos de ejemplo', async () => {
  const respuesta = { ok: true, json: async () => ({ message: { content: 'respuesta' }, text: 'respuesta', pista: 'Pista de prueba' }) };
  const a = cargarApp({ fetch: () => Promise.resolve(respuesta) });
  await a.crudo("preguntar('hola')");
  await a.crudo("preguntar('analiza este documento')");
  await a.crudo("apple('play')");
  assert.deepEqual(a.llamadasFetch.map(c => c.url), ['/api/music']);
});

test('sin servidor todo sigue funcionando con datos de ejemplo', async () => {
  const a = cargarApp();
  await a.crudo("preguntar('hola')");
  assert.match(a.eval('S.chat[S.chat.length-1].t'), /Datos de ejemplo/);
  await a.crudo("apple('next')");
  assert.equal(a.eval('M.real'), false);
  assert.ok(a.eval('typeof M.pista') === 'string');
});

/* ---------- Tokens, tipografía y CSS ---------- */
test(':root define los tokens Graphite y los del acento por defecto', () => {
  const t = tokensRaiz();
  for (const [k, v] of Object.entries(TOKENS_ESPERADOS)) assert.equal(t[k].toUpperCase(), v, `--${k}`);
  const a = cargarApp();
  const limon = a.eval("ACCENTS.find(x=>x[0]==='limon')");
  assert.equal(t.ac.toUpperCase(), limon[1].toUpperCase());
  assert.equal(t.ink.toUpperCase(), limon[3].toUpperCase());
  assert.match(t.glow, /^#[0-9a-fA-F]{6}$/);
  assert.equal(t['color-scheme'], undefined);
  assert.match(/:root\s*\{\s*color-scheme\s*:\s*dark/.exec(CSS)[0], /dark/);
});

test('la paleta de datos del CSS coincide con AREAS', () => {
  const t = tokensRaiz();
  for (const [id, [, hex]] of Object.entries(AREAS_ESPERADAS)) assert.equal(t[id].toUpperCase(), hex, `--${id}`);
});

test('las tarjetas llevan borde de 1 px, resalte superior y degradado suave', () => {
  assert.match(CSS, /\.card\{[^}]*border:1px solid var\(--line2?\)/);
  assert.match(CSS, /\.card\{[^}]*linear-gradient\(180deg,rgba\(255,255,255,\.0\d+\),rgba\(255,255,255,0\)/);
  assert.match(CSS, /\.card\{[^}]*inset 0 1px 0 rgba\(255,255,255,\.0\d+\)/);
});

test('tipografía: Geist con alternativa system-ui, números tabulares y nada que dependa de la red', () => {
  const t = tokensRaiz();
  assert.match(t.sans, /^Geist,\s*system-ui/);
  assert.match(t.sans, /sans-serif$/);
  assert.match(t.mono, /"Geist Mono",\s*ui-monospace/);
  assert.match(t.mono, /monospace$/);
  assert.match(CSS, /body\{[^}]*font:[^;}]*var\(--sans\)/);
  assert.match(CSS, /body\{[^}]*font-variant-numeric:tabular-nums/);
  for (const m of CSS.matchAll(/font-family\s*:\s*([^;}]+)/g)) assert.match(m[1].trim(), /^(var\(--(sans|mono)\)|inherit)$/, 'solo la pila definida en :root');
});

test('solo oscuro: sin tema claro, sin prefers-color-scheme y con color-scheme dark', () => {
  assert.match(INDEX, /<meta name="color-scheme" content="dark">/);
  assert.doesNotMatch(INDEX, /prefers-color-scheme/i);
  assert.doesNotMatch(INDEX, /color-scheme\s*:\s*(light|normal)/i);
  assert.doesNotMatch(INDEX, /data-theme|theme-light|\.light\b|html\.light|['"]light['"]/i);
});

test('foco visible de teclado en todos los controles y en el selector de acento', () => {
  assert.match(CSS, /(^|[\n}])\s*:focus-visible\{outline:2px solid var\(--(ac|fg)\)/);
  assert.match(CSS, /\.acc:focus-visible\{outline:2px solid var\(--fg\)/);
  // Quien quita el contorno nativo debe dejar otro indicador de foco visible
  const sustitutos = {
    '.box textarea': /\.box:focus-within\{border-color:var\(--ac\)\}/,
    '.pal input': /\.pal:focus-within\{border-color:var\(--ac\)\}/,
    '.mnodo': /\.mnodo:focus-visible \.fr\{display:block\}/
  };
  const sinContorno = [...CSS.matchAll(/([^{}]+)\{([^{}]*outline\s*:\s*(?:none|0)\s*(?:;|$)[^{}]*)\}/g)].map(m => m[1].trim());
  assert.ok(sinContorno.length > 0);
  for (const sel of sinContorno) {
    assert.ok(sustitutos[sel], `«${sel}» quita el contorno de foco sin indicador alternativo`);
    assert.match(CSS, sustitutos[sel], `falta el indicador de foco de «${sel}»`);
  }
  assert.match(CSS, /\.acc\{[^}]*width:18px;height:18px/);
});

test('respeta prefers-reduced-motion: apaga animaciones, transiciones y desplazamiento suave', () => {
  assert.match(CSS, /@media\s*\(prefers-reduced-motion:\s*reduce\)\s*\{\s*\*\s*,\s*\*::before\s*,\s*\*::after\s*\{[^}]*animation-duration:\.001ms!important[^}]*transition-duration:\.001ms!important[^}]*scroll-behavior:auto!important/);
  assert.doesNotMatch(INDEX, /scroll-behavior\s*:\s*smooth|behavior\s*:\s*['"]smooth['"]/);
});

test('escritorio sin scroll vertical y diseño adaptable', () => {
  assert.match(CSS, /@media \(min-width:861px\)\s*\{[^@]*html,body\{height:100%;overflow:hidden\}/);
  assert.match(CSS, /@media \(max-width:860px\)/);
  assert.match(INDEX, /<meta name="viewport" content="width=device-width, initial-scale=1">/);
  assert.match(INDEX, /<html lang="es">/);
});

/* ---------- Paleta de datos ---------- */
test('AREAS y TIPOS_DECIDIR llevan exactamente la paleta de datos', () => {
  const a = cargarApp();
  const mayusculas = o => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, Array.isArray(v) ? [v[0], v[1].toUpperCase()] : v.toUpperCase()]));
  assert.deepEqual(mayusculas(a.eval('AREAS')), AREAS_ESPERADAS);
  assert.deepEqual(mayusculas(a.eval('TIPOS_DECIDIR')), TIPOS_ESPERADOS);
});

test('Decidir y Bandeja usan colores de la paleta (o variables) y nunca los antiguos', () => {
  const a = cargarApp();
  const paleta = new Set([...Object.values(AREAS_ESPERADAS).map(v => v[1]), ...Object.values(TIPOS_ESPERADOS)]);
  for (const d of a.eval('D.decidir')) assert.equal(a.eval(`colorTipo(D.decidir.find(x=>x.id===${JSON.stringify(d.id)}))`).toUpperCase(), TIPOS_ESPERADOS[d.tipo], `Decidir · ${d.tipo}`);
  for (const [fuente, color] of a.eval('D.bandeja')) assert.ok(/^var\(--/.test(color) || paleta.has(color.toUpperCase()), `Bandeja · ${fuente}: ${color}`);
});

test('AV y AREAS describen las mismas seis áreas, en el mismo orden y con los mismos nombres', () => {
  const a = cargarApp();
  const av = a.eval('AV.map(x=>[x.id,x.n])');
  assert.deepEqual(av, Object.entries(AREAS_ESPERADAS).map(([id, [n]]) => [id, n]));
  for (const t of a.eval('D.tareas')) assert.ok(AREAS_ESPERADAS[t.ar], `tarea ${t.id} con área desconocida`);
  for (const h of a.eval('HAB')) assert.ok(AREAS_ESPERADAS[h.ar], `hábito ${h.id} con área desconocida`);
});

/* ---------- Valores inventados aislados ---------- */
test('cada valor inventado tiene su constante o función con nombre, antes de los datos', () => {
  const dentro = INDEX.indexOf('Valores de ejemplo aislados');
  const datos = INDEX.indexOf('const D = {');
  assert.ok(dentro > 0 && dentro < datos, 'falta el bloque «Valores de ejemplo aislados» antes de D');
  for (const nombre of ['HOY', 'SCORE_PREV', 'FOCO_PREV', 'TAREAS_PREV', 'TAREAS_SEMANA_ANT', 'SEMANA_PREV', 'SEMANA_RESUMEN', 'SEMANA_HEAT_DETALLE', 'CONOCIMIENTO_STATS', 'BANDEJA_STATS']) {
    const i = INDEX.indexOf(`let ${nombre} =`);
    assert.ok(i > dentro && i < datos, `${nombre} debe declararse con let en el bloque aislado (aplicarModelo lo reemplaza)`);
  }
  assert.equal([...INDEX.matchAll(/let HOY =/g)].length, 1);
  const a = cargarApp();
  for (const f of ['constanciaEjemplo', 'coloresConstancia', 'nivelConstancia', 'semanaDias', 'semanaISO', 'proximoEvento', 'ahoraISO', 'semanaScore', 'graficaFoco', 'graficaTareas']) assert.equal(a.eval(`typeof ${f}`), 'function', f);
  assert.ok(a.eval('Array.isArray(D.notas)') && a.eval('D.notas.length') >= 6 && a.eval('D.notas.length') <= 8);
});

test('la insignia de Conocimiento sale de CONOCIMIENTO_STATS.pendientes', () => {
  const html = sustituir('pendientes:12,', 'pendientes:7,');
  const a = cargarApp({ html });
  assert.equal(Number(a.$('#dock a[data-grupo="informacion"] .dock-badge').textContent), a.eval("badge('correo')+7"));
  a.ir('conocimiento');
  assert.match(a.$('#app').textContent, /7 pendientes/);
  assert.doesNotMatch(a.$('#app').textContent, /12 pendientes/);
});

test('la puntuación de los días cerrados sale de SCORE_PREV', () => {
  const a = cargarApp({ html: sustituir('let SCORE_PREV = [58,71];', 'let SCORE_PREV = [11,22];') });
  assert.deepEqual(a.eval('semanaScore().slice(0,2)'), [11, 22]);
  for (const vista of ['revision', 'areas']) {
    const html = a.vista(vista);
    assert.match(html, /title="lun: 11"/, vista);
    assert.match(html, /title="mar: 22"/, vista);
    assert.doesNotMatch(html, /title="lun: 58"/, vista);
  }
  assert.match(a.vista('revision'), /Puntuación media<\/div><div class="big">\d+<\/div>/);
});

test('FOCO_PREV, TAREAS_PREV, TAREAS_SEMANA_ANT y BANDEJA_STATS cambian lo que se ve en Inicio', () => {
  const base = cargarApp().vista('inicio');
  const cambios = [
    ['let FOCO_PREV = [60,75,52,88,70,95,65,72,85,78,80,90,75];', 'let FOCO_PREV = [10,10,10,10,10,10,10,10,10,10,10,10,10];'],
    ['let TAREAS_PREV = [[10,9],[9,9]];', 'let TAREAS_PREV = [[4,1],[3,1]];'],
    ['let TAREAS_SEMANA_ANT = 14;', 'let TAREAS_SEMANA_ANT = 40;']
  ];
  for (const [origen, destino] of cambios) assert.notEqual(cargarApp({ html: sustituir(origen, destino) }).vista('inicio'), base, origen);
  const bandeja = cargarApp({ html: sustituir('let BANDEJA_STATS = {captados:38, utiles:12, porRevisar:9, descartados:17};', 'let BANDEJA_STATS = {captados:41, utiles:13, porRevisar:8, descartados:20};') }).vista('inicio');
  assert.match(bandeja, /<b>41<\/b>captados/);
  assert.match(bandeja, /<b class="ac">13<\/b>útiles/);
  assert.match(bandeja, /13 útiles · 8 por revisar · 20 descartados/);
});

test('la revisión semanal sale de SEMANA_PREV, SEMANA_RESUMEN y TAREAS_SEMANA_ANT', () => {
  const base = cargarApp().vista('revision');
  const resumen = cargarApp({ html: sustituir("titular:'Buena semana, con dos frenos'", "titular:'Titular de prueba'") }).vista('revision');
  assert.match(resumen, /<h1>Titular de prueba<\/h1>/);
  assert.doesNotMatch(resumen, /Buena semana, con dos frenos/);
  assert.notEqual(cargarApp({ html: sustituir('focoMin:480, sesiones:16', 'focoMin:600, sesiones:20') }).vista('revision'), base);
  assert.notEqual(cargarApp({ html: sustituir('let TAREAS_SEMANA_ANT = 14;', 'let TAREAS_SEMANA_ANT = 40;') }).vista('revision'), base);
});

test('Constancia desglosa las cinco actividades con acentos y deja vacíos los días futuros', () => {
  const a = cargarApp();
  a.crudo("Math.random = () => { throw new Error('Math.random no debe usarse al pintar vistas') }");
  for (const v of VISTAS) a.ir(v);
  const una = a.vista('revision');
  const otra = a.vista('revision');
  assert.equal(una, otra);
  a.ir('revision');
  const celdas = a.$$('.heat-day');
  assert.equal(celdas.length, 16 * 7);
  assert.ok(celdas.every(c => c.querySelectorAll('i[data-level]').length === 5));
  const niveles = celdas.flatMap(c => c.querySelectorAll('i[data-level]').map(x => Number(x.attrs['data-level'])));
  assert.ok(niveles.every(n => n >= 0 && n <= 4));
  assert.ok(new Set(niveles.filter(Boolean)).size >= 3, 'la muestra enseña intensidades distintas');
  const colores = a.eval('coloresConstancia()');
  const acentos = a.eval('ACCENTS.map(a=>a[1])');
  assert.deepEqual(Object.keys(colores), ['trabajo', 'personal', 'tareas', 'entrenos', 'foco']);
  assert.ok(Object.values(colores).every(c => acentos.includes(c)), 'los colores salen de la paleta de acentos');
  assert.equal(new Set(Object.values(colores)).size, 5, 'las cinco actividades tienen un color distinto');
  for (const id of Object.keys(colores)) assert.ok(a.$$('.heat-key').some(x => x.querySelector('i').attrs.style.includes(colores[id])));
  const futuros = 6 - a.eval('diaSemana(HOY)');
  const diasFuturos = celdas.slice(-futuros);
  assert.ok(diasFuturos.every(c => c.querySelectorAll('i[data-level="0"]').length === 5), 'los días que no han llegado valen 0');
  assert.match(a.$('.hfoot').textContent, /Cada cuadro es un día/);
});

test('las etiquetas de la semana derivan de HOY', () => {
  const a = cargarApp();
  assert.deepEqual(a.eval('semanaDias().map(d=>d.n)'), ['lun 2', 'mar 3', 'mié 4', 'jue 5', 'vie 6', 'sáb 7', 'dom 8']);
  assert.deepEqual(a.eval('semanaDias().map(d=>d.hoy)'), [false, false, true, false, false, false, false]);
  const otra = cargarApp({ html: sustituir("let HOY = '2026-11-04';", "let HOY = '2026-12-16';"), ahora: new Date(2026, 11, 16, 10, 30) });
  assert.deepEqual(otra.eval('semanaDias().map(d=>d.n)'), ['lun 14', 'mar 15', 'mié 16', 'jue 17', 'vie 18', 'sáb 19', 'dom 20']);
  assert.match(otra.vista('inicio'), /miércoles, 16 de diciembre/i);
});
