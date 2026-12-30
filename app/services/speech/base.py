class TTSAdapter:
    name, extension, requires_internet = "base", "mp3", True
    def list_voices(self): raise NotImplementedError      # [{voice_id, language, locale, display_name}]
    def is_available(self): raise NotImplementedError
    def supports_language(self, language):
        return any(v["language"] == language for v in self.list_voices())
    def generate(self, text, language, voice_id, speed, output_path): raise NotImplementedError
