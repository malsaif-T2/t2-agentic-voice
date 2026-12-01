"""The waiting lines of an agent with a brain (D-150): what the caller hears while a team's agent
works, said from the phrase cache like a tool's progress line (`Language.progress`).

- **`working`**, said once a reply 2.5 s after the caller's turn when nothing was said by then;
  **`still`**, said 10 s after the last thing said while their agent still works, at most three
  times a reply (agent/team_talker.py times both).
- **The library's wordings.** An agent with a brain gets them for each key its team gave none
  of (`with_waiting_lines`, which `VoiceAgent` applies, key by key, so a team's own wording of
  one key keeps the library's of the other); the language presets themselves stay as they are,
  with no progress line. `working` is the owner's wordings of Agent Lab's progress line, said in
  turn; `still` is one line a language.

The Arabic texts are written with `\\u` escapes, as the library's tables of Arabic characters are
(domain/presets.py), each with its sound and meaning in a comment.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from t2_agentic_voice.core.settings.base import read_only
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.declared_language import Language

# The keys of the two waiting lines, as `Language.progress` holds them.
WORKING = "working"
STILL = "still"
WAITING_KEYS = (WORKING, STILL)
# lahza min fadlak (one moment, please): lam, hah, zah, teh marbuta; meem, noon; feh, dad, lam,
# kaf; a full stop. Said in both Arabic presets.
_ONE_MOMENT = "\u0644\u062d\u0638\u0629 \u0645\u0646 \u0641\u0636\u0644\u0643."
# The library's wordings of each waiting line, by its key, then by the language's tag.
WAITING_LINES: Mapping[str, Mapping[LanguageTag, tuple[str, ...]]] = {
    WORKING: {
        "ar-SA": (
            _ONE_MOMENT,
            # khallni ashoof (let me see): khah, lam, noon, yeh; alef with hamza above, sheen,
            # waw, feh; a full stop.
            "\u062e\u0644\u0646\u064a \u0623\u0634\u0648\u0641.",
            # thawani bas (just seconds): theh, waw, alef, noon, yeh; beh, seen; a full stop.
            "\u062b\u0648\u0627\u0646\u064a \u0628\u0633.",
        ),
        "ar": (
            _ONE_MOMENT,
            # da'ni atahaqqaq (let me check): dal, ain, noon, yeh; alef with hamza above, teh,
            # hah, qaf, qaf; a full stop.
            "\u062f\u0639\u0646\u064a \u0623\u062a\u062d\u0642\u0642.",
            # thawanin faqat (seconds only): theh, waw, alef, noon, kasratan; feh, qaf, tah; a
            # full stop.
            "\u062b\u0648\u0627\u0646\u064d \u0641\u0642\u0637.",
        ),
        "en": ("One moment.", "Let me check.", "Just a second."),
    },
    STILL: {
        # lissa ashayyik lak, shukran ala sabrak (still checking for you, thanks for your
        # patience): lam, seen, shadda, alef; alef with hamza above, sheen, yeh, kaf; lam, kaf;
        # the Arabic comma; sheen, kaf, reh, alef, fathatan; ain, lam, alef maksura; sad, beh,
        # reh, kaf; a full stop.
        "ar-SA": (
            "\u0644\u0633\u0651\u0627 \u0623\u0634\u064a\u0643 \u0644\u0643\u060c "
            "\u0634\u0643\u0631\u0627\u064b \u0639\u0644\u0649 \u0635\u0628\u0631\u0643.",
        ),
        # ma zilt atahaqqaq, shukran li-intidharik (I am still checking, thank you for
        # waiting): meem, alef; zain, lam, teh; alef with hamza above, teh, hah, qaf, qaf; the
        # Arabic comma; sheen, kaf, reh, alef, fathatan; lam, alef, noon, teh, zah, alef, reh,
        # kaf; a full stop.
        "ar": (
            "\u0645\u0627 \u0632\u0644\u062a \u0623\u062a\u062d\u0642\u0642\u060c "
            "\u0634\u0643\u0631\u0627\u064b \u0644\u0627\u0646\u062a\u0638\u0627\u0631\u0643.",
        ),
        "en": ("Still on it, thanks for waiting.",),
    },
}


def with_waiting_lines(languages: Sequence[Language]) -> tuple[Language, ...]:
    """Each of `languages`, given the library's wording of each waiting line its team gave none
    of (the module's docstring); one that has both, as it is."""
    return tuple(_filled(language) for language in languages)


def _filled(language: Language) -> Language:
    missing = {
        key: lines[language.tag]
        for key, lines in WAITING_LINES.items()
        if key not in language.progress
    }
    if not missing:
        return language
    progress = read_only({**language.progress, **missing})
    return language.model_copy(update={"progress": progress})
