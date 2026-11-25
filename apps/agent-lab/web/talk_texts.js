// The talk page's own words (talk.js), in English, by the owner's answer of 2026-11-23, each set
// with textContent; a text that holds a name takes it through texts.js' `fill` ("{title}"), never
// as markup. The words a call says on both pages (its states, Connecting, Mute and Unmute, the
// call ended or lost, a start that failed) are texts.js' own, so the lab and the talk page say
// them alike; talk.html holds the words that never change (the link back, Conversation).

export const TALK = {
  pageTitle: "{title} · Agent Lab",
  reading: "Getting the agent…",
  preparing: "Getting {title} ready: the first time can take up to about a minute.",
  ready: "Ready: press Call to talk.",
  notReady: "{title} could not be made ready just now: press Call to try again.",
  call: "Call",
  end: "End",
  serversDown:
    "Some of this agent's tools cannot be reached just now: the call still starts, and the agent says so if it needs them.",
  missing: "This address names no agent: open one from Agent Lab's list.",
  unknown: "There is no such agent: someone may have deleted it.",
  needsFix: "This agent needs a fix in Agent Lab before it can be called.",
  newer: "A newer Agent Lab saved this agent: call it there.",
  unread: "This agent could not be read just now: {why}",
  // A card's row marks (cards.js), as the flight page words them in English.
  marks: { best: "Lowest fare", chosen: "Your pick", unavailable: "Not available" },
};
