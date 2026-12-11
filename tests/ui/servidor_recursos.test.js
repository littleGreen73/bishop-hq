'use strict';
/* Enlaces en Conocimiento: Por ver / Visto / Útil, guardar uno, resumir con Ollama y el aviso de Semana. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

test('Semana avisa de los enlaces viejos y Conocimiento deja moverlos', async () => {
  const a = await abrir();
  a.ir('revision');
  assert.match(a.$('.recaviso').textContent, /1 enlace lleva más de 14 días sin abrir/);
  a.ir('conocimiento');
  const card = () => a.$('.recc');
  assert.match(card().textContent, /ejemplo.com · agentes/);
  a.click('[data-act="rec-proponer"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/recursos/proponer', 'POST').length, 1);
  assert.match(card().textContent, /Agentes con memoria/);
  a.click('[data-rest="util"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/recurso/estado', 'POST')[0].cuerpo, { id: 'Kb/raw/enlaces/2026-10-18-ejemplo.md', estado: 'util' });
  assert.match(toast(a), /Movido a «Útil»/);
  assert.match(card().textContent, /Nada por ver/);
  a.click('[data-recf="util"]');
  assert.match(card().textContent, /ejemplo.com · agentes/);
  a.ir('revision');
  assert.ok(!a.$('.recaviso'));
  assert.deepEqual(sinErrores(a), []);
});

test('guardar un enlace desde el panel', async () => {
  const a = await abrir();
  a.ir('conocimiento');
  a.escribir('#ru', 'no es un enlace');
  a.enviar('#rform');
  await a.asentar();
  assert.equal(a.servidor.de('/api/recurso/nuevo', 'POST').length, 0);
  a.escribir('#ru', 'https://ejemplo.com/nuevo');
  a.escribir('#rn', 'para el finde');
  a.enviar('#rform');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/recurso/nuevo', 'POST')[0].cuerpo, { url: 'https://ejemplo.com/nuevo', nota: 'para el finde' });
  assert.match(toast(a), /Guardado para ver luego/);
  assert.match(a.$('.recc').textContent, /ejemplo.com\/nuevo/);
});
