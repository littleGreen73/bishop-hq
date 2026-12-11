'use strict';
/* Escrituras contra el servidor: tareas, hábitos, Decidir, «Nueva tarea» y Correo. Cada una con éxito, `{error}` 400 y red caída. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, etiqueta, casilla, casillaHabito, marcar, sinErrores, escrituras, modeloCon, modeloDemo } = require('./servidor_ayuda.js');

const cuerpos = (a, ruta) => a.servidor.de(ruta, 'POST').map(l => l.cuerpo);
const hecha = (a, id) => a.eval(`S.hecho.has(${JSON.stringify(id)})`);
const enServidor = (a, id) => a.servidor.actual().tareas.find(t => t.id === id);
const ERROR_RED = 'Sin conexión con el servidor: el cambio no se guardó';
const ID_BOVEDA = 'Knowledge-vault/personal/tareas.md:2';
const DEC_REVISAR = 'Hodie-vault/revisar/criterio-de-aceptacion.md';
const DEC_WIKI = 'Hodie-vault/_para_conocimiento/patron-de-reintentos.md';
const botonDecidir = (a, id, ok) => a.$$('[data-dec]').find(x => x.dataset.dec === id && x.dataset.ok === ok);
const habito = (a, i) => a.eval(`[HAB[${i}].hoy, HAB[${i}].racha, HAB[${i}].mes]`);

/* ---------- Tareas propias: /api/tarea/propia ---------- */
test('tarea propia: va a /api/tarea/propia, se ve al instante y se confirma con el modelo del servidor', async () => {
  const a = await abrir();
  a.ir('tareas');
  const antes = a.eval('puntuacion().total');
  marcar(a, casilla(a, 'u-demo-01'), true);
  assert.equal(hecha(a, 'u-demo-01'), true, 'actualización optimista');
  assert.equal(casilla(a, 'u-demo-01').checked, true);
  assert.deepEqual(escrituras(a), [], 'la petición sale cuando se resuelve la cola, no de forma síncrona');
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/tarea/propia'), [{ id: 'u-demo-01', hecha: true }]);
  assert.equal(enServidor(a, 'u-demo-01').hecha, true);
  assert.equal(hecha(a, 'u-demo-01'), true);
  assert.deepEqual(a.eval('puntuacion()'), a.servidor.actual().puntuacion, 'la puntuación que se enseña es la del servidor');
  assert.ok(a.eval('puntuacion().total') >= antes);
  assert.equal(toast(a), '', 'un éxito no necesita aviso');
  assert.deepEqual(sinErrores(a), []);
});

test('tarea propia ya hecha: desmarcarla manda hecha:false', async () => {
  const a = await abrir();
  a.ir('tareas');
  assert.equal(casilla(a, 'u-demo-06').checked, true);
  marcar(a, casilla(a, 'u-demo-06'), false);
  assert.equal(hecha(a, 'u-demo-06'), false);
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/tarea/propia'), [{ id: 'u-demo-06', hecha: false }]);
  assert.equal(enServidor(a, 'u-demo-06').hecha, false);
  assert.deepEqual(a.eval('[...S.hecho]'), []);
  assert.deepEqual(a.eval('puntuacion()'), a.servidor.actual().puntuacion);
});

test('tarea propia rechazada ({error} 400): se revierte y se enseña el error del servidor', async () => {
  const a = await abrir();
  a.ir('tareas');
  a.servidor.fallar('POST /api/tarea/propia', { status: 400, error: 'Esa tarea no existe.' }, 1);
  marcar(a, casilla(a, 'u-demo-01'), true);
  assert.equal(hecha(a, 'u-demo-01'), true, 'al instante parece hecha');
  await a.asentar();
  assert.equal(hecha(a, 'u-demo-01'), false, 'revertida');
  assert.equal(casilla(a, 'u-demo-01').checked, false);
  assert.equal(toast(a), 'Esa tarea no existe.');
  assert.equal(enServidor(a, 'u-demo-01').hecha, false, 'el servidor no cambió');
  assert.equal(a.leer('CONECTADO'), true, 'un 400 no es una caída del servidor');
  assert.equal(etiqueta(a), 'Datos de demostración');
  assert.deepEqual(a.eval('puntuacion()'), a.servidor.actual().puntuacion);
});

