'use strict';
/* Revisión trimestral: aviso en Inicio, tarjeta en Semana con el progreso de los objetivos y cierre con nota. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores, modeloCon } = require('./servidor_ayuda.js');

const toca = () => modeloCon(m => {
  m.trimestral = { toca: true, trimestre: '2026-T4', hasta: '2027-01-14', hecha: '', nota: '', equilibrio: 6.5, ultima: null,
    objetivos: [{ ar: 'salud', texto: 'Entrenos en el año', actual: 90, meta: 180, unidad: 'días', pc: 50 }] };
});

test('si no toca no hay aviso ni tarjeta', async () => {
  const a = await abrir();
  assert.equal(a.$('[data-trim-chip]'), null);
  a.ir('revision');
  assert.equal(a.$('.trimc'), null);
});

test('si toca: Inicio avisa y Semana enseña el progreso y deja cerrarla', async () => {
  const a = await abrir({ modelo: toca() });
  assert.match(a.$('[data-trim-chip]').textContent, /Revisión trimestral.*2026 · trimestre 4/);
  a.ir('revision');
  const c = a.$('.trimc');
  assert.match(c.textContent, /Entrenos en el año50%/);
  assert.match(c.textContent, /Equilibrio medio del trimestre: 6\.5/);
  a.escribir('#trnota', ' Subir a 4 entrenos ');
  a.click('[data-act="trim-cerrar"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/trimestral', 'POST')[0].cuerpo, { nota: 'Subir a 4 entrenos' });
  assert.match(toast(a), /Revisión trimestral guardada/);
  assert.match(a.$('.trimc').textContent, /Hecha el 4 de noviembre de 2026/);
  a.ir('inicio');
  assert.equal(a.$('[data-trim-chip]'), null);
  assert.deepEqual(sinErrores(a), []);
});
