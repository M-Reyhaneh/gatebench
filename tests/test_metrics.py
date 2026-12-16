"""Metric tests: hand-computed cases first, then a scikit-learn oracle cross-check."""

from fractions import Fraction

import numpy as np
import pytest

from gatebench.metrics import (
    LABELS,
    aggregate_swap,
    agreement,
    agreement_without_ties,
    cluster_bootstrap,
    cohen_kappa,
    confusion_matrix,
    coverage,
    effective_agreement,
    first_slot_preference,
    macro_f1,
    per_class_scores,
    repeatability,
    swap_consistency,
    vote_level_agreement,
)

F, S, T = "FIRST", "SECOND", "TIE"

# Hand-computed reference case (see docs/PROTOCOL.md section 7 for definitions).
#   idx:   0  1  2  3  4  5  6     7  8  9
Y_TRUE = [F, F, F, S, S, T, T, F, S, T]
Y_PRED = [F, F, S, S, T, T, None, F, S, F]
# valid = 9; correct = idx 0,1,3,5,7,8 = 6
# confusion (rows true F,S,T; cols pred F,S,T):
#   F: [3,1,0]  S: [0,2,1]  T: [1,0,1]
# p_o = 6/9; p_e = (4*4 + 3*3 + 2*2)/81 = 29/81; kappa = (54-29)/(81-29) = 25/52
# F1: F = 3/4, S = 2/3, T = 1/2 -> macro = 23/36
# without ties: idx 0,1,2,3,7,8 -> 5/6


def approx(x):
    return pytest.approx(float(x), abs=1e-12)


class TestHandComputed:
    def test_rates(self):
        assert coverage(Y_PRED).value == approx(Fraction(9, 10))
        assert agreement(Y_TRUE, Y_PRED).value == approx(Fraction(6, 9))
        assert effective_agreement(Y_TRUE, Y_PRED).value == approx(Fraction(6, 10))
        r = agreement_without_ties(Y_TRUE, Y_PRED)
        assert (r.numerator, r.denominator) == (5, 6)

    def test_confusion_matrix(self):
        cm = confusion_matrix(Y_TRUE, Y_PRED)
        assert cm.tolist() == [[3, 1, 0], [0, 2, 1], [1, 0, 1]]

    def test_kappa(self):
        assert cohen_kappa(confusion_matrix(Y_TRUE, Y_PRED)) == approx(Fraction(25, 52))

    def test_per_class_and_macro_f1(self):
        cm = confusion_matrix(Y_TRUE, Y_PRED)
        scores = {s.label: s for s in per_class_scores(cm)}
        assert scores[F].precision == approx(Fraction(3, 4))
        assert scores[S].recall == approx(Fraction(2, 3))
        assert scores[T].f1 == approx(Fraction(1, 2))
        assert [scores[x].support for x in LABELS] == [4, 3, 2]
        m = macro_f1(cm)
        assert m.value == approx(Fraction(23, 36))
        assert m.zeroed_classes == ()


class TestEdgeCases:
    def test_high_agreement_zero_kappa(self):
        # 90% agreement, but the judge always says FIRST: p_o = p_e = 0.9 -> kappa 0.
        y_true = [F] * 9 + [S]
        y_pred = [F] * 10
        assert agreement(y_true, y_pred).value == approx(0.9)
        assert cohen_kappa(confusion_matrix(y_true, y_pred)) == approx(0.0)

    def test_kappa_undefined_when_single_class_everywhere(self):
        assert cohen_kappa(confusion_matrix([F, F], [F, F])) is None

    def test_kappa_undefined_when_no_valid_verdicts(self):
        assert cohen_kappa(confusion_matrix([F, S], [None, None])) is None

    def test_class_never_predicted_is_flagged_and_zeroed(self):
        cm = confusion_matrix([F, S, T], [F, S, F])  # judge never says TIE
        scores = {s.label: s for s in per_class_scores(cm)}
        assert scores[T].precision is None
        assert scores[T].f1 == 0.0
        m = macro_f1(cm)
        assert m.zeroed_classes == (T,)
        assert m.value == approx(Fraction(1, 3) * (Fraction(2, 3) + 1 + 0))

    def test_empty_inputs_are_undefined_not_zero(self):
        assert agreement([], []).value is None
        assert coverage([]).value is None
        assert macro_f1(confusion_matrix([], [])).value is None

    def test_non_verdict_never_counts_as_tie(self):
        assert agreement([T], [None]).denominator == 0
        assert effective_agreement([T], [None]).value == 0.0

    def test_unknown_label_rejected(self):
        with pytest.raises(ValueError, match="unknown labels"):
            confusion_matrix([F], ["A"])

    def test_length_mismatch_rejected(self):
        with pytest.raises(ValueError):
            agreement([F, S], [F])


