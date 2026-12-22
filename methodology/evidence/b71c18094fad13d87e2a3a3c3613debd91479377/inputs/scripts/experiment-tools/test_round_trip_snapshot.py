import itertools
import unittest


class RoundTrip(unittest.TestCase):
    def test_cuts(self):
        observed = set()
        local = set()
        channels = {}
        for a, b in itertools.product(range(3), repeat=2):
            cut = (a, b)
            held = int(a != 1) + int(b == 1)
            if held == 1:
                local.add(cut)
            messages = [('out', a >= 1, b >= 1), ('back', b >= 2, a >= 2)]
            if any(received and not sent for _, sent, received in messages):
                continue
            observed.add(cut)
            pending = [name for name, sent, received in messages if sent and not received]
            self.assertEqual(held + len(pending), 1)
            if pending:
                channels[cut] = pending
        trace = 'ABBA'
        prefixes = {(trace[:i].count('A'), trace[:i].count('B')) for i in range(5)}
        self.assertEqual(observed, prefixes)
        self.assertEqual(local - observed, {(0, 2), (2, 0)})
        self.assertEqual(observed - local, {(1, 0), (1, 2)})
        self.assertEqual(channels, {(1, 0): ['out'], (1, 2): ['back']})
