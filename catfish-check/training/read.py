"""Lets the language model on this PC read practice chats: python3 read.py ANSWERS.jsonl CHATS.json [CHATS.json ...]

Uses the same code as a real check, so Ollama has to run. Answers are kept in ANSWERS.jsonl, and a stopped run goes on where it was.
At the end it prints how many chats got a caution from the model, from the word rules, and from either.
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent / "six")]
out, *files = map(Path, sys.argv[1:])
sys.argv[1:] = [str(Path(__file__).parents[1]), str(files[0])]   # score.py reads which program to test from here
import reader  # noqa: E402
import score  # noqa: E402

if __name__ == "__main__":
    problem = reader.ready()
    if problem:
        sys.exit(problem)
    known = {(x["file"], x["n"]): x for x in map(json.loads, out.read_text().splitlines())} if out.exists() else {}
    for path in files:
        total = Counter()
        for n, c in enumerate(json.loads(path.read_text())):
            key = (f"{path.parent.name}/{path.name}", n)
            if key not in known:
                start = time.time()
                answer = reader.read([{"sender": who, "text": text} for _, who, text in c["messages"]], "them")
                known[key] = {"file": key[0], "n": n, "lang": c["lang"], "seconds": round(time.time() - start, 1), "answer": answer}
                with out.open("a") as f:
                    f.write(json.dumps(known[key], ensure_ascii=False) + "\n")
            answer, rules = known[key]["answer"], score.run(c)[0] != ""
            kind, warned = "asks" if c.get("asks") else "", answer.get("verdict") == "scam" and bool(answer.get("sure"))
            total.update({(kind, "all"): 1, (kind, "model"): warned, (kind, "rules"): rules, (kind, "either"): warned or rules, (kind, "leans"): answer.get("verdict") == "scam" and not warned, (kind, "no answer"): "error" in answer})
        for kind in ("", "asks"):
            if total[kind, "all"]:
                print(f"{path.stem}{' (asks for a loan)' if kind else ''}: of {total[kind, 'all']},", ", ".join(f"{x} {total[kind, x]}" for x in ("model", "rules", "either", "leans", "no answer")))
