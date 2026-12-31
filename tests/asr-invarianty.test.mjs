/* ═══════════════════════════════════════════════════════════════════════════
   ASR-ИНВАРИАНТЫ · тест честности фонда (issue #32, node:test)

   Три текста (№69–71) — ASR-транскрипции, а не чистовики. Инвариант: пометка
   «ASR · НЕ ЧИСТОВИК» обязана дожить от источника до корпуса без потерь —
   в пломбах, в шапках файлов и в блоках корпуса.
   запуск: node --test tests/asr-invarianty.test.mjs
   ═══════════════════════════════════════════════════════════════════════════ */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const КОРЕНЬ = join(dirname(fileURLToPath(import.meta.url)), '..');

function пломбы() {
  return JSON.parse(readFileSync(join(КОРЕНЬ, 'download', 'RUVSON_ТЕКСТЫ_71_ПЛОМБЫ.json'), 'utf-8'));
}
const этоASR = (s) => /ASR/i.test(s.kind || '');

test('ASR: ровно три транскрипции и это №69, №70, №71', () => {
  const asr = пломбы().songs.filter(этоASR);
  assert.equal(asr.length, 3, 'фонд честен только при 3 ASR (counts.asr=3)');
  assert.deepEqual(asr.map(s => s.n).sort((a, b) => a - b), [69, 70, 71]);
});

test('ASR: каждая пломба честно помечена — kind с «ASR» и «честно», источник указан', () => {
  for (const s of пломбы().songs.filter(этоASR)) {
    assert.ok(/честно/i.test(s.kind), `№${s.n}: в kind нет слова «честно»`);
    assert.ok(s.source && s.source.length > 0, `№${s.n}: ASR без указания источника — нечестно`);
    assert.equal(s.sha256_source, null, `№${s.n}: у ASR нет источника-чистовика, sha256_source обязан быть null`);
    assert.ok(s.youtube, `№${s.n}: ASR без youtube-идентификатора оригинала`);
  }
});

test('ASR: источник каждой транскрипции — файл download/NN_*ТРАНСКРИПЦИЯ.txt с честной шапкой', () => {
  const папка = readdirSync(join(КОРЕНЬ, 'download'));
  for (const s of пломбы().songs.filter(этоASR)) {
    const имя = папка.find(ф => ф.startsWith(`${s.n}_`) && ф.endsWith('ТРАНСКРИПЦИЯ.txt'));
    assert.ok(имя, `№${s.n}: файла *ТРАНСКРИПЦИЯ.txt нет в download/`);
    const шапка = readFileSync(join(КОРЕНЬ, 'download', имя), 'utf-8').split(/\r?\n/, 3);
    assert.match(шапка[0], /ASR-транскрипция/i, `№${s.n}: первая строка не помечена как ASR-транскрипция`);
    assert.match(шапка[0], /НЕ ЧИСТОВИК/i, `№${s.n}: шапка обязана честно говорить «НЕ ЧИСТОВИК»`);
  }
});

test('ASR: разметка не теряется в корпусе — блоки №69–71 несут ASR-маркер', () => {
  const корпус = readFileSync(join(КОРЕНЬ, 'download', 'RUVSON_ВСЕ_ТЕКСТЫ_71.txt'), 'utf-8');
  for (const n of [69, 70, 71]) {
    const блок = корпус.match(new RegExp(`^\\s*№\\s*${n}\\s*·.*$`, 'm'));
    assert.ok(блок, `№${n}: блока нет в корпусе`);
    assert.match(блок[0], /ASR-ТРАНСКРИПЦИЯ/i, `№${n}: блок корпуса потерял ASR-разметку`);
    assert.match(блок[0], /НЕ ЧИСТОВИК/i, `№${n}: блок корпуса потерял пометку «НЕ ЧИСТОВИК»`);
  }
});

test('чистовики: ни один из 68 не выдаёт себя за ASR и не теряет статус', () => {
  const чистовики = пломбы().songs.filter(s => !этоASR(s));
  assert.equal(чистовики.length, 68);
  for (const s of чистовики) {
    assert.doesNotMatch(s.kind, /ASR/i, `№${s.n}: чистовик помечен как ASR — путаница видов`);
    assert.ok(s.sha256_source, `№${s.n}: у чистовика обязан быть sha256 источника`);
  }
  /* и в файловой системе: файлов ТРАНСКРИПЦИЯ ровно три, все принадлежат ASR-номерам */
  const транскрипции = readdirSync(join(КОРЕНЬ, 'download')).filter(ф => ф.endsWith('ТРАНСКРИПЦИЯ.txt'));
  assert.equal(транскрипции.length, 3, 'внезапная четвёртая транскрипция — вне пломб, дрейф');
  for (const ф of транскрипции) {
    const n = Number.parseInt(ф, 10);
    assert.ok([69, 70, 71].includes(n), `файл ${ф} вне реестра ASR-номеров`);
  }
});

test('инвариант против перепутывания: заголовок транскрипции называет её песню тем же номером', () => {
  const asr = пломбы().songs.filter(этоASR);
  const папка = readdirSync(join(КОРЕНЬ, 'download'));
  for (const s of asr) {
    const имя = папка.find(ф => ф.startsWith(`${s.n}_`) && ф.endsWith('ТРАНСКРИПЦИЯ.txt'));
    const нормализовано = (т) => т.replace(/_/g, ' ').trim().toLowerCase();
    const имяИзФайла = нормализовано(имя.replace(/\.txt$/, '').replace(/^\d+_/, '').replace(/_?ТРАНСКРИПЦИЯ$/i, ''));
    assert.ok(
      нормализовано(s.title) === имяИзФайла,
      `№${s.n}: файл называет «${имяИзФайла}», пломба — «${нормализовано(s.title)}»: песня перепутана`
    );
  }
});
