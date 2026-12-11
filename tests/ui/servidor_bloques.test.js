'use strict';
/* Vista Día con bloques: una tarea en una franja crea un bloque; el bloque en curso sale en el dock y en Foco. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

const alDia = async op => {
  const a = await abrir(op);
  a.ir('calendario');
  a.click('[data-calmodo="Día"]');
  return a;
};

test('la vista Día enseña las franjas, el bloque guardado y las tareas', async () => {
  const a = await alDia();
  assert.equal(a.$$('[data-franja]').length, 32);
  assert.match(a.$('[data-bloque="b-1"]').textContent, /09:00–10:00.*Revisar el PR de la factoría/);
  assert.ok(a.$$('[data-diatarea]').length > 0);
  assert.match(a.$('h1').textContent, /4 de noviembre/);
  assert.deepEqual(sinErrores(a), []);
});

test('pulsar una tarea y luego una franja crea el bloque; × lo quita', async () => {
  const a = await alDia();
  a.click('[data-franja="12:00"]');
  assert.match(toast(a), /Elige primero una tarea/);
  const t = a.$('[data-diatarea]'), id = t.dataset.diatarea;
  a.click(`[data-diatarea="${id}"]`);
  a.cambiar('#bmin', '45');
  a.click('[data-franja="12:00"]');
  await a.asentar();
  const c = a.servidor.de('/api/bloque/nuevo', 'POST')[0].cuerpo;
  assert.deepEqual([c.fecha, c.ini, c.minutos, c.tarea], ['2026-11-04', '12:00', 45, id]);
  assert.match(toast(a), /Bloque de 45 min a las 12:00/);
  assert.equal(a.$$('[data-bloque]').length, 2);
  a.click('[data-bloquedel="b-1"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/bloque/borrar', 'POST')[0].cuerpo, { id: 'b-1' });
  assert.equal(a.$('[data-bloque="b-1"]'), null);
});

test('con un bloque en curso el dock lo enseña y Foco ofrece empezar con él', async () => {
  const a = await abrir({ ahora: new Date(2026, 10, 4, 9, 30, 0) });
  assert.match(a.$('[data-dock-bloque]').textContent, /Revisar el.*30′/);
  a.ir('foco');
  a.click('[data-act="bloque-foco"]');
  await a.asentar();
  const c = a.servidor.de('/api/foco', 'POST')[0].cuerpo;
  assert.deepEqual([c.accion, c.minutos, c.texto], ['iniciar', 30, 'Revisar el PR de la factoría']);
});