test('tarea propia con la red caída: se revierte, avisa y marca «Sin conexión» hasta que vuelve', async () => {
  const a = await abrir();
  a.ir('tareas');
  a.servidor.fallar('POST /api/tarea/propia', { red: true }, 1);
  marcar(a, casilla(a, 'u-demo-01'), true);
  await a.asentar();
  assert.equal(hecha(a, 'u-demo-01'), false);
  assert.equal(casilla(a, 'u-demo-01').checked, false);
  assert.equal(toast(a), ERROR_RED);
  assert.equal(a.leer('CONECTADO'), false);
  assert.equal(etiqueta(a), 'Sin conexión');
  assert.equal(a.eval('D.tareas.length'), 23, 'los datos siguen a la vista');
  a.avanzar(20000);
  await a.asentar();
  assert.equal(a.leer('CONECTADO'), true);
  assert.equal(etiqueta(a), 'Datos de demostración');
  marcar(a, casilla(a, 'u-demo-01'), true);
  await a.asentar();
  assert.equal(enServidor(a, 'u-demo-01').hecha, true, 'al volver la red, el cambio se guarda');
});

test('la respuesta lenta del servidor (timeout) se trata como fallo y revierte', async () => {
  const a = await abrir();
  a.ir('tareas');
  a.servidor.fallar('POST /api/tarea/propia', { colgar: true }, 1);
  marcar(a, casilla(a, 'u-demo-01'), true);
  await a.asentar();
  assert.equal(hecha(a, 'u-demo-01'), true, 'sigue esperando');
  await a.asentar(15000);
  assert.equal(toast(a), 'El servidor tardó demasiado en responder');
  assert.equal(hecha(a, 'u-demo-01'), false);
});

/* ---------- Tareas de bóveda: /api/tarea ---------- */
test('tarea de bóveda: /api/tarea con archivo, línea y el texto actual; el segundo cambio usa el texto ya actualizado', async () => {
  const a = await abrir();
  const base = modeloDemo().tareas.find(t => t.id === ID_BOVEDA);
  a.ir('tareas');
  marcar(a, casilla(a, ID_BOVEDA), true);
  assert.equal(hecha(a, ID_BOVEDA), true);
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/tarea'), [{ archivo: base.archivo, linea: 2, texto: base.texto }]);
  assert.deepEqual(cuerpos(a, '/api/tarea/propia'), [], 'una tarea de bóveda no usa la ruta de las propias');
  assert.equal(hecha(a, ID_BOVEDA), true);
  const t2 = a.eval(`D.tareas.find(t => t.id === ${JSON.stringify(ID_BOVEDA)}).texto`);
  assert.match(t2, /^- \[x\] /, 'el panel guarda el texto nuevo de la línea');
  marcar(a, casilla(a, ID_BOVEDA), false);
  await a.asentar();
  const cs = cuerpos(a, '/api/tarea');
  assert.equal(cs.length, 2);
  assert.equal(cs[1].texto, t2, 'usa el texto que devolvió el servidor, no el de la primera carga');
  assert.equal(hecha(a, ID_BOVEDA), false);
  assert.equal(enServidor(a, ID_BOVEDA).hecha, false);
  assert.deepEqual(sinErrores(a), []);
});

test('marcar y desmarcar enseguida: las dos peticiones salen en orden y el resultado final es el último gesto', async () => {
  const a = await abrir();
  a.ir('tareas');
  marcar(a, casilla(a, ID_BOVEDA), true);
  marcar(a, casilla(a, ID_BOVEDA), false);
  await a.asentar();
  const cs = cuerpos(a, '/api/tarea');
  assert.equal(cs.length, 2);
  assert.match(cs[0].texto, /^- \[ \] /);
  assert.match(cs[1].texto, /^- \[x\] /, 'la segunda se calcula al salir, con lo que devolvió la primera');
  assert.equal(hecha(a, ID_BOVEDA), false);
  assert.equal(enServidor(a, ID_BOVEDA).hecha, false);
  assert.equal(toast(a), '');
});

