// The job's panel and the orders sent to it, from the server's state (`showJob`, `showOrders`):
// the goal, the steps as they happen, the card of an open question or of a step that needs a yes,
// and the result. Each is redrawn only when it changed, so a button is never replaced under a
// finger. Every text is set with textContent.

const $ = (id) => document.getElementById(id);

function made(tag, text, className = "") {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = text;
  return element;
}

// Whether `value` differs from what `key` last showed.
const shown = new Map();
function changed(key, value) {
  const now = JSON.stringify(value);
  if (shown.get(key) === now) return false;
  shown.set(key, now);
  return true;
}

function button(text, press, className = "") {
  const element = made("button", text, className);
  element.setAttribute("type", "button");
  element.addEventListener("click", press);
  return element;
}

function card(open, t, language, press) {
  const number = open.number;
  const step = open.kind === "step";
  const said = step && language === "ar" && open.text_ar ? open.text_ar : open.text;
  const text = made("p", said, "asked");
  text.dir = "auto";
  const row = document.createElement("div");
  row.className = "choices";
  if (step) {
    row.append(button(t.approve, () => press("approve", number), "primary"));
    row.append(button(t.decline, () => press("decline", number)));
  } else {
    for (const option of open.options) row.append(button(option, () => press("answer", number, option)));
  }
  const parts = [made("h3", step ? t.step : t.question), text];
  if (open.pays) parts.push(made("p", t.pays, "note"));
  return [...parts, row];
}

// `press(what, number, text)` is called by the card's buttons.
export function showJob(state, t, language, press) {
  const { job, next_up: next } = state;
  if (!changed("job", [job && { ...job, seconds: 0 }, next, language])) return;
  const over = job === null || ["done", "stopped", "failed"].includes(job.state);
  $("goal").textContent = job === null ? t.no_job : job.goal;
  $("job-state").hidden = job === null;
  $("job-state").textContent = job === null ? "" : t.job_states[job.state];
  $("job-state").dataset.state = job === null ? "" : job.state;
  $("card").hidden = !job?.open;
  $("card").replaceChildren(...(job?.open ? card(job.open, t, language, press) : []));
  const steps = (job?.steps ?? []).map((text) => made("li", text, "done"));
  if (job?.current) steps.push(made("li", job.current, "now"));
  $("steps").replaceChildren(...steps);
  $("result").hidden = !job?.result;
  $("result-text").textContent = job?.result ?? "";
  $("next-up").hidden = !next;
  $("next-text").textContent = next ? t.next_up + next : "";
  $("controls").hidden = over;
  $("pause").hidden = job?.state === "paused";
  $("resume").hidden = job?.state !== "paused";
}

export function showOrders(orders, t, language) {
  if (!changed("orders", [orders, language])) return;
  const rows = [...orders].reverse().map((order) => {
    const row = document.createElement("li");
    row.className = `order ${order.status}`;
    row.append(made("b", t.tools[order.tool] ?? order.tool));
    row.append(made("i", t.order[order.status]));
    for (const [name, text] of [[t.heard, order.heard], [t.sent, order.sent]]) {
      if (!text) continue;
      const line = document.createElement("p");
      line.append(made("small", name));
      const words = made("span", text);
      words.dir = "auto";
      line.append(words);
      row.append(line);
    }
    return row;
  });
  $("orders").replaceChildren(...rows);
}
