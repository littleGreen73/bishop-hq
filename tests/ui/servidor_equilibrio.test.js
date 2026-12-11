'use strict';
/* Rueda de equilibrio en la revisión semanal: 1 a 10 por área, Finanzas solo de lectura. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

test('la rueda sale en Semana con la semana pasada y Finanzas sin selector', async () => {
  const a = await abrir();
  a.ir('revision');
  const c = a.$('.ruedac');
  assert.ok(c.querySelector('svg.rueda'));
  assert.equal(c.querySelectorAll('[data-equi]').length, 5);
  assert.equal(a.$('[data-equi="finanzas"]'), null);
  assert.match(c.textContent, /Finanzas.*solo lectura/);
  assert.match(c.textContent, /media 5\.5/);
  assert.deepEqual(sinErrores(a), []);
});

test('guardar manda solo las áreas puntuadas', async () => {
  const a = await abrir();
  a.ir('revision');
  a.cambiar('[data-equi="trabajo"]', '8');
  a.cambiar('[data-equi="salud"]', '4');
  a.click('[data-act="equi-guardar"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/semana/equilibrio', 'POST')[0].cuerpo, { puntos: { trabajo: 8, salud: 4 } });
  assert.match(toast(a), /Rueda de la semana guardada/);
  assert.equal(a.$('[data-equi="trabajo"]').value, '8');
});
