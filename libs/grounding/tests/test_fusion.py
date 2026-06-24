import unittest

from grounding.fusion import reciprocal_rank_fusion


class RRF(unittest.TestCase):
    def test_item_in_both_lists_ranks_first(self):
        dense = ["a", "b", "c"]
        sparse = ["a", "d", "e"]
        fused = reciprocal_rank_fusion([dense, sparse])
        self.assertEqual(fused[0][0], "a")  # appears top of both

    def test_deterministic_tie_break_by_id(self):
        fused = reciprocal_rank_fusion([["x", "y"], ["y", "x"]])
        # x and y have identical fused scores; order is stable by id.
        ids = [i for i, _ in fused]
        self.assertEqual(ids, ["x", "y"])

    def test_weights_bias_results(self):
        dense = ["a", "b"]
        sparse = ["b", "a"]
        fused = reciprocal_rank_fusion([dense, sparse], weights=[5.0, 1.0])
        self.assertEqual(fused[0][0], "a")  # dense weighted heavily


if __name__ == "__main__":
    unittest.main()
