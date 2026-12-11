'use strict';
/* Cápsula del tiempo contra el servidor: /api/capsula y modelo.capsula. Escribir y sellar, sellada sin carta, abierta con metas. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, abrirSinServidor, toast, texto, sinErrores, modeloCon } = require('./servidor_ayuda.js');

const tarjeta = a => a.$('section.capsula');
const chip = a => a.$('[data-capsula-chip]');

test('sin escribir: Inicio la recuerda y Semana deja escribirla y sellarla', async () => {
  const a = await abrir();
  assert.match(chip(a).textContent, /Cápsula.*escríbela para 2026/);
  a.ir('revision');
  assert.match(tarjeta(a).textContent, /Cápsula del tiempo/);
  assert.equal(a.$('#capabre').value, '2026-12-31');
  a.escribir('#cap', '  Hola, yo del futuro.  ');
  a.click('[data-act="capsula-sellar"]');
  await a.asentar();
  const [l] = a.servidor.de('/api/capsula', 'POST');
  assert.deepEqual(l.cuerpo, { carta: 'Hola, yo del futuro.', abrir: '2026-12-31' });
  assert.match(toast(a), /Cápsula sellada hasta el 31 de diciembre de 2026/);
  assert.match(tarjeta(a).textContent, /Sellada.*31 de diciembre de 2026.*faltan 57 días/);
  assert.equal(a.$('#cap'), null);
  assert.doesNotMatch(texto(a), /Hola, yo del futuro/);
  a.ir('inicio');
  assert.equal(chip(a), null);
  assert.deepEqual(sinErrores(a), []);
});

test('una carta vacía no sale hacia el servidor', async () => {
  const a = await abrir();
  a.ir('revision');
  a.click('[data-act="capsula-sellar"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/capsula', 'POST').length, 0);
  assert.match(toast(a), /Escribe la carta/);
});

test('sellada: reescribir avisa, manda reescribir y se puede cancelar', async () => {
  const a = await abrir({ modelo: modeloCon(m => { m.capsula = { estado: 'sellada', abrir: '2027-12-31', escrita: '2026-11-01', faltan: 422, nota: 'Knowledge-vault/personal/capsula-2027.md', puede: true }; }) });
  a.ir('revision');
  assert.match(tarjeta(a).textContent, /Knowledge-vault\/personal\/capsula-2027\.md/);
  a.click('[data-act="capsula-reescribir"]');
  assert.match(tarjeta(a).textContent, /Sustituye a la carta sellada/);
  a.click('[data-act="capsula-cancelar"]');
  assert.equal(a.$('#cap'), null);
  a.click('[data-act="capsula-reescribir"]');
  a.escribir('#cap', 'Otra');
  a.click('[data-act="capsula-sellar"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/capsula', 'POST')[0].cuerpo.reescribir, true);
});

test('abierta: Inicio avisa y Semana enseña la carta (escapada) con las metas de entonces y las de ahora', async () => {
  const a = await abrir({ modelo: modeloCon(m => { m.capsula = { estado: 'abierta', abrir: '2026-11-04', escrita: '2025-11-04', faltan: 0, nota: 'Knowledge-vault/personal/capsula-2026.md', puede: true,
    carta: '<img src=x onerror=alert(1)> Querido yo', entonces: [{ ar: 'trabajo', n: 'Trabajo', meta: 'Cambiar de equipo', prog: 10 }] }; }) });
  assert.match(chip(a).textContent, /ya se puede abrir/);
  a.ir('revision');
  const t = tarjeta(a).textContent;
  assert.match(a.$('[data-capsula-carta]').textContent, /<img src=x onerror=alert\(1\)> Querido yo/);
  assert.equal(tarjeta(a).querySelectorAll('img').length, 0);
  assert.match(t, /Trabajo · Cambiar de equipo \(10 %\)/);
  assert.match(t, /→ Entregar la fase 2 de Proyecto Faro \(60 %\)/);
  a.click('[data-act="capsula-nueva"]');
  assert.equal(a.$('#capabre').value, '2026-12-31');
  assert.deepEqual(sinErrores(a), []);
});

test('sin bóveda de conocimiento no ofrece escribirla', async () => {
  const a = await abrir({ modelo: modeloCon(m => { m.capsula.puede = false; }) });
  assert.equal(chip(a), null);
  a.ir('revision');
  assert.equal(a.$('#cap'), null);
  assert.match(tarjeta(a).textContent, /hace falta la bóveda de conocimiento/);
});

test('sin servidor se puede ver pero no se guarda', async () => {
  const a = await abrirSinServidor();
  a.ir('revision');
  a.escribir('#cap', 'Prueba');
  a.click('[data-act="capsula-sellar"]');
  await a.asentar();
  assert.match(toast(a), /Datos de ejemplo/);
});
