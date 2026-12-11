'use strict';
/* Foco de la semana: se fija en Semana y sale en Inicio y en Tareas. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

test('sin fijar: Inicio lo recuerda y Semana enseña el de la semana pasada', async () => {
  const a = await abrir();
  assert.match(a.$('[data-foco-chip]').textContent, /Foco de la semana.*sin fijar/);
  a.ir('revision');
  assert.match(a.$('.focosem').textContent, /La semana pasada: Cerrar la integración del ERP/);
  a.ir('tareas');
  assert.equal(a.$('[data-foco-linea]'), null);
});

test('guardarlo lo manda y se ve en Inicio y en Tareas', async () => {
  const a = await abrir();
  a.ir('revision');
  a.escribir('#fs0', '  Cerrar la Fase 2 ');
  a.escribir('#fs2', 'Entrenar 4 días');
  a.click('[data-act="foco-semana-guardar"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/semana/foco', 'POST')[0].cuerpo, { items: ['Cerrar la Fase 2', 'Entrenar 4 días'] });
  assert.match(toast(a), /Foco de la semana guardado/);
  a.ir('inicio');
  assert.match(a.$('[data-foco-chip]').textContent, /Cerrar la Fase 2.*\+1/);
  a.ir('tareas');
  assert.match(a.$('[data-foco-linea]').textContent, /Cerrar la Fase 2.*Entrenar 4 días/);
  assert.deepEqual(sinErrores(a), []);
});
