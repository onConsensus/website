import itertools
import math
import unittest


class TerritorialVote(unittest.TestCase):
    def test_counts(self):
        failures = [0] * 14
        totals = [0] * 14
        for votes in itertools.product((0, 1), repeat=13):
            y = sum(votes)
            totals[y] += 1
            won = sum(sum(d) * 2 > len(d) for d in (votes[:3], votes[3:6], votes[6:]))
            failures[y] += won < 2
        weighted = [0] * 14
        for a, b, c in itertools.product(range(4), range(4), range(8)):
            if sum((a >= 2, b >= 2, c >= 4)) < 2:
                weighted[a+b+c] += math.comb(3,a)*math.comb(3,b)*math.comb(7,c)
        self.assertEqual(failures, weighted)
        self.assertEqual(totals, [math.comb(13,y) for y in range(14)])
        self.assertEqual(failures[7:], [442,69,9,0,0,0,0])
        self.assertEqual(totals[7:11], [1716,1287,715,286])
        self.assertEqual(3*3*math.comb(7,5),189)
