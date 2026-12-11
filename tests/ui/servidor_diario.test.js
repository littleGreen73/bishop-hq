'use strict';
/* Cierre del día: chip en Inicio a partir de la hora, tarjeta en Semana con las preguntas y el ánimo. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

test('antes de la hora no hay chip; después sí', async () => {
  const a = await abrir();
  assert.equal(a.$('[data-cierre-chip]'), null);
  const b = await abrir({ ahora: new Date(2026, 10, 4, 21, 45, 0) });
  assert.match(b.$('[data-cierre-chip]').textContent, /Cierre del día/);
});

test('guardar pide el ánimo, manda las respuestas y lo marca hecho', async () => {
  const a = await abrir({ ahora: new Date(2026, 10, 4, 21, 45, 0) });
  a.ir('revision');
  assert.equal(a.$$('.cierrec input.fld').length, 5);
  a.click('[data-act="cierre-guardar"]');
  assert.match(toast(a), /Elige tu ánimo/);
  a.escribir('#dq0', ' Cerré la demo ');
  a.click('[data-animo="4"]');
  a.click('[data-act="cierre-guardar"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/diario', 'POST')[0].cuerpo, { respuestas: ['Cerré la demo', '', '', '', ''], animo: 4 });
  assert.match(toast(a), /guardado en tu diario/);
  assert.match(a.$('.cierrec h2').textContent, /hecho · ánimo 4/);
  a.ir('inicio');
  assert.equal(a.$('[data-cierre-chip]'), null);
  assert.deepEqual(sinErrores(a), []);
});

test('hábitos y ánimo: con pocos días dice cuántos faltan; con datos, una fila por hábito', async () => {
  const { modeloCon } = require('./servidor_ayuda.js');
  const a = await abrir();
  a.ir('revision');
  assert.match(a.$('.cruce').textContent, /llevas 3 de 14 días/);
  const b = await abrir({ modelo: modeloCon(m => { m.diario.cruce = { dias: 20, minimo: 14, habitos: [{ id: 1, n: 'Entreno', evitar: false, con: 4.5, sin: 3, dias_con: 9 }] }; }) });
  b.ir('revision');
  assert.match(b.$('[data-cruce="1"]').textContent, /Entreno.*4\.5.*3/);
});
