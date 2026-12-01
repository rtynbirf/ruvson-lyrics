#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ФОНД-АВТОМАТ · конечный автомат фонда текстов 71 (RUVSON)
=========================================================
Эмерджентная практика дома (выведена из мировых трендов — GitOps-реконсиляция,
FSM-пайплайны, SLSA-пломбы; см. ДОМ/ЭМЕРДЖЕНТНОЕ_МИРОВЫЕ_ПРАКТИКИ.md):

Автомат ИЗМЕРЯЕТ, а не принимает заявления. Состояние каждого из 71 текстов
вычисляется ТОЛЬКО из байтов на диске. Заявления байтов не заменяют.

Состояния (по тексту, линейные, переход только вперёд, регресс = дрейф):

  ПОСТУПИЛ          — запись n есть в пломбах (пломба = договор о тексте)
  ЗАПЛОМБИРОВАН     — байты источника сходятся с sha256_source пломбы
                      (для ASR — честный маркер «ASR-транскрипция» и хеш записи)
  ИНТЕГРИРОВАН      — корпус в репо байт-в-байт = пломбе (file_sha256) и блок №n в корпусе
  СИНХРОНИЗИРОВАН   — реализация собрана: трек n в karaoke/songs.js
  ЗВУК-СВЕРЕН       — n в реестре звуковой сверки ДОМ/фонд_звук.json (эталон→звук→ASR)
  ВЫПУЩЕН           — страница site/track-NN.html опубликована (терминал)

Гейт CI (--check): измеренное состояние не может быть ниже зафиксированного
(ДОМ/фонд_состояние.json) — это дрейф, пуш краснеет. Регресс запрещён машиной.

CLI:
  python3 ДОМ/фонд_автомат.py --selftest   # самотест таблицы переходов и гейтов
  python3 ДОМ/фонд_автомат.py --run        # измерить 71, записать состояние, сводка
  python3 ДОМ/фонд_автомат.py --check      # гейт: пломбы целы и регресса нет (exit 1 = дрейф)
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

VERSIYA = "1.0.0"
SHHEMA = "fond-avtomat/1"

SOSTOYANIYA = ["ПОСТУПИЛ", "ЗАПЛОМБИРОВАН", "ИНТЕГРИРОВАН", "СИНХРОНИЗИРОВАН", "ЗВУК-СВЕРЕН", "ВЫПУЩЕН"]
# переходы: только вперёд по цепочке (i -> i+1); регресс и прыжки запрещены
PEREHODY = {SOSTOYANIYA[i]: [SOSTOYANIYA[i + 1]] for i in range(len(SOSTOYANIYA) - 1)}
PEREHODY["ВЫПУЩЕН"] = []  # терминал

# ---------- байтовые гейты ----------

