#!/usr/bin/env python3
"""RUVSON manifest generator: hashes prove identity, never acoustic alignment."""
import argparse, datetime, hashlib, json, os, re, sys, unicodedata
from pathlib import Path
TIME_TAG=re.compile(r"^\[(\d+):(\d{1,2})(?:\.(\d{1,3}))?\]")
META_TAG=re.compile(r"^\[([A-Za-z][A-Za-z0-9_-]*):(.*?)\]$")
def sha256_file(path):
 h=hashlib.sha256()
 with open(path,"rb") as f:
  for block in iter(lambda:f.read(1024*1024),b""): h.update(block)
 return h.hexdigest()
def norm(s): return " ".join(unicodedata.normalize("NFKC",s).casefold().split())
def parse_lrc(path):
 timed=[]; untimed=[]; meta={}; previous=-1.0
 with open(path,encoding="utf-8-sig") as f:
  for n,raw in enumerate(f,1):
   line=raw.strip()
   if not line: continue
   m=META_TAG.fullmatch(line)
   if m: meta.setdefault(m.group(1).lower(),[]).append(m.group(2).strip()); continue
   if line.startswith("["):
    rest=line; stamps=[]
    while (m:=TIME_TAG.match(rest)):
     mm,ss,frac=m.groups()
     if len(ss)!=2 or int(ss)>=60: raise ValueError(f"Секунды вне диапазона в строке {n}")
     frac=(frac or "0").ljust(3,"0"); t=int(mm)*60+int(ss)+int(frac)/1000
     stamps.append(t); rest=rest[m.end():]
    if not stamps: raise ValueError(f"Некорректный LRC-тег в строке {n}")
    lyric=rest.strip()
    if not lyric: raise ValueError(f"Пустой текст при таймкоде в строке {n}")
    for t in stamps:
     if t<previous: raise ValueError(f"Немонотонный таймкод в строке {n}")
     previous=t; timed.append({"line_id":n,"seconds":round(t,3),"text":lyric})
    continue
   untimed.append(line)
 return {"timed_lines":timed,"untimed_lines":untimed,"metadata":meta}
def parse_lrc_timestamps(path): return parse_lrc(path)["timed_lines"]
def generate_ruvson_manifest(audio_path,text_path,lrc_path=None,tact_ver="v11.84"):
 for p,label in ((audio_path,"Аудиофайл"),(text_path,"Текстовый файл")):
  if not os.path.isfile(p): raise FileNotFoundError(f"{label} не найден: {p}")
 ah,th=sha256_file(audio_path),sha256_file(text_path)
 text=Path(text_path).read_text(encoding="utf-8-sig")
 data={"timed_lines":[],"untimed_lines":[],"metadata":{}}; lh=None
 if lrc_path:
  if not os.path.isfile(lrc_path): raise FileNotFoundError(f"LRC-файл не найден: {lrc_path}")
  lh=sha256_file(lrc_path); data=parse_lrc(lrc_path)
 text_lines=[norm(x) for x in text.splitlines() if norm(x)]
 lrc_lines=[norm(x["text"]) for x in data["timed_lines"]]+[norm(x) for x in data["untimed_lines"] if norm(x)]
 tset=set(text_lines); lset=set(lrc_lines)
 coverage=round(100*len(tset & lset)/len(tset),2) if tset else 0.0
 if lrc_lines==text_lines: coverage_status="EXACT_SEQUENCE"
 elif lrc_lines and all(x in tset for x in lrc_lines): coverage_status="SUBSET_ONLY"
 else: coverage_status="MISMATCH_OR_INCOMPLETE"
 seal=hashlib.sha256(json.dumps({"audio":ah,"text":th,"lrc":lh},sort_keys=True,separators=(",",":")).encode()).hexdigest()
 return {"protocol":"RUVSON-CALIBRATION-V1","witness_schema":"witness/1","tact_version":tact_ver,
  "created_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"canonical_seal_sha256":seal,
  "artifacts":{"audio":{"filename":os.path.basename(audio_path),"size_bytes":os.path.getsize(audio_path),"sha256":ah},
   "text":{"filename":os.path.basename(text_path),"size_bytes":os.path.getsize(text_path),"sha256":th},
   "lrc":{"filename":os.path.basename(lrc_path) if lrc_path else None,"sha256":lh,
          "timed_lines_count":len(data["timed_lines"]),"untimed_lines_count":len(data["untimed_lines"])}},
  "timecodes":data["timed_lines"],"lrc_metadata":data["metadata"],
  "verification_status":{"artifact_integrity":"HASHED","lrc_structure":"VALID" if lrc_path else "ABSENT",
   "lrc_text_coverage":coverage_status,"lrc_text_coverage_percent":coverage,
   "sound_alignment":"UNVERIFIED","max_deviation_ms_allowed":50,"measured_max_deviation_ms":None,
   "status":"PENDING_AUDIO_ALIGNMENT"}}
def main():
 p=argparse.ArgumentParser(); p.add_argument("--audio",required=True); p.add_argument("--text",required=True)
 p.add_argument("--lrc"); p.add_argument("--out"); p.add_argument("--tact",default="v11.84"); a=p.parse_args()
 try:
  m=generate_ruvson_manifest(a.audio,a.text,a.lrc,a.tact); data=json.dumps(m,ensure_ascii=False,indent=2)+"\n"
  Path(a.out).write_text(data,encoding="utf-8") if a.out else print(data,end="")
  return 0
 except Exception as e: print("[ERROR]",e,file=sys.stderr); return 1
if __name__=="__main__": raise SystemExit(main())
