import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const { askView } = createRequire(import.meta.url)("../../web/analyse/ask.js");

test("a found answer shows its text and a clickable time only for found quotes", () => {
  const v = askView({ status: "done", text: "q?", answer: { found: true, answer: "Yes.",
    quotes: [{ quote: "said", verified: true, at_ms: 65000 }, { quote: "invented", verified: false }] } });
  assert.equal(v.answer, "Yes.");
  assert.deepEqual(v.quotes, [{ quote: "said", at_ms: 65000, label: "▶ 01:05" },
    { quote: "invented", at_ms: null, label: "not found in the transcript" }]);
});

test("not found, waiting and failed each say so in plain words", () => {
  const nf = askView({ status: "done", answer: { found: false, answer: "", quotes: [] } });
  assert.equal(nf.answer, "Not found in this recording.");
  assert.deepEqual(nf.quotes, []);
  assert.equal(askView({ status: "done", answer: { found: false, unbacked: true, answer: "", quotes: [] } }).answer,
    "No answer: the model could not point to a line in the recording.");
  assert.equal(askView({ status: "queued", answer: null }).answer, "Waiting to answer...");
  assert.equal(askView({ status: "running", answer: null }).answer, "Looking through the transcript...");
  assert.equal(askView({ status: "failed", error: "boom", answer: null }).answer, "Could not answer: boom");
});