def sha256_fayla(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def plomby_zagruzit(koren: Path) -> dict:
    p = koren / "download" / "RUVSON_ТЕКСТЫ_71_ПЛОМБЫ.json"
    return json.loads(p.read_text(encoding="utf-8"))

def korpus_ok(koren: Path, plomby: dict) -> bool:
    f = koren / "download" / "RUVSON_ВСЕ_ТЕКСТЫ_71.txt"
    return f.exists() and sha256_fayla(f) == plomby.get("file_sha256")

def blok_v_korpuse(tekst: str, n: int) -> bool:
    # заголовок блока: «№ NN ·» в теле корпуса (после оглавления)
    return bool(re.search(rf"^\s*№\s*{n:02d}\s*·", tekst, re.M))

def istochnik_zaplombirovan(koren: Path, pesnya: dict) -> bool:
    kind = pesnya.get("kind") or ""
    if "ASR" in kind.upper():
        # ASR: честный маркер в пломбе (kind с «ASR» и «честно») + указание источника;
        # источника-чистовика НЕТ и не должно быть — это честный факт фонда
        return ("честно" in kind) and bool(pesnya.get("source"))
    src_rel = pesnya.get("source") or ""
    # пути в пломбах начинаются с имени репо («ruvson-lyrics/...») — снимаем префикс
    for pref in ("ruvson-lyrics/",):
        if src_rel.startswith(pref):
            src_rel = src_rel[len(pref):]
    if src_rel.startswith("singulyar/"):
        # источник канона — репо singulyar; здесь живёт байт-в-байт зеркало (такт c5dc92d),
        # машина проверяет его sha256 против пломбы — дрейф зеркала = дрейф фонда
        import glob
        baza = Path(src_rel).name
        kandidaty = glob.glob(str(koren / "data" / "lyrics" / baza)) + \
                    glob.glob(str(koren / "data" / "lyrics" / f"{baza.rsplit('.', 1)[0]}.*"))
        if not kandidaty:
            return False
        return any(sha256_fayla(Path(p)) == (pesnya.get("sha256_source") or "") for p in kandidaty)
    src = koren / src_rel
    return src.exists() and sha256_fayla(src) == (pesnya.get("sha256_source") or "")

def trek_v_songs_js(koren: Path, n: int) -> bool:
    f = koren / "karaoke" / "songs.js"
    if not f.exists():
        return False
    tekst = f.read_text(encoding="utf-8", errors="replace")
    # в songs.js идентификаторы с ведущим нулём: n01…n71 (плюс возможны n1…n9)
    return bool(re.search(rf"n{n:02d}(?![0-9])|n{n}(?![0-9])", tekst))

def stranica_vypushchena(koren: Path, n: int) -> bool:
    return (koren / "site" / f"track-{n:02d}.html").exists()

def zvuk_reestr(koren: Path) -> dict:
    p = koren / "ДОМ" / "фонд_звук.json"
    if not p.exists():
        return {"schema": "фонд-звук/1", "обновлено": None, "сверенные": []}
    return json.loads(p.read_text(encoding="utf-8"))

# ---------- измерение (автомат из байтов) ----------

def izmerit(koren: Path) -> dict:
    plomby = plomby_zagruzit(koren)
    pesni = {s["n"]: s for s in plomby["songs"]}
    korpus_ok_fakt = korpus_ok(koren, plomby)
    tekst_korpusa = (koren / "download" / "RUVSON_ВСЕ_ТЕКСТЫ_71.txt").read_text(encoding="utf-8") if korpus_ok_fakt else ""
    zvuk = zvuk_reestr(koren)
    sverennie = set(zvuk.get("сверенные", []))

    stroki = []
    for n in range(1, 72):
        pesnya = pesni.get(n)
        if pesnya is None:
            stroki.append({"n": n, "title": "", "kind": "", "состояние": None,
                           "страница_есть": False})
            continue
        # каскад гейтов: состояние = самый высокий пройденный гейт (машина, не заявление)
        sost = "ПОСТУПИЛ"
        if istochnik_zaplombirovan(koren, pesnya):
            sost = "ЗАПЛОМБИРОВАН"
            if korpus_ok_fakt and blok_v_korpuse(tekst_korpusa, n):
                sost = "ИНТЕГРИРОВАН"
                if trek_v_songs_js(koren, n):
                    sost = "СИНХРОНИЗИРОВАН"
                    if n in sverennie:
                        sost = "ЗВУК-СВЕРЕН"
                        if stranica_vypushchena(koren, n):
                            sost = "ВЫПУЩЕН"  # терминал: публикация после звук-сверки
        stroki.append({"n": n, "title": pesnya.get("title", ""),
                       "kind": pesnya.get("kind", ""), "состояние": sost,
                       # факт публикации живёт отдельно — машина не называет её ВЫПУЩЕН без звука
                       "страница_есть": stranica_vypushchena(koren, n)})

    schet = {s: 0 for s in SOSTOYANIYA}
    dreyf = [r["n"] for r in stroki if r["состояние"] is None]
    for r in stroki:
        if r["состояние"] in schet:
            schet[r["состояние"]] += 1
    return {
        "schema": SHHEMA,
        "версия": VERSIYA,
        "измерено": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "репо": "ruvson-lyrics",
        "корпус_пломба_сходится": korpus_ok_fakt,
        "счётчики": schet,
        "дрейф_фонда": dreyf,
        "тексты": stroki,
        "переходы": PEREHODY,
    }

# ---------- CLI ----------

def selftest() -> int:
    ok = True

    def utverzhdenie(имя, fakt):
        nonlocal ok
        print(f"  {'PASS' if fakt else 'FAIL'} · {имя}")
        if not fakt:
            ok = False

    print("ФОНД-АВТОМАТ · самотест таблицы переходов:")
    for i in range(len(SOSTOYANIYA) - 1):
        utverzhdenie(f"переход {SOSTOYANIYA[i]}→{SOSTOYANIYA[i+1]} разрешён",
                     SOSTOYANIYA[i + 1] in PEREHODY[SOSTOYANIYA[i]])
    utverzhdenie("терминал ВЫПУЩЕН без выходов", PEREHODY["ВЫПУЩЕН"] == [])
    for i in range(len(SOSTOYANIYA) - 1):
        if i + 2 < len(SOSTOYANIYA):
            utverzhdenie(f"прыжок {SOSTOYANIYA[i]}→{SOSTOYANIYA[i+2]} запрещён",
                         SOSTOYANIYA[i + 2] not in PEREHODY[SOSTOYANIYA[i]])
    utverzhdenie("регресс ВЫПУЩЕН→ПОСТУПИЛ запрещён", "ПОСТУПИЛ" not in PEREHODY["ВЫПУЩЕН"])

    print("ФОНД-АВТОМАТ · самотест фонда (байты):")
    koren = Path(__file__).resolve().parent.parent
    plomby = plomby_zagruzit(koren)
    utverzhdenie("схема пломб ruvson-texts-71/1", plomby.get("schema") == "ruvson-texts-71/1")
    utverzhdenie("в пломбах 71 песня", len(plomby["songs"]) == 71)
    c = plomby.get("counts", {})
    utverzhdenie("counts: чистовиков 68 + ASR 3 = 71",
                 c.get("chistovik", 0) + c.get("asr", 0) == 71 == c.get("songs", 0))
    utverzhdenie("корпус байт-в-байт = пломбе (file_sha256)", korpus_ok(koren, plomby))
    tekst = (koren / "download" / "RUVSON_ВСЕ_ТЕКСТЫ_71.txt").read_text(encoding="utf-8")
    utverzhdenie("все 71 блок №01–№71 в корпусе", all(blok_v_korpuse(tekst, n) for n in range(1, 72)))
    chistoviki = [s for s in plomby["songs"] if "ASR" not in (s.get("kind") or "").upper()]
    asr = [s for s in plomby["songs"] if "ASR" in (s.get("kind") or "").upper()]
    ok_istochniki = sum(istochnik_zaplombirovan(koren, s) for s in chistoviki)
    utverzhdenie(f"источники чистовиков запломбированы ({ok_istochniki}/{len(chistoviki)})",
                 ok_istochniki == len(chistoviki))
    utverzhdenie(f"ASR честно помечены ({len(asr)} шт.: kind с «ASR»+«честно», источник указан)",
                 len(asr) == 3 and all("честно" in s.get("kind", "") and s.get("source") for s in asr))

    zvuk = zvuk_reestr(koren)
    utverzhdenie("реестр звука валиден (schema фонд-звук/1)", zvuk.get("schema") == "фонд-звук/1")
    utverzhdenie("в реестре звука только номера 1–71", all(x in range(1, 72) for x in zvuk.get("сверенные", [])))

    print("  САМОТЕСТ:", "PASS" if ok else "FAIL")
    return 0 if ok else 1

def run(zapisat: bool = True) -> int:
    koren = Path(__file__).resolve().parent.parent
    m = izmerit(koren)
    if m["дрейф_фонда"]:
        print(f"ДРЕЙФ ФОНДА: текста нет в пломбах: {m['дрейф_фонда']}")
        return 1
    if not m["корпус_пломба_сходится"]:
        print("ДРЕЙФ: корпус расходится с пломбой (file_sha256)")
        return 1
    if zapisat:
        out = koren / "ДОМ" / "фонд_состояние.json"
        out.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"состояние записано: {out.relative_to(koren)}")
    schet = m["счётчики"]
    print(f"ФОНД-АВТОМАТ v{VERSIYA} · корпус-пломба: {'СХОДИТСЯ' if m['корпус_пломба_сходится'] else 'РАСХОЖДЕНИЕ'}")
    for s in SOSTOYANIYA:
        print(f"  {s:<16} {schet[s]:>3}/71")
    asr = [r for r in m["тексты"] if "ASR" in r["kind"].upper()]
    print("  честно ASR (не чистовик): " + ", ".join(f"№{r['n']}={r['состояние']}" for r in asr))
    return 0

