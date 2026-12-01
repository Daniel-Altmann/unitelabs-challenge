"use strict";

// The exporter embeds the workflow vocabulary, official text and device frames from Python.
function compileOfflineCell(source, example) {
  const grammar = example.grammar;
  if (source.trim().replace(/\r\n/g, "\n") === grammar.official) return example;
  const text = source.normalize("NFKC").toLowerCase().replaceAll("ß", "ss")
    .replaceAll(String.fromCharCode(96), "").replace(/^[ \t]*(?:[-*]|\d{1,2}[.)])[ \t]+/gm, "")
    .replace(/\bout[\s-]+([12])\b/g, "out_$1").replace(/\s+/g, " ").trim();
  const matches = [...text.matchAll(new RegExp(grammar.verbs, "g"))];
  const full = (pattern, value) => new RegExp("^(?:" + pattern + ")$").test(value);
  if (matches.length !== 4 || !full("(?:" + grammar.order + "[\\s,]+)*", text.slice(0, matches[0].index))) {
    throw Error("Vier Schritte beschreiben: Mischen, Zentrifugieren mit CW, Messen und Ablegen.");
  }
  const trailing = new RegExp("(?:[\\s.,;!]+(?:" + grammar.order + "|und|and))+$");
  const parts = matches.map((match, index) => {
    const clause = text.slice(match.index, matches[index + 1]?.index ?? text.length).replace(/[ .;,!]+$/, "");
    return index === 3 ? clause : clause.replace(trailing, "").replace(/[ .;,!]+$/, "");
  });
  const parameters = {};
  for (const [index, kind] of ["mix", "spin"].entries()) {
    const label = kind === "mix" ? "Mischen" : "Zentrifugieren";
    const start = parts[index].match(new RegExp("^" + grammar[kind] + " " + grammar.sample + "\\b"));
    if (!start) throw Error(label + ": P1 als Probe angeben.");
    const tail = parts[index].slice(start[0].length);
    const duration = [...tail.matchAll(new RegExp(grammar.duration, "g"))];
    const speed = [...tail.matchAll(new RegExp(grammar.speed, "g"))];
    if (duration.length !== 1 || speed.length !== 1) throw Error(label + ": genau eine Zeit und eine Drehzahl angeben.");
    let words = tail.replace(new RegExp(grammar.duration), "@time").replace(new RegExp(grammar.speed), "@speed");
    if (kind === "spin") {
      const balance = new RegExp("(?<!\\w)" + grammar.balance + "\\b", "g");
      if ([...words.matchAll(balance)].length !== 1) throw Error("CW als Gegengewicht angeben.");
      words = words.replace(balance, "");
    }
    words = words.replace(new RegExp("(?<!\\w)" + grammar.devices[kind] + "\\b", "g"), "")
      .replaceAll(",", " ").trim().replace(/\s+/g, " ");
    if (!full(grammar.measures, words)) throw Error(label + ": zusätzliche oder unklare Angaben.");
    const [whole, fraction = ""] = duration[0][1].replace(",", ".").split(".");
    const seconds = Number(whole + fraction) * (duration[0][2].startsWith("min") ? 60 : 1) / 10 ** fraction.length;
    const rpm = Number(speed[0][1]);
    if (!Number.isInteger(seconds) || seconds < 1 || (kind === "mix" && seconds > 999999)) throw Error(label + ": Zeit in ganzen Sekunden im Gerätebereich angeben.");
    const bounds = kind === "mix" ? [100, 2500] : [1, 1875];
    if (rpm < bounds[0] || rpm > bounds[1]) throw Error(label + ": Drehzahl muss zwischen " + bounds.join(" und ") + " rpm liegen.");
    parameters[kind + "_s"] = seconds;
    parameters[kind + "_rpm"] = rpm;
  }
  if (!full(grammar.measurement, parts[2])) throw Error("Messung: alle 96 Wells bei 492 nm angeben.");
  if (!full(grammar.placement, parts[3])) throw Error("Ablage: P1 auf OUT_1 und CW auf OUT_2 angeben.");
  const frames = example.frames.map(frame => {
    const description = grammar.descriptions[frame.kind];
    if (!description) return frame;
    return {...frame, description: description.replace("{seconds}", parameters[frame.kind + "_s"])
      .replace("{rpm}", parameters[frame.kind + "_rpm"])};
  });
  return {...example, source, parameters, frames};
}