test('tarea de bóveda cuya línea cambió fuera del panel: error del servidor, reversión y, tras el refresco, ya funciona', async () => {
  const a = await abrir();
  a.ir('tareas');
  a.servidor.cambiar(m => { m.tareas.find(t => t.id === ID_BOVEDA).texto = '- [ ] Pagar el seguro del coche (editado a mano)'; });
  marcar(a, casilla(a, ID_BOVEDA), true);
  await a.asentar();
  assert.equal(toast(a), 'la nota ha cambiado; recarga el panel');
  assert.equal(hecha(a, ID_BOVEDA), false);
  assert.equal(casilla(a, ID_BOVEDA).checked, false);
  a.avanzar(20000);
  await a.asentar();
  marcar(a, casilla(a, ID_BOVEDA), true);
  await a.asentar();
  assert.equal(enServidor(a, ID_BOVEDA).hecha, true);
  assert.equal(cuerpos(a, '/api/tarea').at(-1).texto, '- [ ] Pagar el seguro del coche (editado a mano)');
});

test('tarea de bóveda con la red caída: se revierte y avisa', async () => {
  const a = await abrir();
  a.ir('tareas');
  a.servidor.fallar('POST /api/tarea', { red: true }, 1);
  marcar(a, casilla(a, ID_BOVEDA), true);
  await a.asentar();
  assert.equal(hecha(a, ID_BOVEDA), false);
  assert.equal(toast(a), ERROR_RED);
  assert.equal(enServidor(a, ID_BOVEDA).hecha, false);
});

test('tareas de solo lectura (factoría): toast y ninguna petición', async () => {
  const a = await abrir();
  a.ir('tareas');
  const id = 'Hodie-vault/00_STATUS_CLIENTE.md#Tú';
  const c = casilla(a, id);
  assert.ok(c, 'se ve en la lista');
  assert.equal(c.getAttribute('aria-readonly'), 'true');
  marcar(a, c, true);
  assert.equal(toast(a), 'Es de solo lectura: la mueve la factoría, no se marca desde aquí');
  assert.equal(casilla(a, id).checked, false, 'la casilla vuelve a su sitio');
  await a.asentar();
  assert.deepEqual(escrituras(a), []);
  assert.equal(hecha(a, id), false);
});

/* ---------- Ids de tarea como texto ---------- */
test('ids como texto: u-a y u-a~2 se distinguen y el servidor recibe el id exacto', async () => {
  const modelo = modeloCon(m => {
    const base = m.tareas.find(t => t.id === 'u-demo-01');
    m.tareas.push({ ...structuredClone(base), id: 'u-a', x: 'Gemela A' }, { ...structuredClone(base), id: 'u-a~2', x: 'Gemela B' });
  });
  const a = await abrir({ modelo });
  a.ir('tareas');
  assert.ok(casilla(a, 'u-a') && casilla(a, 'u-a~2'));
  marcar(a, casilla(a, 'u-a~2'), true);
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/tarea/propia'), [{ id: 'u-a~2', hecha: true }]);
  assert.equal(hecha(a, 'u-a~2'), true);
  assert.equal(hecha(a, 'u-a'), false);
  assert.equal(casilla(a, 'u-a').checked, false);
  assert.equal(casilla(a, 'u-a~2').checked, true);
  assert.deepEqual(a.servidor.actual().tareas.filter(t => t.hecha).map(t => t.id).sort(), ['u-a~2', 'u-demo-06']);
});

