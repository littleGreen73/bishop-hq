'use strict';
/* Prompt contra el servidor: todo pasa por el enrutador (/api/ia), se ve quién respondió y por qué, y los botones de proveedor. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, sinErrores, modeloCon } = require('./servidor_ayuda.js');
const { ErrorHTTP } = require('./servidor_falso.js');

const MOTORES = [['Ollama', 'qwen2.5:7b', '1 modelo', 'var(--ok)'], ['Claude', 'agotado hasta 15:40', 'claude -p en local · 100 % de 5 h', 'var(--warn)'],
  ['ChatGPT', 'listo', 'codex exec · 2 hoy', 'var(--ok)'], ['Antigravity', 'sin conectar', 'agy -p · 0 hoy', 'var(--mu)'],
  ['Gmail', 'no', '', 'var(--mu)'], ['Calendario', 'no', '', 'var(--mu)'], ['Bóvedas', '1', 'Knowledge-vault', 'var(--ok)']];
const conMotores = () => modeloCon(m => { m.motores = MOTORES; });

async function preguntar(a, texto) {
  a.ir('prompt');
  a.escribir('#p', texto);
  a.enviar('#form');
  await a.asentar();
}

test('Auto pregunta al enrutador con el tipo de pregunta y enseña quién respondió y por qué', async () => {
  const a = await abrir({ modelo: conMotores() });
  a.servidor.respuestaIA = { proveedor: 'chatgpt', nombre: 'ChatGPT', motivo: '↪ Claude agotado hasta las 15:40 → responde ChatGPT', text: 'Hecho' };
  await preguntar(a, 'refactoriza este código');
  const [l] = a.servidor.de('/api/ia', 'POST');
  assert.equal(l.cuerpo.proveedor, 'auto');
  assert.equal(l.cuerpo.tipo, 'codigo');
  assert.match(l.cuerpo.prompt, /refactoriza este código$/);
  const ultimo = a.$$('#msgs .msg').pop();
  assert.match(ultimo.textContent, /ChatGPT/);
  assert.match(a.$('[data-motivo]').textContent, /Claude agotado hasta las 15:40 → responde ChatGPT/);
  assert.match(ultimo.textContent, /Hecho/);
  assert.equal(a.servidor.de('/api/claude').length + a.servidor.de('/api/ollama').length, 0);
  assert.deepEqual(sinErrores(a), []);
});

test('lo corto va como rápido y un documento largo como documento', async () => {
  const a = await abrir();
  await preguntar(a, '¿qué toca hoy?');
  await preguntar(a, 'x'.repeat(401));
  assert.deepEqual(a.servidor.de('/api/ia', 'POST').map(l => l.cuerpo.tipo), ['rapido', 'documento']);
});

test('los botones de proveedor se colorean según los motores y fijan el proveedor', async () => {
  const a = await abrir({ modelo: conMotores() });
  a.ir('prompt');
  const botones = Object.fromEntries(a.$$('[data-mod]').map(b => [b.dataset.mod, b]));
  assert.deepEqual(Object.keys(botones), ['Auto', 'Claude', 'ChatGPT', 'Antigravity', 'Ollama']);
  const color = n => botones[n].querySelector('.dot').attrs.style;
  assert.match(color('Claude'), /var\(--warn\)/);
  assert.match(color('ChatGPT'), /var\(--ok\)/);
  assert.match(color('Antigravity'), /var\(--mu2\)/);
  a.click('[data-mod="Antigravity"]');
  await preguntar(a, 'hola');
  assert.equal(a.servidor.de('/api/ia', 'POST')[0].cuerpo.proveedor, 'antigravity');
});

test('si nadie responde se ve el error del servidor', async () => {
  const a = await abrir();
  a.servidor.respuestaIA = new ErrorHTTP(502, 'Ningún proveedor de IA ha respondido: Claude no está conectado');
  await preguntar(a, 'hola');
  const ultimo = a.$$('#msgs .msg').pop();
  assert.match(ultimo.textContent, /BISHOP · sin respuesta/);
  assert.match(ultimo.textContent, /Ningún proveedor de IA ha respondido/);
});

test('La IA cuenta los proveedores disponibles', async () => {
  const a = await abrir({ modelo: conMotores() });
  a.ir('ia');
  assert.match(a.$('#app').textContent, /Disponible ahora: ChatGPT y Ollama/);
});
