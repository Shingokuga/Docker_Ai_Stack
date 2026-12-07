"""Normalisation du texte francais avant synthese : chiffres, prix, heures, dates, telephones, sigles, markdown.

Pocket TTS lit mal les chiffres en francais (« 12 mars a 14 h 30 » devenait du charabia) : tout ce qui se lit
autrement qu'il ne s'ecrit est ecrit en toutes lettres ici. Sans dependance reseau (num2words).
"""
import re

from num2words import num2words

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre"]
UNITES = {"km": "kilomètres", "m": "mètres", "cm": "centimètres", "mm": "millimètres", "kg": "kilos", "g": "grammes",
          "mg": "milligrammes", "l": "litres", "ml": "millilitres", "ko": "kilo-octets", "mo": "méga-octets",
          "go": "giga-octets", "to": "téra-octets", "kb": "kilo-octets", "mb": "méga-octets", "gb": "giga-octets",
          "tb": "téra-octets", "s": "secondes", "min": "minutes", "h": "heures", "ms": "millisecondes",
          "ghz": "gigahertz", "mhz": "mégahertz", "w": "watts", "kw": "kilowatts", "v": "volts"}
DEVISES = {"€": ("euro", "euros", "centime", "centimes"), "$": ("dollar", "dollars", "cent", "cents"),
           "£": ("livre", "livres", "penny", "pence")}


def _n(n):
    return num2words(int(n), lang="fr")


def _prix(m):
    entier, dec, sym = m.group(1).replace(" ", "").replace(" ", ""), m.group(2), m.group(3)
    un, plur, cun, cplur = DEVISES[sym]
    e = int(entier)
    txt = "%s %s" % (_n(e), un if e in (0, 1) else plur)
    if dec and int(dec):
        c = int(dec.ljust(2, "0")[:2])
        txt += " %s %s" % (_n(c), cun if c == 1 else cplur)
    return txt


def _heure(m):
    h, mn = int(m.group(1)), m.group(2)
    if h > 24:
        return m.group(0)
    txt = "%s %s" % (_n(h), "heure" if h in (0, 1) else "heures")
    if mn and int(mn):
        txt += " " + _n(mn)
    return txt


def _date(m):
    j, mo, a = int(m.group(1)), int(m.group(2)), m.group(3)
    if not (1 <= j <= 31 and 1 <= mo <= 12):
        return m.group(0)
    jour = "premier" if j == 1 else _n(j)
    txt = "%s %s" % (jour, MOIS[mo - 1])
    if a:
        a = int(a) + (2000 if len(a) == 2 else 0)
        txt += " " + _n(a)
    return txt


def _telephone(m):
    paires = re.findall(r"\d{2}", re.sub(r"[ .\-]", "", m.group(0).replace("+33", "0")))
    return ", ".join(" ".join(("zéro " + _n(p[1])) if p[0] == "0" else _n(p) for p in [x]) for x in paires)


def _decimal(m):
    ent, dec = m.group(1), m.group(2)
    zeros = len(dec) - len(dec.lstrip("0"))
    return "%s virgule %s%s" % (_n(ent), "zéro " * zeros, _n(dec) if dec.strip("0") else "")


def _ordinal(m):
    n, suf = int(m.group(1)), m.group(2).lower()
    if n == 1:
        return "premier" if suf in ("er", "") else "première"
    return num2words(n, lang="fr", to="ordinal")


def _pourcent(m):
    return m.group(1) + " pour cent"


def _unite(m):
    mot = UNITES.get(m.group(2).lower())
    return "%s %s" % (m.group(1), mot) if mot else m.group(0)


def _nombre(m):
    brut = re.sub(r"[   ]", "", m.group(0))
    return _n(brut)


def normaliser(texte):
    t = texte
    # --- nettoyage de ce qui n'est pas dit : markdown, liens, code, emojis
    t = re.sub(r"```.*?```", " ", t, flags=re.S)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"https?://\S+", " lien ", t)
    t = re.sub(r"[*_#>|~]+", " ", t)
    t = re.sub(r"^\s*[-•]\s+", "", t, flags=re.M)
    t = re.sub("[\U0001F000-\U0001FFFF☀-➿️]", "", t)
    # --- telephones FR (10 chiffres en paires) : AVANT les nombres
    t = re.sub(r"(?<![\d,.])(?:\+33\s?[1-9]|0[1-9])(?:[ .\-]?\d{2}){4}(?![\d])", _telephone, t)
    # --- dates 12/03/2026 ou 12-03-26
    t = re.sub(r"\b(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}|\d{2}))?\b(?![\d,])",
               lambda m: _date(m) if m.group(3) or "/" in m.group(0) else m.group(0), t)
    # --- prix : 71,50 € / 12 € / 1 200,00 $
    t = re.sub(r"(\d[\d   ]*?)(?:[,.](\d{1,2}))?\s*([€$£])", _prix, t)
    # --- heures : 14 h 30, 9h, 14:30
    t = re.sub(r"\b(\d{1,2})\s?[hH]\s?(\d{2})?\b", _heure, t)
    t = re.sub(r"\b(\d{1,2}):(\d{2})\b", _heure, t)
    # --- pourcentages, ordinaux, decimaux, unites
    t = re.sub(r"(\d+(?:[,.]\d+)?)\s?%", lambda m: _pourcent(m), t)
    t = re.sub(r"\b(\d+)\s?(er|ère|re|e|ème|eme|nd|nde)\b", _ordinal, t)
    t = re.sub(r"\b(\d+(?:[,.]\d+)?)\s?([A-Za-z]{1,3})\b(?!['’\w])", _unite, t)
    t = re.sub(r"\b(\d+)[,.](\d+)\b", _decimal, t)
    # --- tous les entiers restants (avec espaces de milliers)
    t = re.sub(r"\d{1,3}(?:[   ]\d{3})+|\d+", _nombre, t)
    # --- sigles usuels, symboles
    t = t.replace("&", " et ").replace("+", " plus ").replace("=", " égale ").replace("/", " sur ")
    t = re.sub(r"\bM\.\s", "Monsieur ", t)
    t = re.sub(r"\bMme\b", "Madame", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


if __name__ == "__main__":  # python normaliser.py : verification a l'oeil
    for ex in ["Votre rendez-vous est fixé au 12 mars à 14 h 30, pour 71,50 € (soit 20 % de remise).",
               "Appelez le 06 12 34 56 78 avant le 03/04/2026.", "Il a 71 ans, le 1er et le 2e étage, 3,5 km.",
               "Ouvrez le fichier README.md : **gras** [lien](http://x.fr) 🙂", "Total : 1 250 000 € en 2026."]:
        print(ex, "\n  ->", normaliser(ex))
