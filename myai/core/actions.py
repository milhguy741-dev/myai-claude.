"""Whitelisted Android actions (speak, notify). Uses plyer on-device; unavailable elsewhere."""


class ActionUnavailable(Exception):
    pass


class Actions:
    def speak(self, text):
        raise ActionUnavailable("Text-to-speech tidak tersedia di platform ini.")

    def notify(self, text):
        raise ActionUnavailable("Notifikasi tidak tersedia di platform ini.")


class AndroidActions(Actions):
    def speak(self, text):
        try:
            from plyer import tts
            tts.speak(text[:500])
        except Exception as e:
            raise ActionUnavailable("TTS gagal: %s" % e)

    def notify(self, text):
        try:
            from plyer import notification
            notification.notify(title="MyAI", message=text[:200])
        except Exception as e:
            raise ActionUnavailable("Notifikasi gagal: %s" % e)
