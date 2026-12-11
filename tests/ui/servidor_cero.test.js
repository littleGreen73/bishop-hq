'use strict';
/* Empezar de cero: oculta las vencidas con dos pulsaciones y se puede deshacer. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

test('dos pulsaciones ocultan las vencidas y «Deshacer» las devuelve', async () => {
  const a = await abrir();
  a.ir('tareas');
  const vencidas = () => a.eval("D.tareas.filter(t=>t.col==='v').length");
  assert.ok(vencidas() > 0);
  a.click('[data-act="cero"]');
  assert.equal(a.servidor.de('/api/empezar-de-cero', 'POST').length, 0);
  assert.match(a.$('[data-act="cero"]').textContent, /Pulsa otra vez/);
  a.click('[data-act="cero"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/empezar-de-cero', 'POST')[0].cuerpo, {});
  assert.equal(vencidas(), 0);
  assert.match(a.$('[data-cero]').textContent, /Empezaste de cero el 4 de noviembre de 2026: \d+ tareas? antiguas? ocultas?/);
  assert.match(toast(a), /empiezas de cero/);
  a.click('[data-act="cero-deshacer"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/empezar-de-cero', 'POST')[1].cuerpo, { deshacer: true });
  assert.ok(vencidas() > 0);
  assert.equal(a.$('[data-cero]'), null);
  assert.deepEqual(sinErrores(a), []);
});
