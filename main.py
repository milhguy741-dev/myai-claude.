"""MyAI Android UI (Kivy). All intelligence lives in myai.core; this file is presentation only."""
import socket
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.switch import Switch
from kivy.uix.textinput import TextInput
from kivy.utils import platform

from myai.core.actions import Actions, AndroidActions
from myai.core.engine import MyAI

THEMES = {"light": {"bg": (0.97, 0.97, 0.98, 1), "fg": (0.1, 0.1, 0.12, 1), "me": (0.8, 0.9, 1, 1), "ai": (0.9, 0.9, 0.92, 1)},
          "dark": {"bg": (0.07, 0.07, 0.09, 1), "fg": (0.93, 0.93, 0.95, 1), "me": (0.15, 0.3, 0.5, 1), "ai": (0.16, 0.16, 0.19, 1)}}


def is_online():
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=1.5).close()
        return True
    except OSError:
        return False


def lbl(text, fg, **kw):
    w = Label(text=text, color=fg, size_hint_y=None, halign="left", valign="middle", **kw)
    w.bind(width=lambda i, v: setattr(i, "text_size", (v - dp(8), None)))
    w.bind(texture_size=lambda i, v: setattr(i, "height", max(dp(36), v[1] + dp(12))))
    return w


def scroll_list():
    sv, box = ScrollView(), BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4), padding=dp(6))
    box.bind(minimum_height=box.setter("height"))
    sv.add_widget(box)
    return sv, box


