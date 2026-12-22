"""RFC 9162 section 2.1.4.2 consistency verification, written from the RFC steps, with a hash count.

This is the study's second verifier. It shares no code with the proof generator
(the parent's proof_ranges() and the study's range hashing) or with the upstream
Go verifier. Besides the verdict it returns V, the number of HASH(0x01 || ...)
invocations made while following the steps; leaf hashing is not part of the
algorithm and is not counted.
"""

from hashlib import sha256


def _node(left, right):
    return sha256(b"\x01" + left + right).digest()


def verify_consistency(first, second, first_hash, second_hash, consistency_path):
    """Return (accepted, V) for a proof that a tree of size first is a prefix of one of size second."""
    hashes = 0
    if not 0 < first < second:
        return False, hashes
    # 1. An empty path cannot prove a strict extension.
    if not consistency_path:
        return False, hashes
    path = list(consistency_path)
    # 2. If first is an exact power of 2, prepend first_hash.
    if first & (first - 1) == 0:
        path.insert(0, first_hash)
    # 3. fn = first - 1, sn = second - 1.
    fn, sn = first - 1, second - 1
    # 4. If LSB(fn) is set, right-shift fn and sn equally until LSB(fn) is not set.
    while fn & 1:
        fn >>= 1
        sn >>= 1
    # 5. fr and sr start at the first value of the path.
    fr = sr = path[0]
    # 6. For each subsequent value c:
    for c in path[1:]:
        if sn == 0:
            return False, hashes
        if fn & 1 or fn == sn:
            fr = _node(c, fr)
            sr = _node(c, sr)
            hashes += 2
            if not fn & 1:
                while not fn & 1 and fn != 0:
                    fn >>= 1
                    sn >>= 1
        else:
            sr = _node(sr, c)
            hashes += 1
        fn >>= 1
        sn >>= 1
    # 7. fr must equal first_hash, sr second_hash, and sn must be 0.
    return fr == first_hash and sr == second_hash and sn == 0, hashes
