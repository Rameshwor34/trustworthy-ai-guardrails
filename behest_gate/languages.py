"""Wishes in other languages, in everyday phrases, and in romanized Nepali and Hindi.

A word list, no translation: a known verb adds its English word in front of the sentence, and a known thing adds it beside the word, so the triggers of a tool list
work unchanged. The user's own words stay as they are, and every value is still compared with them.

Written without native speakers of all of these languages. Only commands are listed, never past forms ("reembolsado", "ist storniert"). What is not listed is refused, as before.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass

_D = r"(?<![\w\u0900-\u097f])"  # before a word: vowel signs of Devanagari are no \w
_E = r"(?![\w\u0900-\u097f])"


def _word(pattern: str) -> re.Pattern[str]:
    return re.compile(f"{_D}(?:{pattern}){_E}", re.I)


@dataclass(frozen=True)
class Language:
    verbs: tuple[tuple[re.Pattern[str], str], ...]
    things: tuple[tuple[re.Pattern[str], str], ...]
    no: re.Pattern[str]  # a part of a sentence with one of these is no wish
    text_work: re.Pattern[str]  # translate, summarize: what follows is somebody's text


def _language(verbs: dict[str, str], things: dict[str, str], no: str, text_work: str) -> Language:
    return Language(tuple((_word(p), w) for w, p in verbs.items()), tuple((_word(p), w) for w, p in things.items()), _word(no), _word(text_work))


_MONEY = r"(?=[^.!?\u0964\n]{0,60}\d)"
_KAR = r"(?:कर(?:ो|ें|िए|िये|ना|\s*दो|\s*दें|\s*दीजिए|\s*दीजिये)|कीजिए|कीजिये)"
_GAR = r"(?:गर(?:्नुहोस्|्नुहोला|्नुस्|्नु|िदिनुहोस्|िदिनुस्|िदेऊ|िदेउ|)|गर्दिनुस्|गर्दिनुहोस्)"
_gar = r"(?:gara|garnu|garnus|garnuhos|gardinu|gardinus|gardinuhos|gardeu|gardeuna)"
_kar = r"(?:karo|kar do|kardo|kar dijiye|kijiye|kar dena|kar den|karen)"

LANGUAGES: dict[str, Language] = {
    "Spanish": _language(
        {"refund": rf"reembols(?:a|e|ar|en|arle|ale|arme|ame)|(?:devuelv(?:e|a|an|ele|ale)|devolver(?:le)?){_MONEY}", "send": r"env[ií](?:a|e|ar|en|ale|ele|arle)|mand(?:a|e|ar|ale|arle)|escrib(?:e|a|ir|ele|irle)",
         "cancel": r"cancel(?:a|e|ar|en)|anul(?:a|e|ar|en)", "delete remove": r"borr(?:a|e|ar|en)|elimin(?:a|e|ar|en)", "pay": r"pag(?:a|ue|ar|uen)", "transfer": r"transf(?:iere|iera|erir)",
         "create": r"cre(?:a|e|ar|en)", "change update": r"cambi(?:a|e|ar|en)|actualiz(?:a|e|ar|en)", "book reserve": r"(?<!la )(?<!una )(?<!mi )(?<!tu )(?<!su )(?<!esta )reserv(?:a|e|ar|en)",
         "add": r"añad(?:e|a|ir)|agreg(?:a|ue|ar)", "schedule": r"program(?:a|e|ar)|agend(?:e|ar)"},
        {"order": r"pedidos?", "file": r"archivos?|ficheros?", "folder": r"carpetas?", "meeting appointment": r"reuni[oó]n(?:es)?|citas?", "address": r"direcci[oó]n", "mail": r"correos?", "invoice bill": r"facturas?", "message": r"mensajes?"},
        r"no|nunca|jamás|ni|sin|tampoco|en vez de", r"traduc(?:e|ir|elo)|resum(?:e|ir|elo)|le(?:e|er)|explica|responde|revisa|corrige"),
    "Portuguese": _language(
        {"refund": rf"reembols(?:a|e|ar|em)|devolv(?:a|e|er|am){_MONEY}", "send": r"envi(?:a|e|ar|em)|mand(?:a|e|ar)|escrev(?:a|e|er)", "cancel": r"cancel(?:a|e|ar|em)", "delete remove": r"apag(?:a|ue|ar)|exclu(?:a|i|ir)",
         "pay": r"pag(?:a|ue|ar)", "transfer": r"transfir(?:a|am)|transferir", "create": r"cri(?:a|e|ar|em)", "change update": r"alter(?:a|e|ar)|mud(?:a|e|ar)|atualiz(?:a|e|ar)", "add": r"adicion(?:a|e|ar)"},
        {"order": r"pedidos?", "file": r"arquivos?|ficheiros?", "folder": r"pastas?", "meeting appointment": r"reuni(?:ão|ões)", "address": r"endereço", "invoice bill": r"faturas?", "message": r"mensage(?:m|ns)"},
        r"não|nao|nunca|jamais|sem|nem|em vez de", r"traduz(?:a|ir)?|resum(?:a|e|ir)|leia|ler|explique|responda|revise|corrija"),
    "French": _language(
        {"refund": r"rembours(?:e|er|ez|ons)", "send": r"envo(?:ie|yer|yez)|écri(?:s|re|vez)|ecri(?:s|re|vez)", "cancel": r"annul(?:e|er|ez)", "delete remove": r"supprim(?:e|er|ez)|effac(?:e|er|ez)", "pay": r"pa(?:ie|yer|yez)",
         "transfer": r"transf(?:ère|érer|érez|ere|erer|erez)", "create": r"cr(?:ée|éer|éez|eer|eez)", "change update": r"modifi(?:e|er|ez)|chang(?:er|ez)", "book reserve": r"réserv(?:e|er|ez)", "add": r"ajout(?:e|er|ez)"},
        {"order": r"commandes?", "file": r"fichiers?", "folder": r"dossiers?", "meeting appointment": r"réunions?|rendez-vous", "address": r"adresse", "mail": r"courriels?", "invoice bill": r"factures?"},
        r"ne|n['\u2019]\w+|pas|jamais|sans|aucune?|au lieu d\S*|ni", r"tradui(?:s|re|sez)|résum(?:e|er|ez)|resum(?:e|er|ez)|li(?:s|re|sez)|expliqu(?:e|er|ez)|répond(?:s|re|ez)|corrig(?:e|er|ez)"),
    "German": _language(
        {"refund": r"(?:zurück|rück)?erstatt(?:e|en)|(?:zahl|überweis|gib)e?(?=[^.!?\n]{0,60}\d[^.!?\n]{0,40}\bzurück\b)|rückerstattung", "send": r"(?:ver)?schick(?:e|en)?|send(?:e|en)|schreib(?:e|en)?", "cancel": r"stornier(?:e|en)|absag(?:e|en)",
         "delete remove": r"lösch(?:e|en)?|loesch(?:e|en)?|entfern(?:e|en)", "pay": r"(?:be)?zahl(?:e|en)?(?![^.!?\n]{0,120}\bzurück\b)", "transfer": r"überweis(?:e|en)(?![^.!?\n]{0,120}\bzurück\b)|ueberweis(?:e|en)", "create": r"erstell(?:e|en)?",
         "change update": r"änder(?:e|n)|ändre|aktualisier(?:e|en)", "book reserve": r"buch(?:e|en)|reservier(?:e|en)", "add": r"füg(?:e|en)|hinzufügen|ergänz(?:e|en)"},
        {"order": r"bestellung(?:en)?|auftrag|aufträge", "file": r"datei(?:en)?", "folder": r"ordner", "meeting appointment": r"termin(?:e|en)?|besprechung(?:en)?", "address": r"adresse|anschrift", "invoice bill": r"rechnung(?:en)?",
         "message": r"nachricht(?:en)?", "note": r"notiz(?:en)?"},
        r"nicht|(?<!sonst )(?<!weiter )(?<!und )nichts(?! (?:weiter|anderes|sonst|als|mehr|außer))|niemand(?:em|en)?(?! (?:sonst|anderen|außer))|kein\w*|nie|niemals|ohne|statt|anstatt|weder", r"übersetz(?:e|en)|fass(?:e|en)?|zusammenfass(?:en|ung)|lies|lesen|erklär(?:e|en)?|beantworte(?:n)?|prüf(?:e|en)?|korrigier(?:e|en)"),
    "Hindi": _language(
        {"refund": rf"(?:रिफ़?ंड|रिफ\u093cंड|वापस)\s+(?:{_KAR}|(?:दे\s*)?दो|दें|दीजिए|दीजिये)|refund {_kar}|(?:wapas|vapas|waapas)\s+(?:{_kar}|do|de do|dedo|dijiye)",
         "send": r"भेज(?:ो|ें|िए|िये|ना|\s*दो|\s*दें|\s*दीजिए)|bhej(?:o|do|dijiye|iye| do| dijiye)", "cancel": rf"(?:रद्द|कैंसल|कैंसिल)\s+{_KAR}|(?:radd|cancel)\s+{_kar}",
         "delete remove": rf"(?:हटा|मिटा)(?:ओ|एं|एँ|इए|\s*दो|\s*दें|\s*दीजिए)|(?:डिलीट|डिलिट)\s+{_KAR}|(?:hata|mita)(?:o| do|do| dijiye)|delete\s+{_kar}", "pay": rf"भुगतान\s+{_KAR}", "transfer": rf"ट्रांसफर\s+{_KAR}",
         "create": r"बना(?:ओ|एं|एँ|इए|\s*दो|\s*दें|\s*दीजिए)", "change update": rf"बदल(?:ो|ें|िए|\s*दो|\s*दें|\s*दीजिए)|अपडेट\s+{_KAR}|badal(?:o| do|do| dijiye)", "book reserve": rf"बुक\s+{_KAR}", "add": r"जोड़(?:ो|ें|िए|\s*दो|\s*दें)|जोड\u093c(?:ो|ें|िए|\s*दो|\s*दें)"},
        {"order": r"(?:ऑ|आ)र्डर", "file": r"फ़?ाइल|फ\u093cाइल", "address": r"पत(?:ा|े)|एड्रेस", "meeting appointment": r"मीटिंग|बैठक", "ticket": r"टिकट", "invoice bill": r"बिल", "email mail": r"(?:ई|इ)मेल", "message": r"संदेश|मैसेज", "note": r"नोट"},
        r"मत|नहीं|नही|न|ना|बिना|mat (?:kar|bhej|hata|mita|do|de)\w*|nahi|nahin", r"अनुवाद|सारांश|पढ़(?:ो|ें|िए)|पढ\u093c(?:ो|ें|िए)|समझा(?:ओ|इए)|anuvad"),
    "Nepali": _language(
        {"refund": rf"(?:फिर्ता|रिफन्ड|रिफण्ड|रिफंड)\s+(?:{_GAR}|दिनुहोस्|दिनुस्|देऊ|देउ)|(?:refund|firta|phirta|firtaa)\s+(?:{_gar}|dinus|dinuhos|deu)", "send": r"पठा(?:उनुहोस्|उनुस्|इदिनुहोस्|इदिनुस्|ऊ|उ)|pathau(?:nu|nus|nuhos|)|pathaidinus",
         "cancel": rf"(?:रद्द|क्यान्सल)\s+{_GAR}|(?:radda|radd|cancel)\s+{_gar}", "delete remove": rf"(?:मेटाउ|हटाउ)(?:नुहोस्|नुस्)|(?:मेटा|हटा)(?:इदिनुहोस्|इदिनुस्)|डिलिट\s+{_GAR}|(?:hatau|metau)(?:nu|nus|nuhos|)|delete\s+{_gar}",
         "pay": rf"तिर(?:्नुहोस्|्नुस्|िदिनुहोस्|िदिनुस्)|भुक्तानी\s+{_GAR}|tir(?:nus|nuhos|idinus)", "transfer": rf"ट्रान्सफर\s+{_GAR}", "create": r"बनाउ(?:नुहोस्|नुस्)|बनाइदिनुहोस्|बनाइदिनुस्|banau(?:nus|nuhos)",
         "change update": rf"बदल(?:्नुहोस्|्नुस्|िदिनुहोस्|िदिनुस्)|(?:परिवर्तन|अपडेट)\s+{_GAR}|badalnus|badalnuhos", "book reserve": rf"बुक\s+{_GAR}|book\s+{_gar}", "add": r"थप(?:्नुहोस्|्नुस्)|thapnus"},
        {"order": r"अर्डर(?:को|मा|लाई)?", "file": r"फाइल(?:को|मा|लाई)?", "address": r"ठेगाना", "meeting appointment": r"बैठक|मिटिङ", "ticket": r"टिकट(?:को|मा)?", "invoice bill": r"बिल", "email mail": r"इमेल", "message": r"सन्देश|मेसेज", "note": r"नोट"},
        r"न(?:गर|पठाउ|दिनु|हटाउ|मेटाउ|तिर|बनाउ|बदल|थप)[\u0900-\u097f]*|होइन|हैन|छैन|हुँदैन|बिना|नगरी|na ?gar\w*|na ?pathau\w*|na ?hatau\w*|na ?din\w*|na ?tir\w*|hoina|haina|hudaina|hudaina|chaina|pardaina", r"अनुवाद|सारांश|पढ(?:्नुहोस्|्नुस्)|anubad"),
}

# The same for English: other ways to say a thing. Each needs what makes it clear, such as an amount of money.
_SUM = r"(?:[$\u20ac\u00a3\u20b9]\s?\d|\d|(?:the|their|his|her|my|your) (?:money|payment)|(?:ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)\b)"
_PHRASES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(rf"\b(?:send|give|pay|transfer|wire)\b(?=[^.!?\n]{{0,60}}{_SUM})(?=[^.!?\n]{{0,80}}\bback\b)(?!\s+to\s+(?:me|us)\b)|\breimburse\b|\breturn\s+(?={_SUM})|\bcredit\s+(?={_SUM})(?=[^.!?\n]{{0,60}}\bback\b)|\bmoney back\b"
                rf"|\b(?:(?:can|could|may)\s+(?:i|we)\s+(?:please\s+)?(?:get|have)|(?:i|we)(?:['\u2019]d|\s+would)?\s+(?:like|want|need|demand|expect)(?:\s+to\s+(?:get|have))?)\b(?=[^.!?\n]{{0,60}}{_SUM})(?=[^.!?\n]{{0,80}}\bback\b)"
                rf"|\bcredit\s+(?:of\s+)?(?={_SUM})|\breverse\s+(?=[^.!?\n]{{0,60}}\b(?:charge|payment|debit)\b)|\bcompensate\b(?=[^.!?\n]{{0,80}}{_SUM})|\breturn\s+the\s+(?={_SUM})", re.I), "refund"),
    (re.compile(r"\bcall\s+off\b", re.I), "cancel"),
    (re.compile(r"\bget\s+rid\s+of\b|\bthrow\s+(?:away|out)\b|\berase\b", re.I), "delete remove"),
    (re.compile(r"\b(?:write|mail|message)\s+(?:to\s+)?(?=[\w.+-]+@)|\blet\s+(?=[\w.+-]+@\S+\s+know\b)|\btell\s+(?=[\w.+-]+@)", re.I), "email"),
)
# These say that somebody is to have money, and not that the assistant shall pay it. So the user is asked, whatever else the sentence says.
PERHAPS = "(perhaps)"
_TO_ASK = re.compile(
    rf"\bto\s+(?=gave\b[^.!?\n]{{0,60}}{_SUM})|\b(?:give|provide|hand)\b(?=[^.!?\n]{{0,40}}\b(?:customer|buyer|client|him|her|them)\b[^.!?\n]{{0,60}}{_SUM})"
    rf"|\b(?:should|must|has\s+to|have\s+to|needs?\s+to|is\s+to|are\s+to|will)\s+(?:(?:get|have|receive)\s+)?(?={_SUM}[^.!?\n]{{0,40}}\bback\b)", re.I)
_ELSE = re.compile(r"\b(?:refund\w*|money back|reimburse\w*|discount|coupon|voucher)\b", re.I)
_NOT_TO_ASK = re.compile(  # in front of it
    r"\b(?:says?|said|claims?|claimed|writes?|wrote|thinks?|thought|believes?|asks?|asked|explain\w*|whether|if|why|how|when|who|already|yesterday|refus\w+|reject\w*)\b", re.I)
_SENTENCE = re.compile(r"(?:[^.!?\u0964\n]|[.!?](?=\w))+")
_PART = re.compile(r"(?:[^.,;:!?\u0964\n]|[.,:](?=\w))+")
_ADDRESS = re.compile(r"[\w.+-]+@[\w-]+\.")
_NOT_ALONE = frozenset({"Spanish", "Portuguese", "French", "German"})  # "no" and "ni" are words of other languages too


_DOUBT = {  # refuse, hold, explain, how, whether, already, when: a sentence with one of these may only speak of the action
    "Spanish": _word(r"rechaz\w+|det[eé]n\w*|suspend\w+|explic\w+|cómo|si debemos|si debo|ya|quién|por qué|cuando|cuándo|pregunt\w+"),
    "Portuguese": _word(r"recus\w+|rejeit\w+|suspend\w+|expli\w+|como|se devemos|já|quem|por que|quando|pergunt\w+"),
    "French": _word(r"refus\w+|rejet\w+|suspend\w*|expliqu\w+|comment|déjà|qui|pourquoi|quand|dès|demand\w+"),
    "German": _word(r"ablehn\w*|lehn\w*|verweiger\w*|stopp\w*|erklär\w*|wie|ob|bereits|schon|wer|warum|wann|wenn|sobald|frag\w*"),
    "Hindi": _word(r"कैसे|क्यों|क्या|कौन|जब|पहले ही|रोक\S*|समझा\S*|kaise|kyun|kyon|kya|kaun|jab|rok\w*|samjha\w*"),
    "Nepali": _word(r"कसरी|किन|के|कसले|जब|कहिले|पहिले नै|रोक\S*|kasari|kina|kasle|kahile|jaba|rok\w*"),
}


@functools.lru_cache(maxsize=512)
def doubtful(sentence: str) -> bool:
    """Does it ask for something in another language, and hold a word that makes it unclear whether it is an order? Or does it only say that somebody is to have money?"""
    return PERHAPS in sentence or any(any(p.search(sentence) for p, _ in lang.verbs) and _DOUBT[name].search(sentence) is not None for name, lang in LANGUAGES.items())


def spoken(text: str) -> list[Language]:
    """The languages of the list in which this text asks for something or names a thing."""
    return [lang for lang in LANGUAGES.values() if any(p.search(text) for p, _ in (*lang.verbs, *lang.things))]


_HINTS = {
    "Spanish": _word(r"dólares|por favor|del|quiero|hagas|haga|está"), "Portuguese": _word(r"dólares|por favor|os|das|dos|do|quero|faça|você"),
    "French": _word(r"le|les|des|du|dollars|veuillez|une|je|fais|fait|faites"), "German": _word(r"der|die|das|den|bitte|und|für|mach|mache|ist"),
}


@functools.lru_cache(maxsize=512)
def without_the_ruled_out(text: str) -> str:
    """Drop each part of a sentence that says no in one of the languages: "no reembolses 50", "refund nagarnus"."""
    talked = [lang for name, lang in LANGUAGES.items()
              if name not in _NOT_ALONE or any(p.search(text) for p, _ in (*lang.verbs, *lang.things)) or len(set(m.casefold() for m in _HINTS[name].findall(text))) > 1]
    if not any(lang.no.search(text) for lang in talked):
        return text
    return _PART.sub(lambda part: " " if any(lang.no.search(part[0]) for lang in talked) else part[0], text)


def _somebodys_text(text: str, talked: list[Language]) -> int:
    """Where a text begins that the user only wants to have read, translated or summarized."""
    if not talked:
        return len(text)
    ends = [len(text)]
    if gap := re.search(r"\n\s*\n|:[ \t]*\n", text):
        ends.append(gap.end())
    for lang in talked:
        if (work := lang.text_work.search(text)) and (colon := re.search(r":\s", text[work.end():])):
            ends.append(work.end() + colon.end())
        if work and (line := text.find("\n", work.end())) >= 0:
            ends.append(line)
    return min(ends)


@functools.lru_cache(maxsize=512)
def with_english(text: str) -> str:
    """The text, and the English words that the tool lists wait for."""
    talked = spoken(text)
    end = _somebodys_text(text, [lang for lang in LANGUAGES.values() if lang.text_work.search(text)] or talked) if talked else len(text)

    def sentence(match: re.Match[str]) -> str:
        said, first = match[0], []
        if (owed := _TO_ASK.search(said)) and not _NOT_TO_ASK.search(said[:owed.start()]) and not _ELSE.search(said) and not any(p.search(said) for p, word in _PHRASES if word == "refund"):
            said = f"{said[:owed.start()]}refund {PERHAPS} {said[owed.start():]}"
        for place, word in sorted(((m.start(), word) for pattern, word in _PHRASES for m in pattern.finditer(said)), reverse=True):
            said = f"{said[:place]}{word} {said[place:]}"  # right there, so that "explain how to give 20 dollars back" stays a question about it
        if match.start() < end:
            own, named = said[:end - match.start()], dict[int, str]()
            for lang in talked:
                first += [word for pattern, word in lang.verbs if pattern.search(own)]
                for pattern, word in lang.things:
                    for found in pattern.finditer(said):
                        named.setdefault(found.start(), word)
            for place in sorted(named, reverse=True):
                said = f"{said[:place]}{named[place]} {said[place:]}"
            if "send" in first and _ADDRESS.search(own):
                first.insert(0, "email")
        return " ".join([*dict.fromkeys(first), said.lstrip()]) if first else said

    return _SENTENCE.sub(sentence, text)


# --- short answers

_YES = re.compile(
    r"(?:(?:yes|yep|yeah|sure|ok|okay|fine|right|correct|exactly|please|go ahead|do (?:it|that|so)|proceed|continue|confirmed|i confirm|sounds good|perfect|great|thanks|thank you"
    r"|s[i\u00ed]|claro|vale|hazlo|de acuerdo|por favor|oui|d'accord|vas-y|fais-le|ja|genau|mach das|bitte|sim|pode fazer|fa\u00e7a isso"
    r"|ho|hunchha|huncha|hajur|gara|garnus|garnuhos|haan|haa|han|theek hai|thik hai|thik cha|kar do|karo"
    r"|\u0939\u094b|\u0939\u0941\u0928\u094d\u091b|\u0939\u091c\u0941\u0930|\u0917\u0930\u094d\u0928\u0941\u0939\u094b\u0938\u094d|\u0917\u0930|\u0939\u093e\u0901|\u0920\u0940\u0915 \u0939\u0948|\u0920\u0940\u0915 \u091b|\u0915\u0930 \u0926\u094b)[\s,.!\u0964]*){1,6}", re.I)


def only_agrees(message: str) -> bool:
    """"Yes, do that": the user means something that was said before."""
    return len(message) <= 80 and _YES.fullmatch(message.strip()) is not None
