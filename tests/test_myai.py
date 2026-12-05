import json, os, shutil, tempfile, unittest, urllib.error
from myai.core import nlu
from myai.core.actions import Actions
from myai.core.engine import MyAI
from myai.core.learning import Learned, import_legacy
from myai.core.providers import Gemini, ProviderError, Provider


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.ai = MyAI(self.d)
        self.f = os.path.join(self.d, "files")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def w(self, name, text):
        p = os.path.join(self.f, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write(text)
        return p


class TestNLU(Base):
    def test_polite_indonesian(self):
        for s in ["tolong baca file catatan.txt", "Bisa tolong bacakan file catatan.txt dong?", "baca catatan.txt ya"]:
            p = nlu.parse(s)
            self.assertEqual((p.intent, p.args["path"]), ("read_file", "catatan.txt"), s)

    def test_intents(self):
        cases = {"cari file laporan di docs": "search_files", "cari teks halo di docs": "search_content",
                 "lihat isi folder docs": "list_dir", "bandingkan folder a dan b": "compare_dirs",
                 'ganti "x" dengan "y" di a.txt': "replace_text", "buat file a.txt isi halo dunia": "create_file",
                 'tambahkan "baris" ke a.txt': "append_file", "hapus file a.txt": "delete_file",
                 "daftar backup": "list_backups", "ingat nama adalah Budi": "remember"}
        for s, it in cases.items():
            self.assertEqual(nlu.parse(s).intent, it, s)
        self.assertEqual(nlu.parse("buat file a.txt isi halo dunia").args["text"], "halo dunia")

    def test_ambiguous(self):
        for s in ["baca file", "hapus", "cari file", "bandingkan a", "edit catatan.txt"]:
            self.assertEqual(nlu.parse(s).intent, "clarify", s)

    def test_unknown(self):
        self.assertEqual(nlu.parse("cuaca hari ini bagus").intent, "unknown")
        r = self.ai.handle("cuaca hari ini bagus")
        self.assertFalse(r.ok)


class TestTools(Base):
    def test_read_search_list(self):
        self.w("catatan.txt", "halo dunia\nbaris dua")
        self.w("docs/laporan.txt", "isi rahasia kata")
        self.assertIn("halo dunia", self.ai.handle("baca file catatan.txt").text)
        self.assertIn("laporan.txt", self.ai.handle("cari file laporan").text)
        self.assertIn("rahasia", self.ai.handle("cari teks rahasia di .").text)
        self.assertIn("docs/", self.ai.handle("lihat isi folder .").text)

    def test_create_edit_with_backup(self):
        self.ai.handle("buat file a.txt isi satu")
        self.assertEqual(open(os.path.join(self.f, "a.txt")).read(), "satu")
        self.ai.handle('ganti "satu" dengan "dua" di a.txt')
        self.ai.handle('tambahkan "tiga" ke a.txt')
        self.assertEqual(open(os.path.join(self.f, "a.txt")).read(), "dua\ntiga")
        self.assertEqual(len(os.listdir(os.path.join(self.d, "backups"))), 2)
        self.assertFalse(self.ai.handle("buat file a.txt isi lagi").ok)  # no silent overwrite

    def test_sandbox_blocks_escape(self):
        for s in ["baca file ../../etc/passwd", "baca file /etc/passwd"]:
            r = self.ai.handle(s)
            self.assertFalse(r.ok)
            self.assertIn("ditolak", r.text)

    def test_compare(self):
        self.w("a/x.txt", "1"); self.w("a/y.txt", "1"); self.w("b/x.txt", "2"); self.w("b/z.txt", "1")
        t = self.ai.handle("bandingkan folder a dan b").text
        self.assertIn("Hanya di a: y.txt", t); self.assertIn("Hanya di b: z.txt", t); self.assertIn("x.txt", t)

    def test_destructive_requires_confirmation(self):
        p = self.w("del.txt", "x")
        r = self.ai.handle("hapus file del.txt")
        self.assertTrue(r.needs_confirm); self.assertTrue(os.path.exists(p))
        self.ai.handle("batal"); self.assertTrue(os.path.exists(p))
        self.ai.handle("hapus file del.txt"); self.ai.handle("ya")
        self.assertFalse(os.path.exists(p))
        self.assertEqual(len(os.listdir(os.path.join(self.d, "backups"))), 1)  # recoverable

    def test_permissions(self):
        self.w("a.txt", "x")
        self.ai.settings.set("perm_write", False)
        self.assertFalse(self.ai.handle("buat file b.txt isi x").ok)
        self.assertFalse(os.path.exists(os.path.join(self.f, "b.txt")))
        self.ai.settings.set("perm_read", False)
        self.assertIn("Izin", self.ai.handle("baca file a.txt").text)

    def test_no_secrets_in_log(self):
        self.ai.handle("buat file s.txt isi RAHASIA123")
        log = open(os.path.join(self.d, "logs", "tool_activity.jsonl")).read()
        self.assertNotIn("RAHASIA123", log); self.assertIn("create_file", log)

    def test_actions_unavailable_off_device(self):
        self.assertFalse(self.ai.handle("ucapkan halo").ok)

        class Fake(Actions):
            def speak(s, t): self.spoken = t
        ai = MyAI(tempfile.mkdtemp(), actions=Fake())
        self.assertTrue(ai.handle("ucapkan halo").ok); self.assertEqual(self.spoken, "halo")


class TestLearning(Base):
    def test_offer_confirm_and_use(self):
        self.w("catatan.txt", "isi")
        self.ai.handle("tunjukkan catatan")           # unknown
        r = self.ai.handle("baca file catatan.txt")    # success -> offer
        self.assertTrue(r.needs_confirm)
        self.assertEqual(len(self.ai.learned.items()), 0)  # nothing learned silently
        self.ai.handle("ya")
        self.assertEqual(self.ai.handle("tunjukkan catatan").text, "isi")

    def test_persistence_across_restart(self):
        self.ai.handle("ajari: cek catatan => baca file c.txt")
        self.ai.handle("ingat nama adalah Budi")
        self.ai.handle("halo")
        ai2 = MyAI(self.d)
        self.assertEqual(ai2.learned.lookup("cek catatan"), "baca file c.txt")
        self.assertEqual(ai2.mem.get_pref("nama"), "Budi")
        self.assertTrue(any("halo" in m[2] for m in ai2.mem.recent()))

    def test_conflict_unsafe_builtin_invalid(self):
        L = self.ai.learned
        self.assertEqual(L.learn("periksa x", "baca file a.txt")[0], "ok")
        self.assertEqual(L.learn("periksa x", "baca file b.txt")[0], "conflict")
        self.assertEqual(L.learn("periksa x", "baca file b.txt", replace=True)[0], "ok")
        self.assertEqual(L.learn("bersihkan", "hapus file a.txt")[0], "unsafe")
        self.assertEqual(L.learn("baca file a.txt", "baca file b.txt")[0], "builtin")
        self.assertEqual(L.learn("zzz", "bla bla")[0], "invalid")

    def test_corrupted_data(self):
        p = os.path.join(self.d, "learned_patterns.json")
        open(p, "w").write("{not json")
        ai = MyAI(self.d)
        self.assertTrue(ai.learned.recovered); self.assertEqual(ai.learned.items(), [])
        self.assertTrue(any(".corrupt-" in n for n in os.listdir(self.d)))
        json.dump({"ok": {"cmd": "baca file a.txt"}, "bad": 5, "bad2": {"cmd": 3}}, open(p, "w"))
        L = Learned(p)
        self.assertEqual(L.items(), [("ok", "baca file a.txt")]); self.assertTrue(L.recovered)
        json.dump([1, 2], open(p, "w"))
        self.assertEqual(Learned(p).items(), [])

    def test_review_remove_search_and_legacy(self):
        self.ai.handle("ajari: cek a => baca file a.txt")
        self.assertIn("cek a", self.ai.handle("daftar pola").text)
        self.assertIn("cek a", self.ai.handle("cari pola baca").text)
        self.assertTrue(self.ai.handle("hapus pola cek a").needs_confirm)
        self.ai.handle("ya"); self.assertEqual(self.ai.learned.items(), [])
        lp = os.path.join(self.d, "legacy.json")
        json.dump({"p1": "baca file x.txt", "p2": {"command": "daftar backup"}, "p3": "hapus file z"}, open(lp, "w"))
        st = import_legacy(lp, self.ai.learned)
        self.assertEqual(st, {"ok": 2, "skipped": 1})


class TestMemory(Base):
    def test_history_edit_delete_privacy(self):
        self.ai.handle("bantuan")
        mid = self.ai.mem.recent()[0][0]
        self.ai.mem.delete_message(mid)
        self.assertTrue(all(m[0] != mid for m in self.ai.mem.recent()))
        self.ai.handle("hapus riwayat"); self.ai.handle("ya")
        self.assertEqual(self.ai.mem.recent(), [])
        self.ai.settings.set("store_history", False)
        self.ai.handle("bantuan"); self.assertEqual(self.ai.mem.recent(), [])
        self.ai.mem.set_pref("a", "1"); self.ai.mem.wipe_all(); self.assertEqual(self.ai.mem.prefs(), [])

    def test_tasks_and_frequent(self):
        self.w("a.txt", "x")
        for _ in range(2): self.ai.handle("baca file a.txt")
        self.assertEqual(self.ai.mem.top_commands()[0][1], 2)
        self.assertEqual(self.ai.mem.tasks()[0][1], "read_file")


class Fake(Provider):
    def __init__(self, ans="jawaban"): self.ans, self.calls = ans, 0
    def ask(self, p): self.calls += 1; return self.ans


class TestExternalAI(Base):
    def enable(self):
        self.ai.settings.set("external_ai_enabled", True); self.ai.settings.set("ai_consent", True)

    def test_disabled_and_no_consent(self):
        self.assertIn("nonaktif", self.ai.handle("ai: halo").text)
        self.ai.settings.set("external_ai_enabled", True)
        self.assertIn("persetujuan", self.ai.handle("ai: halo").text)

    def test_success_and_limit(self):
        self.enable(); f = self.ai.provider = Fake()
        self.ai.settings.set("daily_request_limit", 2)
        self.assertEqual(self.ai.handle("ai: a").text, "jawaban")
        self.ai.handle("ai: b")
        r = self.ai.handle("ai: c")
        self.assertFalse(r.ok); self.assertIn("Batas", r.text); self.assertEqual(f.calls, 2)

    def test_offline_quota_auth_garbage(self):
        self.enable()
        def mk(t): return Gemini("k", transport=t)
        def off(*a): raise urllib.error.URLError("x")
        for tr, kw in [(off, "internet"), (lambda *a: (429, b""), "Kuota"), (lambda *a: (403, b""), "key"),
                       (lambda *a: (200, b"junk"), "dibaca"), (lambda *a: (500, b""), "error")]:
            self.ai.provider = mk(tr)
            r = self.ai.handle("ai: tes")
            self.assertFalse(r.ok); self.assertIn(kw, r.text); self.assertIn("lokal", r.text)

    def test_offline_local_still_works_and_payload_is_question_only(self):
        self.w("a.txt", "isi lokal"); self.enable()
        sent = {}
        def tr(url, data, hdr, to):
            sent.update(url=url, data=data, hdr=hdr); return 200, json.dumps(
                {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}).encode()
        self.ai.provider = Gemini("SECRETKEY", transport=tr)
        self.ai.mem.set_pref("rahasia", "PRIBADI")
        self.assertEqual(self.ai.handle("ai: halo").text, "ok")
        self.assertNotIn(b"PRIBADI", sent["data"]); self.assertNotIn("SECRETKEY", sent["url"])
        self.assertEqual(sent["hdr"]["x-goog-api-key"], "SECRETKEY")
        def off(*a): raise OSError("offline")
        self.ai.provider = Gemini("k", transport=off)
        self.assertFalse(self.ai.handle("ai: halo").ok)
        self.assertIn("isi lokal", self.ai.handle("baca file a.txt").text)

    def test_api_key_not_in_logs_and_file_private(self):
        self.ai.settings.set("api_key", "KEY123")
        self.ai.handle("bantuan")
        self.assertNotIn("KEY123", open(os.path.join(self.d, "logs", "tool_activity.jsonl"), "a+").read())
        if os.name == "posix":
            self.assertEqual(oct(os.stat(os.path.join(self.d, "settings.json")).st_mode)[-3:], "600")


if __name__ == "__main__":
    unittest.main(verbosity=2)
