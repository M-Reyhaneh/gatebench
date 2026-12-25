"""MT-Bench ingestion tests. Synthetic rows only; network is replaced by httpx.MockTransport."""

import hashlib

import httpx
import pandas as pd
import pytest

from gatebench.data import mtbench
from gatebench.data.mtbench import (
    CanonicalLabel,
    IngestionError,
    download_split,
    load_raw,
    normalize,
    normalize_frame,
    to_canonical_label,
)
from gatebench.data.profile import majority_label, profile_votes


def conv(qid: int, model: str, answer_suffix: str = "") -> list[dict]:
    return [
        {"role": "user", "content": f"question {qid} turn 1"},
        {"role": "assistant", "content": f"{model} answer q{qid} t1{answer_suffix}"},
        {"role": "user", "content": f"question {qid} turn 2"},
        {"role": "assistant", "content": f"{model} answer q{qid} t2"},
    ]


def row(qid, a, b, winner, judge, turn=1, **overrides) -> dict:
    r = {
        "question_id": qid,
        "model_a": a,
        "model_b": b,
        "winner": winner,
        "judge": judge,
        "turn": turn,
        "conversation_a": conv(qid, a),
        "conversation_b": conv(qid, b),
    }
    r.update(overrides)
    return r


# Hand-built fixture; expected profile values are computed by hand in the comments.
FIXTURE = [
    # Item X = (1, alpha, beta, 1)
    row(1, "alpha", "beta", "model_a", "expert_1"),  # FIRST
    row(1, "beta", "alpha", "model_b", "expert_2"),  # reversed; alpha wins -> FIRST
    row(1, "alpha", "beta", "tie", "author_1"),  # TIE
    # Item Y = (1, alpha, gamma, 1)
    row(1, "alpha", "gamma", "model_b", "expert_1"),  # SECOND (gamma)
    row(1, "gamma", "alpha", "model_b", "expert_2"),  # reversed; alpha wins -> FIRST
    # Item Z = (2, beta, gamma, 2)
    row(2, "beta", "gamma", "tie", "expert_1", turn=2),  # TIE
]


# ----------------------------------------------------------------- label mapping


@pytest.mark.parametrize(
    ("winner", "reversed_order", "expected"),
    [
        ("model_a", False, CanonicalLabel.FIRST),
        ("model_b", False, CanonicalLabel.SECOND),
        ("model_a", True, CanonicalLabel.SECOND),
        ("model_b", True, CanonicalLabel.FIRST),
        ("tie", False, CanonicalLabel.TIE),
        ("tie", True, CanonicalLabel.TIE),
    ],
)
def test_canonical_label_mapping(winner, reversed_order, expected):
    assert to_canonical_label(winner, reversed_order=reversed_order) is expected


def test_unknown_winner_rejected_by_mapping():
    with pytest.raises(IngestionError):
        to_canonical_label("tie (bothbad)", reversed_order=False)


def test_both_presentation_orders_map_to_same_item_and_identity():
    v1, v2 = normalize([FIXTURE[0], FIXTURE[1]])
    assert v1.item_key == v2.item_key == (1, "alpha", "beta", 1)
    assert not v1.is_reversed and v2.is_reversed
    assert v1.canonical_label is v2.canonical_label is CanonicalLabel.FIRST


# ----------------------------------------------------------------- validation


@pytest.mark.parametrize(
    "bad",
    [
        row(1, "alpha", "beta", "tie (bothbad)", "expert_1"),
        row(1, "alpha", "alpha", "tie", "expert_1"),
        row(1, "alpha", "beta", "tie", "expert_1", turn=3),
        row(1, "alpha", "beta", "tie", ""),
        row(1, "alpha", "beta", "tie", "expert_1", conversation_b=conv(2, "beta")),
        row(1, "alpha", "beta", "tie", "expert_1", conversation_a=conv(1, "alpha")[:1]),
        row(
            1,
            "alpha",
            "beta",
            "tie",
            "expert_1",
            conversation_a=[
                {"role": "assistant", "content": "x"},
                {"role": "user", "content": "y"},
            ],
        ),
        row(
            1,
            "alpha",
            "beta",
            "tie",
            "expert_1",
            conversation_a=[
                {"role": "user", "content": "question 1 turn 1"},
                {"role": "assistant", "content": "x" * (mtbench.MAX_MESSAGE_CHARS + 1)},
            ],
            conversation_b=[
                {"role": "user", "content": "question 1 turn 1"},
                {"role": "assistant", "content": "ok"},
            ],
        ),
    ],
    ids=[
        "unknown_winner",
        "same_model",
        "turn_3",
        "empty_judge",
        "user_turns_differ",
        "too_short_for_turn",
        "role_order",
        "oversized_message",
    ],
)
def test_invalid_rows_raise(bad):
    with pytest.raises(IngestionError):
        normalize([bad])


def test_extra_or_missing_message_fields_rejected():
    bad_conv = [
        {"role": "user", "content": "q", "name": "x"},
        {"role": "assistant", "content": "a"},
    ]
    with pytest.raises(IngestionError):
        normalize([row(1, "a", "b", "tie", "j", conversation_a=bad_conv)])


# ----------------------------------------------------------------- profile (hand-computed)


