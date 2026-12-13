"""Malay and Chinese questions over English documents.

The knowledge base is in English, and the scope rules, keyword coverage and
answerability check all compare query words against document text. So instead
of matching a Malay or Chinese question directly, we translate it to English,
run the normal pipeline on the English text, and ask the model to write the
answer in the user's language. Fixed replies (no information / out of scope /
greetings) are localised here.
"""
import re
from typing import Optional

LANGUAGE_NAMES = {"en": "English", "ms": "Bahasa Melayu (Malay)", "zh": "Chinese"}

# Malay function words and common question/property words that are not English words.
MALAY_WORDS = {
    "yang", "dan", "untuk", "saya", "anda", "kami", "berapa", "apakah", "adakah", "bagaimana",
    "bolehkah", "siapa", "kenapa", "mengapa", "bilakah", "dengan", "tidak", "boleh", "perlu",
    "bayar", "sewa", "menyewa", "rumah", "penyewa", "tuan", "tanah", "ini", "itu", "ada",
    "kalau", "jika", "bila", "mana", "notis", "tempoh", "bulan", "tahun", "harga", "berhampiran",
    "dekat", "stesen", "kawasan", "cukai", "pintu", "perjanjian", "penamatan", "awal", "berapakah",
    "di", "ke", "dari", "pada", "akan", "sudah", "belum", "lagi", "juga", "atau", "tentang",
    "mahu", "nak", "hendak", "terima", "kasih", "selamat", "pagi", "petang", "malam", "hai",
}
MALAY_QUESTION_WORDS = {"berapa", "berapakah", "apakah", "adakah", "bagaimana", "bolehkah", "siapa",
                        "kenapa", "mengapa", "bilakah", "hai", "helo"}
CJK = re.compile(r"[㐀-䶿一-鿿]")

LOCALISED = {
    "ms": {
        "admin": "Tiada maklumat berkaitan ditemui. Sila hubungi admin untuk mengemas kini pangkalan data dokumen.",
        "scope": "Chatbot ini hanya menjawab soalan tentang Kuala Lumpur. Sila tanya tentang tempat, perkhidmatan atau hal hartanah di Kuala Lumpur.",
        "hello": "Hai! Saya Pembantu Kuala Lumpur anda. Tanya saya tentang hartanah, penyewaan, kawasan kejiranan, pengangkutan atau kemudahan di KL.",
        "welcome": "Sama-sama.",
        "bye": "Selamat tinggal.",
    },
    "zh": {
        "admin": "未找到相关信息。请联系管理员更新文档数据库。",
        "scope": "本聊天机器人只回答与吉隆坡有关的问题。请询问吉隆坡的地点、服务或房地产事项。",
        "hello": "你好！我是你的吉隆坡助手。可以问我关于吉隆坡的房产、租赁、社区、交通或设施的问题。",
        "welcome": "不客气。",
        "bye": "再见。",
    },
}


def detect_language(text: str) -> str:
    """'zh' for Chinese characters, 'ms' for Malay, otherwise 'en'."""
    t = (text or "").strip()
    if not t:
        return "en"
    if CJK.search(t):
        return "zh"
    words = re.findall(r"[a-zA-Z]+", t.lower())
    if not words:
        return "en"
    hits = [w for w in words if w in MALAY_WORDS]
    if len(hits) >= 2 and len(hits) / len(words) >= 0.25:
        return "ms"
    if len(words) <= 4 and any(w in MALAY_QUESTION_WORDS for w in words):
        return "ms"
    return "en"


class LanguageMixin:
    translate_prompt = (
        "Translate the following {language} text into English.\n"
        "Keep names of places, people and buildings, amounts (RM), dates and clause numbers exactly as written.\n"
        "Output ONLY the English translation on one line, nothing else.\n\n"
        "Text: {text}\n"
        "English:"
    )

    def detect_language(self, text: str) -> str:
        return detect_language(text)

    def _translate_to_english(self, text: str, language: str) -> str:
        """Best effort; returns the original text if the model fails."""
        try:
            raw = self.llm.complete(
                self.translate_prompt.format(language=LANGUAGE_NAMES.get(language, language), text=text)
            ).text
        except Exception as e:
            print(f" [CRAG] Translation failed: {e}")
            return text
        line = next((l.strip() for l in (raw or "").splitlines() if l.strip()), "")
        line = re.sub(r"^(english|translation)\s*:\s*", "", line, flags=re.IGNORECASE).strip().strip('"').strip("'")
        if not line or len(line) > max(400, len(text) * 6) or CJK.search(line):
            return text
        return line

    def language_instruction(self, language: str) -> str:
        if language == "en":
            return ""
        return (
            f"LANGUAGE: The user asked in {LANGUAGE_NAMES[language]}. Write the whole answer in "
            f"{LANGUAGE_NAMES[language]}, keeping names, amounts and clause numbers as in the Context. "
            f"If you must use the fallback message, write it exactly in English."
        )

    def add_language_instruction(self, prompt: str, language: str) -> str:
        instruction = self.language_instruction(language)
        if not instruction:
            return prompt
        marker = "<|end|>\n<|assistant|>"
        if marker in prompt:
            return prompt.replace(marker, f"{instruction}\n{marker}", 1)
        return f"{prompt}\n{instruction}\n"

    def localize_reply(self, text: Optional[str], language: str) -> Optional[str]:
        """Fixed English replies in the user's language; other text unchanged."""
        if text is None or language not in LOCALISED:
            return text
        table = LOCALISED[language]
        stripped = text.strip()
        if stripped == self.ADMIN_UPDATE_MESSAGE:
            return table["admin"]
        if stripped == self.KL_SCOPE_MESSAGE:
            return table["scope"]
        greetings = set(self.STATIC_GREETINGS.values()) | {"Hello! I’m your Kuala Lumpur Assistant. Ask me about property, tenancy, neighbourhoods, transport or amenities in KL."}
        if stripped in greetings:
            if stripped == "You're welcome.":
                return table["welcome"]
            if stripped == "Goodbye.":
                return table["bye"]
            return table["hello"]
        return text

    def is_refusal(self, text: Optional[str]) -> bool:
        """True for the fixed refusals in any supported language."""
        t = (text or "").strip()
        if t in {self.ADMIN_UPDATE_MESSAGE, self.KL_SCOPE_MESSAGE}:
            return True
        return any(t in (table["admin"], table["scope"]) for table in LOCALISED.values())
