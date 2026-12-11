'use strict';
/* Mappy contra el servidor: GET /api/mappy al entrar, propuestas para las que no tienen y resolver con lo editado. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, abrirSinServidor, toast, texto, sinErrores } = require('./servidor_ayuda.js');

test('al entrar lee la bandeja y pide propuesta para las que no tienen', async () => {
  const a = await abrir();
  assert.equal(a.servidor.de('/api/mappy').length, 0, 'no se lee hasta entrar en Mappy');
  a.ir('mappy');
  await a.asentar();
  assert.equal(a.servidor.de('/api/mappy', 'GET').length, 1);
  const [p] = a.servidor.de('/api/mappy/proponer', 'POST');
  assert.deepEqual(p.cuerpo, {});
  assert.equal(a.$$('[data-mappy-sel]').length, 2);
  assert.doesNotMatch(texto(a), /sin propuesta/);
  assert.match(texto(a), /Carpeta · Bandeja/);
  assert.match(texto(a), /82 % de confianza/);
  assert.equal(a.$('[data-mappy-accion="tarea"]').classList.contains('pri'), true, 'la acción propuesta va destacada');
  assert.deepEqual(sinErrores(a), []);
});

test('resolver manda lo editado, saca la nota y la tarea llega al panel', async () => {
  const a = await abrir();
  a.ir('mappy');
  await a.asentar();
  assert.equal(a.$('#mpt').value, 'Llamar al fisio');
  assert.equal(a.$('#mpf').value, '2026-11-06');
  a.escribir('#mpt', 'Pedir cita al fisio');
  a.escribir('#mpf', '');
  a.click('[data-mappy-accion="tarea"]');
  await a.asentar();
  const [l] = a.servidor.de('/api/mappy/resolver', 'POST');
  assert.deepEqual(l.cuerpo, { id: 'f:llamar.txt', accion: 'tarea', titulo: 'Pedir cita al fisio', area: 'salud', fecha: '' });
  assert.match(toast(a), /tarea: Pedir cita al fisio/);
  assert.equal(a.$$('[data-mappy-sel]').length, 1);
  assert.ok(a.eval("D.tareas.some(t=>t.x==='Pedir cita al fisio')"));
  assert.deepEqual(sinErrores(a), []);
});

test('una tarea lleva la energía y los minutos elegidos', async () => {
  const a = await abrir();
  a.ir('mappy');
  await a.asentar();
  a.cambiar('#mpe', 'alta');
  a.escribir('#mpm', '600');
  a.click('[data-mappy-accion="tarea"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/mappy/resolver', 'POST').length, 0);
  assert.match(toast(a), /de 1 a 480/);
  a.escribir('#mpm', '45');
  a.click('[data-mappy-accion="tarea"]');
  await a.asentar();
  const [l] = a.servidor.de('/api/mappy/resolver', 'POST');
  assert.equal(l.cuerpo.energia, 'alta');
  assert.equal(l.cuerpo.minutos, 45);
});

test('elegir otra nota cambia el detalle; un error del servidor se ve', async () => {
  const a = await abrir();
  a.servidor.fallar('/api/mappy', { status: 500, error: 'Notas de Apple: sin permiso' }, 1);
  a.ir('mappy');
  await a.asentar();
  assert.match(texto(a), /Notas de Apple: sin permiso/);
  a.click('[data-mappy="recargar"]');
  await a.asentar();
  a.click('[data-mappy-sel="a:x-coredata://A/ICNote/p2"]');
  assert.match(a.$('.mpd h2').textContent, /Idea de charla/);
  assert.equal(a.$('#mpt').value, 'Idea de charla');
});

test('sin servidor enseña ejemplos y no envía nada', async () => {
  const a = await abrirSinServidor();
  a.ir('mappy');
  await a.asentar();
  assert.match(texto(a), /Datos de ejemplo/);
  a.click('[data-mappy-accion="apunte"]');
  await a.asentar();
  assert.deepEqual(a.llamadasFetch, []);
});
