"""Local natural-language understanding (Indonesian + English), rule based, no external AI."""
import re
from dataclasses import dataclass, field

FILLERS = sorted(["tolong", "mohon", "bisakah", "bisa", "coba", "dong", "deh", "ya", "kak",
                  "silakan", "minta", "please"], key=len, reverse=True)
_F = "|".join(FILLERS)
_LEAD = re.compile(r"^(?:%s)\b[\s,]*" % _F, re.I)
_TRAIL = re.compile(r"[\s,]*\b(?:%s)\b[\s.!?]*$" % _F, re.I)

DESTRUCTIVE = {"delete_file", "forget_pattern", "clear_history"}
NON_LEARNABLE = DESTRUCTIVE | {"teach", "ask_ai", "remember"}
NO_INTENT = {"unknown", "clarify", "empty"}

P = r"""(?:"[^"]+"|'[^']+'|\S+)"""


def g(n):
    return "(?P<%s>%s)" % (n, P)


def unq(s):
    s = s.strip()
    return s[1:-1] if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'" else s


def normalize(text):
    t = (text or "").strip()
    for _ in range(6):
        n = re.sub(r"(?<=\S)[.!?]+$", "", _TRAIL.sub("", _LEAD.sub("", t)).strip()).strip()
        if n == t:
            break
        t = n
    return re.sub(r"\s+", " ", t)


RULES = [
    ("teach", r"ajari\s*:?\s*(?P<phrase>.+?)\s*(?:=>|->)\s*(?P<cmd>.+)"),
    ("ask_ai", r"(?:tanya\s+ai|ai)\s*:\s*(?P<q>.+)"),
    ("help", r"(?:bantuan|help|menu)"),
    ("list_backups", r"(?:daftar|lihat|list)\s+(?:semua\s+)?backup"),
    ("backup", r"(?:backup|cadangkan|buat\s+backup(?:\s+dari)?)\s+(?:file\s+|folder\s+)?" + g("path")),
    ("list_patterns", r"(?:daftar|lihat|list)\s+(?:pola|pattern)"),
    ("search_patterns", r"cari\s+(?:pola|pattern)\s+(?P<q>.+)"),
    ("forget_pattern", r"(?:hapus|lupakan)\s+(?:pola|pattern)\s+(?P<q>.+)"),
    ("clear_history", r"hapus\s+(?:riwayat|history)(?:\s+chat)?"),
    ("show_memory", r"(?:lihat|tampilkan|daftar)\s+(?:memori|preferensi)"),
    ("speak", r"(?:ucapkan|katakan|bacakan\s+dengan\s+suara)\s+(?P<text>.+)"),
    ("notify", r"(?:notifikasi|beri\s+notifikasi)\s*:?\s*(?P<text>.+)"),
    ("compare_dirs", r"(?:bandingkan|compare)\s+(?:folder\s+|direktori\s+)?" + g("a") +
     r"\s+(?:dan|dengan|and|vs|ke)\s+" + g("b")),
    ("replace_text", r"(?:ganti|ubah|replace)\s+" + g("old") + r"\s+(?:dengan|jadi|menjadi|with)\s+" +
     g("new") + r"\s+(?:di|pada|in)\s+(?:file\s+)?" + g("path")),
    ("append_file", r"(?:tambah(?:kan)?|append)\s+(?P<text>\"[^\"]+\"|'[^']+')\s+(?:ke|di|to)\s+(?:file\s+)?" + g("path")),
    ("create_file", r"(?:buat(?:kan)?|create|bikin)\s+file\s+(?:baru\s+)?" + g("path") +
     r"(?:\s+(?:isi(?:nya)?|berisi|dengan\s+isi|content)\s+(?P<text>.+))?"),
    ("delete_file", r"(?:hapus|delete|remove)\s+(?:file\s+)?" + g("path")),
    ("search_content", r"(?:cari|search|find)\s+(?:teks|kata|isi|text)\s+" + g("q") +
     r"(?:\s+(?:di|dalam|in)\s+(?:folder\s+)?" + g("dir") + r")?"),
    ("search_files", r"(?:cari|temukan|search|find)\s+(?:file\s+)?" + g("q") +
     r"(?:\s+(?:di|dalam|in)\s+(?:folder\s+|direktori\s+)?" + g("dir") + r")?"),
    ("list_dir", r"(?:(?:tampilkan|lihat|daftar|list)\s+)?(?:isi\s+)?(?:folder|direktori|dir|ls)(?:\s+" + g("path") + r")?"),
    ("list_dir", r"(?:daftar|list|tampilkan|lihat)\s+(?:semua\s+)?file(?:\s+(?:di|dalam))?(?:\s+(?:folder\s+)?" + g("path") + r")?"),
    ("read_file", r"(?:baca(?:kan)?|buka|read|cat|show|tampilkan|lihat)\s+(?:isi\s+)?(?:file\s+)?" + g("path")),
    ("remember", r"ingat(?:\s+bahwa)?\s*:?\s*(?P<k>\w+)\s*(?:=|adalah)\s*(?P<v>.+)"),
]
_COMPILED = [(n, re.compile(r, re.I | re.S)) for n, r in RULES]
_CLARIFY = re.compile(r"(?P<v>baca\w*|buka|lihat|tampilkan|hapus|cari|temukan|edit|ubah|buat\w*|bikin|ganti|"
                      r"tambah\w*|bandingkan|compare|backup|cadangkan|ingat|ucapkan|katakan)\b.*", re.I | re.S)
