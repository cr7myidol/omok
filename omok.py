#!/usr/bin/env python3
"""오목(Gomoku/Renju) 엔진 — 위협 우선 + VCF(4로만 몰아 이기기) + 알파베타.

    python3 omok.py move --board <15줄 '.'·'B'·'W'> --me W [--renju] [--time 10]   # 다음 수(1부터 행 열)
    python3 omok.py play [--renju] [--human black]                                 # 터미널에서 사람 vs 엔진
    python3 omok.py bench --games 10                                               # 엔진 vs 1수 탐욕 — 이기는지 확인
    python3 omok.py test                                                           # 전술 시험(막기·VCF·금수)

수 고르는 순서(전술이 먼저, 탐색은 나중):
 1. 내가 5목을 만들 수 있으면 둔다.
 2. 상대 5목 자리(4)가 있으면 막는다.
 3. 내 VCF(4를 계속 만들어 상대가 막을 수밖에 없게 하다가 이기는 수순)가 있으면 그 첫 수.
 4. 내가 열린 4(양쪽이 빈 4)를 만들 수 있으면 둔다 — 막을 수 없다.
 5. 상대에게 VCF 나 열린 3(다음에 열린 4)이 있으면 막는 후보만 놓고 탐색한다.
 6. 그 밖에는 후보 상위 몇 개를 알파베타로 몇 수 앞까지 본다.
렌주(--renju)면 흑의 33·44·장목은 gomoku 스킬의 규칙 모듈(RIF 규칙)로 거른다.
"""
from __future__ import annotations

import argparse
import pathlib
import random
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path.home() / ".claude/skills/gomoku/scripts"))
try:
    from gomoku_rules import RuleEvaluator, freeze
except ImportError:                                   # 스킬이 없으면 금수 판정 없이(자유 규칙만)
    RuleEvaluator = None

N = 15
EMPTY, BLACK, WHITE = 0, 1, 2
DIRS = ((0, 1), (1, 0), (1, 1), (1, -1))

# 모양 점수 — x = 내 돌, . = 빈칸, o = 상대 돌·판 밖
SHAPES = [
    ("five", 10_000_000, ["xxxxx"]),
    ("open4", 500_000, [".xxxx."]),
    ("four", 20_000, ["xxxx.", ".xxxx", "xxx.x", "xx.xx", "x.xxx"]),
    ("open3", 15_000, [".xxx..", "..xxx.", ".xx.x.", ".x.xx."]),
    ("three", 1_500, ["xxx..", "..xxx", "xx.x.", ".x.xx", "x.xx.", ".xx.x", "x..xx", "xx..x", "x.x.x"]),
    ("open2", 800, ["..xx..", ".x.x.", ".x..x.", "...xx.", ".xx..."]),
    ("two", 100, ["xx...", "...xx", "x.x..", "..x.x", "x..x.", ".x..x"]),
]
RX = [(n, v, re.compile("(?=(" + "|".join(re.escape(p) for p in ps) + "))")) for n, v, ps in SHAPES]


