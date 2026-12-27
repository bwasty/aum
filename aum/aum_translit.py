"""Devanagari -> IAST, table-based. No model. Stdlib only.

translit(text): consonants carry an inherent a unless a vowel sign or virāma follows; anusvāra ṃ, candrabindu m̐,
visarga ḥ, avagraha ', daṇḍa/double daṇḍa dropped, Devanagari digits -> ASCII digits, nukta ignored.
normalize(text): lowercase, ṃ -> m at word end, then strip spaces and hyphens (the comparison form).
"""
import re

VOWELS = {"अ": "a", "आ": "ā", "इ": "i", "ई": "ī", "उ": "u", "ऊ": "ū", "ऋ": "ṛ", "ॠ": "ṝ", "ऌ": "ḷ", "ॡ": "ḹ",
          "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au"}
SIGNS = {"ा": "ā", "ि": "i", "ी": "ī", "ु": "u", "ू": "ū", "ृ": "ṛ", "ॄ": "ṝ", "ॢ": "ḷ", "ॣ": "ḹ",
         "े": "e", "ै": "ai", "ो": "o", "ौ": "au"}
CONS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ",
                ["k", "kh", "g", "gh", "ṅ", "c", "ch", "j", "jh", "ñ", "ṭ", "ṭh", "ḍ", "ḍh", "ṇ", "t", "th", "d", "dh", "n",
                 "p", "ph", "b", "bh", "m", "y", "r", "l", "v", "ś", "ṣ", "s", "h", "ḷ"]))
OTHER = {"ं": "ṃ", "ँ": "m̐", "ः": "ḥ", "ऽ": "'", "।": "", "॥": "", "ॐ": "oṃ"}
VIRAMA, NUKTA = "्", "़"
DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}


def translit(text):
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c in CONS:
            out.append(CONS[c]); i += 1
            if i < len(text) and text[i] == NUKTA:
                i += 1
            if i < len(text) and text[i] == VIRAMA:
                i += 1
            elif i < len(text) and text[i] in SIGNS:
                out.append(SIGNS[text[i]]); i += 1
            else:
                out.append("a")
            continue
        out.append(VOWELS.get(c) or OTHER.get(c) if (c in VOWELS or c in OTHER) else DIGITS.get(c, c))
        i += 1
    return "".join(out)


def normalize(text):
    t = re.sub(r"ṃ(?![\w'])", "m", text.lower())
    return re.sub(r"[\s-]+", "", t)