EXAMPLES = {"baca": "baca file catatan.txt", "buka": "buka file catatan.txt", "lihat": "lihat isi folder docs",
            "tampilkan": "tampilkan isi file catatan.txt", "hapus": "hapus file lama.txt",
            "cari": "cari file laporan di docs", "temukan": "temukan file laporan",
            "edit": 'ganti "lama" dengan "baru" di catatan.txt', "ubah": 'ganti "lama" dengan "baru" di catatan.txt',
            "ganti": 'ganti "lama" dengan "baru" di catatan.txt', "buat": "buat file baru.txt isi halo",
            "bikin": "buat file baru.txt isi halo", "tambah": 'tambahkan "teks" ke catatan.txt',
            "bandingkan": "bandingkan folder a dan b", "compare": "bandingkan folder a dan b",
            "backup": "backup catatan.txt", "cadangkan": "backup catatan.txt",
            "ingat": "ingat nama adalah Budi", "ucapkan": "ucapkan halo", "katakan": "ucapkan halo"}
_KEYWORDS = {"file", "folder", "direktori", "teks", "kata", "isi", "text"}


@dataclass
class Parsed:
    intent: str
    args: dict = field(default_factory=dict)
    source: str = "rule"
    message: str = ""


def parse_builtin(text):
    n = normalize(text)
    if not n:
        return Parsed("empty")
    for name, rx in _COMPILED:
        m = rx.fullmatch(n)
        if not m:
            continue
        args = {k: unq(v) for k, v in m.groupdict().items() if v is not None}
        if any(v.lower() in _KEYWORDS for k, v in args.items() if k in ("path", "q", "dir", "a", "b")):
            break  # e.g. "baca file" with no name -> ambiguous
        if name == "list_dir":
            args.setdefault("path", ".")
        return Parsed(name, args)
    m = _CLARIFY.fullmatch(n)
    if m:
        v = m.group("v").lower()
        ex = next((e for k, e in EXAMPLES.items() if v.startswith(k)), "bantuan")
        return Parsed("clarify", message="Perintah '%s' kurang lengkap atau ambigu. Contoh: %s" % (v, ex))
    return Parsed("unknown")


def parse(text, learned=None):
    p = parse_builtin(text)
    if p.intent in NO_INTENT and learned is not None:
        canon = learned.lookup(normalize(text))
        if canon:
            q = parse_builtin(canon)
            if q.intent not in NO_INTENT:
                q.source = "learned"
                return q
    return p
