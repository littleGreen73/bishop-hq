'use strict';
/*
 * Servidor falso de BISHOP para las pruebas de la interfaz. Imita GET /api/panel y las rutas POST de bishop
 * (servidor.py y datos.py) sobre tests/ui/bishop_demo.json, una copia del ejemplo real de /api/panel en modo demo.
 * No abre ningún puerto: `servidor.fetch` es una función suelta (sin `this`) que cargarApp({ servidor }) instala como el `fetch`
 * de la página, y `servidor.reloj` (que cargarApp sustituye por el reloj falso) marca la hora del servidor.
 * Este fichero no se llama *.test.js para que `node --test tests/ui` no lo ejecute como prueba.
 */
const fs = require('node:fs');
const path = require('node:path');

const RUTA_DEMO = path.join(__dirname, 'bishop_demo.json');
const AREAS = ['trabajo', 'cliente', 'salud', 'estudio', 'personal', 'finanzas'];
const ORDEN_COL = { v: 0, h: 1, s: 2, a: 3 };
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const DIAS = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'];
const VACIO = 'Nada pendiente para hoy. Buen momento para avanzar en la factoría o revisar Decidir.';

const copia = v => JSON.parse(JSON.stringify(v));
const modeloDemo = () => JSON.parse(fs.readFileSync(RUTA_DEMO, 'utf8'));
const pad = n => String(n).padStart(2, '0');
const fecha = ms => { const d = new Date(ms); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
const hora = ms => { const d = new Date(ms); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const momento = ms => `${fecha(ms)}T${hora(ms)}:${pad(new Date(ms).getSeconds())}`;

class ErrorHTTP extends Error {
  constructor(status, mensaje) { super(mensaje); this.status = status; }
}

/* Validaciones con los mismos mensajes que bishop/datos.py */
function pedirTexto(v, tope, que, defecto) {
  const t = typeof v === 'string' ? v.trim() : '';
  if (!t) { if (defecto !== undefined) return defecto; throw new ErrorHTTP(400, `Escribe ${que}.`); }
  if (t.length > tope) throw new ErrorHTTP(400, `Máximo ${tope} caracteres.`);
  return t;
}
function pedirArea(v, defecto) {
  if (v === undefined || v === null || v === '') return defecto;
  if (typeof v !== 'string' || !AREAS.includes(v)) throw new ErrorHTTP(400, 'Área no válida.');
  return v;
}
function pedirMinutos(v, defecto, maximo) {
  if (v === undefined || v === null) return defecto;
  if (typeof v !== 'number' || !Number.isInteger(v) || v < 1 || v > maximo) throw new ErrorHTTP(400, `Los minutos tienen que ser un entero entre 1 y ${maximo}.`);
  return v;
}
function pedirFecha(v) {
  if (v === undefined || v === null || v === '') return '';
  if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(v)) throw new ErrorHTTP(400, 'La fecha tiene que ser aaaa-mm-dd.');
  return v;
}
function pedirLogico(c, nombre) {
  if (typeof c[nombre] !== 'boolean') throw new ErrorHTTP(400, `${nombre} debe ser verdadero o falso`);
  return c[nombre];
}

/**
 * Opciones: modelo (sustituye al de demostración).
 * Estado y ayudas: reloj(), llamadas, de(ruta, metodo?), limpiar(), sinConsolidar, resultadoDecidir, textoIA, pista,
 * fallar(ruta, fallo|null, veces?), retener(ruta) → liberar(), cambiar(fn), iniciarDesdeTelegram({t, ar, min}), actual(), activa().
 */
function crearServidor(op = {}) {
  const modelo = copia(op.modelo || modeloDemo());
  let activa = null;            // sesión de foco: {t, ar, min, iniMs, finMs, origen}
  let contador = 0;
  const fallos = new Map();     // clave → {fallo, veces}
  const retenidas = new Map();  // clave → respuestas a la espera de liberar()

  const srv = {
    reloj: () => Date.now(),
    llamadas: [],
    sinConsolidar: false,       // true: el servidor no mueve al historial la sesión cuyo fin ya pasó (para probar el límite de peticiones)
    resultadoDecidir: 'registrado',
    resueltas: [],              // lo que devuelve GET /api/decidir/resueltas
    textoIA: 'Respuesta de prueba',
    pista: 'Pista de prueba · Artista',
    bovedas: [      // GET /api/bovedas
      { id: 'Knowledge-vault', principal: true, contexto: true, listo: true, enlaces: {} },
      { id: 'Hodie-vault', principal: false, contexto: false, listo: false, enlaces: {} }
    ],
    chatsPendientes: 2,      // sesiones de Claude Code por recoger
    mappyFuentes: [{ id: 'carpeta', n: 'Carpeta · Bandeja', ok: true, motivo: '' }],
    mappy: [      // la bandeja de Mappy (GET /api/mappy)
      { id: 'f:llamar.txt', origen: 'carpeta', t: 'Llamar al fisio', texto: 'Llamar al fisio el jueves', fecha: '2026-11-04T09:00:00', imagen: false,
        propuesta: { accion: 'tarea', area: 'salud', titulo: 'Llamar al fisio', fecha: '2026-11-06', proyecto: '', confianza: 82, motivo: 'Hay algo que hacer', origen: 'ollama' } },
      { id: 'a:x-coredata://A/ICNote/p2', origen: 'notas', t: 'Idea de charla', texto: 'Ollama en local', fecha: '2026-11-03T20:00:00', imagen: false, propuesta: null }
    ]
  };
  const bandeja = () => ({ activo: true, fuentes: copia(srv.mappyFuentes), items: copia(srv.mappy), pendientes: srv.mappy.length, sin_propuesta: srv.mappy.filter(x => !x.propuesta).length });

  const publica = (a, ahora) => ({ t: a.t, ar: a.ar, min: a.min, ini: momento(a.iniMs), fin: momento(a.finMs), origen: a.origen, restante: Math.max(0, Math.trunc((a.finMs - ahora) / 1000)) });

  // Deja el modelo como lo devolvería bishop ahora mismo: consolida la sesión vencida y recalcula lo derivado.
  function componer() {
    const ahora = srv.reloj(), f = modelo.foco;
    if (activa && !srv.sinConsolidar && ahora >= activa.finMs) {
      f.hist_hoy.push({ t: activa.t, ar: activa.ar, min: activa.min, h: hora(activa.finMs) });
      activa = null;
    }
    f.min_hoy = f.hist_hoy.reduce((s, h) => s + h.min, 0);
    f.sesiones_hoy = f.hist_hoy.length;
    f.activo = activa ? publica(activa, ahora) : null;
    modelo.generado = momento(ahora);
    modelo.hechas_hoy = modelo.tareas.filter(t => t.hecha && !t.ro).map(t => t.id);
    const hab = modelo.habitos, partes = [
      Math.min(40, 8 * modelo.hechas_hoy.length),
      Math.min(30, Math.trunc(f.min_hoy / 3 + 0.5)),
      Math.min(20, 4 * hab.filter(h => h.hoy).length),
      hab.some(h => h.entreno && h.hoy) ? 10 : 0
    ];
    modelo.puntuacion = { total: partes.reduce((s, n) => s + n, 0), tareas: partes[0], foco: partes[1], hab: partes[2], ent: partes[3] };
    const pend = modelo.tareas.filter(t => !t.hecha && !t.ro && (t.col === 'v' || t.col === 'h'));
    const cola = [...pend.filter(t => t.col === 'v'), ...pend.filter(t => t.col === 'h')];
    modelo.ahora = cola.length
      ? { tarea: copia(cola[0]), pendientes: cola.length, motivo: cola[0].col === 'v' ? `Está vencida desde el ${cola[0].d}. Quitártela ahora libera el resto del día.` : 'Es para hoy y es lo siguiente de tu plan.' }
      : { tarea: null, pendientes: 0, motivo: VACIO };
    return modelo;
  }
  const salida = (extra = {}) => ({ ...extra, ok: true, panel: copia(componer()) });
  const ordenarNotas = () => modelo.notas.sort((a, b) => (a.c < b.c ? 1 : a.c > b.c ? -1 : 0));
  const etiquetaDia = due => {
    const [y, m, d] = due.split('-').map(Number), dia = new Date(y, m - 1, d, 12);
    return due === modelo.hoy ? 'hoy' : due <= fecha(new Date(modelo.hoy + 'T12:00:00').getTime() + (7 - ((new Date(modelo.hoy + 'T12:00:00').getDay() + 6) % 7)) * 86400000 - 86400000) ? DIAS[dia.getDay()] : `${d} ${MESES[m - 1]}`;
  };

  const GETS = {
    '/api/panel': () => copia(componer()),
    '/api/decidir/item': q => {
      const id = q.get('id') || '';
      if (!modelo.decidir.some(d => d.id === id)) throw new ErrorHTTP(404, 'Esa propuesta ya no está en la cola.');
      return { id, texto: `# ${modelo.decidir.find(d => d.id === id).t}\n\n${modelo.decidir.find(d => d.id === id).p}\n`, revision: 'a'.repeat(64) };
    },
    '/api/decidir/resueltas': () => ({ resueltas: copia(srv.resueltas) }),
    '/api/mappy': () => bandeja(),
    '/api/bovedas': () => ({ bovedas: copia(srv.bovedas) }),
    '/api/chats': () => ({ activo: true, fuente: '~/.claude/projects', existe: true, pendientes: srv.chatsPendientes, ultimas: [] }),
    '/api/finanzas': () => ({ configurado: true, ok: true, motivo: '', origen: 'hoja', leido: '10:30',
      filas: [['Patrimonio', '48.250 €'], ['Ahorro del mes', '620 €']] }),
    '/api/agentes': () => ({ activo: true, en_marcha: 1, fuentes: { claude_existe: true, codex_existe: false }, hooks: { Stop: 1 },
      sesiones: [{ agente: 'claude', sesion: 's1', titulo: 'Arregla el test de vencimientos', carpeta: 'bishop-hq', boveda: 'Bishop-vault', fin: '2026-11-04T10:29:00', tuyos: 3, suyos: 4, activa: true },
        { agente: 'codex', sesion: 'cx', titulo: 'Revisa la spec', carpeta: 'otro', boveda: '', fin: '2026-11-03T10:00:00', tuyos: 1, suyos: 1, activa: false }] }),
    '/api/nota': q => {
      const archivo = q.get('archivo') || '';
      const nota = modelo.conocimiento.grupos.flatMap(g => g.items).find(i => i[4] === archivo);
      if (!nota) throw new ErrorHTTP(400, 'solo se pueden abrir notas .md de wiki/ y raw/ de la bóveda de conocimiento');
      return { archivo, texto: `# ${nota[0]}\n\nContenido de prueba de ${archivo}\n`, cortado: false, mtime: '1', editable: false };
    }
  };
  const POSTS = {
    '/api/foco': c => {
      if (c.accion === 'iniciar') {
        componer();
        if (activa) throw new ErrorHTTP(400, 'Ya hay una sesión de foco en marcha. Para la actual antes de empezar otra.');
        const t = pedirTexto(c.texto, 200, 'el texto', 'Sesión libre'), ar = pedirArea(c.area, 'trabajo'), min = pedirMinutos(c.minutos, 25, 240);
        const iniMs = Math.floor(srv.reloj() / 1000) * 1000;
        activa = { t, ar, min, iniMs, finMs: iniMs + min * 60000, origen: 'panel' };
        return salida({ sesion: publica(activa, srv.reloj()) });
      }
      if (c.accion === 'terminar' || c.accion === 'descartar') {
        componer();
        const a = activa, ahora = srv.reloj();
        activa = null;
        if (!a || c.accion === 'descartar') return salida({ sesion: null });
        const min = Math.min(a.min, Math.trunc((ahora - a.iniMs) / 60000 + 0.5));      // los minutos transcurridos, nunca más de los previstos
        if (min < 1) return salida({ sesion: null });
        modelo.foco.hist_hoy.push({ t: a.t, ar: a.ar, min, h: hora(ahora) });
        return salida({ sesion: { t: a.t, ar: a.ar, min, fecha: fecha(ahora), h: hora(ahora) } });
      }
      throw new ErrorHTTP(400, 'accion debe ser iniciar, terminar o descartar');
    },
    '/api/habito': c => {
      if (c.id === undefined || c.id === null || c.id === '') throw new ErrorHTTP(400, 'Falta el campo «id».');
      const hecho = pedirLogico(c, 'hecho'), h = modelo.habitos.find(x => String(x.id) === String(c.id));
      if (!h) throw new ErrorHTTP(400, 'Ese hábito no existe.');
      if (h.hoy !== hecho) { h.hoy = hecho; h.racha = Math.max(0, h.racha + (hecho ? 1 : -1)); h.mes = Math.max(0, h.mes + (hecho ? 1 : -1)); }
      return salida({ habito: copia(h) });
    },
    '/api/habito/nuevo': c => {      // como datos.habito_nuevo
      const n = pedirTexto(c.nombre, 80, 'el hábito'), ar = pedirArea(c.area, 'personal'), tipo = c.tipo === undefined ? 'hacer' : c.tipo;
      if (!['hacer', 'evitar'].includes(tipo)) throw new ErrorHTTP(400, 'El tipo tiene que ser «hacer» o «evitar».');
      if (modelo.habitos.some(x => x.n.toLowerCase() === n.toLowerCase())) throw new ErrorHTTP(400, 'Ya hay un hábito con ese nombre.');
      const h = { id: Math.max(0, ...modelo.habitos.map(x => Number(x.id) || 0)) + 1, n, ar, racha: tipo === 'evitar' ? 1 : 0, hoy: false, mes: tipo === 'evitar' ? 1 : 0 };
      if (tipo === 'evitar') h.tipo = 'evitar';
      modelo.habitos.push(h);
      return salida({ habito: copia(h) });
    },
    '/api/habito/borrar': c => {
      const i = modelo.habitos.findIndex(x => String(x.id) === String(c.id));
      if (i < 0) throw new ErrorHTTP(400, 'Ese hábito no existe.');
      if (modelo.habitos[i].entreno) throw new ErrorHTTP(400, 'El entreno no se borra: cuenta en la puntuación.');
      const [h] = modelo.habitos.splice(i, 1);
      return salida({ habito: { id: h.id } });
    },
    '/api/area/objetivos': c => {    // como datos.area_objetivos
      const a = modelo.areas.find(x => x.id === c.area);
      if (!a) throw new ErrorHTTP(400, 'Área no válida.');
      if (!Array.isArray(c.objetivos) || c.objetivos.length > 5) throw new ErrorHTTP(400, 'Hasta 5 objetivos por área.');
      const objs = c.objetivos.map(o => {
        if (!o || typeof o.meta !== 'number' || !(o.meta > 0)) throw new ErrorHTTP(400, 'La meta tiene que ser un número mayor que 0.');
        return { texto: pedirTexto(o.texto, 120, 'el objetivo'), actual: typeof o.actual === 'number' && o.actual >= 0 ? o.actual : 0, meta: o.meta, unidad: String(o.unidad || '').trim().slice(0, 20) };
      });
      a.largo = String(c.largo || '').trim().slice(0, 200); a.objetivos = objs;
      return salida({ area: copia(a) });
    },
    '/api/area/objetivo': c => {
      const a = modelo.areas.find(x => x.id === c.area), o = a && (a.objetivos || [])[c.i];
      if (!o || typeof c.actual !== 'number' || c.actual < 0) throw new ErrorHTTP(400, 'Ese objetivo no existe.');
      o.actual = c.actual;
      return salida({ objetivo: copia(o) });
    },
    '/api/tarea/nueva': c => {
      const x = pedirTexto(c.texto, 200, 'la tarea'), ar = pedirArea(c.area, 'personal'), min = pedirMinutos(c.minutos, 25, 480), due = pedirFecha(c.due);
      if (c.voz !== undefined && typeof c.voz !== 'boolean') throw new ErrorHTTP(400, 'voz debe ser verdadero o falso');
      const hoy = modelo.hoy, lunes = new Date(hoy + 'T12:00:00'), dom = fecha(lunes.getTime() + (6 - ((lunes.getDay() + 6) % 7)) * 86400000);
      const col = !due ? 'a' : due < hoy ? 'v' : due === hoy ? 'h' : due <= dom ? 's' : 'a';
      if (c.prioridad !== undefined && ![1, 2, 3].includes(c.prioridad)) throw new ErrorHTTP(400, 'La prioridad tiene que ser 1, 2 o 3.');
      if (c.energia !== undefined && !['', 'baja', 'media', 'alta'].includes(c.energia)) throw new ErrorHTTP(400, 'La energía tiene que ser baja, media o alta.');
      const t = { id: `u-srv-${++contador}`, x, p: 'BISHOP', d: due ? etiquetaDia(due) : '—', col, ar, min, voz: !!c.voz, due, hecha: false, propia: true, pri: c.prioridad || 2, ...(c.energia ? { en: c.energia } : {}) };
      modelo.tareas.push(t);
      const clave = u => [ORDEN_COL[u.col], u.ro ? 1 : 0, u.due || '9999'];
      modelo.tareas = modelo.tareas.map((u, i) => [u, i]).sort(([a, i], [b, j]) => {
        const ka = clave(a), kb = clave(b);
        for (let k = 0; k < 3; k++) if (ka[k] !== kb[k]) return ka[k] < kb[k] ? -1 : 1;
        return i - j;
      }).map(([u]) => u);
      return salida({ tarea: copia(t) });
    },
    '/api/tarea/propia': c => {
      if (typeof c.id !== 'string' || !c.id) throw new ErrorHTTP(400, 'id debe ser un texto');
      const hecha = pedirLogico(c, 'hecha'), t = modelo.tareas.find(x => x.propia && x.id === c.id);
      if (!t) throw new ErrorHTTP(400, 'Esa tarea no existe.');
      t.hecha = hecha;
      return salida({ tarea: copia(t) });
    },
    '/api/tarea': c => {
      if (typeof c.archivo !== 'string' || !Number.isInteger(c.linea) || typeof c.texto !== 'string') throw new ErrorHTTP(400, 'línea o texto no válidos');
      const t = modelo.tareas.find(x => !x.ro && x.archivo === c.archivo && x.linea === c.linea);
      if (!t || t.texto !== c.texto) throw new ErrorHTTP(400, 'la nota ha cambiado; recarga el panel');
      const m = /^(\s*- \[)([ xX])(\].*)$/.exec(t.texto);
      if (!m) throw new ErrorHTTP(400, 'esa línea ya no es una casilla');
      t.hecha = m[2] === ' ';
      t.texto = m[1] + (t.hecha ? 'x' : ' ') + m[3];
      return salida({ estado: {} });
    },
    '/api/decidir': c => {
      if (typeof c.id !== 'string' || !c.id) throw new ErrorHTTP(400, 'id debe ser un texto');
      pedirLogico(c, 'ok');
      const i = modelo.decidir.findIndex(d => d.id === c.id);
      if (i < 0) throw new ErrorHTTP(404, 'Esa propuesta ya no está en la cola.');
      modelo.decidir.splice(i, 1);
      return salida({ estado: {}, resultado: srv.resultadoDecidir });
    },
    '/api/decidir/resumen': c => {
      if (typeof c.id !== 'string' || typeof c.texto !== 'string' || typeof c.revision !== 'string') throw new ErrorHTTP(400, 'borrador no válido');
      return { ok: true, resumen: typeof srv.textoIA === 'function' ? srv.textoIA(c) : srv.textoIA };
    },
    '/api/diario': c => {             // como diario.guardar
      if (!Array.isArray(c.respuestas) || c.respuestas.length > modelo.diario.preguntas.length || !c.respuestas.every(r => typeof r === 'string')) throw new ErrorHTTP(400, 'Las respuestas son una lista de textos, una por pregunta.');
      if (![1, 2, 3, 4, 5].includes(c.animo)) throw new ErrorHTTP(400, 'El ánimo es un entero del 1 al 5.');
      Object.assign(modelo.diario, { hecho: true, animo: c.animo });
      modelo.diario.semana[modelo.diario.semana.length - 1].animo = c.animo;
      return salida({ diario: { ...copia(modelo.diario), nota: 'Knowledge-vault/personal/diario/' + modelo.hoy + '.md' } });
    },
    '/api/empezar-de-cero': c => {    // como datos.empezar_de_cero: oculta las vencidas sin tocar nada
      if (c.deshacer !== undefined && typeof c.deshacer !== 'boolean') throw new ErrorHTTP(400, '«deshacer» tiene que ser verdadero o falso.');
      if (c.deshacer) { modelo.tareas.push(...(modelo._ocultas || [])); modelo._ocultas = []; modelo.empezar_de_cero = { fecha: '', ocultas: 0 }; }
      else { modelo._ocultas = modelo.tareas.filter(t => t.col === 'v' && !t.hecha); modelo.tareas = modelo.tareas.filter(t => !(t.col === 'v' && !t.hecha)); modelo.empezar_de_cero = { fecha: modelo.hoy, ocultas: modelo._ocultas.length }; }
      return salida({ corte: modelo.empezar_de_cero.fecha });
    },
    '/api/tarea/energia': c => {       // como datos.tarea_energia
      if (!['', 'baja', 'media', 'alta'].includes(c.energia)) throw new ErrorHTTP(400, 'La energía tiene que ser baja, media o alta.');
      const t = modelo.tareas.find(x => x.id === c.id && x.propia);
      if (!t) throw new ErrorHTTP(400, 'Esa tarea no existe.');
      if (c.energia) t.en = c.energia; else delete t.en;
      return salida({ tarea: { id: t.id, energia: c.energia } });
    },
    '/api/energia': c => {
      if (!['', 'baja', 'media', 'alta'].includes(c.nivel)) throw new ErrorHTTP(400, 'La energía tiene que ser baja, media o alta.');
      modelo.energia_hoy = c.nivel;
      return salida({ energia_hoy: c.nivel });
    },
    '/api/tarea/prioridad': c => {
      if (![1, 2, 3].includes(c.prioridad)) throw new ErrorHTTP(400, 'La prioridad tiene que ser 1 (crítica), 2 (importante) o 3 (si hay tiempo).');
      const t = modelo.tareas.find(x => x.id === c.id && x.propia);
      if (!t) throw new ErrorHTTP(400, 'Esa tarea no existe.');
      t.pri = c.prioridad;
      return salida({ tarea: { id: t.id, prioridad: t.pri } });
    },
    '/api/apunte': c => {
      const t = pedirTexto(c.texto, 500, 'la nota'), ar = pedirArea(c.area, 'personal'), ahora = srv.reloj();
      const n = { id: 'nsrv' + (++contador), t, ar, c: `${fecha(ahora)}T${hora(ahora)}` };
      modelo.notas.push(n);      // como bishop: se guardan por orden de alta y el modelo las ordena por fecha descendente (estable: a la misma hora sale antes la más antigua)
      ordenarNotas();
      return salida({ apunte: copia(n) });
    },
    '/api/apunte/borrar': c => {
      if (typeof c.id !== 'string' || !c.id) throw new ErrorHTTP(400, 'Falta el identificador del apunte.');
      const i = modelo.notas.findIndex(n => n.id === c.id);
      if (i >= 0) modelo.notas.splice(i, 1);
      return salida({ borrado: i >= 0 });
    },
    '/api/trimestral': c => {        // como trimestral.cerrar
      if (!modelo.trimestral.toca) throw new ErrorHTTP(400, 'Ahora no toca revisión trimestral.');
      if (c.nota !== undefined && typeof c.nota !== 'string') throw new ErrorHTTP(400, 'La nota tiene que ser texto.');
      Object.assign(modelo.trimestral, { hecha: modelo.hoy, nota: (c.nota || '').trim(), ultima: { trimestre: modelo.trimestral.trimestre, fecha: modelo.hoy } });
      return salida({ trimestral: copia(modelo.trimestral) });
    },
    '/api/recurso/nuevo': c => {
      if (!/^https?:\/\//.test(c.url || '')) throw new ErrorHTTP(400, 'Eso no parece un enlace (http o https).');
      const x = { id: 'Kb/raw/enlaces/nuevo.md', url: c.url, titulo: c.url.replace(/^https?:\/\//, ''), nota: c.nota || '', estado: 'por-ver',
        fecha: '2026-11-04', visto: '', categoria: '', resumen: '', dias: 0, viejo: false };
      modelo.recursos.lista.unshift(x);
      modelo.recursos.cuenta['por-ver']++;
      return salida({ recurso: { id: x.id, nuevo: true, titulo: x.titulo } });
    },
    '/api/recurso/estado': c => {
      const x = modelo.recursos.lista.find(y => y.id === c.id);
      if (!x) throw new ErrorHTTP(400, 'Ese enlace no existe.');
      modelo.recursos.cuenta[x.estado]--; modelo.recursos.cuenta[c.estado]++;
      Object.assign(x, { estado: c.estado, visto: '2026-11-04', viejo: false });
      modelo.recursos.viejos = modelo.recursos.lista.filter(y => y.viejo).length;
      return salida({ estado_recurso: c.estado });
    },
    '/api/recursos/proponer': () => {
      for (const x of modelo.recursos.lista) if (!x.resumen) Object.assign(x, { categoria: 'IA', resumen: 'Agentes con memoria' });
      modelo.recursos.sin_propuesta = 0;
      return salida({ propuestos: 1 });
    },
    '/api/desglosar': c => {
      const x = { id: 'd-1', area: c.area, meta: 'Estar en forma', fecha: '2026-11-04', proveedor: c.local === false ? 'Claude' : 'Ollama',
        raiz: 'Correr una media maratón', ramas: ['Base aeróbica'],
        tareas: [{ texto: 'Elegir la carrera', minutos: 15, energia: 'baja', fecha: '2026-11-04' },
          { texto: 'Hacer el plan', minutos: 45, energia: 'alta', fecha: '2026-11-06' },
          { texto: 'Comprar zapatillas', minutos: 60, energia: 'media', fecha: '2026-11-09' }] };
      modelo.desgloses = [x];
      return salida({ desglose: x });
    },
    '/api/desglose/aprobar': c => {
      if (!modelo.desgloses.some(x => x.id === c.id)) throw new ErrorHTTP(400, 'Ese desglose ya no existe.');
      modelo.desgloses = modelo.desgloses.filter(x => x.id !== c.id);
      return salida({ tareas: c.tareas.map((t, i) => ({ id: 'u-d' + i, x: t.texto })), nota: 'Kb/personal/planes/plan.md' });
    },
    '/api/desglose/descartar': c => {
      modelo.desgloses = modelo.desgloses.filter(x => x.id !== c.id);
      return salida();
    },
    '/api/persona/nueva': c => {
      if (typeof c.nombre !== 'string' || !c.nombre.trim()) throw new ErrorHTTP(400, 'Escribe el nombre.');
      const x = { id: 'p-' + (modelo.personas.lista.length + 2), nombre: c.nombre.trim(), relacion: c.relacion || 'personal', cada: 30, ultimo: '',
        cumple: '', notas: '', proyecto: '', historial: [], dias: null, toca: false, cumple_en: null };
      modelo.personas.lista.push(x);
      return salida({ persona: x });
    },
    '/api/persona/editar': c => {
      const x = modelo.personas.lista.find(y => y.id === c.id);
      if (!x) throw new ErrorHTTP(400, 'Esa persona no existe.');
      for (const k of ['nombre', 'relacion', 'cada', 'cumple', 'notas', 'proyecto']) if (k in c) x[k] = c[k];
      return salida({ persona: x });
    },
    '/api/persona/borrar': c => {
      modelo.personas.lista = modelo.personas.lista.filter(x => x.id !== c.id);
      return salida();
    },
    '/api/persona/contacto': c => {
      const x = modelo.personas.lista.find(y => y.id === c.id);
      if (!x) throw new ErrorHTTP(400, 'Esa persona no existe.');
      Object.assign(x, { ultimo: '2026-11-04', dias: 0, toca: false });
      x.historial.unshift({ fecha: '2026-11-04', nota: c.nota || '' });
      modelo.personas.toca = modelo.personas.lista.filter(y => y.toca).length;
      return salida({ persona: x });
    },
    '/api/vencimiento/nuevo': c => {
      if (typeof c.nombre !== 'string' || !c.nombre.trim()) throw new ErrorHTTP(400, 'Escribe el vencimiento.');
      if (!/^\d{4}-\d{2}-\d{2}$/.test(c.fecha || '')) throw new ErrorHTTP(400, 'Falta la fecha del vencimiento.');
      const x = { id: 'v-' + (modelo.vencimientos.lista.length + 2), nombre: c.nombre.trim(), categoria: c.categoria || 'otro', fecha: c.fecha,
        repeticion: c.repeticion || 'ninguna', aviso: c.aviso ?? 30, importe: c.importe ?? null, area: c.area || 'personal', tarea: '',
        falta: 30, vencido: false, avisar: false };
      modelo.vencimientos.lista.push(x);
      return salida({ vencimiento: x });
    },
    '/api/vencimiento/borrar': c => {
      modelo.vencimientos.lista = modelo.vencimientos.lista.filter(x => x.id !== c.id);
      return salida();
    },
    '/api/vencimiento/renovar': c => {
      const x = modelo.vencimientos.lista.find(y => y.id === c.id);
      if (!x) throw new ErrorHTTP(400, 'Ese vencimiento no existe.');
      if (x.repeticion === 'ninguna') { modelo.vencimientos.lista = modelo.vencimientos.lista.filter(y => y !== x); return salida({ vencimiento: null }); }
      x.fecha = (Number(x.fecha.slice(0, 4)) + 1) + x.fecha.slice(4);
      Object.assign(x, { falta: 381, avisar: false });
      return salida({ vencimiento: x });
    },
    '/api/vencimiento/tarea': c => {
      const x = modelo.vencimientos.lista.find(y => y.id === c.id);
      if (!x || x.tarea) throw new ErrorHTTP(400, 'Ya tiene su tarea.');
      x.tarea = 'u-v';
      return salida({ tarea: { id: 'u-v', x: 'Renovar: ' + x.nombre, due: x.fecha } });
    },
    '/api/bloque/nuevo': c => {      // como datos.bloque_nuevo
      if (typeof c.ini !== 'string' || !/^([01]\d|2[0-3]):[0-5]\d$/.test(c.ini)) throw new ErrorHTTP(400, 'La hora tiene que ser hh:mm.');
      const fecha = pedirFecha(c.fecha), min = pedirMinutos(c.minutos, 30, 240), texto = pedirTexto(c.texto, 200, 'qué vas a hacer'), ar = pedirArea(c.area, 'personal');
      const m = Number(c.ini.slice(0, 2)) * 60 + Number(c.ini.slice(3)) + min, fin = `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
      if (m > 1440) throw new ErrorHTTP(400, 'El bloque no puede pasar de medianoche.');
      if (modelo.bloques.lista.some(b => b.fecha === fecha && b.ini < fin && c.ini < b.fin)) throw new ErrorHTTP(400, 'Ya hay un bloque en esa franja.');
      const b = { id: `b-${modelo.bloques.lista.length + 1}x`, fecha, ini: c.ini, fin, texto, ar, ...(c.tarea ? { tarea: c.tarea } : {}) };
      modelo.bloques.lista.push(b);
      return salida({ bloque: copia(b) });
    },
    '/api/bloque/borrar': c => {
      const i = modelo.bloques.lista.findIndex(b => b.id === c.id);
      if (i < 0) throw new ErrorHTTP(400, 'Ese bloque no existe.');
      modelo.bloques.lista.splice(i, 1);
      return salida({ bloque: { id: c.id } });
    },
    '/api/semana/equilibrio': c => {    // como datos.equilibrio_guardar
      const p = c.puntos, areas = modelo.equilibrio.areas;
      if (!p || typeof p !== 'object' || Array.isArray(p) || Object.entries(p).some(([k, v]) => !areas.includes(k) || !Number.isInteger(v) || v < 1 || v > 10))
        throw new ErrorHTTP(400, 'Cada área se puntúa con un entero del 1 al 10.');
      modelo.equilibrio.actual = { ...p };
      return salida({ equilibrio: copia(modelo.equilibrio) });
    },
    '/api/semana/foco': c => {
      if (!Array.isArray(c.items) || c.items.length > 3 || !c.items.every(x => typeof x === 'string')) throw new ErrorHTTP(400, 'El foco de la semana son hasta 3 frases.');
      modelo.foco_semana = { semana: modelo.foco_semana.semana, items: c.items.map(x => x.trim()).filter(Boolean), anterior: [] };
      return salida({ foco_semana: copia(modelo.foco_semana) });
    },
    '/api/capsula': c => {      // como bishop/capsula.py: la carta no vuelve en el modelo hasta que se abre
      if (typeof c.carta !== 'string' || !c.carta.trim()) throw new ErrorHTTP(400, 'Escribe la carta.');
      if (c.carta.trim().length > 20000) throw new ErrorHTTP(400, 'Máximo 20000 caracteres.');
      if (c.reescribir !== undefined && typeof c.reescribir !== 'boolean') throw new ErrorHTTP(400, 'reescribir debe ser verdadero o falso');
      const hoy = modelo.hoy, abrir = c.abrir === undefined || c.abrir === '' ? `${Number(hoy.slice(5, 7)) === 12 ? Number(hoy.slice(0, 4)) + 1 : hoy.slice(0, 4)}-12-31` : c.abrir;
      if (typeof abrir !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(abrir)) throw new ErrorHTTP(400, 'La fecha tiene que ser aaaa-mm-dd.');
      if (abrir <= hoy) throw new ErrorHTTP(400, 'La fecha de apertura tiene que ser posterior a hoy.');
      const actual = modelo.capsula;
      if (actual && actual.estado === 'sellada' && c.reescribir !== true) throw new ErrorHTTP(400, 'Ya tienes una cápsula sellada.');
      srv.carta = c.carta.trim();
      const nota = `Knowledge-vault/personal/capsula-${abrir.slice(0, 4)}.md`;
      modelo.capsula = { estado: 'sellada', abrir, escrita: hoy, faltan: Math.round((new Date(abrir + 'T12:00:00') - new Date(hoy + 'T12:00:00')) / 86400000), nota, puede: true };
      return salida({ capsula: { abrir, nota } });
    },
    '/api/boveda/preparar': c => {
      const b = srv.bovedas.find(x => x.id === c.id);
      if (!b) throw new ErrorHTTP(400, 'Esa bóveda no está en la configuración.');
      Object.assign(b, { contexto: true, listo: true, enlaces: { 'CLAUDE.md': 'enlace', 'AGENTS.md': 'enlace', 'GEMINI.md': 'enlace' } });
      return { ok: true, boveda: { ...copia(b), creado: true, respetados: [] }, bovedas: copia(srv.bovedas) };
    },
    '/api/proyecto/nuevo': c => {     // como ligeros.nuevo (sin bóveda)
      const n = pedirTexto(c.nombre, 60, 'el nombre del proyecto'), ar = pedirArea(c.area, 'personal');
      const p = { id: `p-${modelo.proyectos.length + 1}x`, ar, n, a: 'sin bóveda', f: 'Por empezar', w: 0, repo: '—', b: '', c: 'Creado', hace: 'hoy', dias: 0, sig: '', hitos: [], tareas: [], adr: [], ligero: true };
      modelo.proyectos.push(p);
      return salida({ proyecto: copia(p) });
    },
    '/api/proyecto/editar': c => {
      const p = modelo.proyectos.find(x => x.id === c.id && x.ligero);
      if (!p) throw new ErrorHTTP(400, 'Ese proyecto no existe.');
      if (c.avance !== undefined && (!Number.isInteger(c.avance) || c.avance < 0 || c.avance > 100)) throw new ErrorHTTP(400, 'El avance es un entero de 0 a 100.');
      Object.assign(p, { f: c.fase ?? p.f, w: c.avance ?? p.w, repo: c.repo || '—', sig: c.sig ?? p.sig, tareas: c.tareas ?? p.tareas, c: c.nota || p.c, hace: 'hoy', dias: 0 });
      return salida({ proyecto: copia(p) });
    },
    '/api/proyecto/borrar': c => {
      const i = modelo.proyectos.findIndex(x => x.id === c.id && x.ligero);
      if (i < 0) throw new ErrorHTTP(400, 'Ese proyecto no existe.');
      modelo.proyectos.splice(i, 1);
      return salida({ proyecto: { id: c.id } });
    },
    '/api/poner-al-dia': () => {
      const filas = modelo.proyectos.filter(p => !p.ligero).map((p, i) => ({ id: p.b || p.id, contexto: 'listo', estado: i === 0 ? 'propuesta' : 'al_dia' }));
      if (filas.length) modelo.decidir.unshift({ id: filas[0].id + '/revisar/2026-11-04-poner-al-dia.md', tipo: 'STATUS', t: 'Poner al día: ' + filas[0].id,
        p: 'al aprobar, se aplica a 00_STATUS_CLIENTE.md', o: filas[0].id + ' · hoy', accion: 'status' });
      return salida({ al_dia: { bovedas: filas, propuestas: filas.length ? 1 : 0, chats: 2 } });
    },
    '/api/proyecto/a-boveda': c => {
      const p = modelo.proyectos.find(x => x.id === c.id && x.ligero);
      if (!p) throw new ErrorHTTP(400, 'Ese proyecto no existe.');
      const id = p.n.split(/\s+/).join('-') + '-vault';
      Object.assign(p, { id, b: id, a: 'proyecto', ligero: false });
      srv.bovedas.push({ id, principal: false, contexto: true, listo: true, enlaces: {} });
      return salida({ boveda: { id, aviso: '' } });
    },
    '/api/boveda/crear': c => {
      if (typeof c.nombre !== 'string' || c.nombre.trim().length < 2) throw new ErrorHTTP(400, 'El nombre debe tener de 2 a 60 letras.');
      const id = c.nombre.trim().split(/\s+/).join('-') + '-vault';
      const b = { id, principal: false, contexto: true, listo: true, enlaces: {} };
      srv.bovedas.push(b);
      return salida({ boveda: { ...copia(b), aviso: '' }, bovedas: copia(srv.bovedas) });
    },
    '/api/chats/recoger': () => {
      const n = srv.chatsPendientes;
      srv.chatsPendientes = 0;
      const recogidas = Array.from({ length: n }, (_, i) => ({ sesion: 's' + i, titulo: 'Chat ' + i, fecha: modelo.hoy, boveda: 'Hodie-vault', nota: `Hodie-vault/chats/${modelo.hoy}-chat-${i}.md`, destilado: true }));
      return salida({ chats: { activo: true, fuente: '~/.claude/projects', existe: true, pendientes: 0, ultimas: recogidas, recogidas, quedan: 0 } });
    },
    '/api/mappy/proponer': c => {      // como bishop/mappy.py: propone las que no tienen (o solo `id`)
      const objetivo = c.id !== undefined ? srv.mappy.filter(x => x.id === c.id) : srv.mappy.filter(x => !x.propuesta);
      if (c.id !== undefined && !objetivo.length) throw new ErrorHTTP(400, 'Esa nota ya no está en la bandeja.');
      objetivo.forEach(x => { x.propuesta = { accion: 'tarea', area: 'personal', titulo: x.t, fecha: '', proyecto: '', confianza: 40, motivo: 'tiene algo por hacer', origen: 'reglas' }; });
      return { ...bandeja(), propuestas: objetivo.length };
    },
    '/api/mappy/resolver': c => {
      if (typeof c.id !== 'string' || !c.id) throw new ErrorHTTP(400, 'Falta el identificador de la nota.');
      if (!['tarea', 'apunte', 'obsidian', 'archivar'].includes(c.accion)) throw new ErrorHTTP(400, 'accion debe ser una de: tarea, apunte, obsidian, archivar');
      const it = srv.mappy.find(x => x.id === c.id);
      if (!it) throw new ErrorHTTP(400, 'Esa nota ya no está en la bandeja.');
      const t = (c.titulo && c.titulo.trim()) || (it.propuesta && it.propuesta.titulo) || it.t, ar = pedirArea(c.area, 'personal');
      let resultado = 'archivada';
      if (c.accion === 'tarea') {
        const due = pedirFecha(c.fecha);
        modelo.tareas.push({ id: `u-srv-${++contador}`, x: t, p: 'Mappy', d: due ? etiquetaDia(due) : '—', col: 'a', ar, min: 25, voz: false, due, hecha: false, propia: true });
        resultado = 'tarea: ' + t;
      } else if (c.accion === 'apunte') {
        const ahora = srv.reloj();
        modelo.notas.push({ id: 'nsrv' + (++contador), t, ar, c: `${fecha(ahora)}T${hora(ahora)}` });
        ordenarNotas();
        resultado = 'apunte: ' + t;
      } else if (c.accion === 'obsidian') resultado = 'a conocimiento: Knowledge-vault/raw/inbox/nota.md';
      srv.mappy = srv.mappy.filter(x => x.id !== c.id);
      return salida({ resultado, mappy: bandeja() });
    },
    '/api/ollama': c => {
      if (!Array.isArray(c.messages) || !c.messages.length) throw new ErrorHTTP(400, 'messages debe ser una lista');
      return { text: typeof srv.textoIA === 'function' ? srv.textoIA(c) : srv.textoIA };
    },
    '/api/ia': c => {           // enrutador de bishop: srv.respuestaIA (objeto o función) decide quién responde
      if (typeof c.prompt !== 'string' || !c.prompt.trim()) throw new ErrorHTTP(400, 'falta el texto de la pregunta');
      const r = typeof srv.respuestaIA === 'function' ? srv.respuestaIA(c) : srv.respuestaIA;
      if (r instanceof ErrorHTTP) throw r;
      return { text: srv.textoIA, proveedor: 'claude', nombre: 'Claude', motivo: '', saltados: [], ...(r || {}) };
    },
    '/api/claude': c => {
      if (typeof c.prompt !== 'string' || !c.prompt.trim()) throw new ErrorHTTP(400, 'prompt debe ser un texto');
      return { text: typeof srv.textoIA === 'function' ? srv.textoIA(c) : srv.textoIA };
    },
    '/api/music': () => ({ pista: srv.pista })
  };

  const respuesta = (status, cuerpo) => ({
    ok: status >= 200 && status < 300,
    status,
    json: () => (typeof cuerpo === 'string' ? Promise.reject(new SyntaxError('Unexpected token < in JSON')) : Promise.resolve(copia(cuerpo))),
    text: () => Promise.resolve(typeof cuerpo === 'string' ? cuerpo : JSON.stringify(cuerpo))
  });
  const abortado = () => Object.assign(new Error('The operation was aborted.'), { name: 'AbortError' });
  const buscar = (mapa, metodo, ruta) => { const k = [metodo + ' ' + ruta, ruta].find(x => mapa.has(x)); return k === undefined ? null : k; };

  function atender(metodo, ruta, cuerpo, init, query) {
    const kf = buscar(fallos, metodo, ruta);
    if (kf !== null) {
      const reg = fallos.get(kf), f = reg.fallo;
      if (--reg.veces <= 0) fallos.delete(kf);
      if (f.red) return Promise.reject(new TypeError('fetch failed'));
      if (f.colgar) return new Promise((_, rechazar) => {
        const s = init && init.signal;
        if (!s) return;
        if (s.aborted) rechazar(abortado()); else s.addEventListener('abort', () => rechazar(abortado()));
      });
      return Promise.resolve(respuesta(f.status || 500, f.texto !== undefined ? f.texto : { error: f.error }));
    }
    let r;
    try {
      const manejador = (metodo === 'GET' ? GETS : POSTS)[ruta];
      if (!manejador) throw new ErrorHTTP(404, `no encuentro ${ruta}`);
      if (metodo === 'POST' && (cuerpo === null || typeof cuerpo !== 'object' || Array.isArray(cuerpo))) throw new ErrorHTTP(400, 'el cuerpo debe ser un objeto JSON');
      r = respuesta(200, metodo === 'GET' ? manejador(query || new URLSearchParams()) : manejador(cuerpo || {}));
    } catch (e) {
      if (!(e instanceof ErrorHTTP)) throw e;
      r = respuesta(e.status, { error: e.message });
    }
    const kr = buscar(retenidas, metodo, ruta);      // el servidor ya ha actuado: solo se retrasa la respuesta
    return kr === null ? Promise.resolve(r) : new Promise(resolver => retenidas.get(kr).push(() => resolver(r)));
  }

  srv.fetch = (url, init = {}) => {
    const ruta = String(url).replace(/^https?:\/\/[^/]+/, '').split('?')[0], metodo = String(init.method || 'GET').toUpperCase();
    const consulta = String(url).split('?')[1] || '';
    const query = new URLSearchParams(consulta);
    let cuerpo;
    if (init.body !== undefined) { try { cuerpo = JSON.parse(init.body); } catch (e) { cuerpo = null; } }
    srv.llamadas.push({ metodo, ruta, cuerpo, url: String(url), init });
    return atender(metodo, ruta, cuerpo, init, query);
  };
  srv.de = (ruta, metodo) => srv.llamadas.filter(l => l.ruta === ruta && (!metodo || l.metodo === metodo));
  srv.limpiar = () => { srv.llamadas.length = 0; };
  // fallo: {status, error} | {status, texto} (no es JSON) | {red: true} (fetch rechaza) | {colgar: true} (no responde hasta que se aborta); null lo quita
  srv.fallar = (ruta, fallo, veces = Infinity) => { if (fallo) fallos.set(ruta, { fallo, veces }); else fallos.delete(ruta); };
  srv.retener = ruta => {      // las respuestas de `ruta` no llegan hasta llamar a la función devuelta
    const pend = [];
    retenidas.set(ruta, pend);
    return () => { retenidas.delete(ruta); pend.splice(0).forEach(f => f()); };
  };
  srv.cambiar = fn => { fn(modelo); };      // cambia datos del servidor «desde fuera» (otro dispositivo, el bot de Telegram…)
  srv.iniciarDesdeTelegram = ({ t = 'Sesión libre', ar = 'trabajo', min = 25 } = {}) => {
    const iniMs = Math.floor(srv.reloj() / 1000) * 1000;
    activa = { t, ar, min, iniMs, finMs: iniMs + min * 60000, origen: 'telegram' };
  };
  srv.actual = () => copia(componer());
  srv.activa = () => (activa ? copia(activa) : null);
  return srv;
}

module.exports = { ErrorHTTP, crearServidor, modeloDemo, copia };
