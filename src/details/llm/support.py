"""quote-support-check: does each found quote back its item? Items with `verified: true` are collected per kind (claim
field table below), sent in batches of BATCH numbered pairs to a code-held prompt, validated with one retry; a pair the
reply leaves out (or a batch whose two replies are invalid) is `unchecked`. Pure with respect to the DB: the step stores
`support: {verdict, reason}` on the items. A verdict is a hint from a small model: items are never removed or edited."""
import json

from jsonschema import Draft202012Validator

from .pipeline import call_validated

BATCH = 15
VERDICTS = ("supports", "partly", "no")
MAX_REASON = 200                  # characters kept of a reason (the prompt asks for under 15 words)
SCHEMA = {"type": "object", "properties": {"verdicts": {"type": "array", "items": {"type": "object", "properties": {
    "n": {"type": "integer"}, "verdict": {"enum": list(VERDICTS)}, "reason": {"type": "string"}},
    "required": ["n", "verdict", "reason"], "additionalProperties": False}}},
    "required": ["verdicts"], "additionalProperties": False}
PROMPT = ("Below are numbered pairs from notes about one recording. Each pair has a claim (what the notes say) and a "
          "quote (words said in the recording). For each pair decide: does the quote support the claim? Answer "
          '"supports" when the quote says what the claim says, "partly" when it backs only part of it or is vague, '
          '"no" when it does not back it or says something else or the opposite. Give a reason under 15 words, in the '
          "same language as the claim. Judge each pair only by its own quote. Reply with JSON only, like "
          '{{"verdicts": [{{"n": 1, "verdict": "supports", "reason": "..."}}]}}, one entry per pair.\n\n{pairs}\n')
UNREAD = "the model's reply could not be read"
MISSING = "the model's reply left this pair out"
# kind -> [(item path, claim field)]: a path is a tuple of keys where "*" walks a list
CLAIMS = {
    "debrief": [(("decisions", "*"), "text"), (("action_items", "*"), "text"), (("risks", "*"), "text"),
                (("open_questions", "*"), "text")],
    "notes": [(("sections", "*", "bullets", "*"), "text")],
    "checklist": [(("items", "*"), "text")],
    "tags": [(("tags", "*"), "name")],
    "brief": [(("decisions", "*"), "text"), (("action_items", "*"), "text"), (("open_questions", "*"), "text"),
              (("chapters", "*"), "title"), (("disagreements", "*", "positions", "*"), "stance")],
}


def _walk(node, pattern, path=()):
    """-> [(path, item)] for every item matching the pattern."""
    if not pattern:
        return [(path, node)]
    key, rest = pattern[0], pattern[1:]
    if key == "*":
        return [x for i, v in enumerate(node if isinstance(node, list) else []) for x in _walk(v, rest, path + (i,))]
    if not isinstance(node, dict) or key not in node:
        return []
    return _walk(node[key], rest, path + (key,))


def pairs(kind, content):
    """-> [{path, claim, quote}] of the items whose quote was found (`verified: true`), in document order per list.
    A brief position's claim is prefixed with its disagreement topic."""
    out = []
    for pattern, field in CLAIMS.get(kind, ()):
        for path, item in _walk(content, pattern):
            if not isinstance(item, dict) or item.get("verified") is not True or not isinstance(item.get("quote"), str):
                continue
            claim = str(item.get(field) or "")
            if kind == "brief" and pattern[0] == "disagreements":
                claim = f"{content['disagreements'][path[1]].get('topic', '')}: {claim}"
            out.append({"path": path, "claim": claim, "quote": item["quote"]})
    return out


def _one(s):
    return " ".join(str(s).split())


def _errors(data, nums):
    errs = [f"{'/'.join(str(p) for p in e.absolute_path) or '(root)'}: {e.message[:200]}"
            for e in sorted(Draft202012Validator(SCHEMA).iter_errors(data), key=lambda e: list(e.absolute_path))[:10]]
    if errs:
        return errs
    seen = set()
    for i, v in enumerate(data["verdicts"]):
        if v["n"] not in nums:
            errs.append(f"verdicts/{i}/n: {v['n']} is not a pair number (pairs: {nums[0]}-{nums[-1]})")
        elif v["n"] in seen:
            errs.append(f"verdicts/{i}/n: pair {v['n']} is answered twice")
        seen.add(v["n"])
    return errs


async def check(chat, items, max_tokens, progress=None):
    """items: pairs() entries. -> ([{verdict, reason}] aligned with items, [Attempt]). LLMError propagates."""
    verdicts, attempts = [], []
    for start in range(0, len(items), BATCH):
        batch = items[start:start + BATCH]
        nums = list(range(1, len(batch) + 1))
        lines = "\n".join(json.dumps({"n": n, "claim": _one(p["claim"]), "quote": _one(p["quote"])}, ensure_ascii=False)
                          for n, p in zip(nums, batch))
        msgs = [{"role": "user", "content": PROMPT.format(pairs=lines)}]
        att = await call_validated(chat, "support", msgs, SCHEMA, lambda d: _errors(d, nums), max_tokens)
        attempts += att
        got = {v["n"]: v for v in att[-1].content["verdicts"]} if att[-1].valid else {}
        for n in nums:
            v = got.get(n)
            verdicts.append({"verdict": v["verdict"], "reason": _one(v["reason"])[:MAX_REASON]} if v else
                            {"verdict": "unchecked", "reason": MISSING if att[-1].valid else UNREAD})
        if progress:
            progress(len(verdicts), len(items))
    return verdicts, attempts
