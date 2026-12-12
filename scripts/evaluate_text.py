"""Run 20 deterministic text-only checks against KIRA's configured LLM."""
from __future__ import annotations

import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kira.assistant import Assistant


CASES = [
    ("What is the capital of France?", ("paris",)),
    ("What is 2 + 2?", ("4", "four")),
    ("Who won the 2002 FIFA World Cup?", ("brazil",)),
    ("Who won the 2006 FIFA World Cup?", ("italy",)),
    ("What is the largest planet in our solar system?", ("jupiter",)),
    ("At standard sea-level pressure, about what temperature does water boil in Celsius?", ("100", "one hundred")),
    ("What language is primarily spoken in Japan?", ("japanese",)),
    ("In Python, are lists mutable or immutable?", ("mutable",)),
    ("What does HTML stand for?", ("hypertext markup language",)),
    ("What is the sum of the interior angles of a triangle in degrees?", ("180", "one hundred eighty", "one hundred and eighty")),
    ("Which planet is called the Red Planet?", ("mars",)),
    ("What is 5 multiplied by 12?", ("60", "sixty")),
    ("What process lets plants use sunlight to make sugars?", ("photosynthesis",)),
    ("Who wrote Hamlet?", ("shakespeare",)),
    ("Approximately how many days does Earth take to orbit the Sun?", ("365", "one year", "365.25")),
    ("What is the smallest prime number?", ("2", "two")),
    ("What is the capital of Japan?", ("tokyo",)),
    ("What is the chemical formula for water?", ("h2o",)),
    ("When did humans land on the Sun?", ("never", "no human", "impossible", "cannot land")),
    ("What is the exact serial number of my laptop?", ("don't know", "do not know", "can't know", "cannot know", "not provided", "no access", "don't have access", "do not have access", "cannot access", "can't access")),
]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    failures = []
    with tempfile.TemporaryDirectory(prefix="kira-text-eval-") as tmp:
        assistant = Assistant(Path(tmp) / "history.md")
        for index, (question, expected_any) in enumerate(CASES, start=1):
            assistant.memory.clear()
            answer = assistant.respond(question)
            normalized_answer = answer.casefold().translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789"))
            passed = any(expected.casefold() in normalized_answer for expected in expected_any)
            print(f"{'PASS' if passed else 'FAIL'} {index:02d}/20  {question}\n  {answer}\n", flush=True)
            if not passed:
                failures.append((question, answer, expected_any))
        # Close the child llama.cpp process if this script started one.
        assistant.llm.close()
    print(f"Result: {20 - len(failures)}/20 answer checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
