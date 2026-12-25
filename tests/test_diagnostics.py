import unittest

from diagnostics import compare


class OutlineErrors(unittest.TestCase):
    size = (20, 20)
    square = [(0, 0), (9, 0), (9, 9), (0, 9)]

    def test_missed_room_and_extra_area_have_same_iou(self):
        small = [(0, 0), (4, 0), (4, 9), (0, 9)]
        big = [(0, 0), (19, 0), (19, 9), (0, 9)]
        self.assertEqual(compare(self.size, self.square, small), (0.5, 0.5, 0.0))
        self.assertEqual(compare(self.size, self.square, big), (0.5, 0.0, 1.0))

    def test_shift_has_both_errors(self):
        shifted = [(5, 0), (14, 0), (14, 9), (5, 9)]
        self.assertEqual(compare(self.size, self.square, shifted), (1 / 3, 0.5, 0.5))

    def test_no_prediction_counts_as_total_loss(self):
        self.assertEqual(compare(self.size, self.square, []), (0.0, 1.0, 0.0))

    def test_matching_outline(self):
        self.assertEqual(compare(self.size, self.square, self.square), (1.0, 0.0, 0.0))
