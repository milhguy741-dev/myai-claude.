import json, os

DEFAULTS = {"language": "id", "theme": "system", "store_history": True, "external_ai_enabled": False,
            "ai_consent": False, "api_key": "", "ai_model": "gemini-2.0-flash",
            "daily_request_limit": 20, "daily_char_limit": 20000,
            "perm_read": True, "perm_write": True, "perm_delete": True, "perm_android": True}


class Settings:
    def __init__(self, path):
        self.path, self.d = path, dict(DEFAULTS)
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                self.d.update({k: v for k, v in raw.items() if k in DEFAULTS and type(v) == type(DEFAULTS[k])})
        except (OSError, ValueError):
            pass

    def get(self, k):
        return self.d[k]

    def set(self, k, v):
        if k not in DEFAULTS or type(v) != type(DEFAULTS[k]):
            raise ValueError("pengaturan tidak valid: %s" % k)
        self.d[k] = v
        self.save()

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.d, f, indent=1)
        try:
            os.chmod(tmp, 0o600)  # API key lives here: app-private storage, owner-only
        except OSError:
            pass
        os.replace(tmp, self.path)

    def permissions(self):
        return {p for p in ("read", "write", "delete", "android") if self.d["perm_" + p]}
