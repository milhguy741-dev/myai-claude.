"""Sandboxed tool system. No shell execution. Every tool: validation, permission check, logging."""
import filecmp, fnmatch, json, os, shutil, time
from .actions import ActionUnavailable

MAX_READ = 1_000_000
MAX_SHOW = 4000
MAX_HITS = 50


class ToolError(Exception):
    pass


# name -> (permission, destructive)
SPEC = {"read_file": ("read", False), "list_dir": ("read", False), "search_files": ("read", False),
        "search_content": ("read", False), "compare_dirs": ("read", False), "list_backups": ("read", False),
        "create_file": ("write", False), "append_file": ("write", False), "replace_text": ("write", False),
        "backup": ("write", False), "delete_file": ("delete", True),
        "list_patterns": (None, False), "search_patterns": (None, False), "forget_pattern": (None, True),
        "speak": ("android", False), "notify": ("android", False)}


class Toolbox:
    def __init__(self, roots, backup_dir, log_path, permissions, learned=None, actions=None):
        self.roots = [os.path.realpath(r) for r in roots]
        self.backup_dir, self.log_path = backup_dir, log_path
        self.permissions = permissions  # callable -> set
        self.learned, self.actions = learned, actions
        os.makedirs(backup_dir, exist_ok=True)
        os.makedirs(os.path.dirname(log_path), exist_ok=True)

    # ---- infrastructure
    def resolve(self, path, must_exist=True):
        if not isinstance(path, str) or not path or "\x00" in path:
            raise ToolError("Path tidak valid.")
        p = path if os.path.isabs(path) else os.path.join(self.roots[0], path)
        real = os.path.realpath(p)
        if not any(real == r or real.startswith(r + os.sep) for r in self.roots):
            raise ToolError("Akses ditolak: di luar folder yang diizinkan.")
        if must_exist and not os.path.exists(real):
            raise ToolError("Tidak ditemukan: %s" % path)
        return real

    def _log(self, name, args, ok, msg):
        safe = {k: (len(v) if k in ("text", "old", "new") and isinstance(v, str) else v) for k, v in args.items()}
        with open(self.log_path, "a", encoding="utf-8") as f:  # never logs file contents or API keys
            f.write(json.dumps({"ts": time.time(), "tool": name, "args": safe, "ok": ok, "msg": msg[:120]},
                               ensure_ascii=False) + "\n")

    def recent_log(self, n=20):
        try:
            with open(self.log_path, encoding="utf-8") as f:
                return [json.loads(l) for l in f.readlines()[-n:]]
        except (OSError, ValueError):
            return []

    def run(self, name, **args):
        if name not in SPEC:
            raise ToolError("Tool tidak dikenal: %s" % name)
        perm = SPEC[name][0]
        try:
            if perm and perm not in self.permissions():
                raise ToolError("Izin '%s' dimatikan di Pengaturan." % perm)
            out = getattr(self, "t_" + name)(**args)
            self._log(name, args, True, "ok")
            return out
        except ToolError as e:
            self._log(name, args, False, str(e))
            raise
        except (OSError, ValueError, TypeError, ActionUnavailable) as e:
            self._log(name, args, False, str(e))
            raise ToolError("Gagal: %s" % e)

    def _backup(self, real):
        dst = os.path.join(self.backup_dir, "%s.%d.bak" % (os.path.basename(real.rstrip(os.sep)), time.time_ns()))
        (shutil.copytree if os.path.isdir(real) else shutil.copy2)(real, dst)
        return dst

    @staticmethod
    def _text(real):
        if os.path.isdir(real):
            raise ToolError("Itu folder, bukan file.")
        if os.path.getsize(real) > MAX_READ:
            raise ToolError("File terlalu besar (>1 MB).")
        try:
            with open(real, encoding="utf-8") as f:
                return f.read()
        except UnicodeDecodeError:
            raise ToolError("Bukan file teks UTF-8.")

    # ---- tools
    def t_read_file(self, path):
        s = self._text(self.resolve(path))
        return s if len(s) <= MAX_SHOW else s[:MAX_SHOW] + "\n...[dipotong, %d karakter]" % len(s)

    def t_list_dir(self, path="."):
        real = self.resolve(path)
        if not os.path.isdir(real):
            raise ToolError("Bukan folder.")
        names = sorted(n + ("/" if os.path.isdir(os.path.join(real, n)) else "") for n in os.listdir(real))
        return "\n".join(names[:200]) or "(kosong)"

    def t_search_files(self, q, dir="."):
        base, hits = self.resolve(dir), []
        pat = q if any(c in q for c in "*?") else "*%s*" % q
        for dp, _, fs in os.walk(base):
            for f in fs:
                if fnmatch.fnmatch(f.lower(), pat.lower()):
                    hits.append(os.path.relpath(os.path.join(dp, f), base))
                    if len(hits) >= MAX_HITS:
                        return "\n".join(hits) + "\n...(dibatasi %d hasil)" % MAX_HITS
        return "\n".join(sorted(hits)) or "Tidak ada hasil."

    def t_search_content(self, q, dir="."):
        base, hits, ql = self.resolve(dir), [], q.lower()
        for dp, _, fs in os.walk(base):
            for f in fs:
                p = os.path.join(dp, f)
                try:
                    if os.path.getsize(p) > MAX_READ:
                        continue
                    with open(p, encoding="utf-8") as fh:
                        for i, line in enumerate(fh, 1):
                            if ql in line.lower():
                                hits.append("%s:%d: %s" % (os.path.relpath(p, base), i, line.strip()[:80]))
                                if len(hits) >= MAX_HITS:
                                    return "\n".join(hits)
                except (OSError, UnicodeDecodeError):
                    continue
        return "\n".join(hits) or "Tidak ada hasil."

    def t_create_file(self, path, text=""):
        real = self.resolve(path, must_exist=False)
        if os.path.exists(real):
            raise ToolError("File sudah ada; gunakan perintah edit.")
        os.makedirs(os.path.dirname(real), exist_ok=True)
        with open(real, "w", encoding="utf-8") as f:
            f.write(text)
        return "File dibuat: %s" % path

    def t_append_file(self, path, text):
        real = self.resolve(path)
        self._text(real)
        b = self._backup(real)
        with open(real, "a", encoding="utf-8") as f:
            f.write(("\n" if os.path.getsize(real) else "") + text)
        return "Teks ditambahkan. Backup: %s" % os.path.basename(b)

    def t_replace_text(self, path, old, new):
        real = self.resolve(path)
        s = self._text(real)
        n = s.count(old)
        if n == 0:
            raise ToolError("Teks '%s' tidak ditemukan." % old)
        b = self._backup(real)
        with open(real, "w", encoding="utf-8") as f:
            f.write(s.replace(old, new))
        return "%d penggantian. Backup: %s" % (n, os.path.basename(b))

    def t_delete_file(self, path):
        real = self.resolve(path)
        if os.path.isdir(real):
            raise ToolError("Hanya file yang bisa dihapus.")
        b = self._backup(real)
        os.remove(real)
        return "File dihapus (backup: %s)." % os.path.basename(b)

    def t_backup(self, path):
        return "Backup dibuat: %s" % os.path.basename(self._backup(self.resolve(path)))

    def t_list_backups(self):
        return "\n".join(sorted(os.listdir(self.backup_dir))[-50:]) or "(belum ada backup)"

    def t_compare_dirs(self, a, b):
        ra, rb = self.resolve(a), self.resolve(b)

        def rel(d):
            return {os.path.relpath(os.path.join(dp, f), d) for dp, _, fs in os.walk(d) for f in fs}
        if not (os.path.isdir(ra) and os.path.isdir(rb)):
            raise ToolError("Keduanya harus folder.")
        fa, fb = rel(ra), rel(rb)
        diff = sorted(f for f in fa & fb if not filecmp.cmp(os.path.join(ra, f), os.path.join(rb, f), shallow=False))
        lines = ["Hanya di %s: %s" % (a, ", ".join(sorted(fa - fb)) or "-"),
                 "Hanya di %s: %s" % (b, ", ".join(sorted(fb - fa)) or "-"),
                 "Isi berbeda: %s" % (", ".join(diff) or "-")]
        return "\n".join(lines)

    def t_list_patterns(self):
        return "\n".join("%s -> %s" % kv for kv in self.learned.items()) or "(belum ada pola)"

    def t_search_patterns(self, q):
        return "\n".join("%s -> %s" % kv for kv in self.learned.search(q)) or "Tidak ada pola cocok."

    def t_forget_pattern(self, q):
        return "Pola dihapus." if self.learned.remove(q) else "Pola tidak ditemukan."

    def t_speak(self, text):
        self.actions.speak(text)
        return "Mengucapkan."

    def t_notify(self, text):
        self.actions.notify(text)
        return "Notifikasi dikirim."
