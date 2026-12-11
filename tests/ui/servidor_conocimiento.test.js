'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { abrir, sinErrores } = require('./servidor_ayuda.js');
const { RUTA_INDEX } = require('./harness.js');

const clic = async (a, el) => { a.click(el); await a.asentar(); };
const rutas = a => a.servidor.llamadas.map(l => `${l.metodo} ${l.ruta}`);

test('Conocimiento: cada grupo es un bloque plegable, todo se ve entero y no se aplasta', async () => {
  const a = await abrir();
  a.ir('conocimiento');
  const grupos = a.$$('.kg');
  const n = a.eval('D.conocimiento.length');
  assert.equal(grupos.length, n, 'un bloque por grupo');
  assert.ok(n > 2);
  assert.deepEqual(a.$$('.kgh').map(x => x.getAttribute('aria-expanded')).slice(0, 3), ['true', 'false', 'false'], 'al entrar solo está desplegado el primero');
  assert.equal(a.$$('.kg .kit').length, a.eval('D.conocimiento[0].items.length'));
  assert.ok(a.$('.kgrid').classList.contains('gn'));
  assert.match(fs.readFileSync(RUTA_INDEX, 'utf8'), /\.kgrid\.gn\{[^}]*grid-auto-rows:auto/, 'las filas ya no se reparten el alto a partes iguales');
  assert.deepEqual(sinErrores(a), []);
});

test('Conocimiento: desplegar, plegar todo y los filtros muestran todas las entradas', async () => {
  const a = await abrir();
  a.ir('conocimiento');
  const total = a.eval('D.conocimiento.reduce((n, g) => n + g.items.length, 0)');
  await clic(a, a.$$('.kgh')[1]);
  assert.equal(a.$$('.kgh')[1].getAttribute('aria-expanded'), 'true');
  assert.equal(a.$$('.kgh')[0].getAttribute('aria-expanded'), 'true', 'abrir otro grupo no cierra el que estaba abierto');
  await clic(a, a.$('[data-kgrp="*abrir"]'));
  assert.equal(a.$$('.kg .kit').length, total, 'Desplegar todo enseña todas las entradas');
  await clic(a, a.$('[data-kgrp="*cerrar"]'));
  assert.equal(a.$$('.kg .kit').length, 0);
  await clic(a, a.$$('.pill').find(x => x.dataset.v === 'Por compilar'));
  assert.equal(a.$$('.kg .kit').length, a.eval('D.conocimiento[0].items.length'), 'con un filtro puesto todo sale desplegado');
});

test('Conocimiento: pulsar una entrada abre su texto en solo lectura y Escape lo cierra', async () => {
  const a = await abrir();
  a.ir('conocimiento');
  const item = a.$('.kit');
  const archivo = item.dataset.kleer;
  assert.ok(archivo);
  await clic(a, item);
  assert.ok(rutas(a).includes('GET /api/nota'));
  const l = a.$('.lector');
  assert.ok(l, 'se abre el lector');
  assert.equal(l.getAttribute('role'), 'dialog');
  assert.match(l.textContent, /solo lectura/);
  assert.match(l.querySelector('pre').textContent, new RegExp('Contenido de prueba de ' + archivo.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
  a.teclear(a.$('[data-lector-cerrar]'), 'Escape');
  await a.asentar();
  assert.equal(a.$('.lector'), null);
  await clic(a, a.$('.kit'));
  await clic(a, a.$('[data-lector-cerrar]'));
  assert.equal(a.$('.lector'), null, 'el botón Cerrar también lo cierra');
  assert.deepEqual(sinErrores(a), []);
});

test('Decidir: la pestaña Resueltas pide el historial y deja releer cada documento', async () => {
  const a = await abrir();
  a.servidor.resueltas = [
    { id: 'Proy-vault/_para_conocimiento/idea.md', t: 'Idea útil', aprobado: true, resultado: 'copiado a Kb-vault/raw/inbox/idea.md', cuando: '2026-12-03T10:15:00', tipo: 'Wiki', existe: true },
    { id: 'Proy-vault/revisar/pregunta.md', t: '¿Qué nombre?', aprobado: false, resultado: 'registrado', cuando: '2026-12-02T09:00:00', tipo: 'Revisar', existe: false }
  ];
  a.ir('decidir');
  assert.deepEqual(a.$$('.segd button').map(x => x.dataset.v), ['Por decidir', 'Resueltas']);
  await clic(a, a.$$('.segd button')[1]);
  assert.ok(rutas(a).includes('GET /api/decidir/resueltas'));
  const filas = a.$$('.dec');
  assert.equal(filas.length, 2);
  assert.match(filas[0].textContent, /Aprobada · Wiki.*Idea útil.*copiado a Kb-vault\/raw\/inbox\/idea\.md/s);
  assert.match(filas[1].textContent, /Rechazada · Revisar/);
  const leer = filas.map(f => f.querySelector('[data-dleer]'));
  assert.equal(leer[0].getAttribute('disabled'), null);
  assert.notEqual(leer[1].getAttribute('disabled'), null, 'si el fichero ya no está, no se puede leer');
  await clic(a, a.$$('.segd button')[0]);
  assert.equal(a.$('.segd [aria-pressed="true"]').dataset.v, 'Por decidir');
  assert.equal(a.$$('.dec').length, a.eval('D.decidir.length'), 'vuelve la cola de pendientes');
  assert.deepEqual(sinErrores(a), []);
});

test('Conocimiento: «Ver resueltas» salta a Decidir con la pestaña Resueltas', async () => {
  const a = await abrir();
  a.ir('conocimiento');
  await clic(a, a.$('[data-act="resueltas"]'));
  assert.equal(a.leer('ACTUAL'), 'decidir');
  assert.equal(a.$('.segd [aria-pressed="true"]').dataset.v, 'Resueltas');
  assert.ok(rutas(a).includes('GET /api/decidir/resueltas'));
});
