'use strict';
/* Contexto de IA por bóveda (Proyectos y Prompt) y recolector de chats (Conocimiento). */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, abrirSinServidor, toast, texto, sinErrores } = require('./servidor_ayuda.js');

test('la ficha del proyecto dice si falta el contexto y lo prepara', async () => {
  const a = await abrir();
  a.ir('proyectos');
  await a.asentar();
  assert.equal(a.servidor.de('/api/bovedas', 'GET').length, 1);
  a.click('[data-proy="Hodie-vault"]');
  assert.match(texto(a), /Contexto IA: sin CONTEXTO\.md/);
  a.click('[data-boveda-preparar="Hodie-vault"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/boveda/preparar', 'POST')[0].cuerpo, { id: 'Hodie-vault' });
  assert.match(toast(a), /Contexto de IA listo en Hodie: edita CONTEXTO\.md/);
  assert.match(texto(a), /Contexto IA: listo/);
  assert.deepEqual(sinErrores(a), []);
});

test('Prompt manda la bóveda elegida y no la manda por defecto', async () => {
  const a = await abrir();
  a.ir('prompt');
  await a.asentar();
  a.escribir('#p', 'hola');
  a.enviar('#form');
  await a.asentar();
  assert.equal(a.servidor.de('/api/ia', 'POST')[0].cuerpo.boveda, undefined);
  a.click('[data-boveda="Hodie-vault"]');
  assert.match(toast(a), /aún no tiene su contexto/);
  a.escribir('#p', 'qué toca hoy');
  a.enviar('#form');
  await a.asentar();
  assert.equal(a.servidor.de('/api/ia', 'POST')[1].cuerpo.boveda, 'Hodie-vault');
});

test('crear una bóveda nueva desde Proyectos', async () => {
  const a = await abrir();
  a.ir('proyectos');
  await a.asentar();
  a.click('[data-act="crear-boveda"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/boveda/crear').length, 0);
  assert.match(toast(a), /Escribe el nombre/);
  a.escribir('#nbv', 'App Entreno');
  a.click('[data-act="crear-boveda"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/boveda/crear', 'POST')[0].cuerpo, { nombre: 'App Entreno' });
  assert.match(toast(a), /App-Entreno-vault creada/);
});

test('sin servidor no hay selector de bóveda ni formulario de crear', async () => {
  const a = await abrirSinServidor();
  a.ir('prompt');
  assert.equal(a.$('[data-boveda]'), null);
  a.ir('proyectos');
  assert.equal(a.$('#nbv'), null);
  assert.deepEqual(a.llamadasFetch, []);
});

test('Conocimiento recoge los chats de Claude Code', async () => {
  const a = await abrir();
  a.ir('conocimiento');
  await a.asentar();
  assert.match(a.$('[data-act="recoger-chats"]').textContent, /Recoger chats \(2\)/);
  a.click('[data-act="recoger-chats"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/chats/recoger', 'POST').length, 1);
  assert.match(toast(a), /2 chats en sus bóvedas.*Decidir/);
  assert.equal(a.$('[data-act="recoger-chats"]').attrs.disabled !== undefined, true);
  assert.deepEqual(sinErrores(a), []);
});
