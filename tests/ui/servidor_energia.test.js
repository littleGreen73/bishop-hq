'use strict';
/* Energía y duración (método NorthPlanner): etiqueta ⚡ en las tareas, energía de hoy y orden de «¿Qué hago ahora?». */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores, modeloCon } = require('./servidor_ayuda.js');

const conEnergia = () => modeloCon(m => {
  m.tareas = m.tareas.filter(t => !(t.col === 'h' || t.col === 'v') || t.ro);
  m.hechas_hoy = [];
  const base = { p: 'BISHOP', d: 'hoy', col: 'h', ar: 'personal', voz: false, due: m.hoy, hecha: false, propia: true, pri: 2 };
  m.tareas.push({ ...base, id: 'u-pesada', x: 'Diseñar la arquitectura', min: 90, en: 'alta' });
  m.tareas.push({ ...base, id: 'u-corta', x: 'Contestar a Ana', min: 3 });
  m.tareas.push({ ...base, id: 'u-media', x: 'Revisar el PR', min: 30, en: 'baja' });
});

test('la etiqueta de energía sale y en las propias se cambia con un clic', async () => {
  const a = await abrir({ modelo: conEnergia() });
  a.ir('tareas');
  assert.equal(a.$('[data-en="u-pesada"]').textContent, '⚡alta');
  a.click('[data-en="u-corta"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/tarea/energia', 'POST')[0].cuerpo, { id: 'u-corta', energia: 'baja' });
  assert.match(toast(a), /Pide energía baja/);
  assert.deepEqual(sinErrores(a), []);
});

test('lo de 3 min va antes y con energía baja lo pesado se queda al final', async () => {
  const a = await abrir({ modelo: conEnergia() });
  assert.equal(a.eval('siguiente().id'), 'u-corta');
  assert.match(a.eval('motivo(siguiente())'), /despéjala/);
  a.ir('tareas');
  a.click('[data-energia="baja"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/energia', 'POST')[0].cuerpo, { nivel: 'baja' });
  assert.deepEqual(a.eval('candidatas().map(t=>t.id)').slice(-1), ['u-pesada']);
  assert.equal(a.$('[data-energia="baja"]').getAttribute('aria-pressed'), 'true');
});

test('una tarea nueva lleva la energía elegida', async () => {
  const a = await abrir();
  a.ir('tareas');
  a.escribir('#tn', 'Ordenar el escritorio');
  a.$('#ten').value = 'baja';
  a.enviar('#ntform');
  await a.asentar();
  assert.equal(a.servidor.de('/api/tarea/nueva', 'POST')[0].cuerpo.energia, 'baja');
});
