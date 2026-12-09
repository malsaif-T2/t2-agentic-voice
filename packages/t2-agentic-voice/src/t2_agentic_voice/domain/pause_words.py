"""The word lists of the second look at a pause Smart Turn called unfinished (`turns.second_look`;
plan 018's Fix 2, D-159): whether the words heard up to the pause are plainly complete, plainly
open, or neither (`pause_verdict`). The lists are the fast path only, the owner's "lists plus a
model's judgement" (D-069, D-082): what they leave, the call's chat model judges
(domain/pause_check.py, voice/session/pause_ask.py).

- **Complete**: the words end in a question mark ("?" or "؟") after a word that is no number, or
  are, whole, a greeting, thanks, a yes or a no, or a goodbye (`complete`), hesitations and
  "please", "oh" and "well" allowed among them (`fillers`).
- **Open**: the words trail off ("..."), end in a comma, a hyphen, a colon or a semicolon, or
  their last word is a hesitation, "and", "or", a preposition, an article, a word that leads a
  clause ("well", "oh": `ends`), digits (a number still being read, a question mark after them
  or not), or a request to wait ("wait", "give me a second", «لحظة»: `wait`).

A pause the lists call complete ends the turn at the look; one they call open keeps waiting for
the silence limit, as every unfinished pause did before, so an open list errs only toward
today's wait. Each language's lists are written in the rule's form (domain/words.py's
`rule_form`; the Arabic with `\\u` escapes, each comment giving the word's sound and meaning,
then its letters), Saudi and Modern Standard Arabic in one, as domain/words.py's are; every
language's lists are read for any words, since a request's named language is not always the
words' (Whisper writes English heard in an Arabic call) and no word of one script is a word of
another. Pure, with no IO.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from t2_agentic_voice.core.settings.words import LanguageCode
from t2_agentic_voice.domain.text.words import phrase_tokens
from t2_agentic_voice.domain.words import rule_form

# What the lists say of a pause's words.
PauseVerdict = Literal["complete", "open"]


class PauseLists(BaseModel):
    """One language's lists, each in the rule's form (the module's docstring): `complete`
    phrases, `wait` phrases, the words a sentence does not end on (`ends`), and the `fillers` a
    complete text may hold beside its phrases. Each word is brought to the rule's form as the
    lists are built; one that says nothing in it is dropped."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    complete: tuple[str, ...]
    wait: tuple[str, ...]
    ends: tuple[str, ...]
    fillers: tuple[str, ...]

    @field_validator("complete", "wait", "ends", "fillers")
    @classmethod
    def _in_rule_form(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(form for word in value if (form := rule_form(word))))


# The Arabic lists, both Arabic presets', in the rule's form (teh marbuta written heh, every alef
# bare, alef maksura written yeh).
_ARABIC_COMPLETE = (
    # as-salaamu 'alaikum, peace be upon you: alef, lam, seen, lam, alef, meem; ain, lam, yeh, kaf,
    # meem
    "\u0627\u0644\u0633\u0644\u0627\u0645 \u0639\u0644\u064a\u0643\u0645",
    # wa 'alaikum as-salaam, and upon you peace: waw, ain, lam, yeh, kaf, meem; alef, lam, seen,
    # lam, alef, meem
    "\u0648\u0639\u0644\u064a\u0643\u0645 \u0627\u0644\u0633\u0644\u0627\u0645",
    # salaam 'alaikum, peace be upon you: seen, lam, alef, meem; ain, lam, yeh, kaf, meem
    "\u0633\u0644\u0627\u0645 \u0639\u0644\u064a\u0643\u0645",
    "\u0645\u0631\u062d\u0628\u0627",  # marhaba, hello: meem, reh, hah, beh, alef
    # marhabtain, hello (Saudi): meem, reh, hah, beh, teh, yeh, noon
    "\u0645\u0631\u062d\u0628\u062a\u064a\u0646",
    "\u0647\u0644\u0627",  # hala, hi (Saudi): heh, lam, alef
    # hala wallah, hi indeed (Saudi): heh, lam, alef; waw, alef, lam, lam, heh
    "\u0647\u0644\u0627 \u0648\u0627\u0644\u0644\u0647",
    "\u0627\u0647\u0644\u0627",  # ahlan, hello: alef, heh, lam, alef
    "\u0627\u0647\u0644\u064a\u0646",  # ahlain, hello (Saudi): alef, heh, lam, yeh, noon
    # ahlan wa sahlan, welcome: alef, heh, lam, alef; waw, seen, heh, lam, alef
    "\u0627\u0647\u0644\u0627 \u0648\u0633\u0647\u0644\u0627",
    "\u0627\u0644\u0648",  # alo, hello (on the phone): alef, lam, waw
    # sabaah al-khair, good morning: sad, beh, alef, hah; alef, lam, khah, yeh, reh
    "\u0635\u0628\u0627\u062d \u0627\u0644\u062e\u064a\u0631",
    # masaa' al-khair, good evening: meem, seen, alef, hamza; alef, lam, khah, yeh, reh
    "\u0645\u0633\u0627\u0621 \u0627\u0644\u062e\u064a\u0631",
    # sabaah an-noor, good morning (the answer): sad, beh, alef, hah; alef, lam, noon, waw, reh
    "\u0635\u0628\u0627\u062d \u0627\u0644\u0646\u0648\u0631",
    # masaa' an-noor, good evening (the answer): meem, seen, alef, hamza; alef, lam, noon, waw, reh
    "\u0645\u0633\u0627\u0621 \u0627\u0644\u0646\u0648\u0631",
    # kaif al-haal, how are you: kaf, yeh, feh; alef, lam, hah, alef, lam
    "\u0643\u064a\u0641 \u0627\u0644\u062d\u0627\u0644",
    # kaif haalak, how are you: kaf, yeh, feh; hah, alef, lam, kaf
    "\u0643\u064a\u0641 \u062d\u0627\u0644\u0643",
    "\u0643\u064a\u0641\u0643",  # kaifak, how are you (Saudi): kaf, yeh, feh, kaf
    "\u0634\u0644\u0648\u0646\u0643",  # shlonak, how are you (Saudi): sheen, lam, waw, noon, kaf
    "\u0634\u0643\u0631\u0627",  # shukran, thanks: sheen, kaf, reh, alef
    # shukran jazeelan, thanks a lot: sheen, kaf, reh, alef; jeem, zain, yeh, lam, alef
    "\u0634\u0643\u0631\u0627 \u062c\u0632\u064a\u0644\u0627",
    # shukran lak, thank you: sheen, kaf, reh, alef; lam, kaf
    "\u0634\u0643\u0631\u0627 \u0644\u0643",
    "\u0645\u0634\u0643\u0648\u0631",  # mashkoor, thanks (Saudi): meem, sheen, kaf, waw, reh
    # mashkoora, thanks (Saudi, to a woman): meem, sheen, kaf, waw, reh, heh
    "\u0645\u0634\u0643\u0648\u0631\u0647",
    # ya'teek al-'aafya, bless you: yeh, ain, tah, yeh, kaf; alef, lam, ain, alef, feh, yeh, heh
    "\u064a\u0639\u0637\u064a\u0643 \u0627\u0644\u0639\u0627\u0641\u064a\u0647",
    # allah ya'teek al-'aafya, God bless you: alef, lam, lam, heh; yeh, ain, tah, yeh, kaf; alef,
    # lam, ain, alef, feh, yeh, heh
    "\u0627\u0644\u0644\u0647 \u064a\u0639\u0637\u064a\u0643 "
    "\u0627\u0644\u0639\u0627\u0641\u064a\u0647",
    "\u062a\u0633\u0644\u0645",  # tislam, thanks (Saudi): teh, seen, lam, meem
    # ma qassart, you did well (Saudi thanks): meem, alef; qaf, sad, reh, teh
    "\u0645\u0627 \u0642\u0635\u0631\u062a",
    # jazaak allah khair, God reward you: jeem, zain, alef, kaf; alef, lam, lam, heh; khah, yeh, reh
    "\u062c\u0632\u0627\u0643 \u0627\u0644\u0644\u0647 \u062e\u064a\u0631",
    # allah yajzaak khair, God reward you (Saudi): alef, lam, lam, heh; yeh, jeem, zain, alef, kaf;
    # khah, yeh, reh
    "\u0627\u0644\u0644\u0647 \u064a\u062c\u0632\u0627\u0643 \u062e\u064a\u0631",
    # allah yis'idak, God make you happy (Saudi thanks): alef, lam, lam, heh; yeh, seen, ain, dal,
    # kaf
    "\u0627\u0644\u0644\u0647 \u064a\u0633\u0639\u062f\u0643",
    "\u0646\u0639\u0645",  # na'am, yes: noon, ain, meem
    "\u0627\u064a",  # ay, yes (Saudi): alef, yeh
    "\u0627\u064a\u0647",  # eeh, yes (Saudi): alef, yeh, heh
    "\u0627\u064a\u0648\u0647",  # aywa, yes (Saudi): alef, yeh, waw, heh
    "\u0627\u064a\u0648\u0627",  # aywa, yes: alef, yeh, waw, alef
    "\u0627\u0643\u064a\u062f",  # akeed, sure: alef, kaf, yeh, dal
    "\u0637\u0628\u0639\u0627",  # tab'an, of course: tah, beh, ain, alef
    "\u0635\u062d",  # sah, right: sad, hah
    "\u0635\u062d\u064a\u062d",  # saheeh, right: sad, hah, yeh, hah
    "\u0628\u0627\u0644\u0636\u0628\u0637",  # bid-dabt, exactly: beh, alef, lam, dad, beh, tah
    "\u062a\u0645\u0627\u0645",  # tamaam, all right: teh, meem, alef, meem
    "\u0637\u064a\u0628",  # tayyib, okay: tah, yeh, beh
    "\u0627\u0648\u0643\u064a",  # okay: alef, waw, kaf, yeh
    "\u0645\u0627\u0634\u064a",  # maashi, fine (Saudi): meem, alef, sheen, yeh
    "\u0632\u064a\u0646",  # zain, good (Saudi): zain, yeh, noon
    "\u0645\u0648\u0627\u0641\u0642",  # muwaafiq, agreed: meem, waw, alef, feh, qaf
    "\u0644\u0627",  # la, no: lam, alef
    # la shukran, no thanks: lam, alef; sheen, kaf, reh, alef
    "\u0644\u0627 \u0634\u0643\u0631\u0627",
    "\u062e\u0644\u0627\u0635",  # khalaas, that's it: khah, lam, alef, sad
    "\u0628\u0633 \u0643\u0630\u0627",  # bas kitha, that's all (Saudi): beh, seen; kaf, thal, alef
    # haatha kil shay, that's all: heh, thal, alef; kaf, lam; sheen, yeh
    "\u0647\u0630\u0627 \u0643\u0644 \u0634\u064a",
    # haatha kull shay', that's all: heh, thal, alef; kaf, lam; sheen, yeh, hamza
    "\u0647\u0630\u0627 \u0643\u0644 \u0634\u064a\u0621",
    # ma'a as-salaama, goodbye: meem, ain; alef, lam, seen, lam, alef, meem, heh
    "\u0645\u0639 \u0627\u0644\u0633\u0644\u0627\u0645\u0647",
    # fi amaan allah, goodbye (in God's keeping): feh, yeh; alef, meem, alef, noon; alef, lam, lam,
    # heh
    "\u0641\u064a \u0627\u0645\u0627\u0646 \u0627\u0644\u0644\u0647",
    # allah yihfathak, God keep you (goodbye): alef, lam, lam, heh; yeh, hah, feh, zah, kaf
    "\u0627\u0644\u0644\u0647 \u064a\u062d\u0641\u0638\u0643",
    "\u0628\u0627\u064a",  # bye: beh, alef, yeh
    # tisbah 'ala khair, good night: teh, sad, beh, hah; ain, lam, yeh; khah, yeh, reh
    "\u062a\u0635\u0628\u062d \u0639\u0644\u064a \u062e\u064a\u0631",
)
_ARABIC_WAIT = (
    "\u0644\u062d\u0638\u0647",  # lahza, a moment: lam, hah, zah, heh
    "\u062b\u0627\u0646\u064a\u0647",  # thaanya, a second: theh, alef, noon, yeh, heh
    # thawaani, seconds (Saudi: one moment): theh, waw, alef, noon, yeh
    "\u062b\u0648\u0627\u0646\u064a",
    "\u062f\u0642\u064a\u0642\u0647",  # daqeeqa, a minute: dal, qaf, yeh, qaf, heh
    "\u0627\u0633\u062a\u0646\u064a",  # istanna, wait (Saudi): alef, seen, teh, noon, yeh
    "\u0627\u0646\u062a\u0638\u0631",  # intazir, wait (MSA): alef, noon, teh, zah, reh
    "\u0627\u0635\u0628\u0631",  # isbir, hold on (Saudi): alef, sad, beh, reh
    "\u0634\u0648\u064a",  # shway, a little (Saudi: hold on): sheen, waw, yeh
    # 'atni thaanya, give me a second (Saudi): ain, tah, noon, yeh; theh, alef, noon, yeh, heh
    "\u0639\u0637\u0646\u064a \u062b\u0627\u0646\u064a\u0647",
    # 'atni daqeeqa, give me a minute (Saudi): ain, tah, noon, yeh; dal, qaf, yeh, qaf, heh
    "\u0639\u0637\u0646\u064a \u062f\u0642\u064a\u0642\u0647",
    # a'tini lahza, give me a moment: alef, ain, tah, noon, yeh; lam, hah, zah, heh
    "\u0627\u0639\u0637\u0646\u064a \u0644\u062d\u0638\u0647",
    # khallini ashoof, let me see (Saudi): khah, lam, noon, yeh; alef, sheen, waw, feh
    "\u062e\u0644\u0646\u064a \u0627\u0634\u0648\u0641",
    # khallini afakkir, let me think (Saudi): khah, lam, noon, yeh; alef, feh, kaf, reh
    "\u062e\u0644\u0646\u064a \u0627\u0641\u0643\u0631",
)
_ARABIC_ENDS = (
    "\u0648",  # wa, and: waw
    "\u0627\u0648",  # aw, or: alef, waw
    "\u062b\u0645",  # thumma, then: theh, meem
    "\u0644\u0643\u0646",  # laakin, but: lam, kaf, noon
    "\u0639\u0634\u0627\u0646",  # 'ashaan, because (Saudi): ain, sheen, alef, noon
    "\u0644\u0627\u0646",  # li'anna, because: lam, alef, noon
    "\u0627\u0630\u0627",  # itha, if: alef, thal, alef
    "\u0644\u0648",  # law, if: lam, waw
    "\u0641\u064a",  # fi, in: feh, yeh
    "\u0645\u0646",  # min, from: meem, noon
    "\u0627\u0644\u064a",  # ila, to: alef, lam, yeh
    "\u0639\u0644\u064a",  # 'ala, on: ain, lam, yeh
    "\u0639\u0646",  # 'an, about: ain, noon
    "\u0645\u0639",  # ma'a, with: meem, ain
    "\u0639\u0646\u062f",  # 'ind, at: ain, noon, dal
    "\u0628\u064a\u0646",  # bain, between: beh, yeh, noon
    "\u062d\u062a\u064a",  # hatta, until: hah, teh, yeh
    "\u0644\u064a\u0646",  # lain, until (Saudi): lam, yeh, noon
    "\u0632\u064a",  # zay, like (Saudi): zain, yeh
    "\u0645\u062b\u0644",  # mithl, like: meem, theh, lam
    "\u0627\u0644",  # al-, the (the article said alone): alef, lam
    "\u0627\u0644\u0644\u064a",  # illi, that (Saudi): alef, lam, lam, yeh
    "\u0627\u0644\u0630\u064a",  # allathi, that (MSA): alef, lam, thal, yeh
    "\u0627\u0644\u062a\u064a",  # allati, that (MSA, feminine): alef, lam, teh, yeh
    "\u064a\u0639\u0646\u064a",  # ya'ni, I mean: yeh, ain, noon, yeh
)
# Hesitations: a pause after one is open, and a complete text may hold them.
_ARABIC_HESITATIONS = (
    "\u0627\u0647",  # aah, ah: alef, heh
    "\u0627\u0627",  # aa, a hesitation: alef, alef
    "\u0627\u0627\u0627",  # aaa, a hesitation: alef, alef, alef
    "\u0627\u0645",  # um, a hesitation: alef, meem
    "\u0627\u0645\u0645",  # umm, a hesitation: alef, meem, meem
    "\u0627\u0645\u0645\u0645",  # ummm, a hesitation: alef, meem, meem, meem
    "\u0645\u0645",  # mm, a hesitation: meem, meem
    "\u0645\u0645\u0645",  # mmm, a hesitation: meem, meem, meem
)
# "Please", which a complete text may hold, though a request may also open with it.
_ARABIC_PLEASE = (
    "\u0644\u0648 \u0633\u0645\u062d\u062a",  # law samaht, please: lam, waw; seen, meem, hah, teh
    "\u0645\u0646 \u0641\u0636\u0644\u0643",  # min fadlak, please: meem, noon; feh, dad, lam, kaf
)

# The English lists, with the Latin spellings Whisper writes for a few Arabic greetings and
# thanks in an English call.
_ENGLISH_COMPLETE = (
    *("hi", "hello", "hey", "hi there", "hello there", "hey there", "good morning"),
    *("good afternoon", "good evening", "how are you", "how are you doing"),
    *("thanks", "thank you", "thank you very much", "thanks a lot", "thank you so much"),
    *("thanks so much", "many thanks", "cheers"),
    *("yes", "yeah", "yep", "yup", "yes please", "sure", "of course", "okay", "ok", "alright"),
    *("all right", "correct", "right", "exactly", "absolutely", "definitely", "perfect"),
    *("great", "fine", "sounds good", "that's right", "that is right"),
    *("no", "nope", "nah", "no thanks", "no thank you", "not really"),
    *("that's it", "that's all", "that is all", "that's enough", "nothing else"),
    *("bye", "goodbye", "good bye", "bye bye", "see you", "see you later", "take care"),
    *("good night", "have a nice day"),
    *("salam", "salam alaikum", "assalamu alaikum", "as salamu alaikum", "marhaba", "shukran"),
)
_ENGLISH_WAIT = (
    *("wait", "wait a second", "wait a minute", "wait a moment", "hold on", "hang on"),
    *("one second", "one sec", "one moment", "just a second", "just a moment", "just a sec"),
    *("give me a second", "give me a sec", "give me a moment", "give me a minute"),
    *("let me think", "let me see", "let me check"),
)
_ENGLISH_ENDS = (
    *("and", "or", "but", "because", "cause", "if", "than", "the", "a", "an", "to", "of", "in"),
    *("at", "for", "from", "with", "by", "about", "into", "like", "my", "your", "our", "their"),
    *("his", "her", "i", "i'm", "we", "it's", "you know", "i mean", "let me"),
    *("well", "oh"),  # lead a thought ("Okay, well."), yet a complete text may open with them
)
_ENGLISH_HESITATIONS = ("um", "uh", "uhm", "umm", "erm", "er", "ah", "hmm", "mm")
_ENGLISH_PLEASE = ("oh", "well", "please")

# Each language preset's lists, by its primary code.
PRESET_PAUSE: Mapping[LanguageCode, PauseLists] = {
    "ar": PauseLists(
        complete=_ARABIC_COMPLETE,
        wait=_ARABIC_WAIT,
        ends=(*_ARABIC_ENDS, *_ARABIC_HESITATIONS),
        fillers=(*_ARABIC_HESITATIONS, *_ARABIC_PLEASE),
    ),
    "en": PauseLists(
        complete=_ENGLISH_COMPLETE,
        wait=_ENGLISH_WAIT,
        ends=(*_ENGLISH_ENDS, *_ENGLISH_HESITATIONS),
        fillers=(*_ENGLISH_HESITATIONS, *_ENGLISH_PLEASE),
    ),
}
_COMPLETE: Final = frozenset(w for each in PRESET_PAUSE.values() for w in each.complete)
_FILLERS: Final = frozenset(w for each in PRESET_PAUSE.values() for w in each.fillers)
_OPEN: Final = frozenset(w for each in PRESET_PAUSE.values() for w in (*each.ends, *each.wait))
_PHRASES: Final = _COMPLETE | _FILLERS | _OPEN
# The marks the words are read at the end of, as written: what may close a sentence after its
# last mark, a question's marks, a text trailing off, and the marks inside a sentence.
_CLOSERS: Final = "\"'\u201d\u2019\u00bb)]}"
_QUESTION: Final = ("?", "\u061f")  # the question mark, and the Arabic one
_TRAILING: Final = ("...", "\u2026")  # three dots, and the ellipsis
# The comma and the Arabic comma, the hyphen and the en and em dashes, the colon, the semicolon
# and the Arabic semicolon.
_INSIDE: Final = (",", "\u060c", "-", "\u2013", "\u2014", ":", ";", "\u061b")


def pause_verdict(text: str) -> PauseVerdict | None:
    """What the lists say of `text`, the words heard up to a pause (the module's docstring):
    `complete`, `open`, or None when they leave it to the model (a text with no word
    included)."""
    written = "".join(char for char in text if unicodedata.category(char) != "Cf")
    written = written.rstrip().rstrip(_CLOSERS).rstrip()
    if written.endswith(_TRAILING):
        return "open"
    words = rule_form(written).split()
    if words and words[-1].isdigit():  # a number still being read, a question mark or not
        return "open"
    if written.rstrip("!").endswith(_QUESTION):
        return "complete"
    if written.endswith(_INSIDE):
        return "open"
    if not words:
        return None
    tokens = phrase_tokens(words, _PHRASES)
    if tokens[-1] in _OPEN:
        return "open"
    placed = all(token in _COMPLETE or token in _FILLERS for token in tokens)
    return "complete" if placed and any(token in _COMPLETE for token in tokens) else None
