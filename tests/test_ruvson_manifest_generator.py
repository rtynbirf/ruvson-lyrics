import json,tempfile,unittest
from pathlib import Path
from ruvson_manifest_generator import generate_ruvson_manifest,parse_lrc,parse_lrc_timestamps
from ruvson_batch_runner import process_ruvson_directory
class RuvsonTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
  self.audio=self.root/"song.wav"; self.text=self.root/"song.txt"; self.lrc=self.root/"song.lrc"
  self.audio.write_bytes(b"synthetic audio"); self.text.write_text("Line one\nLine two\nLine three\n",encoding="utf-8")
 def tearDown(self): self.tmp.cleanup()
 def test_standard_metadata_and_unsynced_lines_are_valid(self):
  self.lrc.write_text("[ti:Song]\n[ar:RUVSON]\n[sync:unsynced]\nLine one\nLine two\n",encoding="utf-8")
  d=parse_lrc(self.lrc); self.assertEqual(d["metadata"]["sync"],["unsynced"])
  m=generate_ruvson_manifest(str(self.audio),str(self.text),str(self.lrc))
  self.assertEqual(m["verification_status"]["lrc_text_coverage"],"SUBSET_ONLY")
  self.assertEqual(m["verification_status"]["sound_alignment"],"UNVERIFIED")
 def test_exact_text_still_not_audio_alignment(self):
  self.lrc.write_text("[ti:Song]\nLine one\nLine two\nLine three\n",encoding="utf-8")
  m=generate_ruvson_manifest(str(self.audio),str(self.text),str(self.lrc))
  self.assertEqual(m["verification_status"]["lrc_text_coverage"],"EXACT_SEQUENCE")
  self.assertIsNone(m["verification_status"]["measured_max_deviation_ms"])
  self.assertEqual(m["verification_status"]["status"],"PENDING_AUDIO_ALIGNMENT")
 def test_bad_seconds_rejected(self):
  self.lrc.write_text("[00:99.00]Bad\n",encoding="utf-8")
  with self.assertRaises(ValueError): parse_lrc_timestamps(self.lrc)
 def test_non_monotonic_rejected(self):
  self.lrc.write_text("[00:02.00]Two\n[00:01.00]One\n",encoding="utf-8")
  with self.assertRaisesRegex(ValueError,"Немонотонный"): parse_lrc_timestamps(self.lrc)
 def test_empty_timed_line_rejected(self):
  self.lrc.write_text("[00:01.00]\n",encoding="utf-8")
  with self.assertRaisesRegex(ValueError,"Пустой текст"): parse_lrc_timestamps(self.lrc)
 def test_forged_line_not_matched(self):
  self.lrc.write_text("[00:01.00]Forged\n",encoding="utf-8")
  m=generate_ruvson_manifest(str(self.audio),str(self.text),str(self.lrc))
  self.assertEqual(m["verification_status"]["lrc_text_coverage"],"MISMATCH_OR_INCOMPLETE")
 def test_batch_does_not_claim_full_pass(self):
  self.lrc.write_text("[ti:Song]\nLine one\n",encoding="utf-8")
  r=process_ruvson_directory(str(self.root),str(self.root/"out"))
  self.assertEqual(r["calibration_progress"]["calibrated_full_pass"],0)
  self.assertEqual(r["calibration_progress"]["pending_audio_alignment"],1)
  self.assertEqual(r["certification_status"],"NOT_CERTIFIED")
  self.assertEqual(json.loads((self.root/"out/manifest_song.json").read_text())["verification_status"]["sound_alignment"],"UNVERIFIED")
if __name__=="__main__": unittest.main()
