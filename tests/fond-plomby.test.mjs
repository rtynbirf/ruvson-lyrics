/* ═══════════════════════════════════════════════════════════════════════════
   ПЛОМБЫ ФОНДА 71 · тест целостности (issue #32, node:test)

   Проверяет реальное поведение, не заявления: каждый sha256 в пломбах
   пересчитывается из байтов на диске и сверяется с договором.
   запуск: node --test tests/fond-plomby.test.mjs
   ═══════════════════════════════════════════════════════════════════════════ */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { dirname, join, basename } from 'node:path';

const КОРЕНЬ = join(dirname(fileURLToPath(import.meta.url)), '..');

const sha256 = (б) => createHash('sha256').update(б).digest('hex');
const sha256Файла = (п) => sha256(readFileSync(п));

function пломбы() {
  return JSON.parse(readFileSync(join(КОРЕНЬ, 'download', 'RUVSON_ТЕКСТЫ_71_ПЛОМБЫ.json'), 'utf-8'));
}

/* Пути в пломбах начинаются с имени репо; источник-канон (singulyar) живёт
   здесь байт-в-байт зеркалом в data/lyrics/ — ищем по базовому имени. */
function локальныйПуть(src) {
  const префикс = 'ruvson-lyrics/';
  let отн = src.startsWith(префикс) ? src.slice(префикс.length) : src;
  if (отн.startsWith('singulyar/')) {
    const база = basename(отн);
    const безРасш = база.includes('.') ? база.slice(0, база.lastIndexOf('.')) : база;
    const папка = join(КОРЕНЬ, 'data', 'lyrics');
    const кандидаты = readdirSync(папка).filter(и => и === база || и.startsWith(безРасш + '.'));
    if (кандидаты.length === 1) return join(папка, кандидаты[0]);
    return join(папка, база); /* однозначного зеркала нет — путь вернётся и не сойдётся по хешу */
  }
  return join(КОРЕНЬ, отн);
}

test('пломбы: схема договора ruvson-texts-71/1 и в нём ровно 71 песня', () => {
  const п = пломбы();
  assert.equal(п.schema, 'ruvson-texts-71/1');
  assert.equal(п.songs.length, 71, 'фонд 71 — не 70 и не 72');
  const номера = п.songs.map(s => s.n).sort((a, b) => a - b);
  assert.deepEqual(номера, Array.from({ length: 71 }, (_, i) => i + 1), 'номера 1–71 без дыр и дублей');
});

test('пломбы: counts сходятся с фактом (68 чистовиков + 3 ASR = 71)', () => {
  const п = пломбы();
  const c = п.counts;
  assert.equal(c.songs, 71);
  const фактЧистовиков = п.songs.filter(s => !/ASR/i.test(s.kind || '')).length;
  const фактASR = п.songs.filter(s => /ASR/i.test(s.kind || '')).length;
  assert.equal(фактЧистовиков, 68, 'виды в массиве песен обязаны совпадать с counts.chistovik');
  assert.equal(фактASR, 3, 'виды в массиве песен обязаны совпадать с counts.asr');
  assert.equal(c.chistovik, фактЧистовиков);
  assert.equal(c.asr, фактASR);
  assert.equal(c.chistovik + c.asr, c.songs);
});

test('корпус байт-в-байт запломбирован: file_sha256 пересчитан и сходится', () => {
  const п = пломбы();
  assert.equal(п.file, 'RUVSON_ВСЕ_ТЕКСТЫ_71.txt');
  const факт = sha256Файла(join(КОРЕНЬ, 'download', п.file));
  assert.equal(факт, п.file_sha256, 'корпус расходится с пломбой — дрейф фонда');
  assert.match(факт, /^[0-9a-f]{64}$/, 'пломба обязана быть hex-sha256');
});

test('корпус: все 71 блок №01–№71 на месте (заголовок «№ NN ·» в теле)', () => {
  const текст = readFileSync(join(КОРЕНЬ, 'download', 'RUVSON_ВСЕ_ТЕКСТЫ_71.txt'), 'utf-8');
  for (let n = 1; n <= 71; n++) {
    const заголовок = new RegExp(`^\\s*№\\s*${String(n).padStart(2, '0')}\\s*·`, 'm');
    assert.match(текст, заголовок, `блок №${n} пропал из корпуса`);
  }
  /* блоки не задвоены: каждого номера ровно один раз */
  const все = текст.match(/^\s*№\s*\d+\s*·/gm) || [];
  assert.equal(все.length, 71, 'блоков в корпусе обязано быть ровно 71');
});

test('пломбы: каждый из 68 источников-чистовиков сверяется sha256 по байтам', () => {
  const п = пломбы();
  const чистовики = п.songs.filter(s => !/ASR/i.test(s.kind || ''));
  assert.equal(чистовики.length, 68);
  for (const s of чистовики) {
    const п2 = локальныйПуть(s.source);
    assert.ok(existsSync(п2), `№${s.n}: источника нет в дереве: ${s.source}`);
    assert.equal(sha256Файла(п2), s.sha256_source, `№${s.n}: байты источника ушли от пломбы`);
  }
});

test('пломбы: порча одного байта источника рвёт пломбу (тест ловит, а не декорирует)', () => {
  const п = пломбы();
  const s = п.songs.find(x => x.n === 1);
  const путь = локальныйПуть(s.source);
  const честныйХеш = sha256Файла(путь);
  const повреждённый = sha256(Buffer.concat([readFileSync(путь), Buffer.from('x')]));
  assert.notEqual(повреждённый, честныйХеш, 'дописанный байт обязан менять sha256 — иначе тест слеп');
});

test('пломбы: каждая песня несёт полный договор (title, kind, source)', () => {
  const п = пломбы();
  for (const s of п.songs) {
    assert.ok(s.title && s.title.length > 0, `№${s.n}: пустой title`);
    assert.ok(s.kind && s.kind.length > 0, `№${s.n}: пустой kind`);
    assert.ok(s.source && s.source.length > 0, `№${s.n}: нет указания источника`);
  }
});