def test_profile_matches_hand_computation():
    p = profile_votes(normalize(FIXTURE))
    assert p["rows"] == 6
    assert p["questions"]["n"] == 2
    assert p["models"] == ["alpha", "beta", "gamma"]
    assert p["rows_by_turn"] == {1: 5, 2: 1}
    assert p["canonical_label_counts"] == {"FIRST": 3, "SECOND": 1, "TIE": 2}
    assert p["rows_in_reverse_canonical_order"] == 2
    assert p["judges"]["n"] == 3
    assert p["judges"]["by_group"] == {"author": 1, "expert": 2}
    assert p["items"]["n"] == 3
    assert p["items"]["votes_per_item_histogram"] == {1: 1, 2: 1, 3: 1}
    assert p["items"]["items_with_votes_in_both_orders"] == 2
    assert p["multi_vote_items"]["n"] == 2
    assert p["multi_vote_items"]["unanimous"] == 0
    # X: (F,F) agree, (F,T) x2 disagree; Y: (S,F) disagree -> 1 of 4 pairs
    assert p["multi_vote_items"]["pairwise_vote_agreement"] == {
        "agreeing_pairs": 1,
        "total_pairs": 4,
        "rate": 0.25,
    }
    # X majority FIRST, Y split 1-1 (no majority), Z TIE
    assert p["item_majority"]["label_counts"] == {"FIRST": 1, "TIE": 1}
    assert p["item_majority"]["no_unique_majority"] == 1
    assert p["data_quality"]["duplicate_votes_same_judge_same_item"] == 0
    assert p["data_quality"]["inconsistent_answer_texts_per_question_model"] == 0


def test_profile_detects_duplicates_and_inconsistent_answers():
    extra = [
        row(1, "alpha", "beta", "model_a", "expert_1"),  # expert_1 votes on item X again
        row(1, "alpha", "gamma", "tie", "expert_3", conversation_a=conv(1, "alpha", " (edited)")),
    ]
    p = profile_votes(normalize(FIXTURE + extra))
    assert p["data_quality"]["duplicate_votes_same_judge_same_item"] == 1
    assert p["data_quality"]["inconsistent_answer_texts_per_question_model"] == 1
    assert p["data_quality"]["inconsistent_examples"] == [[1, "alpha"]]


def test_majority_label_rules():
    F, S, T = CanonicalLabel.FIRST, CanonicalLabel.SECOND, CanonicalLabel.TIE
    assert majority_label([F]) is F
    assert majority_label([F, F, T]) is F
    assert majority_label([F, S]) is None
    assert majority_label([F, S, T]) is None
    assert majority_label([T, T, F, S]) is T


# ----------------------------------------------------------------- parquet round trip


def test_parquet_round_trip_and_sha_check(tmp_path):
    path = tmp_path / "human.parquet"
    pd.DataFrame(FIXTURE).to_parquet(path)
    df = load_raw(path, expected_sha256=mtbench.sha256_file(path))
    votes = normalize_frame(df)
    assert [v.canonical_label for v in votes] == [v.canonical_label for v in normalize(FIXTURE)]
    with pytest.raises(IngestionError, match="sha256"):
        load_raw(path, expected_sha256="0" * 64)


def test_missing_column_rejected(tmp_path):
    path = tmp_path / "bad.parquet"
    pd.DataFrame(FIXTURE).drop(columns=["judge"]).to_parquet(path)
    with pytest.raises(IngestionError, match="missing columns"):
        load_raw(path)


# ----------------------------------------------------------------- download (mocked)


def mock_client(body: bytes, status: int = 200, seen: list | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(str(request.url))
        return httpx.Response(status, content=body)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_download_uses_pinned_revision_and_records_provenance(tmp_path):
    body = b"parquet-bytes"
    seen: list[str] = []
    dest = tmp_path / "raw" / "human.parquet"
    prov = download_split(dest, client=mock_client(body, seen=seen))
    assert seen == [mtbench.HUMAN_URL]
    assert mtbench.DATASET_REVISION in seen[0]
    assert dest.read_bytes() == body
    assert prov.sha256 == hashlib.sha256(body).hexdigest()
    assert prov.size_bytes == len(body)
    assert prov.license == "cc-by-4.0"


def test_download_gpt4_pair_uses_the_same_pinned_revision(tmp_path):
    seen: list[str] = []
    prov = download_split(
        tmp_path / "g.parquet", file=mtbench.GPT4_PAIR_FILE, client=mock_client(b"x", seen=seen)
    )
    assert seen == [prov.url]
    assert mtbench.DATASET_REVISION in prov.url and prov.file == mtbench.GPT4_PAIR_FILE


def test_download_sha_mismatch_leaves_no_file(tmp_path):
    dest = tmp_path / "human.parquet"
    with pytest.raises(IngestionError, match="sha256 mismatch"):
        download_split(dest, expected_sha256="0" * 64, client=mock_client(b"tampered"))
    assert not dest.exists()
    assert not list(tmp_path.iterdir())


def test_download_size_cap(tmp_path):
    dest = tmp_path / "human.parquet"
    with pytest.raises(IngestionError, match="cap"):
        download_split(dest, client=mock_client(b"x" * 100), max_bytes=10)
    assert not dest.exists()


def test_download_http_error(tmp_path):
    dest = tmp_path / "human.parquet"
    with pytest.raises(httpx.HTTPStatusError):
        download_split(dest, client=mock_client(b"", status=404))
    assert not dest.exists()