class Game:
    def __init__(self, renju: bool = False):
        self.b = [[EMPTY] * N for _ in range(N)]
        self.renju = renju
        self.rules = RuleEvaluator(renju) if (renju and RuleEvaluator) else None
        self.hist: list[tuple[int, int, int]] = []

    def put(self, r, c, v):
        self.b[r][c] = v
        self.hist.append((r, c, v))

    def undo(self):
        r, c, _ = self.hist.pop()
        self.b[r][c] = EMPTY

    # ── 한 점의 선 모양 ──
    def window(self, r, c, dr, dc, v, k=5) -> str:
        """(r,c) 를 가운데로 한 방향 2k+1 칸 문자열. (r,c) 자체는 v 로 놓았다고 보고."""
        out = []
        for i in range(-k, k + 1):
            rr, cc = r + dr * i, c + dc * i
            if not (0 <= rr < N and 0 <= cc < N):
                out.append("o")
                continue
            x = v if i == 0 else self.b[rr][cc]
            out.append("." if x == EMPTY else "x" if x == v else "o")
        return "".join(out)

    def shapes_at(self, r, c, v) -> dict[str, int]:
        """(r,c) 에 v 를 두었을 때 그 점을 지나는 모양 수(방향별로 가장 센 것 하나)."""
        got: dict[str, int] = {}
        for dr, dc in DIRS:
            w = self.window(r, c, dr, dc, v)
            for name, _, rx in RX:
                if any(m.start() <= 5 <= m.start() + len(m.group(1)) - 1 for m in rx.finditer(w)):
                    got[name] = got.get(name, 0) + 1
                    break
        return got

    def move_score(self, r, c, v) -> int:
        s = self.shapes_at(r, c, v)
        if s.get("five"):
            return 10_000_000
        fours = s.get("four", 0) + s.get("open4", 0)
        if s.get("open4") or fours >= 2 or (fours and s.get("open3")):
            return 1_000_000                          # 막을 수 없는 꼴
        if s.get("open3", 0) >= 2:
            return 200_000
        return sum(v_ * s.get(n, 0) for n, v_, _ in RX)

    def legal(self, r, c, v) -> bool:
        if self.b[r][c] != EMPTY:
            return False
        if self.rules and v == BLACK:
            return self.rules.assess(freeze(self.b), (r, c), v).legal
        return True

    def cands(self, rad=2) -> list[tuple[int, int]]:
        if not self.hist:
            return [(N // 2, N // 2)]
        seen = set()
        for r, c, _ in self.hist:
            for dr in range(-rad, rad + 1):
                for dc in range(-rad, rad + 1):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < N and 0 <= cc < N and self.b[rr][cc] == EMPTY:
                        seen.add((rr, cc))
        return list(seen)

    def ranked(self, v, width=None) -> list[tuple[int, int, int]]:
        """후보를 (공격 점수 + 막기 점수) 순으로. 금수는 뺀다."""
        o = 3 - v
        out = []
        for r, c in self.cands():
            a, d = self.move_score(r, c, v), self.move_score(r, c, o)
            out.append((a + int(d * 0.9), r, c))
        out.sort(reverse=True)
        res = [(s, r, c) for s, r, c in out if self.legal(r, c, v)] if self.rules and v == BLACK else out
        return res[:width] if width else res

    def wins_at(self, v) -> list[tuple[int, int]]:
        return [(r, c) for r, c in self.cands(1) if self.shapes_at(r, c, v).get("five") and self.legal(r, c, v)]

    def four_moves(self, v) -> list[tuple[int, int]]:
        return [(r, c) for r, c in self.cands(1)
                if (lambda s: s.get("four") or s.get("open4"))(self.shapes_at(r, c, v)) and self.legal(r, c, v)]

    # ── VCF ──
    def vcf(self, v, depth=12, deadline=None, memo=None) -> tuple[int, int] | None:
        """v 가 4만 연달아 만들어 이기는 첫 수. 상대는 매번 5목 자리를 막아야 한다."""
        memo = {} if memo is None else memo
        if depth == 0 or (deadline and time.time() > deadline):
            return None
        o = 3 - v
        key = (tuple(map(tuple, self.b)), v)
        if key in memo:
            return memo[key]
        res = None
        if self.wins_at(o):                           # 상대가 이미 5목 자리가 있으면 내 4는 늦다
            memo[key] = None
            return None
        for r, c in self.four_moves(v):
            self.put(r, c, v)
            done = False
            if self.shapes_at(r, c, v).get("five"):
                done = True
            else:
                blocks = self.wins_at(v)
                if len(blocks) >= 2:                  # 막을 자리가 둘 = 이김
                    done = True
                elif len(blocks) == 1:
                    br, bc = blocks[0]
                    if not self.legal(br, bc, o):     # 상대(흑)가 금수라 못 막음
                        done = True
                    else:
                        self.put(br, bc, o)
                        if not self.shapes_at(br, bc, o).get("five") and not self.wins_at(o) or self.four_moves(v):
                            if not self.wins_at(o) and self.vcf(v, depth - 1, deadline, memo):
                                done = True
                        self.undo()
            self.undo()
            if done:
                res = (r, c)
                break
        memo[key] = res
        return res

    # ── 판 평가 ──
    def lines(self):
        for r in range(N):
            yield [(r, c) for c in range(N)]
        for c in range(N):
            yield [(r, c) for r in range(N)]
        for k in range(-(N - 5), N - 4):
            yield [(r, r - k) for r in range(N) if 0 <= r - k < N]
            yield [(r, k + (N - 1) - r) for r in range(N) if 0 <= k + (N - 1) - r < N]

    def evaluate(self, v) -> int:
        """v 입장 판 점수 = 내 모양 합 − 상대 모양 합(상대 차례면 상대 위협을 더 무겁게)."""
        tot = {BLACK: 0, WHITE: 0}
        for ln in self.lines():
            if len(ln) < 5:
                continue
            for who in (BLACK, WHITE):
                s = "o" + "".join("." if self.b[r][c] == EMPTY else "x" if self.b[r][c] == who else "o" for r, c in ln) + "o"
                if "x" not in s:
                    continue
                for _, val, rx in RX:
                    tot[who] += val * len(rx.findall(s))
        return tot[v] - int(tot[3 - v] * 1.1)

    # ── 고르기 ──
    def best(self, v, budget=8.0, verbose=False) -> tuple[int, int]:
        deadline = time.time() + budget
        o = 3 - v
        if not self.hist:
            return (N // 2, N // 2)
        win = self.wins_at(v)
        if win:
            return win[0]
        must = self.wins_at(o)
        if must:
            legal = [p for p in must if self.legal(*p, v)]
            return (legal or must)[0]
        k = self.vcf(v, 14, time.time() + budget * 0.35)
        if k:
            if verbose:
                print("  VCF", k)
            return k
        rk = self.ranked(v)
        for s, r, c in rk[:5]:
            if s >= 1_000_000 and self.move_score(r, c, v) >= 1_000_000:
                return (r, c)                          # 열린 4·44·43 — 막을 수 없음
        # 상대 위협: 상대 VCF 가 있거나 상대가 막을 수 없는 꼴을 만들 수 있으면, 그걸 막는 후보만
        opp_vcf = self.vcf(o, 10, time.time() + budget * 0.15)
        # 상대가 다음 수에 열린 4(못 막음)나 33·43 을 만들 자리 — 그 자리와 그 3의 양 끝이 막을 후보
        danger = [(r, c) for r, c in self.cands(1)
                  if self.move_score(r, c, o) >= 200_000 or self.shapes_at(r, c, o).get("open4")]
        pool = rk[:12]
        if opp_vcf or danger:
            keep = set(danger) | ({opp_vcf} if opp_vcf else set())
            pool = [x for x in rk if (x[1], x[2]) in keep or x[0] >= 20_000][:12] or pool
        best, bv, depth = (pool[0][1], pool[0][2]), -10**12, 2
        while time.time() < deadline and depth <= 6:
            try:
                cur, cv = None, -10**12
                for _, r, c in pool:
                    self.put(r, c, v)
                    try:
                        val = -self._nega(o, depth - 1, -10**12, -cv, deadline)
                    finally:
                        self.undo()                    # 시간이 다 돼 끊겨도 둔 돌을 치운다(안 치우면 판에 가짜 돌이 남는다)
                    if val > cv:
                        cur, cv = (r, c), val
                best, bv = cur, cv
                if verbose:
                    print(f"  깊이 {depth}: {best[0] + 1} {best[1] + 1} 평가 {bv}")
                depth += 1
            except TimeoutError:
                break
        return best

    def _nega(self, v, depth, alpha, beta, deadline) -> int:
        if time.time() > deadline:
            raise TimeoutError
        if self._five_last():
            return -10**9                              # 방금 둔 쪽(상대)이 5목
        if depth == 0:
            return self.evaluate(v)
        best = -10**12
        for _, r, c in self.ranked(v, 8):
            self.put(r, c, v)
            try:
                val = -self._nega(3 - v, depth - 1, -beta, -alpha, deadline)
            finally:
                self.undo()
            best = max(best, val)
            alpha = max(alpha, val)
            if alpha >= beta:
                break
        return best if best > -10**12 else 0

    def _five_last(self) -> bool:
        r, c, v = self.hist[-1]
        for dr, dc in DIRS:
            n = 1
            for s in (1, -1):
                rr, cc = r + dr * s, c + dc * s
                while 0 <= rr < N and 0 <= cc < N and self.b[rr][cc] == v:
                    n += 1
                    rr += dr * s
                    cc += dc * s
            if n == 5 or (n > 5 and not (self.rules and v == BLACK)):
                return True
        return False

    def show(self) -> str:
        last = self.hist[-1][:2] if self.hist else None
        rows = ["     " + " ".join(f"{c + 1:02d}" for c in range(N))]
        for r in range(N):
            rows.append(f"{r + 1:02d}  " + " ".join(
                f" {'.BW'[self.b[r][c]].lower() if (r, c) == last else '.BW'[self.b[r][c]]}" for c in range(N)))
        return "\n".join(rows)


def parse_board(text: str, renju: bool) -> Game:
    g = Game(renju)
    rows = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if len(rows) == N + 1:
        rows = rows[1:]                                # 머리줄(열 번호) 있으면 뺀다
    for r, ln in enumerate(rows[:N]):
        cells = ln.split()[1:] if len(ln.split()) == N + 1 else list(ln.replace(" ", ""))
        for c, ch in enumerate(cells[:N]):
            ch = ch.upper()
            if ch in "BW":
                g.put(r, c, BLACK if ch == "B" else WHITE)
    return g


def selfcheck():
    g = Game()
    for c in range(4):
        g.put(7, 3 + c, BLACK)
    assert g.best(WHITE, 2) in ((7, 2), (7, 7)), "4 막기"
    g = Game()
    for c in range(4):
        g.put(5, 2 + c, WHITE)
    g.put(9, 9, BLACK)
    assert g.best(WHITE, 2) in ((5, 1), (5, 6)), "5목 두기"
    # VCF: 백이 4-4 로 이기는 판(가로 3 + 세로 3, 교차점이 비어 있고 양 끝이 막힌 꼴)
    g = Game()
    for p in [(7, 4), (7, 5), (7, 6), (4, 7), (5, 7), (6, 7)]:
        g.put(*p, WHITE)
    for p in [(7, 3), (3, 7), (0, 0)]:
        g.put(*p, BLACK)
    assert g.best(WHITE, 3) == (7, 7), f"4-4 / VCF {g.best(WHITE, 3)}"
    if RuleEvaluator:
        g = Game(renju=True)
        for p in [(7, 5), (7, 6), (5, 7), (6, 7)]:
            g.put(*p, BLACK)
        g.put(0, 0, WHITE)
        g.put(0, 14, WHITE)
        assert not g.legal(7, 7, BLACK), "렌주 흑 33 금수"
    g = Game()
    for p, v in [((7, 7), BLACK), ((7, 8), WHITE), ((8, 7), BLACK), ((6, 6), WHITE), ((9, 9), BLACK)]:
        g.put(*p, v)
    before = [row[:] for row in g.b]
    g.best(WHITE, 0.05)                               # 시간이 바로 끊겨도
    assert g.b == before and len(g.hist) == 5, "탐색이 판을 바꾸면 안 된다"
    print("전술 시험 통과")


def greedy(g: Game, v):
    w = g.wins_at(v) or g.wins_at(3 - v)
    if w:
        return w[0]
    rk = g.ranked(v, 1)
    return (rk[0][1], rk[0][2])


def bench(games, budget, renju):
    wins = 0
    for i in range(games):
        g = Game(renju)
        eng = BLACK if i % 2 == 0 else WHITE
        g.put(7, 7, BLACK)
        rnd = random.Random(i)
        g.put(7 + rnd.choice([-1, 0, 1]), 7 + rnd.choice([-1, 1]), WHITE)  # 시작을 판마다 조금 다르게
        v, res = BLACK, None
        for _ in range(200):
            p = g.best(v, budget) if v == eng else greedy(g, v)
            g.put(*p, v)
            if g._five_last():
                res = v
                break
            v = 3 - v
        wins += res == eng
        print(f"{i + 1}판 엔진={'흑' if eng == BLACK else '백'} → {'엔진 승' if res == eng else '무' if res is None else '탐욕 승'} ({len(g.hist)}수)", flush=True)
    print(f"엔진 {wins}/{games}")


def play(renju, human):
    g = Game(renju)
    hv = BLACK if human == "black" else WHITE
    v = BLACK
    while True:
        print(g.show())
        if v == hv:
            t = input("당신 수(행 열, 예 8 8): ").split()
            r, c = int(t[0]) - 1, int(t[1]) - 1
            if not g.legal(r, c, v):
                print("둘 수 없는 자리")
                continue
        else:
            r, c = g.best(v, 8, verbose=True)
            print(f"엔진: {r + 1} {c + 1}")
        g.put(r, c, v)
        if g._five_last():
            print(g.show())
            print("끝 —", "흑" if v == BLACK else "백", "승")
            return
        v = 3 - v


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["move", "play", "bench", "test"])
    ap.add_argument("--board", default="")
    ap.add_argument("--me", default="W")
    ap.add_argument("--renju", action="store_true")
    ap.add_argument("--time", type=float, default=8.0)
    ap.add_argument("--human", default="black")
    ap.add_argument("--games", type=int, default=6)
    a = ap.parse_args()
    if a.cmd == "test":
        selfcheck()
    elif a.cmd == "bench":
        bench(a.games, a.time, a.renju)
    elif a.cmd == "play":
        play(a.renju, a.human)
    else:
        g = parse_board(a.board or sys.stdin.read(), a.renju)
        v = BLACK if a.me.upper().startswith("B") else WHITE
        r, c = g.best(v, a.time)
        print(f"{r + 1} {c + 1}")
