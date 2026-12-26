import os
import base64
import lzma

# Optimal 15-puzzle solver.
#
# Heuristic: additive disjoint pattern databases over three groups of five
# tiles. Each table stores, for every placement of the group's tiles plus
# the blank, how many moves of that group's tiles are needed to bring them
# home (blank moves through other tiles are free in the abstract space).
# The three values add up to an admissible lower bound.
#
# What is actually stored in table.txt is the excess of each table value
# over the group's Manhattan sum, halved and capped at 3, packed two bits
# per state. So h = manhattan + 2 * (excess0 + excess1 + excess2), and the
# cap only ever lowers h, never breaks admissibility.
#
# Search is A* with buckets indexed by (f, -g): f is a small integer, so a
# bucket array beats a heap here, and deepest-first inside one f keeps the
# number of opened boards down.

GROUPS = ((1, 2, 3, 5, 6), (4, 7, 8, 11, 12), (9, 10, 13, 14, 15))

MANH = [[abs(c // 4 - (t - 1) // 4) + abs(c % 4 - (t - 1) % 4)
         for c in range(16)] for t in range(16)]

# EXP[b] = the four 2-bit excess values packed in byte b.
EXP = [tuple((b >> (2 * k)) & 3 for k in range(4)) for b in range(256)]


def _neighbours(cell):
    r, c = divmod(cell, 4)
    out = []
    if r > 0:
        out.append(cell - 4)
    if r < 3:
        out.append(cell + 4)
    if c > 0:
        out.append(cell - 1)
    if c < 3:
        out.append(cell + 1)
    return out


# MOVES[blank][prev + 1] = tuple of (next_blank, shift, board_coef, base)
# for every slide that does not undo the previous one. The board is one
# 64-bit int, four bits per cell; sliding tile t into the blank changes it
# by t * board_coef.
MOVES = []
for _b in range(16):
    _per_prev = []
    for _prev in range(-1, 16):
        _per_prev.append(tuple(
            (nb, nb << 2, (1 << (4 * _b)) - (1 << (4 * nb)), (_b << 4) | nb)
            for nb in _neighbours(_b) if nb != _prev))
    MOVES.append(tuple(_per_prev))
MOVES = tuple(MOVES)

# DELTA[(tile << 8) | (blank << 4) | next_blank] =
#   (d_idx0, d_idx1, d_idx2, d_manhattan)
# A group's table index packs positions as nibbles: blank first, then its
# five tiles. Every slide moves the blank (all three indices change) and
# one tile (only its own group's index changes further).
DELTA = [None] * (16 * 256)
for _gi, _group in enumerate(GROUPS):
    for _i, _t in enumerate(_group):
        _shift = 4 * (_i + 1)
        for _b in range(16):
            for _nb in range(16):
                _ds = [_nb - _b, _nb - _b, _nb - _b]
                _ds[_gi] += (_b - _nb) << _shift
                DELTA[(_t << 8) | (_b << 4) | _nb] = (
                    _ds[0], _ds[1], _ds[2], MANH[_t][_b] - MANH[_t][_nb])

BUCKETS = [[] for _ in range(128 << 6)]


def load_tables():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "table.txt"), "rb") as f:
        raw = lzma.decompress(base64.b64decode(f.read()))
    step = len(raw) // 3
    return raw[:step], raw[step:2 * step], raw[2 * step:]


def solve(board, tables):
    e0, e1, e2 = tables
    exp = EXP
    delta = DELTA
    moves = MOVES
    manh_table = MANH

    pos = [0] * 16
    state = 0
    manh = 0
    for cell, t in enumerate(board):
        pos[t] = cell
        state |= t << (4 * cell)
        if t:
            manh += manh_table[t][cell]

    idx = []
    for group in GROUPS:
        s = pos[0]
        for i, t in enumerate(group):
            s |= pos[t] << (4 * (i + 1))
        idx.append(s)
    i0, i1, i2 = idx
    h = manh + 2 * (exp[e0[i0 >> 2]][i0 & 3]
                    + exp[e1[i1 >> 2]][i1 & 3]
                    + exp[e2[i2 >> 2]][i2 & 3])

    buckets = BUCKETS
    buckets[(h << 6) | 63].append((state, i0, i1, i2, pos[0], -1, 0, manh))

    closed = set()
    cur = h << 6
    while True:
        bucket = buckets[cur]
        if not bucket:
            cur += 1
            continue
        state, s0, s1, s2, blank, prev, g, smanh = bucket.pop()
        if state in closed:
            continue
        closed.add(state)
        if (cur >> 6) == g:  # h == 0, and A* pops in f order: optimal
            for b in buckets:
                if b:
                    b.clear()
            return g
        ng = g + 1
        for nb, sh, coef, base in moves[blank][prev + 1]:
            t = (state >> sh) & 15
            ns = state + t * coef
            d0, d1, d2, dmanh = delta[(t << 8) | base]
            n0 = s0 + d0
            n1 = s1 + d1
            n2 = s2 + d2
            nmanh = smanh + dmanh
            nh = nmanh + 2 * (exp[e0[n0 >> 2]][n0 & 3]
                              + exp[e1[n1 >> 2]][n1 & 3]
                              + exp[e2[n2 >> 2]][n2 & 3])
            bi = ((ng + nh) << 6) | (63 - ng)
            buckets[bi].append((ns, n0, n1, n2, nb, blank, ng, nmanh))
            if bi < cur:
                cur = bi


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
    if not names:
        names = sorted(os.listdir(in_dir))
    name = names[0]
    with open(os.path.join(in_dir, name)) as f:
        nums = list(map(int, f.read().split()))

    tables = load_tables()
    answers = []
    for k in range(0, len(nums), 16):
        answers.append(str(solve(nums[k:k + 16], tables)))

    os.makedirs(out_dir, exist_ok=True)
    out_name = name[:-3] + ".out" if name.endswith(".in") else name + ".out"
    with open(os.path.join(out_dir, out_name), "w") as f:
        f.write("\n".join(answers) + "\n")


if __name__ == "__main__":
    main()
