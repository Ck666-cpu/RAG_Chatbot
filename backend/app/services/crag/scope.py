"""What is in scope (Kuala Lumpur), greetings, names and fixed replies.

Part of CRAGService (see app/services/crag_service.py); methods use `self`
for helpers defined in the sibling mixins.
"""
from typing import Dict, Any, Optional
import re


class ScopeMixin:
    ADMIN_UPDATE_MESSAGE = "No relevant information found. Please contact admin to update documents database."

    KL_SCOPE_MESSAGE = "This chatbot answers questions about Kuala Lumpur only. Please ask about a place, service or property matter within Kuala Lumpur."

    DIRECT_ANSWER_CONFIDENCE = 1.0

    KL_LOCATION_TERMS = {
        "kuala lumpur", "kl", "setapak", "wangsa maju", "sentul", "kepong", "segambut",
        "mont kiara", "sri hartamas", "desa petaling", "kuchai lama", "old klang road",
        "okr", "oug", "bangsar", "bangsar south", "brickfields", "bukit jalil",
        "sri petaling", "cheras", "ampang hilir", "jalan ipoh", "klcc", "bukit bintang",
        "pudu", "chan sow lin", "titiwangsa", "sungai besi", "pandan indah",
        "pandan jaya", "damansara heights", "jalan tun razak", "jalan ampang",
        "kampung baru", "kg baru", "taman desa", "desa pandan", "maluri", "cochrane",
        "publika", "dutamas", "jinjang", "kepong baru", "bandar menjalara",
        "jalan kuching", "sentul west", "sentul east", "bandar tun razak",
        "bandar sri permaisuri", "alam damai", "tasik permaisuri", "setiawangsa",
        "jelatek", "pwtc", "putra world trade centre", "kl sentral", "federal hill",
        "happy garden"
    }

    NON_KL_LOCATION_TERMS = {
        "johor", "johor bahru", "jb", "penang", "georgetown", "selangor", "shah alam",
        "petaling jaya", "pj", "puchong", "cyberjaya", "putrajaya", "kajang", "klang",
        "seremban", "melaka", "malacca", "ipoh", "perak", "kedah", "perlis",
        "terengganu", "kelantan", "pahang", "sabah", "sarawak", "labuan",
        "negeri sembilan", "kota kinabalu", "kk", "kuching", "miri", "nilai",
        "rawang", "ampang jaya", "selayang", "gombak", "sunway", "bandar sunway",
        "damansara", "ara damansara", "kota damansara", "semenyih", "subang jaya"
    }

    DOMAIN_TERMS = {
        "property", "real estate", "tenancy", "tenant", "landlord", "rent", "rental",
        "lease", "agreement", "contract", "deposit", "security deposit", "earnest deposit",
        "booking fee", "termination", "eviction", "notice", "premises", "maintenance",
        "utilities", "inspection", "renewal", "sublet", "sublease", "occupancy",
        "arrears", "late fee", "rights", "obligation", "clause", "condo", "condominium",
        "apartment", "house", "landed", "commercial", "office", "shoplot", "sale",
        "purchase", "spa", "mot", "title", "strata title", "individual title",
        "valuation", "market value", "loan", "mortgage", "financing", "agent fee",
        "commission", "quit rent", "cukai tanah", "assessment", "cukai pintu",
        "developer", "subsale", "ownership", "transfer"
    }

    # Kuala Lumpur topics beyond real estate. Questions about these are in scope and
    # answered from the uploaded documents (e.g. neighbourhood or transport guides).
    KL_TOPIC_TERMS = {
        "lrt", "mrt", "monorail", "ktm", "komuter", "brt", "rapidkl", "rapid kl", "bus", "train",
        "station", "transport", "public transport", "commute", "traffic", "highway", "toll",
        "parking", "airport", "klia", "grab", "taxi", "school", "international school",
        "university", "college", "hospital", "clinic", "mall", "shopping", "market", "pasar",
        "park", "lake", "museum", "mosque", "temple", "church", "attraction", "tourist",
        "food", "restaurant", "hawker", "cafe", "neighbourhood", "neighborhood", "area",
        "district", "township", "amenities", "facilities", "safety", "crime", "flood",
        "dbkl", "city hall", "council", "population", "weather", "climate", "cost of living",
        "utilities", "tnb", "water", "internet", "fibre", "postcode", "zip code",
        "landmark", "tower", "petronas", "klcc", "merdeka", "golden triangle",
    }

    STATIC_GREETINGS = {
        "hello": "Hello! I’m your Kuala Lumpur Assistant. Ask me about property, tenancy, neighbourhoods, transport or amenities in KL.",
        "hi": "Hello! I’m your Kuala Lumpur Assistant. Ask me about property, tenancy, neighbourhoods, transport or amenities in KL.",
        "hey": "Hello! I’m your Kuala Lumpur Assistant. Ask me about property, tenancy, neighbourhoods, transport or amenities in KL.",
        "good morning": "Hello! I’m your Kuala Lumpur Assistant. Ask me about property, tenancy, neighbourhoods, transport or amenities in KL.",
        "good afternoon": "Hello! I’m your Kuala Lumpur Assistant. Ask me about property, tenancy, neighbourhoods, transport or amenities in KL.",
        "good evening": "Hello! I’m your Kuala Lumpur Assistant. Ask me about property, tenancy, neighbourhoods, transport or amenities in KL.",
        "thanks": "You're welcome.",
        "thank you": "You're welcome.",
        "bye": "Goodbye.",
    }

    def _normalize_query(self, query: str) -> str:
        q = (query or "").lower()
        q = q.replace("should included", "should be included")
        q = q.replace("what include", "what is included")
        q = q.replace("where is kfc is", "where is")
        q = q.replace("mentakap", "mentakab")
        q = re.sub(r"\s+", " ", q)
        return q.strip()

    def _looks_domain_related(self, query: str) -> bool:
        q = (query or "").lower()
        if self._contains_any_term(q, self.DOMAIN_TERMS):
            return True
        # wider scope: any question about a KL place, or a KL topic asked without
        # naming a place outside KL
        if self._is_kl_related_location(q):
            return True
        return self._contains_any_term(q, self.KL_TOPIC_TERMS) and not self._is_explicitly_non_kl_location(q)

    def _is_out_of_kl_scope(self, query: str) -> bool:
        """A question that names a place outside KL and none inside it."""
        return self._is_explicitly_non_kl_location(query)

    def _contains_any_term(self, text: str, terms) -> bool:
        normalized = f" {(text or '').lower()} "
        for term in terms:
            term = str(term).strip().lower()
            if not term:
                continue
            if len(term) <= 3 or " " in term or term in {"kl", "pj", "jb", "ttdi", "okr", "oug", "pwtc"}:
                if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", normalized):
                    return True
            elif term in normalized:
                return True
        return False

    def _is_kl_related_location(self, query: str) -> bool:
        q = (query or "").lower()
        return self._contains_any_term(q, self.KL_LOCATION_TERMS)

    def _is_explicitly_non_kl_location(self, query: str) -> bool:
        q = (query or "").lower()
        if self._is_kl_related_location(q):
            return False
        return self._contains_any_term(q, self.NON_KL_LOCATION_TERMS)

    def _is_scope_help_query(self, query: str) -> bool:
        q = (query or "").lower().strip()
        patterns = {
            "scope", "what can you do", "what questions can i ask",
            "how do i use this chatbot", "what is your scope", "what do you cover",
            "how should i use this chatbot", "what kind of questions can i ask"
        }
        return self._contains_any_term(q, patterns)

    def _static_greeting_reply(self, query: str) -> str:
        normalized = (query or "").lower().strip().strip("!.? ")
        if normalized in self.STATIC_GREETINGS:
            return self.STATIC_GREETINGS[normalized]
        # longest prefix first so "thank you so much" matches "thank you", not "thanks"
        for key in sorted(self.STATIC_GREETINGS, key=len, reverse=True):
            if normalized.startswith(key + " "):
                return self.STATIC_GREETINGS[key]
        return "Hello! I’m your Kuala Lumpur Assistant. Ask me about property, tenancy, neighbourhoods, transport or amenities in KL."

    def _safe_session_acknowledgement(self, query: str, user_name: str = "") -> str:
        display_name = user_name.strip()
        if not display_name:
            extracted = self._extract_name(query)
            if extracted:
                display_name = extracted
        return f"Got it, {display_name}." if display_name else "Got it."

    def _handle_session(self, query: str, result_template: Dict[str, Any]) -> str:
        extracted_name = self._extract_name(query)
        if extracted_name:
            result_template["session_updates"] = {"user_name": extracted_name}
            return f"Got it, {extracted_name}."
        return "Got it."

    _NOT_A_NAME = {
        "looking", "trying", "asking", "wondering", "interested", "planning", "going", "not",
        "a", "an", "the", "here", "new", "renting", "buying", "selling", "staying", "moving",
        "confused", "sure", "tenant", "landlord", "agent", "owner", "buyer", "seller", "staff",
        "admin", "fine", "good", "ok", "okay", "back", "done", "ready", "able", "also", "still",
        "currently", "just", "very", "so", "in", "at", "from", "with", "living", "working",
    }

    @classmethod
    def extract_user_name(cls, text: str) -> Optional[str]:
        """Rule-based name extraction used for session memory (no LLM call)."""
        t = (text or "").strip()
        for pattern in (r"\bmy name is\s+([A-Za-z][\w\-]{1,30})\b", r"\bcall me\s+([A-Za-z][\w\-]{1,30})\b"):
            m = re.search(pattern, t, flags=re.IGNORECASE)
            if m and m.group(1).lower() not in cls._NOT_A_NAME:
                return m.group(1).capitalize()
        # "I am X" / "I'm X" only counts for short introductions like "Hi, I'm Aina"
        m = re.search(r"\b(?:i am|i'm|im)\s+([A-Za-z][\w\-]{1,30})[\s.!]*$", t, flags=re.IGNORECASE)
        if m and len(t.split()) <= 5 and m.group(1).lower() not in cls._NOT_A_NAME:
            return m.group(1).capitalize()
        return None

    def _extract_name(self, query: str) -> str:
        rule_based = self.extract_user_name(query)
        if rule_based:
            return rule_based
        try:
            extracted_name = self.llm.complete(self.session_prompt.format(query_str=query)).text.strip()
            extracted_name = re.sub(r"[^\w\s]", "", extracted_name)
            if extracted_name and "NONE" not in extracted_name.upper() and len(extracted_name) < 20:
                return extracted_name
        except Exception:
            pass
        return ""

    def _safe_general_reply(self, query: str) -> str:
        q = (query or "").lower().strip()
        if self._is_scope_help_query(q):
            return (
                "I can answer questions about Kuala Lumpur (property and tenancy matters, neighbourhoods, "
                "transport, amenities and local services) based on the uploaded documents. "
                f"If the information is not in the database, I will reply exactly: {self.ADMIN_UPDATE_MESSAGE}"
            )
        if q in self.STATIC_GREETINGS:
            return self._static_greeting_reply(q)
        return self.ADMIN_UPDATE_MESSAGE