class MyAIApp(App):
    title = "MyAI"

    def build(self):
        self.ai = MyAI(self.user_data_dir, actions=AndroidActions() if platform == "android" else Actions())
        t = self.ai.settings.get("theme")
        self.th = THEMES["dark" if t == "dark" else "light"]
        Window.clearcolor = self.th["bg"]
        root = BoxLayout(orientation="vertical")
        self.status = Label(text="", size_hint_y=None, height=dp(28), color=self.th["fg"])
        self.sm = ScreenManager()
        for name, fn in (("chat", self.chat_screen), ("activity", self.activity_screen),
                         ("data", self.data_screen), ("settings", self.settings_screen)):
            s = Screen(name=name)
            s.add_widget(fn())
            self.sm.add_widget(s)
        nav = BoxLayout(size_hint_y=None, height=dp(52))
        for name, text in (("chat", "Chat"), ("activity", "Aktivitas"), ("data", "Memori & Pola"), ("settings", "Pengaturan")):
            nav.add_widget(Button(text=text, on_release=lambda _b, n=name: self.go(n)))
        root.add_widget(self.status)
        root.add_widget(self.sm)
        root.add_widget(nav)
        for n in self.ai.notes:
            self.bubble(n, "ai")
        self.refresh_status()
        return root

    def go(self, name):
        self.sm.current = name
        {"activity": self.fill_activity, "data": self.fill_data, "settings": self.refresh_status}.get(name, lambda: None)()

    def refresh_status(self, *_):
        def work():
            on = is_online()
            ext = self.ai.settings.get("external_ai_enabled")
            msg = "Mode: %s | AI eksternal: %s" % ("online" if on else "offline (fitur lokal aktif)",
                                                   ("aktif" if on else "aktif, butuh internet") if ext else "nonaktif")
            Clock.schedule_once(lambda _dt: setattr(self.status, "text", msg))
        threading.Thread(target=work, daemon=True).start()

    def confirm(self, text, on_yes):
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))
        box.add_widget(Label(text=text))
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        pop = Popup(title="Konfirmasi", content=box, size_hint=(0.85, 0.35))
        row.add_widget(Button(text="Batal", on_release=lambda _b: pop.dismiss()))
        row.add_widget(Button(text="Ya, hapus", on_release=lambda _b: (pop.dismiss(), on_yes())))
        box.add_widget(row)
        pop.open()

    # ---------------- chat
    def chat_screen(self):
        box = BoxLayout(orientation="vertical")
        self.chat_sv, self.chat_box = scroll_list()
        box.add_widget(self.chat_sv)
        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(4), padding=dp(4))
        self.inp = TextInput(multiline=False, hint_text="Ketik perintah… (ketik 'bantuan')")
        self.inp.bind(on_text_validate=self.send)
        row.add_widget(self.inp)
        row.add_widget(Button(text="Kirim", size_hint_x=None, width=dp(80), on_release=self.send))
        box.add_widget(row)
        for _id, role, text in self.ai.mem.recent(30):
            self.bubble(text, "me" if role == "user" else "ai")
        return box

    def bubble(self, text, who):
        w = lbl(text, self.th["fg"])
        w.padding = (dp(8), dp(6))
        self.chat_box.add_widget(w)
        Clock.schedule_once(lambda _dt: setattr(self.chat_sv, "scroll_y", 0), 0.1)

    def send(self, *_):
        text = self.inp.text.strip()
        if not text:
            return
        self.inp.text = ""
        self.bubble("Anda: " + text, "me")

        def work():
            r = self.ai.handle(text)
            Clock.schedule_once(lambda _dt: self.bubble(("MyAI: " if r.ok else "MyAI ⚠: ") + r.text, "ai"))
        threading.Thread(target=work, daemon=True).start()

    # ---------------- activity
    def activity_screen(self):
        self.act_sv, self.act_box = scroll_list()
        return self.act_sv

    def fill_activity(self):
        self.act_box.clear_widgets()
        self.act_box.add_widget(lbl("Aktivitas tool terbaru:", self.th["fg"], bold=True))
        for e in reversed(self.ai.tools.recent_log(25)):
            self.act_box.add_widget(lbl("%s %s — %s" % ("✔" if e["ok"] else "✖", e["tool"], e["msg"]), self.th["fg"]))

    # ---------------- memory & patterns
    def data_screen(self):
        self.data_sv, self.data_box = scroll_list()
        return self.data_sv

    def row(self, text, on_delete):
        r = BoxLayout(size_hint_y=None, height=dp(48))
        r.add_widget(Label(text=text[:60], color=self.th["fg"]))
        r.add_widget(Button(text="Hapus", size_hint_x=None, width=dp(80), on_release=lambda _b: on_delete()))
        self.data_box.add_widget(r)

    def fill_data(self):
        b, fg = self.data_box, self.th["fg"]
        b.clear_widgets()
        b.add_widget(lbl("Pola yang dipelajari", fg, bold=True))
        for k, c in self.ai.learned.items():
            self.row("%s → %s" % (k, c), lambda k=k: (self.ai.learned.remove(k), self.fill_data()))
        b.add_widget(lbl("Preferensi", fg, bold=True))
        for k, v in self.ai.mem.prefs():
            self.row("%s = %s" % (k, v), lambda k=k: (self.ai.mem.delete_pref(k), self.fill_data()))
        b.add_widget(lbl("Riwayat chat (20 terakhir)", fg, bold=True))
        for mid, role, text in self.ai.mem.recent(20):
            self.row("%s: %s" % (role, text), lambda m=mid: (self.ai.mem.delete_message(m), self.fill_data()))
        b.add_widget(Button(text="Hapus SEMUA memori & riwayat", size_hint_y=None, height=dp(48),
                            on_release=lambda _b: self.confirm("Hapus semua memori, preferensi, dan riwayat?",
                                                               lambda: (self.ai.mem.wipe_all(), self.fill_data()))))

    # ---------------- settings
    def settings_screen(self):
        sv, b = scroll_list()
        fg, s = self.th["fg"], self.ai.settings
        b.add_widget(lbl("Pengaturan (bahasa default: Indonesia)", fg, bold=True))
        for key, text in (("external_ai_enabled", "Aktifkan AI eksternal (Gemini, butuh internet)"),
                          ("ai_consent", "Saya setuju: HANYA teks pertanyaan 'ai: …' dikirim ke Google Gemini"),
                          ("store_history", "Simpan riwayat chat"), ("perm_read", "Izin baca file"),
                          ("perm_write", "Izin tulis/ubah file"), ("perm_delete", "Izin hapus file (tetap perlu konfirmasi)"),
                          ("perm_android", "Izin aksi Android (suara, notifikasi)")):
            r = BoxLayout(size_hint_y=None, height=dp(56))
            r.add_widget(lbl(text, fg))
            sw = Switch(active=s.get(key), size_hint_x=None, width=dp(80))
            sw.bind(active=lambda _i, v, k=key: (s.set(k, v), self.refresh_status()))
            r.add_widget(sw)
            b.add_widget(r)
        b.add_widget(lbl("API key Gemini milik Anda (disimpan lokal di penyimpanan privat aplikasi, tidak terenkripsi hardware):", fg))
        self.key_in = TextInput(text=s.get("api_key"), password=True, multiline=False, size_hint_y=None, height=dp(44))
        b.add_widget(self.key_in)
        b.add_widget(Button(text="Simpan API key", size_hint_y=None, height=dp(44),
                            on_release=lambda _b: s.set("api_key", self.key_in.text.strip())))
        b.add_widget(Button(text="Tema: ganti terang/gelap (mulai ulang untuk menerapkan)", size_hint_y=None, height=dp(44),
                            on_release=lambda _b: s.set("theme", "light" if s.get("theme") == "dark" else "dark")))
        b.add_widget(Button(text="Minta izin Android (penyimpanan)", size_hint_y=None, height=dp(44),
                            on_release=lambda _b: self.ask_perms()))
        b.add_widget(Button(text="Cek status online", size_hint_y=None, height=dp(44), on_release=self.refresh_status))
        b.add_widget(lbl("Folder kerja: %s/files" % self.user_data_dir, fg))
        return sv

    def ask_perms(self):
        if platform != "android":
            self.bubble("Izin Android hanya tersedia di perangkat.", "ai")
            return
        from android.permissions import Permission, request_permissions
        request_permissions([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE])


if __name__ == "__main__":
    MyAIApp().run()
