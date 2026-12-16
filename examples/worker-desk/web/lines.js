// The conversation, spoken and typed lines in the order they came (`Lines`). During a call the
// lines are the call's own captions: the person's turn once heard, the assistant's reply growing
// clause by clause as it is said, a clause a stop cut marked. A typed line shows at once and is
// matched with its caption when that comes, so it is never shown twice.

export class Lines {
  #list;
  #empty;
  #typed;
  #turns = new Map(); // the person's lines of this call, by turn
  #replies = new Map(); // the assistant's, by reply: its line's text element and its clauses
  #waiting = []; // typed lines whose caption has not come

  // `list`, the element that holds the lines; `empty`, what shows while there are none; `typed`,
  // a function giving the word that marks a typed line.
  constructor(list, empty, typed) {
    this.#list = list;
    this.#empty = empty;
    this.#typed = typed;
  }

  // A new call numbers its turns and replies from the start again.
  call() {
    this.#turns.clear();
    this.#replies.clear();
    this.#waiting = [];
  }

  // Every line gone, then `lines` as the server kept them (a page opened again).
  seed(lines) {
    this.call();
    this.#list.replaceChildren();
    for (const { who, how, text } of lines) this.#add(who, how).textContent = text;
    this.#empty.hidden = lines.length > 0;
  }

  // A line the person typed; `spoken_for` when a call will caption it.
  typed(text, spoken_for) {
    const shown = this.#add("person", "typed");
    shown.textContent = text;
    if (spoken_for) this.#waiting.push({ text, shown });
  }

  caption({ speaker, text, turn_id, reply_id, clause, cut }) {
    if (speaker === "caller") {
      const at = this.#waiting.findIndex((each) => each.text === text.trim());
      const typed = at >= 0 ? this.#waiting.splice(at, 1)[0].shown : null;
      const shown = this.#turns.get(turn_id) ?? typed ?? this.#add("person", "spoken");
      this.#turns.set(turn_id, shown);
      shown.textContent = text;
      return;
    }
    let reply = this.#replies.get(reply_id);
    if (!reply) {
      reply = { shown: this.#add("talker", "spoken"), clauses: new Map() };
      this.#replies.set(reply_id, reply);
    }
    reply.clauses.set(clause, cut ? `${text} …` : text);
    const said = [...reply.clauses].sort(([a], [b]) => a - b).map(([, each]) => each);
    reply.shown.textContent = said.join(" ");
  }

  #add(who, how) {
    const line = document.createElement("li");
    line.className = `line ${who}`;
    line.dir = "auto";
    const shown = document.createElement("span");
    line.append(shown);
    if (how === "typed") {
      const mark = document.createElement("small");
      mark.textContent = this.#typed();
      line.append(mark);
    }
    this.#list.append(line);
    this.#empty.hidden = true;
    line.scrollIntoView({ block: "nearest" });
    return shown;
  }
}
