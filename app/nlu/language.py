"""Language detection by words that exist in only one of the supported languages."""

import re
import unicodedata
from typing import Literal, get_args

Language = Literal["en", "pt", "es"]
LANGUAGES: tuple[Language, ...] = get_args(Language)

# Written without accents, because people type without them.
_WORDS: dict[Language, frozenset[str]] = {
    "pt": frozenset(
        [
            "nao",
            "voce",
            "voces",
            "quero",
            "procuro",
            "preciso",
            "gostaria",
            "imovel",
            "imoveis",
            "aluguel",
            "alugar",
            "quarto",
            "quartos",
            "banheiro",
            "banheiros",
            "ate",
            "com",
            "tem",
            "uma",
            "um",
            "qual",
            "quais",
            "quanto",
            "quantos",
            "onde",
            "amanha",
            "hoje",
            "obrigado",
            "obrigada",
            "ola",
            "oi",
            "bom",
            "boa",
            "mais",
            "cachorro",
            "vaga",
            "vagas",
            "academia",
            "isso",
            "esse",
            "essa",
            "ao",
            "em",
            "sao",
            "posso",
            "pode",
            "poderia",
            "marcar",
            "manha",
            "terca",
            "quinta",
            "sexta",
            "feira",
            "preco",
            "bairro",
            "moveis",
            "mobiliado",
            "perto",
            "tambem",
            "seria",
            "estou",
            "meu",
            "minha",
            "ele",
            "ela",
            "dele",
            "dela",
            "outro",
            "outra",
            "aceita",
            "animais",
            "fica",
        ]
    ),
    "es": frozenset(
        [
            "quiero",
            "busco",
            "necesito",
            "quisiera",
            "inmueble",
            "inmuebles",
            "alquiler",
            "alquilar",
            "arriendo",
            "habitacion",
            "habitaciones",
            "bano",
            "banos",
            "hasta",
            "con",
            "tiene",
            "una",
            "un",
            "cual",
            "cuanto",
            "cuantos",
            "donde",
            "manana",
            "hoy",
            "gracias",
            "hola",
            "buenos",
            "buenas",
            "mas",
            "perro",
            "perros",
            "estacionamiento",
            "gimnasio",
            "precio",
            "el",
            "los",
            "las",
            "del",
            "lunes",
            "martes",
            "miercoles",
            "jueves",
            "viernes",
            "puedo",
            "puede",
            "y",
            "en",
            "barrio",
            "cerca",
            "tambien",
            "estoy",
            "mi",
            "otro",
            "otra",
            "acepta",
            "mascotas",
            "piso",
            "departamento",
            "hay",
            "muestrame",
        ]
    ),
    "en": frozenset(
        [
            "the",
            "i",
            "you",
            "is",
            "are",
            "what",
            "which",
            "how",
            "much",
            "many",
            "want",
            "need",
            "looking",
            "for",
            "bedroom",
            "bedrooms",
            "bathroom",
            "bathrooms",
            "rent",
            "with",
            "under",
            "apartment",
            "house",
            "tomorrow",
            "today",
            "show",
            "find",
            "price",
            "have",
            "has",
            "does",
            "can",
            "could",
            "any",
            "in",
            "near",
            "and",
            "or",
            "schedule",
            "book",
            "it",
            "this",
            "that",
            "hello",
            "hi",
            "thanks",
            "thank",
            "please",
            "tell",
            "about",
            "my",
            "would",
            "like",
            "of",
            "to",
            "there",
            "available",
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "one",
        ]
    ),
}


# What a number may be counting. "Apartment 2 bedrooms" is not listing 2, "the 2 houses" is not the
# 2nd of the month and "as 3 opções" is not three o'clock. Written without accents.
COUNTED = (
    r"[\s-]*(?:\+|ou mais|or more|o mas)?[\s-]*"
    r"(?:quartos?|dorm\w*|suites?|habitaci\w+|recamaras?|cuartos?|ambientes?|bed\w*|br|bd|bath\w*|ba|"
    r"banheiros?|banos?|vagas?|carros?|cars?|andar(?:es)?|pisos?|plantas?|pavimentos?|floors?|"
    r"stor(?:y|ies)|minut\w*|min|km|quilometros?|miles?|milhas?|millas?|metros?|m2|sq|pes|pies|ft|"
    r"mil|k|pessoas?|people|persons?|personas?|guests?|anos?|years?|mes(?:es)?|months?|dias?|days?|"
    r"semanas?|weeks?|opc\w+|options?|casas?|houses?|homes?|apartamentos?|aptos?|apartments?|ones?|"
    r"departamentos?|imove(?:l|is)|inmuebles?|listings?|places?|units?|visitas?|visits?|tours?|"
    r"primeir[oa]s|primer[oa]s|ultim[oa]s|outr[oa]s|otr[oa]s|others?|"
    r"cachorros?|gatos?|dogs?|cats?|pets?|perros?)\b"
)


def plain(text: str) -> str:
    """Lowercase, without accents and with single spaces."""
    text = text.replace("\u2019", "'")  # the apostrophe that phones write, as in "I\u2019m"
    without_accents = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", without_accents).strip().lower()


def _scores(text: str) -> tuple[dict[Language, int], int]:
    words = re.findall(r"[a-z]+", plain(text))
    scores = {language: sum(word in _WORDS[language] for word in words) for language in LANGUAGES}
    if re.search(r"[ãõç]", text.lower()):
        scores["pt"] += 2
    if re.search(r"[ñ¿¡]", text.lower()):
        scores["es"] += 2
    return scores, len(words)


def detect_language(text: str) -> Language | None:
    """Return the language of a text, or None when it is too short or ambiguous to tell."""
    scores, _ = _scores(text)
    best, second = sorted(LANGUAGES, key=scores.__getitem__, reverse=True)[:2]
    return best if scores[best] > scores[second] else None


def follow_language(text: str, current: Language) -> Language:
    """Change the language of a conversation only when the message leaves little doubt."""
    found = detect_language(text)
    if found is None or found == current:
        return current
    scores, words = _scores(text)
    if scores[found] >= 2:
        return found
    # In a short message one word is enough, unless it is only part of a name such as Las Olas.
    strong, _ = _scores(re.sub(r"\b(?:el|los|las|del)\b", " ", text, flags=re.IGNORECASE))
    clear = scores[current] == 0 and strong[found] >= 0.4 * words
    return found if clear else current