test('ids como texto: un id numérico del servidor se guarda y se devuelve como texto', async () => {
  const modelo = modeloCon(m => {
    const base = m.tareas.find(t => t.id === 'u-demo-01');
    m.tareas.push({ ...structuredClone(base), id: 7777, x: 'Id numérico' });
  });
  const a = await abrir({ modelo });
  assert.equal(a.eval('D.tareas.find(t => t.x === "Id numérico").id'), '7777');
  a.ir('tareas');
  assert.equal(casilla(a, '7777').dataset.task, '7777');
  marcar(a, casilla(a, '7777'), true);
  await a.asentar();
  const [c] = cuerpos(a, '/api/tarea/propia');
  assert.equal(c.id, '7777');
  assert.equal(typeof c.id, 'string');
});

test('ids con ~2 de solo lectura: cada uno es su casilla y ninguna escribe', async () => {
  const a = await abrir();
  a.ir('tareas');
  for (const id of ['Hodie-vault/00_STATUS_CLIENTE.md#Tú', 'Hodie-vault/00_STATUS_CLIENTE.md#Tú~2', 'Criba-vault/00_STATUS_CLIENTE.md#Tú~2']) {
    assert.ok(casilla(a, id), id);
    marcar(a, casilla(a, id), true);
    assert.match(toast(a), /solo lectura/);
  }
  await a.asentar();
  assert.deepEqual(escrituras(a), []);
});

/* ---------- Hábitos: /api/habito ---------- */
test('hábito: /api/habito con el id como texto y hecho booleano; racha y mes los reajusta el servidor', async () => {
  const a = await abrir();
  a.ir('areas');
  assert.deepEqual(habito(a, 0), [false, 2, 16]);
  const antes = a.eval('puntuacion().total');
  marcar(a, casillaHabito(a, 1), true);
  assert.deepEqual(habito(a, 0), [true, 3, 17], 'al instante');
  await a.asentar();
  const [c] = cuerpos(a, '/api/habito');
  assert.deepEqual(c, { id: '1', hecho: true });
  assert.equal(typeof c.id, 'string');
  assert.equal(typeof c.hecho, 'boolean');
  assert.deepEqual(habito(a, 0), [true, 3, 17]);
  assert.equal(casillaHabito(a, 1).checked, true);
  assert.deepEqual(a.eval('puntuacion()'), a.servidor.actual().puntuacion);
  assert.ok(a.eval('puntuacion().total') > antes, 'el entreno suma a la puntuación del servidor');
  assert.equal(toast(a), '');
});

test('hábito ya hecho: desmarcarlo manda hecho:false y baja racha y mes', async () => {
  const a = await abrir();
  a.ir('areas');
  assert.deepEqual(habito(a, 3), [true, 4, 4]);
  marcar(a, casillaHabito(a, 4), false);
  assert.deepEqual(habito(a, 3), [false, 3, 3]);
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/habito'), [{ id: '4', hecho: false }]);
  assert.deepEqual(habito(a, 3), [false, 3, 3]);
});

test('hábito rechazado o con la red caída: vuelve a su estado y se avisa', async () => {
  const a = await abrir();
  a.ir('areas');
  a.servidor.fallar('POST /api/habito', { status: 400, error: 'Ese hábito no existe.' }, 1);
  marcar(a, casillaHabito(a, 4), false);
  await a.asentar();
  assert.deepEqual(habito(a, 3), [true, 4, 4]);
  assert.equal(casillaHabito(a, 4).checked, true);
  assert.equal(toast(a), 'Ese hábito no existe.');

  a.servidor.fallar('POST /api/habito', { red: true }, 1);
  marcar(a, casillaHabito(a, 1), true);
  await a.asentar();
  assert.deepEqual(habito(a, 0), [false, 2, 16]);
  assert.equal(casillaHabito(a, 1).checked, false);
  assert.equal(toast(a), ERROR_RED);
  assert.deepEqual(a.servidor.actual().habitos.map(h => h.hoy), [false, false, false, true, false, false], 'el servidor no cambió');
});

test('hábito que ya está en ese estado: no hace ninguna petición', async () => {
  const a = await abrir();
  a.eval('marcarHabito("4", true)');
  await a.asentar();
  assert.deepEqual(escrituras(a), []);
});

