import unittest
from experiments.v2.scoring import _budgets, _matched


def f(n):
    return {'motifs_all': {'a': n}}


class ScoringTests(unittest.TestCase):
    def test_budget_shared_globally_and_secondary_cannot_lower_primary(self):
        folds = [{'real_feat': f(100), 'seeds': {1: {'B2': f(80), 'Ours-Individual': f(70), 'B1': f(10), 'B4': f(30), 'Ours-Group': f(4), 'Ours-Shuffled': f(5)}}},
                 {'real_feat': f(90), 'seeds': {1: {'B2': f(60), 'Ours-Individual': f(90), 'B1': f(11), 'B4': f(31), 'Ours-Group': f(6), 'Ours-Shuffled': f(6)}}}]
        b = _budgets(folds, {'h': f(50)})
        assert b['B2'] == b['Ours-Individual'] == 50
        assert b['B1'] == 10 and b['Ours-Group'] == 4
        del folds[1]['seeds'][1]['B2']
        assert _budgets(folds, {'h': f(50)})['B2'] is None


    def test_matched_requires_positive_count_and_sufficient_mass(self):
        assert _matched(f(2), f(4), ['a'], 3, (), ('x',), ('y',)) is None
        assert _matched(f(2), f(4), ['a'], None, (), ('x',), ('y',)) is None
        assert _matched(f(2), f(4), ['a'], 2, (), ('x',), ('y',)) == 0
