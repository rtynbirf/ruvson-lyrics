#!/usr/bin/env python3
"""Batch RUVSON manifest builder; no FULL_PASS without acoustic evidence."""
import argparse, datetime, hashlib, json, sys
from pathlib import Path
from ruvson_manifest_generator import generate_ruvson_manifest
AUDIO_EXTENSIONS={".mp3",".wav",".flac",".m4a",".ogg"}
def process_ruvson_directory(input_dir,output_dir,tact_ver="v11.84"):
 src=Path(input_dir); out=Path(output_dir)
 if not src.is_dir(): raise FileNotFoundError(f"Каталог не найден: {input_dir}")
 out.mkdir(parents=True,exist_ok=True); audio=sorted(p for p in src.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS)
 rows=[]; seals=[]; counts={"full_pass":0,"pending_audio_alignment":0,"missing_text":0,"errors":0,"processed":0}
 for af in audio:
  tf=src/(af.stem+".txt"); lf=src/(af.stem+".lrc")
  row={"track_name":af.stem,"audio_file":af.name,"status":"UNPROCESSED","manifest_file":None,"seal_sha256":None}
  if not tf.is_file(): row["status"]="MISSING_TEXT"; counts["missing_text"]+=1; rows.append(row); continue
  try:
   m=generate_ruvson_manifest(str(af),str(tf),str(lf) if lf.is_file() else None,tact_ver)
   name="manifest_"+af.stem+".json"; (out/name).write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
   seal=m["canonical_seal_sha256"]; seals.append(seal); counts["processed"]+=1
   status=m["verification_status"]["sound_alignment"]; row.update(status=status,manifest_file=name,seal_sha256=seal)
   if status=="FULL_PASS": counts["full_pass"]+=1
   else: counts["pending_audio_alignment"]+=1
  except (OSError,ValueError) as e: row.update(status="ERROR",error=str(e)); counts["errors"]+=1
  rows.append(row)
 total=len(audio); percent=round(100*counts["full_pass"]/total,2) if total else 0.0
 return {"protocol":"RUVSON-BATCH-CALIBRATION-V1","tact_version":tact_ver,
  "timestamp_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
  "batch_seal_sha256":hashlib.sha256("\n".join(seals).encode("ascii")).hexdigest() if seals else None,
  "calibration_progress":{"completion_percentage":percent,"total_tracks":total,
   "calibrated_full_pass":counts["full_pass"],"pending_audio_alignment":counts["pending_audio_alignment"],
   "missing_text_critical":counts["missing_text"],"errors":counts["errors"],"processed_manifests":counts["processed"]},
  "certification_status":"NOT_CERTIFIED" if counts["full_pass"]==0 else "REQUIRES_EXTERNAL_REVIEW","tracks":rows}
def main():
 p=argparse.ArgumentParser(); p.add_argument("--dir",required=True); p.add_argument("--out-dir",default="./manifests")
 p.add_argument("--report",default="ruvson_batch_report.json"); p.add_argument("--tact",default="v11.84"); a=p.parse_args()
 try:
  r=process_ruvson_directory(a.dir,a.out_dir,a.tact); Path(a.report).write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
  q=r["calibration_progress"]; print(f"processed={q['processed_manifests']}/{q['total_tracks']} pending_audio={q['pending_audio_alignment']} errors={q['errors']} status={r['certification_status']}")
  return 1 if q["errors"] else 0
 except Exception as e: print("[ERROR]",e,file=sys.stderr); return 1
if __name__=="__main__": raise SystemExit(main())