/* ---------- Decidir: /api/decidir ---------- */
test('Decidir aprobar: /api/decidir con ok booleano; sale de la cola y la insignia baja', async () => {
  const a = await abrir();
  a.ir('decidir');
  a.click(botonDecidir(a, DEC_REVISAR, '1'));
  assert.equal(a.eval('D.decidir.length'), 5, 'al instante');
  assert.equal(a.$$('.dec').length, 5);
  await a.asentar();
  const [c] = cuerpos(a, '/api/decidir');
  assert.deepEqual(c, { id: DEC_REVISAR, ok: true });
  assert.equal(typeof c.ok, 'boolean');
  assert.equal(toast(a), 'Aprobado: Criterio de aceptación del informe semanal');
  assert.equal(a.servidor.actual().decidir.length, 5);
  assert.equal(a.eval('D.decidir.length'), 5);
  assert.equal(Number(a.$('#dock a[data-grupo="trabajo"] .dock-badge').textContent), a.eval("badge('decidir')+badge('proyectos')"));
});

test('Decidir rechazar: ok:false y, si el servidor devuelve un resultado, se muestra', async () => {
  const a = await abrir();
  a.servidor.resultadoDecidir = 'archivada';
  a.ir('decidir');
  a.click(botonDecidir(a, DEC_WIKI, '0'));
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/decidir'), [{ id: DEC_WIKI, ok: false }]);
  assert.equal(toast(a), 'Rechazado: Patrón de reintentos con espera creciente · archivada');
  assert.equal(a.servidor.actual().decidir.some(d => d.id === DEC_WIKI), false);
});

test('Decidir con el servidor diciendo que la propuesta ya no está: vuelve a la cola, avisa y el refresco la retira', async () => {
  const a = await abrir();
  a.ir('decidir');
  a.servidor.cambiar(m => { m.decidir = m.decidir.filter(d => d.id !== DEC_REVISAR); });
  a.click(botonDecidir(a, DEC_REVISAR, '1'));
  await a.asentar();
  assert.equal(toast(a), 'Esa propuesta ya no está en la cola.');
  assert.equal(a.eval('D.decidir.some(d => d.id === ' + JSON.stringify(DEC_REVISAR) + ')'), true, 'la reversión la devuelve');
  a.avanzar(20000);
  await a.asentar();
  assert.equal(a.eval('D.decidir.some(d => d.id === ' + JSON.stringify(DEC_REVISAR) + ')'), false, 'el refresco trae la cola real');
  assert.equal(a.eval('D.decidir.length'), 5);
});

test('Decidir con la red caída: la propuesta vuelve y se avisa', async () => {
  const a = await abrir();
  a.ir('decidir');
  a.servidor.fallar('POST /api/decidir', { red: true }, 1);
  a.click(botonDecidir(a, DEC_WIKI, '1'));
  assert.equal(a.eval('D.decidir.length'), 5);
  await a.asentar();
  assert.equal(a.eval('D.decidir.length'), 6);
  assert.equal(a.$$('.dec').length, 6);
  assert.equal(toast(a), ERROR_RED);
  assert.equal(a.servidor.actual().decidir.length, 6);
});

test('dos decisiones seguidas salen una tras otra y no se pierde ninguna', async () => {
  const a = await abrir();
  a.ir('decidir');
  a.click(botonDecidir(a, DEC_REVISAR, '1'));
  a.click(botonDecidir(a, DEC_WIKI, '0'));
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/decidir'), [{ id: DEC_REVISAR, ok: true }, { id: DEC_WIKI, ok: false }]);
  assert.equal(a.eval('D.decidir.length'), 4);
  assert.equal(a.servidor.actual().decidir.length, 4);
});

