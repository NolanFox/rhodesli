import unittest
from copy import deepcopy

from oracle import combine


def table(cell):
    return [[[[cell() for _ in range(2)] for _ in range(2)] for _ in range(5)] for _ in range(2)]


class CombineTests(unittest.TestCase):
    def setUp(self):
        self.base = table(lambda: 5)
        self.other = table(lambda: [2, 10])
        self.mid = table(lambda: [-4, 20])
        self.present = [[[True, True] for _ in range(2)] for _ in range(2)]

    def combine(self):
        inputs = self.base, self.other, self.mid, self.present
        before = deepcopy(inputs)
        result = combine(*inputs)
        self.assertEqual(inputs, before)
        self.assertEqual(result[0], self.base)
        return result

    def test_crossed_means_everywhere(self):
        _, other, mid = self.combine()
        self.assertEqual(other, [[[[7.5, 7.5], [3.5, 3.5]]] * 5 for _ in range(2)])
        self.assertEqual(mid, [[[[12.5, 12.5], [0.5, 0.5]]] * 5 for _ in range(2)])

    def test_shared_input_rows_keep_distinct_slot_results(self):
        self.base = [[[[5] * 2] * 2] * 5] * 2
        _, other, mid = self.combine()
        self.assertEqual(other[0][0], [[7.5, 7.5], [3.5, 3.5]])
        self.assertEqual(mid[0][0], [[12.5, 12.5], [0.5, 0.5]])

    def test_missing_base(self):
        self.base[1][4][1][0] = None
        for arm in self.combine():
            self.assertIsNone(arm[1][4][1][0])

    def test_either_missing_type_blocks_both_means_for_target_only(self):
        for flags in ([False, True], [True, False], [False, False]):
            with self.subTest(flags=flags):
                self.present[1][1] = flags
                _, other, mid = self.combine()
                for i in range(2):
                    self.assertEqual(other[i][2], [[7.5, 5], [3.5, 3.5]])
                    self.assertEqual(mid[i][2], [[12.5, 5], [0.5, 0.5]])

    def test_off_diagonal_uses_matching_cell(self):
        self.base[0][3][0][1] = 8
        self.other[0][3][0][1] = [100, 6]
        self.mid[0][3][0][1] = [200, -2]
        _, other, mid = self.combine()
        self.assertEqual(other[0][3][0][1], 7)
        self.assertEqual(mid[0][3][0][1], 3)


if __name__ == "__main__":
    unittest.main()
