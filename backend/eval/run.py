"""
Measure search quality with real APIs: does a known paper come back for its topic?

    py -m eval.run              expansion + search (about 1 LLM call per topic)
    py -m eval.run --no-llm     search only
    py -m eval.run --critic     the full pipeline up to the final papers
    options: --start N --count N   run part of the topics, to stay within free limits
             --pause N             wait N seconds between topics; use about 25 with --critic
                                   on Groq's free tier
             --save FILE           write the details as JSON

Run it from backend/ before and after changing prompts, models or ranking settings.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

from app.agent.critic_agent import critique_results
from app.agent.Librarian_agent import SearchUnavailable, search_and_rank
from app.agent.query_expansion_agent import MAX_SEARCHES, MAX_TITLES, expand_query
from app.services.llm import LLMUnavailable

TOPICS = json.loads(Path(__file__).with_name("topics.json").read_text("utf-8"))


def plain(title: str) -> str:
    return re.sub(r"\W", "", title.lower())


def rank_of(expected: str, papers: list[dict]) -> int | None:
    for i, paper in enumerate(papers, 1):
        if plain(paper["title"]).startswith(plain(expected)):
            return i
    return None


def run_topic(case: dict, args) -> dict:
    started = time.monotonic()
    state = {"topic": case["query"], "expanded_queries": [], "years": None}
    row = {**case, "llm_failed": False}
    if not args.no_llm:
        try:
            expanded = expand_query(case["query"], [])
            state.update(
                topic=expanded.topic,
                expanded_queries=expanded.searches[:MAX_SEARCHES] + expanded.titles[:MAX_TITLES],
            )
        except LLMUnavailable:
            row["llm_failed"] = True
    try:
        state = search_and_rank(state)
    except SearchUnavailable:
        return {**row, "search_failed": True, "candidate_rank": None, "final_rank": None,
                "seconds": round(time.monotonic() - started, 1)}
    row["searches"] = state["search_terms"]
    row["candidate_rank"] = rank_of(case["expect"], state["results"])
    if args.critic:
        final = critique_results(state)["results"]
        row["final_rank"] = rank_of(case["expect"], final)
        row["final"] = [(p["score"], p["title"]) for p in final]
        row["llm_failed"] |= bool(final) and final[0]["score"] is None
    row["seconds"] = round(time.monotonic() - started, 1)
    return row


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Measure search quality")
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--critic", action="store_true")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=len(TOPICS))
    parser.add_argument("--pause", type=float, default=0)
    parser.add_argument("--save")
    args = parser.parse_args()

    rows = []
    for case in TOPICS[args.start:args.start + args.count]:
        if rows:
            time.sleep(args.pause)
        row = run_topic(case, args)
        rows.append(row)
        print(f"candidate={row['candidate_rank']} final={row.get('final_rank', '-')} "
              f"{row['seconds']}s{' LLM FAILED' if row['llm_failed'] else ''}"
              f"{' SEARCH FAILED' if row.get('search_failed') else ''} | "
              f"{row['expect'][:60]}", flush=True)
        if args.save:  # after every topic, so a crash loses nothing
            Path(args.save).write_text(
                json.dumps(rows, indent=1, ensure_ascii=False), "utf-8")

    total = len(rows)
    print(f"\nReached the critic: {sum(bool(r['candidate_rank']) for r in rows)}/{total}")
    if args.critic:
        print(f"In the final papers: {sum(bool(r['final_rank']) for r in rows)}/{total}")
    print(f"Search failures: {sum(bool(r.get('search_failed')) for r in rows)}/{total}")
    print(f"LLM failures: {sum(r['llm_failed'] for r in rows)}/{total}, "
          f"average {sum(r['seconds'] for r in rows) / total:.1f}s")


if __name__ == "__main__":
    main()
