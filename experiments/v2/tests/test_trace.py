import unittest
from experiments.v2.trace import assigned, offered


class TraceTests(unittest.TestCase):
    def test_offers_only_count_linked_visits(self):
        visits = [{'handoff_bounds': None}, {'handoff_bounds': [0, 5]}, {'handoff_bounds': None}]
        assert offered({'agent_day_offers': {0: {'x': {'solo_visits': visits}}}}) == {'stays': 3, 'transitions': 1}


    def test_assigned_classifies_short_same_day_pairs(self):
        seq = [dict(place_id=p, start_week_min=s, end_week_min=e) for p, s, e in [
            ('outside', 0, 5), ('inside', 5, 10), ('inside2', 15, 20),
            ('outside', 20, 25), ('inside', 50, 55), ('outside', 1440, 1445)]]
        assert assigned({'x': seq}, {'inside', 'inside2'}) == {'in': 1, 'internal': 1, 'out': 1}