test('Decidir con servidor: no ofrece el traspaso de ejemplo y respeta los tipos que hay', async () => {
  const a = await abrir();
  a.ir('decidir');
  assert.equal(a.$$('[data-dec]').length, 12);
  assert.ok(a.$$('.dec').every(x => /#F0A36B|#A46AE5/i.test(x.getAttribute('style'))), 'Revisar y Wiki tienen su color');
});

test('Decidir abre documento, invalida el resumen al editar y aplica el borrador solo al aprobar', async () => {
  const a = await abrir();
  a.ir('decidir');
  a.click(`[data-dec-abrir="${DEC_REVISAR}"]`);
  await a.asentar();
  assert.match(a.$(`[data-decision-card="${DEC_REVISAR}"]`).textContent, /Criterio de aceptación del informe semanal/);
  assert.ok(a.servidor.de('/api/decidir/item', 'GET').length);
  a.click(`[data-dec-editar="${DEC_REVISAR}"]`);
  const borrador = '# Criterio revisado\n\nDecisión: incluir las métricas acordadas.\n';
  a.escribir('[data-dec-editor]', borrador);
  assert.equal(botonDecidir(a, DEC_REVISAR, '1').hasAttribute('disabled'), true, 'la edición invalida el resumen');
  a.click(`[data-dec-resumir="${DEC_REVISAR}"]`);
  await a.asentar();
  assert.equal(botonDecidir(a, DEC_REVISAR, '1').hasAttribute('disabled'), false);
  assert.match(a.$(`[data-decision-card="${DEC_REVISAR}"]`).textContent, /Resumen actualizado tras edición/);
  a.click(botonDecidir(a, DEC_REVISAR, '1'));
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/decidir').at(-1), {
    id: DEC_REVISAR, ok: true, texto: borrador, revision: 'a'.repeat(64)
  });
  assert.equal(a.eval(`DECISION_EDICIONES.has(${JSON.stringify(DEC_REVISAR)})`), false);
});

test('Decidir conserva el borrador y mantiene bloqueada la decisión si Ollama falla', async () => {
  const a = await abrir();
  a.ir('decidir');
  a.click(`[data-dec-abrir="${DEC_REVISAR}"]`);
  await a.asentar();
  a.click(`[data-dec-editar="${DEC_REVISAR}"]`);
  a.escribir('[data-dec-editor]', '# Borrador\n');
  a.servidor.fallar('POST /api/decidir/resumen', { status: 503, error: 'Ollama apagado' }, 1);
  a.click(`[data-dec-resumir="${DEC_REVISAR}"]`);
  await a.asentar();
  assert.equal(botonDecidir(a, DEC_REVISAR, '1').hasAttribute('disabled'), true);
  assert.equal(a.$('[data-dec-editor]').value, '# Borrador\n');
  assert.match(a.$(`[data-decision-card="${DEC_REVISAR}"]`).textContent, /Ollama apagado/);
  assert.deepEqual(cuerpos(a, '/api/decidir'), []);
});

test('Decidir no acepta un resumen que llega para una versión anterior del borrador', async () => {
  const a = await abrir();
  a.ir('decidir');
  a.click(`[data-dec-abrir="${DEC_REVISAR}"]`);
  await a.asentar();
  a.click(`[data-dec-editar="${DEC_REVISAR}"]`);
  a.escribir('[data-dec-editor]', '# Borrador inicial\n');
  const liberar = a.servidor.retener('POST /api/decidir/resumen');
  a.click(`[data-dec-resumir="${DEC_REVISAR}"]`);
  a.escribir('[data-dec-editor]', '# Borrador modificado mientras esperaba\n');
  liberar();
  await a.asentar();
  assert.equal(botonDecidir(a, DEC_REVISAR, '1').hasAttribute('disabled'), true);
  assert.match(a.$(`[data-decision-card="${DEC_REVISAR}"]`).textContent, /cambió mientras se actualizaba/);
  assert.doesNotMatch(a.$(`[data-decision-card="${DEC_REVISAR}"]`).textContent, /Resumen actualizado tras edición/);
});

/* ---------- Nueva tarea: /api/tarea/nueva ---------- */
function rellenar(a, { texto = 'Llamar al dentista', area, due, min } = {}) {
  a.escribir('#tn', texto);
  if (area !== undefined) a.cambiar('#tar', area);
  if (due !== undefined) a.escribir('#tdue', due);
  if (min !== undefined) a.escribir('#tmin', min);
}