class TestVoteLevelAndBias:
    def test_vote_level_agreement_weights_each_item_once(self):
        r = vote_level_agreement([F, T, None], [[F, F, T], [T], [F]])
        # (2/3 + 1) / 2 covered items
        assert r.value == approx(Fraction(5, 6))
        assert r.denominator == 2

    @pytest.mark.parametrize(
        ("o1", "o2", "abstain", "tie"),
        [
            (F, F, F, F),
            (T, T, T, T),
            (F, S, None, T),
            (F, T, None, T),
            (F, None, None, None),
            (None, None, None, None),
        ],
    )
    def test_aggregate_swap(self, o1, o2, abstain, tie):
        assert aggregate_swap(o1, o2) == abstain
        assert aggregate_swap(o1, o2, rule="tie") == tie

    def test_aggregate_swap_unknown_rule(self):
        with pytest.raises(ValueError):
            aggregate_swap(F, F, rule="first")

    def test_swap_consistency(self):
        r = swap_consistency([(F, F), (F, S), (T, T), (None, F)])
        assert (r.numerator, r.denominator) == (2, 3)

    def test_first_slot_preference(self):
        r = first_slot_preference(["A", "A", "B", "TIE", None])
        assert (r.numerator, r.denominator) == (2, 3)

    def test_repeatability(self):
        r, invalid = repeatability([[F, F, F], [F, S, F], [T, T, None]])
        assert (r.numerator, r.denominator, invalid) == (1, 3, 1)


class TestClusterBootstrap:
    @staticmethod
    def agreement_stat(y_true, y_pred):
        def stat(idx):
            return agreement([y_true[i] for i in idx], [y_pred[i] for i in idx]).value

        return stat

    def test_resamples_whole_clusters(self):
        # Cluster q1 is all correct, q2 all wrong. Cluster resampling can only produce
        # agreement in {0, 0.5, 1}; row resampling would also produce 0.25 and 0.75.
        y_true = [F, F, F, F]
        y_pred = [F, F, S, S]
        res = cluster_bootstrap(
            ["q1", "q1", "q2", "q2"], self.agreement_stat(y_true, y_pred), n_resamples=500
        )
        assert set(res.replicates) <= {0.0, 0.5, 1.0}
        assert res.point == 0.5

    def test_deterministic_with_seed(self):
        stat = self.agreement_stat(Y_TRUE, Y_PRED)
        clusters = [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
        a = cluster_bootstrap(clusters, stat, n_resamples=300, seed=7)
        b = cluster_bootstrap(clusters, stat, n_resamples=300, seed=7)
        c = cluster_bootstrap(clusters, stat, n_resamples=300, seed=8)
        assert (a.low, a.high) == (b.low, b.high)
        assert a.replicates != c.replicates
        assert a.low <= a.point <= a.high

    def test_constant_statistic_gives_degenerate_ci(self):
        res = cluster_bootstrap([1, 2, 3], lambda idx: 0.7, n_resamples=50)
        assert (res.low, res.high, res.n_undefined) == (0.7, 0.7, 0)

    def test_undefined_replicates_counted_and_flagged(self):
        # kappa is undefined whenever only cluster "a" (single class) is drawn.
        y_true, y_pred = [F, F, S], [F, F, F]

        def stat(idx):
            return cohen_kappa(confusion_matrix([y_true[i] for i in idx], [y_pred[i] for i in idx]))

        res = cluster_bootstrap(["a", "a", "b"], stat, n_resamples=400, seed=1)
        assert res.n_undefined > 0
        assert res.n_undefined + len(res.replicates) == 400
        assert res.unreliable  # ~25% of replicates draw only "a"


class TestSklearnOracle:
    """Randomized agreement with scikit-learn on fully valid predictions."""

    @pytest.mark.parametrize("seed", range(20))
    def test_matches_sklearn(self, seed):
        sk = pytest.importorskip("sklearn.metrics")
        rng = np.random.default_rng(seed)
        n = int(rng.integers(5, 60))
        y_true = list(rng.choice(LABELS, size=n, p=[0.45, 0.35, 0.2]))
        y_pred = list(rng.choice(LABELS, size=n, p=[0.5, 0.3, 0.2]))
        cm = confusion_matrix(y_true, y_pred)
        assert cm.tolist() == sk.confusion_matrix(y_true, y_pred, labels=list(LABELS)).tolist()
        assert agreement(y_true, y_pred).value == pytest.approx(sk.accuracy_score(y_true, y_pred))
        ours = cohen_kappa(cm)
        if ours is not None:
            assert ours == pytest.approx(sk.cohen_kappa_score(y_true, y_pred, labels=list(LABELS)))
        assert macro_f1(cm).value == pytest.approx(
            sk.f1_score(y_true, y_pred, labels=list(LABELS), average="macro", zero_division=0)
        )
