"""Optional external AI providers. Local engine never depends on this module succeeding."""
import json, time, urllib.request, urllib.error


class ProviderError(Exception):
    def __init__(self, kind, msg):
        super().__init__(msg)
        self.kind = kind  # offline | quota | auth | limit | other


class Provider:
    name = "base"

    def ask(self, prompt):
        raise NotImplementedError


def _urllib_transport(url, data, headers, timeout):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Gemini(Provider):
    name = "gemini"

    def __init__(self, api_key, model="gemini-2.0-flash", transport=None, timeout=20):
        self.key, self.model, self.timeout = api_key, model, timeout
        self.transport = transport or _urllib_transport

    def ask(self, prompt):
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % self.model
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
        hdr = {"Content-Type": "application/json", "x-goog-api-key": self.key}
        try:
            status, raw = self.transport(url, body, hdr, self.timeout)
        except (OSError, TimeoutError) as e:
            raise ProviderError("offline", "Tidak ada koneksi internet (%s)." % type(e).__name__)
        if status == 429:
            raise ProviderError("quota", "Kuota API habis / terlalu banyak permintaan.")
        if status in (400, 401, 403):
            raise ProviderError("auth", "API key ditolak atau permintaan tidak valid (HTTP %d)." % status)
        if status != 200:
            raise ProviderError("other", "Layanan AI error (HTTP %d)." % status)
        try:
            return json.loads(raw)["candidates"][0]["content"]["parts"][0]["text"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("other", "Respons AI tidak dapat dibaca.")


class Usage:
    """Daily request/character caps stored locally (spending safeguard)."""

    def __init__(self, path):
        self.path = path

    def _load(self):
        today = time.strftime("%Y-%m-%d")
        try:
            with open(self.path) as f:
                d = json.load(f)
            if d.get("date") == today:
                return d
        except (OSError, ValueError):
            pass
        return {"date": today, "requests": 0, "chars": 0}

    def check(self, nchars, max_req, max_chars):
        d = self._load()
        if d["requests"] >= max_req or d["chars"] + nchars > max_chars:
            raise ProviderError("limit", "Batas pemakaian harian tercapai (%d/%d permintaan)." % (d["requests"], max_req))

    def record(self, nchars):
        d = self._load()
        d["requests"] += 1
        d["chars"] += nchars
        with open(self.path, "w") as f:
            json.dump(d, f)

    def snapshot(self):
        return self._load()
