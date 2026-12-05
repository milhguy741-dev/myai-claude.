"""Persistent, user-reviewable command-pattern learning. Never modifies source code."""
import json, os, time
from . import nlu

MAX_PHRASE = 120


class Learned:
    def __init__(self, path):
        self.path, self.data, self.recovered = path, {}, False
        self._load()

    def _load(self):
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("not an object")
        except (OSError, ValueError):
            self._quarantine()
            return
        for k, v in raw.items():  # drop malformed entries individually
            if isinstance(k, str) and isinstance(v, dict) and isinstance(v.get("cmd"), str):
                c = v.get("count", 0)
                self.data[k] = {"cmd": v["cmd"], "count": c if isinstance(c, int) else 0, "ts": v.get("ts", 0)}
            else:
                self.recovered = True

    def _quarantine(self):
        self.recovered = True
        try:
            os.replace(self.path, "%s.corrupt-%d" % (self.path, time.time_ns()))
        except OSError:
            pass

    def save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    @staticmethod
    def key(phrase):
        return nlu.normalize(phrase).lower()

    def lookup(self, norm):
        e = self.data.get(self.key(norm))
        return e["cmd"] if e else None

    def learn(self, phrase, cmd, replace=False):
        """Returns (status, message). status: ok|conflict|builtin|unsafe|invalid|exists"""
        k = self.key(phrase)
        if not k or len(k) > MAX_PHRASE:
            return "invalid", "Frasa kosong atau terlalu panjang."
        if nlu.parse_builtin(k).intent not in nlu.NO_INTENT:
            return "builtin", "Frasa itu sudah menjadi perintah bawaan."
        p = nlu.parse_builtin(cmd)
        if p.intent in nlu.NO_INTENT:
            return "invalid", "Perintah tujuan tidak valid: '%s'." % cmd
        if p.intent in nlu.NON_LEARNABLE:
            return "unsafe", "Perintah berisiko tidak boleh dipelajari otomatis (%s)." % p.intent
        old = self.data.get(k)
        if old and old["cmd"] == cmd:
            return "exists", "Pola sudah ada."
        if old and not replace:
            return "conflict", "Konflik: '%s' sudah dipetakan ke '%s'." % (k, old["cmd"])
        self.data[k] = {"cmd": cmd, "count": 0, "ts": int(time.time())}
        self.save()
        return "ok", "Dipelajari: '%s' -> '%s'." % (k, cmd)

    def search(self, q):
        q = q.lower()
        return [(k, v["cmd"]) for k, v in sorted(self.data.items()) if q in k or q in v["cmd"].lower()]

    def items(self):
        return [(k, v["cmd"]) for k, v in sorted(self.data.items())]

    def remove(self, key):
        k = self.key(key)
        if k in self.data:
            del self.data[k]
            self.save()
            return True
        return False


def import_legacy(path, learned):
    """Best-effort import of an older learned_patterns.json (format NOT verified; tolerant parser)."""
    stats = {"ok": 0, "skipped": 0}
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return stats
    pairs = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, str):
                pairs.append((k, v))
            elif isinstance(v, dict):
                c = next((v[x] for x in ("cmd", "command", "resolved", "target") if isinstance(v.get(x), str)), None)
                pairs.append((k, c))
    elif isinstance(raw, list):
        for v in raw:
            if isinstance(v, dict):
                pairs.append((v.get("phrase") or v.get("pattern"), v.get("cmd") or v.get("command")))
    for ph, c in pairs:
        if isinstance(ph, str) and isinstance(c, str) and learned.learn(ph, c)[0] in ("ok", "exists"):
            stats["ok"] += 1
        else:
            stats["skipped"] += 1
    return stats
