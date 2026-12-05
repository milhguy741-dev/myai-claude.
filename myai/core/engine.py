"""MyAI engine: local-first command handling, confirmation, learning, memory, optional external AI."""
import os
from dataclasses import dataclass
from . import nlu
from .actions import Actions
from .learning import Learned
from .memory import Memory
from .providers import Gemini, ProviderError, Usage
from .settings import Settings
from .tools import SPEC, ToolError, Toolbox

YES = {"ya", "iya", "y", "ok", "oke", "lanjut", "yakin", "yes"}
NO = {"tidak", "batal", "no", "n", "jangan", "cancel"}
HELP = ("Perintah contoh:\n- baca file catatan.txt\n- lihat isi folder .\n- cari file laporan di docs\n"
        "- cari teks kata di .\n- buat file a.txt isi halo\n- tambahkan \"baris\" ke a.txt\n"
        "- ganti \"lama\" dengan \"baru\" di a.txt\n- bandingkan folder a dan b\n- backup a.txt / daftar backup\n"
        "- hapus file a.txt (perlu konfirmasi)\n- ajari: frasa => perintah\n- daftar pola / hapus pola frasa\n"
        "- ingat nama adalah Budi / lihat memori\n- ucapkan halo / notifikasi: teks\n- ai: pertanyaan (opsional, perlu internet)")


@dataclass
class Response:
    text: str
    ok: bool = True
    needs_confirm: bool = False
    intent: str = ""


class MyAI:
    def __init__(self, data_dir, roots=None, provider=None, actions=None):
        self.dir = data_dir
        for sub in ("logs", "backups", "files"):
            os.makedirs(os.path.join(data_dir, sub), exist_ok=True)
        self.settings = Settings(os.path.join(data_dir, "settings.json"))
        self.mem = Memory(os.path.join(data_dir, "memory.db"))
        self.learned = Learned(os.path.join(data_dir, "learned_patterns.json"))
        self.usage = Usage(os.path.join(data_dir, "ai_usage.json"))
        self.provider = provider
        self.tools = Toolbox(roots or [os.path.join(data_dir, "files")], os.path.join(data_dir, "backups"),
                             os.path.join(data_dir, "logs", "tool_activity.jsonl"), self.settings.permissions,
                             self.learned, actions or Actions())
        self.pending = None
        self._last_unknown = None
        self.notes = ["Data pola rusak dipulihkan; berkas lama dikarantina."] if self.learned.recovered else []

    def handle(self, text):
        raw = (text or "").strip()
        keep = self.settings.get("store_history")
        if keep and raw:
            self.mem.add_message("user", raw)
        r = self._handle(raw)
        if keep and r.intent != "clear_history":
            self.mem.add_message("assistant", r.text)
        return r

    def _handle(self, raw):
        low = raw.lower().rstrip(".! ")
        if self.pending:
            pend, self.pending = self.pending, None
            if low in YES:
                return self._confirmed(pend)
            if low in NO:
                return Response("Dibatalkan.")
        p = nlu.parse(raw, self.learned)
        it = p.intent
        if it == "empty":
            return Response("Silakan ketik perintah. Ketik 'bantuan'.", False, intent=it)
        if it == "unknown":
            self._last_unknown = nlu.normalize(raw)
            return Response("Saya belum mengerti perintah itu. Jalankan perintah yang benar; setelah berhasil saya akan "
                            "menawarkan untuk mempelajarinya. Ketik 'bantuan' untuk contoh.", False, intent=it)
        if it == "clarify":
            return Response(p.message, False, intent=it)
        if it == "help":
            return Response(HELP, intent=it)
        if it == "teach":
            st, msg = self.learned.learn(p.args["phrase"], p.args["cmd"])
            return Response(msg, st in ("ok", "exists"), intent=it)
        if it == "ask_ai":
            return self._ask_ai(p.args["q"])
        if it == "remember":
            self.mem.set_pref(p.args["k"].lower(), p.args["v"])
            return Response("Diingat: %s = %s" % (p.args["k"].lower(), p.args["v"]), intent=it)
        if it == "show_memory":
            prefs = "\n".join("%s = %s" % kv for kv in self.mem.prefs()) or "(kosong)"
            top = "\n".join("%s (%dx)" % c for c in self.mem.top_commands()) or "(belum ada)"
            return Response("Preferensi:\n%s\n\nPerintah sering dipakai:\n%s" % (prefs, top), intent=it)
        if it == "clear_history" or it in nlu.DESTRUCTIVE:
            self.pending = {"kind": "tool", "name": it, "args": p.args, "raw": raw}
            what = {"clear_history": "seluruh riwayat chat", "delete_file": "file '%s'" % p.args.get("path"),
                    "forget_pattern": "pola '%s'" % p.args.get("q")}[it]
            return Response("Yakin menghapus %s? Balas 'ya' atau 'batal'." % what, True, True, it)
        if it in SPEC:
            return self._run(it, p.args, raw, p.source)
        return Response("Perintah tidak didukung.", False, intent=it)

    def _confirmed(self, pend):
        if pend["kind"] == "learn":
            st, msg = self.learned.learn(pend["phrase"], pend["cmd"])
            return Response(msg, st in ("ok", "exists"))
        if pend["name"] == "clear_history":
            self.mem.clear_messages()
            return Response("Riwayat chat dihapus.", intent="clear_history")
        return self._run(pend["name"], pend["args"], pend["raw"], "rule")

    def _run(self, name, args, raw, source):
        try:
            out = self.tools.run(name, **args)
        except ToolError as e:
            self.mem.log_task(name, False, str(e))
            return Response(str(e), False, intent=name)
        self.mem.log_task(name, True, out.splitlines()[0] if out else "")
        self.mem.bump(nlu.normalize(raw))
        resp = Response(out, True, intent=name)
        if self._last_unknown and source == "rule" and name not in ("list_patterns", "search_patterns", "forget_pattern"):
            self.pending = {"kind": "learn", "phrase": self._last_unknown, "cmd": raw}
            resp.text += "\n\nMau saya pelajari '%s' sebagai '%s'? (ya/tidak)" % (self._last_unknown, raw)
            resp.needs_confirm = True
            self._last_unknown = None
        return resp

    def _ask_ai(self, q):
        s = self.settings
        if not s.get("external_ai_enabled"):
            return Response("AI eksternal nonaktif (opsional). Aktifkan di Pengaturan. Perintah lokal tetap berfungsi.", False)
        if not s.get("ai_consent"):
            return Response("Butuh persetujuan Anda: HANYA teks pertanyaan ini yang dikirim ke penyedia AI "
                            "(tanpa file/memori). Setujui di Pengaturan.", False)
        if not s.get("api_key") and self.provider is None:
            return Response("API key belum diisi (Pengaturan).", False)
        try:
            self.usage.check(len(q), s.get("daily_request_limit"), s.get("daily_char_limit"))
            prov = self.provider or Gemini(s.get("api_key"), s.get("ai_model"))
            ans = prov.ask(q)
            self.usage.record(len(q))
            return Response(ans, True, intent="ask_ai")
        except ProviderError as e:
            hint = " (butuh internet)" if e.kind == "offline" else ""
            return Response("AI eksternal gagal%s: %s Fitur lokal tetap tersedia." % (hint, e), False, intent="ask_ai")
