"""The model's own progress line on each tool call (`session.model_progress_line`, off by default,
GP-18; plan 012's G22): the owner, after their calls of 2026-11-25, wanted lines such as "Let me
check" or «ثواني بس» made with the context of the tool or the conversation, more natural and less
robotic. The session says the line at the tool's progress time (voice/session/talker_progress.py).

- **Offered** (`ToolLines.schemas`): each of the agent's tools that has a progress line
  (`Tool.progress`) is shown to the model with one more argument, `LINE` (required, last, so the
  model writes it after the tool's own arguments and can say what it looks for), unless the
  tool's own parameters already hold that name: such a tool is shown as it is and gets no line.
  Its description (`line_told`) asks for one short, natural sentence a person says while doing
  it, never a clipped label (G22's line read: 19 of 77 lines were "Adding note" and the like),
  in the reply's language and register as the reply-language line names them (agent/prompt.py's
  `reply_in`: a Saudi reply's line in the Saudi dialect, an MSA reply's in MSA; 4 of G22's 6
  Arabic lines were formal Arabic in a Saudi call). An action, which is read back rather than
  run, a tool with no progress line and a tool that says it takes none (`Tool.model_line` False,
  as a tool that changes things does: its line is said while the change may not be agreed yet,
  as G22 heard "Saving your note" while the write was held) are shown as they are.
- **Taken off** (`ToolLines.taken`): before a call of a tool offered the line runs, the argument
  is taken out of the call's JSON arguments, so no tool ever sees it: the tool's start
  (`ToolBegan`), its trace and its run read the arguments without it, while the model's own
  request keeps it in the calls the talker keeps for the next turns, as the model wrote it. So
  is a line the model writes on a call it was never offered one (a tool that changes things, a
  tool with no progress line, an action), as it does once it has seen the argument on the other
  tools: such a line is taken off too and never said, its stock line kept (the owner's try 5 of
  plan 012: Google Docs' create, a write, refused the argument it was never offered, three times
  in one turn). Only a tool or action whose own parameters hold the name keeps it. A call whose
  arguments are not a JSON object is left as it came, for the runner to refuse.
- **Checked** (`ToolLines.check`): a line is said only as plain speech (agent/plain_speech.py),
  holding no leak of the model's reasoning, stage note or tag (agent/leaked_reasoning.py, read as
  the reply's own text is) and no ID-shaped number the call's evidence lacks (rule B), and within
  its own rails: at most `MAX_WORDS` words, no digit, no question, no yes or no word (the yes
  rule's lists, but «اي», which MSA reads as "any"), no word that says the tool's work is done
  (`DONE`, and rule A's claims of any action with the settings' `guard.claims`), and in the
  reply's language by its script (more words in Arabic letters than in Latin ones for Arabic, the
  switch note's count). A missing or empty line is none; a refused one is its `Refusal`, which
  agent/tool_calls.py logs alone, never the line's words, the tool's stock line said instead.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from t2_agentic_voice.actions.runner import ToolRunner
from t2_agentic_voice.agent.language import Register, script_words
from t2_agentic_voice.agent.leaked_reasoning import LeakedReasoning
from t2_agentic_voice.agent.plain_speech import is_speech, spoken
from t2_agentic_voice.agent.prompt import reply_in
from t2_agentic_voice.core.settings.guard import GuardSettings
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.settings.words import primary_code
from t2_agentic_voice.domain.claims import any_action_claims
from t2_agentic_voice.domain.guard_ids import check_ids
from t2_agentic_voice.domain.interruption_words import QUESTION_MARKS
from t2_agentic_voice.domain.ports.chat_model import ToolCallRequest, ToolSchema
from t2_agentic_voice.domain.text.words import phrase_tokens
from t2_agentic_voice.domain.words import rule_form
from t2_agentic_voice.domain.yes_words import PRESET_CONSENT

# The argument each tool offered the line takes, and what the model reads of it (`line_told`):
# two sentences of the kind it asks for, then the reply's language and register (`reply_in`).
LINE: Final = "line_for_caller"
EXAMPLES: Final = ("Let me check your notes.", "One moment, I'm looking that up.")
LINE_TOLD: Final = (
    "What you say to the caller while this runs: one short, natural sentence a person would say "
    'while doing it, in your own words, such as "{0}" or "{1}"; a few words, never a clipped '
    "label. Say it {reply_in}, as your reply is. Never a result, a number, a yes or a no, and "
    "never that it is done."
)
# The most words a line may have: a short sentence of about four to twelve.
MAX_WORDS: Final = 12
# Why a line was refused (the module's docstring).
Refusal = Literal["not_speech", "leak", "long", "number", "question", "yes_no", "done", "language"]
# The no words a line may not hold, as the rule reads them: no, nope, nah; la, laa', kalla (no).
_NO: Final = ("no", "nope", "nah", "لا", "لاء", "كلا")
# The yes rule's yes word a line may hold: ay (yes, Saudi), which MSA reads as "any": alef, yeh.
_ANY: Final = "اي"
# The words that say a tool's work is done, in the rule's form (teh marbuta written heh, every
# alef bare); each Arabic comment gives the word's sound and meaning, then its letters.
DONE: Final = (
    *("done", "found", "finished", "complete", "completed", "saved", "added", "deleted"),
    *("removed", "booked", "sent", "created", "updated", "cancelled", "canceled", "confirmed"),
    *("all set", "here it is", "here they are"),
    "تم",  # tamm, done: teh, meem
    "تمت",  # tammat, it was done: teh, meem, teh
    "خلصت",  # khallast, I finished: khah, lam, sad, teh
    "خلصنا",  # khallasna, we finished: khah, lam, sad, noon, alef
    "انتهيت",  # intaheit, I finished: alef, noon, teh, heh, yeh, teh
    # intaheina, we finished: alef, noon, teh, heh, yeh, noon, alef
    "انتهينا",
    "لقيت",  # lageet, I found: lam, qaf, yeh, teh
    "لقيتها",  # lageetha, I found it: lam, qaf, yeh, teh, heh, alef
    "لقيته",  # lageeteh, I found it: lam, qaf, yeh, teh, heh
    "وجدت",  # wajadt, I found: waw, jeem, dal, teh
    "حفظت",  # hafatht, I saved: hah, feh, zah, teh
    "اضفت",  # adaft, I added: alef, dad, feh, teh
    "ضفت",  # dhift, I added (Saudi): dad, feh, teh
    "حذفت",  # hathaft, I deleted: hah, thal, feh, teh
    "سجلت",  # sajjalt, I registered: seen, jeem, lam, teh
    "حجزت",  # hajazt, I booked: hah, jeem, zain, teh
    "ارسلت",  # arsalt, I sent: alef, reh, seen, lam, teh
    "خلاص",  # khalas, done: khah, lam, alef, sad
    "جاهز",  # jahiz, ready: jeem, alef, heh, zain
    "جاهزه",  # jahza, ready: jeem, alef, heh, zain, heh
)


@dataclass(frozen=True, slots=True)
class LineVerdict:
    """What the check made of a line: its words as said (`text`, spaces made one and the marks
    plain speech takes out), or why it was refused (`refused`); neither for a line that says
    nothing."""

    text: str | None = None
    refused: Refusal | None = None


def line_told(language: LanguageTag, register: Register = "saudi", *, held: bool = False) -> str:
    """The line's description for a reply in `language` to a caller whose Arabic is in
    `register`, `held` for the whole call or not (the module's docstring)."""
    return LINE_TOLD.format(*EXAMPLES, reply_in=reply_in(language, register, held=held))


def with_line(schema: ToolSchema, told: str) -> ToolSchema:
    """`schema` with the line's argument, described by `told`, added, required, after its own
    (the module's docstring)."""
    parameters = dict(schema.parameters)
    given = parameters.get("properties")
    properties = dict(given) if isinstance(given, Mapping) else {}
    properties[LINE] = {"type": "string", "description": told}
    required = parameters.get("required")
    parameters["properties"] = properties
    parameters["required"] = [*(required if isinstance(required, list) else ()), LINE]
    return ToolSchema(name=schema.name, description=schema.description, parameters=parameters)


def _takes_line(schema: ToolSchema) -> bool:
    """Whether `schema`'s own parameters leave the line's name free."""
    properties = schema.parameters.get("properties")
    return not (isinstance(properties, Mapping) and LINE in properties)


class ToolLines:
    """The model's own progress lines of one reply (the module's docstring): offered on each of
    `runner`'s tools with a progress line that takes one, described for the caller's `register`,
    `held` for the call or not, and checked by the reply's `guard` settings, the call's `year`,
    the call's `evidence` so far (rule B's) and the agent's tool and action `names` (the tags a
    stage note may write); `actions`, the schemas of the agent's actions, each of which keeps an
    argument of the line's name when its own parameters hold one."""

    def __init__(
        self,
        runner: ToolRunner,
        *,
        guard: GuardSettings,
        year: int,
        evidence: Callable[[], Sequence[str]],
        names: Sequence[str] = (),
        register: Register = "saudi",
        held: bool = False,
        actions: Sequence[ToolSchema] = (),
    ) -> None:
        self._guard, self._year, self._evidence, self._names = guard, year, evidence, tuple(names)
        self._register, self._held = register, held
        self.offered = frozenset(
            schema.name
            for schema in runner.schemas()
            if (tool := runner.tool(schema.name)) is not None
            and tool.progress is not None
            and tool.model_line
            and _takes_line(schema)
        )
        self._own = frozenset(
            schema.name for schema in (*runner.schemas(), *actions) if not _takes_line(schema)
        )
        yes = {rule_form(word) for words in PRESET_CONSENT.values() for word in words.yes} - {_ANY}
        self._yes_no = frozenset(yes | {rule_form(word) for word in _NO})
        claims = any_action_claims(guard.claims)
        self._done = frozenset(rule_form(word) for word in (*DONE, *claims)) - {""}
        self._phrases = self._yes_no | self._done

    def schemas(
        self, schemas: Sequence[ToolSchema], language: LanguageTag
    ) -> tuple[ToolSchema, ...]:
        """`schemas`, the tools a request of a reply in `language` offers, each offered the line
        with its argument."""
        told = line_told(language, self._register, held=self._held)
        return tuple(with_line(e, told) if e.name in self.offered else e for e in schemas)

    def taken(self, call: ToolCallRequest) -> tuple[ToolCallRequest, str | None]:
        """`call` as its tool runs it, the line's argument taken out, and the line it held: a
        text, or None when it held none or was never offered one (a stray line, taken out all
        the same); as it came, with none, for a tool whose own parameter holds the name, or
        arguments that are not a JSON object."""
        if call.name in self._own:
            return call, None
        try:
            given = json.loads(call.arguments)
        except ValueError:
            return call, None
        if not isinstance(given, dict) or LINE not in given:
            return call, None
        line = given.pop(LINE)
        ran = call.model_copy(update={"arguments": json.dumps(given, ensure_ascii=False)})
        said = isinstance(line, str) and call.name in self.offered
        return ran, line if said else None

    def check(self, line: str, language: LanguageTag) -> LineVerdict:
        """`line`, said in a reply in `language`, as the module's docstring checks it."""
        text = spoken(line)
        if not text:
            return LineVerdict()
        refused = self._refused(text, language)
        return LineVerdict(refused=refused) if refused is not None else LineVerdict(text=text)

    def _refused(self, text: str, language: LanguageTag) -> Refusal | None:
        if not is_speech(text):
            return "not_speech"
        leak = LeakedReasoning(
            arabic=language != "en", stage_notes=self._guard.drop_stage_notes, names=self._names
        )
        leak.text(text)
        leak.close()
        if leak.found:
            return "leak"
        if len(text.split()) > MAX_WORDS:
            return "long"
        evidence = self._evidence()
        ids = check_ids(text, evidence=evidence, settings=self._guard, year=self._year)
        if any(char.isdigit() for char in text) or not ids.passed:
            return "number"
        if any(mark in text for mark in QUESTION_MARKS):
            return "question"
        tokens = phrase_tokens(rule_form(text).split(), self._phrases)
        if any(token in self._yes_no for token in tokens):
            return "yes_no"
        if any(token in self._done for token in tokens):
            return "done"
        arabic, latin = script_words(text)
        written = "ar" if arabic > latin else "en" if latin > arabic else None
        return None if written == primary_code(language) else "language"
