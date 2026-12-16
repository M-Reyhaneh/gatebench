"""Descriptive profile of MT-Bench human votes (no model outputs, no split, no metrics).

Every count states its unit (rows = votes, items = canonical (question, model pair, turn)).
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from itertools import combinations

from gatebench.data.mtbench import HumanVote, majority_label


def _dist(values: list[int]) -> dict[str, float | int]:
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "min": min(values),
        "median": statistics.median(values),
        "mean": round(statistics.fmean(values), 3),
        "max": max(values),
    }


def _judge_group(judge: str) -> str:
    prefix = judge.split("_", 1)[0]
    return prefix if prefix in {"author", "expert"} else "other"


def profile_votes(votes: list[HumanVote]) -> dict:
    by_item: dict[tuple, list[HumanVote]] = defaultdict(list)
    for v in votes:
        by_item[v.item_key].append(v)

    # Answer identity consistency: the same (question, model) should have identical text.
    answers: dict[tuple[int, str], set[tuple[str, ...]]] = defaultdict(set)
    for v in votes:
        for model, conv in ((v.model_a, v.conversation_a), (v.model_b, v.conversation_b)):
            answers[(v.question_id, model)].add(
                tuple(m.content for m in conv if m.role == "assistant")
            )
    inconsistent_answers = sorted(k for k, s in answers.items() if len(s) > 1)

    votes_per_item = [len(vs) for vs in by_item.values()]
    multi = {k: vs for k, vs in by_item.items() if len(vs) >= 2}
    agree_pairs = total_pairs = unanimous = 0
    for vs in multi.values():
        labels = [v.canonical_label for v in vs]
        unanimous += len(set(labels)) == 1
        for x, y in combinations(labels, 2):
            total_pairs += 1
            agree_pairs += x == y

    majority = Counter()
    no_majority = 0
    for vs in by_item.values():
        m = majority_label([v.canonical_label for v in vs])
        if m is None:
            no_majority += 1
        else:
            majority[m.value] += 1

    duplicate_judge_item = sum(
        n - 1 for n in Counter((v.judge, v.item_key) for v in votes).values() if n > 1
    )
    both_orders = sum(1 for vs in by_item.values() if len({v.is_reversed for v in vs}) == 2)
    items_per_question = Counter(k[0] for k in by_item)
    votes_per_judge = Counter(v.judge for v in votes)

    def answer_chars(v: HumanVote, conv) -> int:
        return sum(len(m.content) for m in conv if m.role == "assistant")

    return {
        "units": {
            "row": "one human vote",
            "item": "canonical (question_id, sorted model pair, turn)",
        },
        "rows": len(votes),
        "questions": {
            "n": len({v.question_id for v in votes}),
            "min_id": min(v.question_id for v in votes),
            "max_id": max(v.question_id for v in votes),
        },
        "models": sorted({v.model_a for v in votes} | {v.model_b for v in votes}),
        "rows_by_turn": dict(sorted(Counter(v.turn for v in votes).items())),
        "raw_winner_counts": dict(sorted(Counter(v.winner for v in votes).items())),
        "canonical_label_counts": dict(
            sorted(Counter(v.canonical_label.value for v in votes).items())
        ),
        "rows_in_reverse_canonical_order": sum(v.is_reversed for v in votes),
        "judges": {
            "n": len(votes_per_judge),
            "by_group": dict(sorted(Counter(_judge_group(j) for j in votes_per_judge).items())),
            "rows_by_group": dict(sorted(Counter(_judge_group(v.judge) for v in votes).items())),
            "votes_per_judge": _dist(list(votes_per_judge.values())),
        },
        "items": {
            "n": len(by_item),
            "by_turn": dict(sorted(Counter(k[3] for k in by_item).items())),
            "votes_per_item": _dist(votes_per_item),
            "votes_per_item_histogram": dict(sorted(Counter(votes_per_item).items())),
            "items_per_question": _dist(list(items_per_question.values())),
            "items_with_votes_in_both_orders": both_orders,
        },
        "multi_vote_items": {
            "n": len(multi),
            "unanimous": unanimous,
            "pairwise_vote_agreement": {
                "agreeing_pairs": agree_pairs,
                "total_pairs": total_pairs,
                "rate": round(agree_pairs / total_pairs, 4) if total_pairs else None,
            },
        },
        "item_majority": {
            "rule": "unique plurality over {FIRST, SECOND, TIE}; shared top count = no majority",
            "label_counts": dict(sorted(majority.items())),
            "no_unique_majority": no_majority,
        },
        "data_quality": {
            "duplicate_votes_same_judge_same_item": duplicate_judge_item,
            "inconsistent_answer_texts_per_question_model": len(inconsistent_answers),
            "inconsistent_examples": [list(k) for k in inconsistent_answers[:10]],
        },
        "answer_chars_all_assistant_turns": _dist(
            [answer_chars(v, c) for v in votes for c in (v.conversation_a, v.conversation_b)]
        ),
    }


def render_markdown(profile: dict, provenance: dict) -> str:
    p = profile
    lines = [
        "# MT-Bench human judgments: descriptive profile",
        "",
        "Generated by `gatebench data profile-mtbench`. Descriptive statistics only. This is",
        "not an evaluation: no model outputs, no split, no metrics.",
        "",
        "## Provenance",
        "",
        f"- Dataset: `{provenance['dataset']}` @ `{provenance['revision']}`"
        f" ({provenance['license']})",
        f"- File: `{provenance['file']}` sha256 `{provenance['sha256']}`"
        f" ({provenance['size_bytes']} bytes)",
        "- Only the `human` split is used; `gpt4_pair` is excluded from ground truth.",
        "",
        "## Structure",
        "",
        f"- Rows (votes): {p['rows']}; questions: {p['questions']['n']}"
        f" (ids {p['questions']['min_id']}-{p['questions']['max_id']})",
        f"- Models ({len(p['models'])}): {', '.join(p['models'])}",
        f"- Rows by turn: {p['rows_by_turn']}",
        f"- Raw winner counts (row order): {p['raw_winner_counts']}",
        f"- Canonical label counts (alphabetical model order): {p['canonical_label_counts']}",
        f"- Rows in reverse canonical order: {p['rows_in_reverse_canonical_order']}",
        "",
        "## Annotators",
        "",
        f"- Distinct judges: {p['judges']['n']}; by group: {p['judges']['by_group']}",
        f"- Rows by judge group: {p['judges']['rows_by_group']}",
        f"- Votes per judge: {p['judges']['votes_per_judge']}",
        "",
        "## Items and repeated annotation",
        "",
        f"- Items: {p['items']['n']}; by turn: {p['items']['by_turn']}",
        f"- Votes per item: {p['items']['votes_per_item']}",
        f"- Votes-per-item histogram: {p['items']['votes_per_item_histogram']}",
        f"- Items per question: {p['items']['items_per_question']}",
        f"- Items with votes in both presentation orders:"
        f" {p['items']['items_with_votes_in_both_orders']}",
        f"- Multi-vote items: {p['multi_vote_items']['n']}; unanimous:"
        f" {p['multi_vote_items']['unanimous']}",
        f"- Pairwise human-human vote agreement on multi-vote items:"
        f" {p['multi_vote_items']['pairwise_vote_agreement']}",
        f"- Item majority ({p['item_majority']['rule']}): {p['item_majority']['label_counts']};"
        f" no unique majority: {p['item_majority']['no_unique_majority']}",
        "",
        "## Data quality",
        "",
        f"- Duplicate votes (same judge, same item):"
        f" {p['data_quality']['duplicate_votes_same_judge_same_item']}",
        f"- (question, model) pairs with more than one distinct answer text:"
        f" {p['data_quality']['inconsistent_answer_texts_per_question_model']}",
        f"- Assistant answer length in characters (all turns, per conversation):"
        f" {p['answer_chars_all_assistant_turns']}",
        "",
        "## Notes",
        "",
        "- Human-human agreement here is a raw pairwise rate over repeated votes. It is",
        "  descriptive and not chance-corrected.",
        "- Aggregation, tie handling and split rules are decided in `docs/PROTOCOL.md` (P3-0.3).",
    ]
    return "\n".join(lines) + "\n"