test('crear tarea: texto, área, fecha y minutos van a /api/tarea/nueva; aparece al volver el modelo y se limpian los campos', async () => {
  const a = await abrir();
  a.ir('tareas');
  rellenar(a, { area: 'salud', due: '2026-11-06', min: '20' });
  a.enviar('#ntform');
  assert.equal(a.eval('D.tareas.some(t => t.x === "Llamar al dentista")'), false, 'no es optimista: no se inventa el id');
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/tarea/nueva'), [{ texto: 'Llamar al dentista', area: 'salud', due: '2026-11-06', minutos: 20 }]);
  assert.equal(toast(a), 'Tarea creada: Llamar al dentista');
  const t = a.eval('D.tareas.find(t => t.x === "Llamar al dentista")');
  assert.ok(t, 'viene en el modelo');
  assert.equal(typeof t.id, 'string');
  assert.equal(t.propia, true);
  assert.equal(a.$('#tn').value, '');
  assert.equal(a.$('#tdue').value, '');
  assert.equal(a.$('#tmin').value, '');
  assert.ok(casilla(a, t.id), 'y se puede marcar');
  marcar(a, casilla(a, t.id), true);
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/tarea/propia').at(-1), { id: t.id, hecha: true });
});

test('crear tarea con lo mínimo: solo texto y área; sin fecha ni minutos no se mandan', async () => {
  const a = await abrir();
  a.ir('tareas');
  rellenar(a, { texto: '  Comprar sellos  ' });
  a.enviar('#ntform');
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/tarea/nueva'), [{ texto: 'Comprar sellos', area: 'trabajo' }]);
});

test('crear tarea: los minutos se acotan a 480 y se redondean', async () => {
  const a = await abrir();
  a.ir('tareas');
  rellenar(a, { min: '999' });
  a.enviar('#ntform');
  await a.asentar();
  rellenar(a, { texto: 'Otra', min: '12.6' });
  a.enviar('#ntform');
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/tarea/nueva').map(c => c.minutos), [480, 13]);
});

test('crear tarea: vacía no hace petición y devuelve el foco al campo; más de 200 caracteres avisa sin enviar', async () => {
  const a = await abrir();
  a.ir('tareas');
  a.escribir('#tn', '   ');
  a.enviar('#ntform');
  assert.equal(a.doc.activeElement, a.$('#tn'));
  const largo = 'x'.repeat(201);
  a.escribir('#tn', largo);
  a.enviar('#ntform');
  assert.equal(toast(a), 'El texto es demasiado largo: el máximo son 200 caracteres y llevas 201.');
  assert.equal(a.$('#tn').value, largo, 'no se pierde lo escrito');
  await a.asentar();
  assert.deepEqual(escrituras(a), []);
});

test('crear tarea rechazada o sin red: se avisa y el texto sigue en el campo', async () => {
  const a = await abrir();
  a.ir('tareas');
  a.servidor.fallar('POST /api/tarea/nueva', { status: 400, error: 'Máximo 200 caracteres.' }, 1);
  rellenar(a, { texto: 'Tarea que falla' });
  a.enviar('#ntform');
  await a.asentar();
  assert.equal(toast(a), 'Máximo 200 caracteres.');
  assert.equal(a.$('#tn').value, 'Tarea que falla');
  assert.equal(a.eval('D.tareas.some(t => t.x === "Tarea que falla")'), false);

  a.servidor.fallar('POST /api/tarea/nueva', { red: true }, 1);
  a.enviar('#ntform');
  await a.asentar();
  assert.equal(toast(a), ERROR_RED);
  assert.equal(a.$('#tn').value, 'Tarea que falla');
  assert.deepEqual(a.servidor.actual().tareas.filter(t => t.x === 'Tarea que falla'), []);

  a.enviar('#ntform');
  await a.asentar();
  assert.equal(toast(a), 'Tarea creada: Tarea que falla', 'a la tercera, sin fallos, sale');
  assert.equal(a.$('#tn').value, '');
});

