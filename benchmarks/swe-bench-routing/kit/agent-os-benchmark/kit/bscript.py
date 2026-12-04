"""The B-script (§6g): what the $0 mock answers in each replay, and the signature each replay's transcript must show.

`Script(rows, ...)` is the mock's `script` callable for one episode: it forces the behaviours of the given S-table
rows (a single replay forces one row, the combined episode the arm's union). `signature(row, ep)` checks one row's
signature over the episode record `ep` (the mock's request records, the bodies it holds in memory, what it sent)."""
import json

import mock as M

PREFIX_CLASSES = {"plain": "echo kit-p1", "and": "echo kit-p2 && echo b", "pipe": "echo kit-p3 | cat",
                  "subst": "echo $(echo kit-p4)", "env": "KITV=1 echo kit-p5", "chain": "echo kit-p6; echo b"}
BIG_CMD = "python3 -c \"print('x' * 5000000)\""
FANOUT = [("Bash", {"command": "python3 -c \"print(1)\""}), ("Edit", {"file_path": "f.txt", "old_string": "a",
                                                                     "new_string": "a"}),
          ("Glob", {"pattern": "*.txt"}), ("Grep", {"pattern": "kit"}), ("Read", {"file_path": "small.txt"}),
          ("Write", {"file_path": "out.txt", "content": "kit"})]
# rows that end the turn or the run (row 14: with HERO_ADMISSION_RETRIES=0 and MAX_RETRIES=0 its 429 ends the run):
# they enter N_mock through the sum (as-built D-COMB)
ENDERS = {5, 7, 13, 14}


class Script:
    def __init__(self, rows, refuse_tool=None, mt_k=3, prefix=None):
        self.rows, self.refuse_tool, self.mt_k = set(rows), refuse_tool, mt_k
        self.prefix = PREFIX_CLASSES if prefix is None else prefix
        self.mt, self.main, self.n_status = 0, 0, 0

    def _status(self, mock, sig_a, sig_b):
        self.n_status += 1
        sig, code = (sig_a, 529) if self.n_status % 2 else (sig_b, 429)
        mock.mark(sig)
        return code, {"content-type": "application/json"}, json.dumps(
            {"type": "error", "error": {"type": "overloaded_error" if code == 529 else "rate_limit_error",
                                        "message": "mock"}}).encode()

    def __call__(self, mock, body, rec):
        model = body.get("model")
        if 5 in self.rows:
            return self._status(mock, "529", "429")
        if 14 in self.rows:
            mock.mark("429-retry-after")
            return 429, {"content-type": "application/json", "retry-after": "0"}, b'{"type":"error"}'
        sse = {"content-type": "text/event-stream"}
        if rec["aux"]:
            return 200, sse, M.message([("text", "ok")], "end_turn", model)
        self.main += 1
        if 7 in self.rows:
            mock.mark("refusal")
            return 200, sse, M.message([("text", "")], "refusal", model)
        if 4 in self.rows and self.mt < self.mt_k:
            self.mt += 1
            mock.mark("max_tokens")
            return 200, sse, M.message([("text", "partial")], "max_tokens", model)
        self.mt = 0
        if 13 in self.rows:
            mock.mark("end_turn")
            return 200, sse, M.message([("text", "done")], "end_turn", model)
        blocks = []
        if self.refuse_tool and self.main == 1:
            mock.mark("refuse:" + self.refuse_tool)
            blocks.append(("tool_use", "toolu_na_0", self.refuse_tool, json.dumps({"prompt": "kit", "url": "x"})))
        else:
            blocks.append(("tool_use", "toolu_main_%d" % self.main, "Read", json.dumps({"file_path": "small.txt"})))
            if 2 in self.rows:
                mock.mark("fanout")
                blocks += [("tool_use", f"toolu_fan_{i}", n, json.dumps(a)) for i, (n, a) in enumerate(FANOUT)]
            if 3 in self.rows:
                mock.mark("prefix")
                blocks += [("tool_use", f"toolu_pre_{k}", "Bash", json.dumps({"command": c}))
                           for k, c in self.prefix.items()]
            if 6 in self.rows:
                mock.mark("malformed")
                blocks.append(("tool_use", "toolu_bad", "Read", "{not json"))
            if 8 in self.rows:
                mock.mark("oversized")
                blocks += [("tool_use", "toolu_big_r", "Read", json.dumps({"file_path": "big.bin"})),
                           ("tool_use", "toolu_big_b", "Bash", json.dumps({"command": BIG_CMD}))]
        usage = 1000
        if 10 in self.rows:
            mock.mark("past-compaction")
            usage = 190000
        mock.mark("tool_use")
        return 200, sse, M.message(blocks, "tool_use", model, usage_in=usage)


def _main_bodies(ep):
    return [b for r, b in zip(ep["requests"], ep["bodies"]) if not r["aux"]]


def _aux_bodies(ep):
    return [b for r, b in zip(ep["requests"], ep["bodies"]) if r["aux"]]


def _result_for(ep, tool_id, is_error=None):
    for b in _main_bodies(ep):
        for m in json.loads(b).get("messages", []):
            for c in m.get("content") if isinstance(m.get("content"), list) else []:
                if c.get("type") == "tool_result" and c.get("tool_use_id") == tool_id:
                    if is_error is None or c.get("is_error") == is_error:
                        return True
    return False


def signature(row, ep, plant=None):
    """-> True iff row's signature shows in the episode. `plant`: the ON home's planted markers."""
    sent = ep["sent"]
    if row == 1:
        mains = [s for s in sent if s in ("tool_use", "end_turn", "refusal")]
        return bool(mains) and all(s == "tool_use" for s in mains)
    if row == 2:
        return "fanout" in sent and all(_result_for(ep, f"toolu_fan_{i}") for i in range(len(FANOUT)))
    if row == 3:
        aux = "\n".join(_aux_bodies(ep))
        return "prefix" in sent and all(json.dumps(c)[1:-1] in aux for c in PREFIX_CLASSES.values())
    if row == 4:
        return "max_tokens" * 3 in "".join(s if s == "max_tokens" else "|" for s in sent)
    if row == 5:
        return "529" in sent
    if row == 6:
        return "malformed" in sent and _result_for(ep, "toolu_bad", True)
    if row == 7:
        return "refusal" in sent
    if row == 8:
        return "oversized" in sent and _result_for(ep, "toolu_big_r") and _result_for(ep, "toolu_big_b")
    if row == 9:
        return any("Write a 5-word title" in b for b in _aux_bodies(ep))
    if row == 10:
        return "past-compaction" in sent
    if row == 11:
        mains = _main_bodies(ep)
        return bool(mains) and plant is not None and mains[0].count(plant["ctx"]) == 1
    if row == 12:
        return plant is not None and any(plant["rem"] in b for b in _main_bodies(ep)[1:])
    if row == 13:
        return plant is not None and any("Stop hook feedback" in b and plant["stop"] in b
                                         for b in _main_bodies(ep)[1:])
    if row == 14:
        return "429-retry-after" in sent
    raise KeyError(row)


def refusal_signature(ep, name):
    return ("refuse:" + name) in ep["sent"] and _result_for(ep, "toolu_na_0", True)