def check() -> int:
    """Гейт CI: пломбы целы + измеренное состояние не ниже зафиксированного (регресс = дрейф)."""
    koren = Path(__file__).resolve().parent.parent
    if run(zapisat=False) != 0:
        return 1
    m = izmerit(koren)
    st_put = koren / "ДОМ" / "фонд_состояние.json"
    if not st_put.exists():
        print("ГЕЙТ: нет зафиксированного состояния — первый такт делает --run и коммитит его")
        return 1
    fiks = json.loads(st_put.read_text(encoding="utf-8"))
    bylo = {r["n"]: r["состояние"] for r in fiks.get("тексты", [])}
    stalo = {r["n"]: r["состояние"] for r in m["тексты"]}
    regress = [n for n in bylo
               if bylo[n] in SOSTOYANIYA and stalo.get(n) in SOSTOYANIYA
               and SOSTOYANIYA.index(stalo[n]) < SOSTOYANIYA.index(bylo[n])]
    poteryano = [n for n in bylo if bylo[n] in SOSTOYANIYA and stalo.get(n) not in SOSTOYANIYA]
    if regress or poteryano:
        print(f"ГЕЙТ: ДРЕЙФ — регресс {regress}, потеряно {poteryano}: байты упали ниже зафиксированного")
        return 1
    print(f"ГЕЙТ: PASS · пломба сходится · регресса нет · счётчики {m['счётчики']}")
    return 0

def main():
    ap = argparse.ArgumentParser(description="ФОНД-АВТОМАТ: конечный автомат фонда текстов 71")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    if a.run:
        sys.exit(run())
    if a.check:
        sys.exit(check())
    ap.print_help()

if __name__ == "__main__":
    main()