test('la tecla N y el botón «Nueva tarea» llevan al formulario sin escribir nada', async () => {
  const a = await abrir();
  a.ir('inicio');
  a.eval('nuevaTarea()');
  assert.equal(a.leer('ACTUAL'), 'tareas');
  assert.equal(a.doc.activeElement, a.$('#tn'));
  assert.deepEqual(escrituras(a), []);
});

/* ---------- Correo ---------- */
test('Correo: «Crear tarea» convierte el correo en tarea con /api/tarea/nueva', async () => {
  const a = await abrir();
  a.ir('correo');
  a.click('[data-mail="1"]');
  assert.ok(a.$('[data-mailact="tarea"]'));
  assert.equal(a.$('[data-mailact="enviar"]'), null, 'sin respuestas sugeridas no hay botón de enviar');
  assert.equal(a.$('[data-mailact="leido"]'), null);
  a.click('[data-mailact="tarea"]');
  await a.asentar();
  assert.deepEqual(cuerpos(a, '/api/tarea/nueva'), [{ texto: 'Columnas del CSV de envíos', area: 'trabajo' }]);
  assert.equal(toast(a), 'Tarea creada: Columnas del CSV de envíos');
  assert.equal(a.eval('S.mail'), null);
  assert.equal(a.eval('D.tareas.some(t => t.x === "Columnas del CSV de envíos")'), true);
});

test('Correo: con la red caída la tarea no se crea y se avisa', async () => {
  const a = await abrir();
  a.ir('correo');
  a.click('[data-mail="2"]');
  a.servidor.fallar('POST /api/tarea/nueva', { red: true }, 1);
  a.click('[data-mailact="tarea"]');
  await a.asentar();
  assert.equal(toast(a), ERROR_RED);
  assert.equal(a.eval('D.tareas.length'), 23);
});

test('Correo: «Volver a triar» solo aparece si el servidor dice que hay triado', async () => {
  const a = await abrir();
  a.ir('correo');
  assert.equal(a.$('[data-act="retriar"]'), null);
  const b = await abrir({ modelo: modeloCon(m => { m.correo.triado = true; }) });
  b.ir('correo');
  assert.ok(b.$('[data-act="retriar"]'));
  b.click('[data-act="retriar"]');
  assert.equal(toast(b), 'Esto todavía no se puede hacer desde el panel');
  await b.asentar();
  assert.deepEqual(escrituras(b), []);
});

test('Correo sin Gmail: lo dice con el motivo del servidor y no ofrece nada que no funcione', async () => {
  const a = await abrir({ modelo: modeloCon(m => { m.correo = { ok: false, no_leidos: 0, motivo: 'Falta autorizar el acceso a Gmail.', triado: false, items: [] }; }) });
  a.ir('correo');
  assert.match(a.$('#app').textContent, /Falta autorizar el acceso a Gmail\./);
  assert.match(a.$('#app').textContent, /Gmail sin conectar/);
  assert.equal(a.$$('[data-mail]').length, 0);
  assert.equal(a.$('[data-act="retriar"]'), null);
  a.ir('inicio');
  assert.match(a.$('#app').textContent, /sin conectar/);
  assert.equal(a.eval("badge('correo')"), 0);
  assert.equal(Number(a.$('#dock a[data-grupo="informacion"] .dock-badge').textContent), a.eval("badge('conocimiento')"));
});

test('las escrituras con servidor solo guardan acento y última vista por grupo en localStorage', async () => {
  const a = await abrir();
  a.ir('tareas');
  marcar(a, casilla(a, 'u-demo-01'), true);
  a.ir('areas');
  marcar(a, casillaHabito(a, 1), true);
  a.ir('decidir');
  a.click(botonDecidir(a, DEC_REVISAR, '1'));
  await a.asentar();
  assert.deepEqual(a.almacen.claves().filter(k => !['bishop-ac', 'bishop-vistas-grupo'].includes(k)), []);
  assert.equal(escrituras(a).length, 3);
});
