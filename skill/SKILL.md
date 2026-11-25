---
name: omok
description: 오목(Gomoku·렌주)을 이기려고 둘 때 — gomoku 스킬의 판(GUI·세션)을 쓰고 수는 위협·VCF·알파베타 엔진(omok.py)이 고른다. 「오목 이겨」「오목 대결」「오목 다음 수」. 판 띄우기·세션 관리 자체는 gomoku 스킬 절차를 따른다.
---

# 오목 엔진으로 두기

엔진 `/Users/an/work/omok/omok.py`(GitHub ansj1105/omok, 비공개). 판·규칙 판정·세션은 gomoku 스킬(`~/.claude/skills/gomoku`)이 맡고, 이 스킬은 **수 고르기만** 바꾼다.
gomoku 스킬 본문은 「수 고를 때 엔진을 돌리지 말라」고 하지만, 사용자가 이기는 대결을 원하면 이 스킬이 우선한다 — 엔진 답을 둔다.

## 한 수

1. gomoku 스킬 절차대로 내 차례를 기다린다(`--wait-for-codex-turn`). 돌아온 `ascii_board`, `game_id`, `revision`, 내 색을 읽는다.
2. 엔진: `python3 /Users/an/work/omok/omok.py move --me <B|W> [--renju] --time 10 --board "<ascii_board>"`
   - 출력 `행 열`(1부터) = 그대로 `--codex-move <행> <열>` 에 넣는다.
   - 렌주 판이면(`renju_rules: true`) `--renju` 를 붙인다 — 흑 33·44·장목을 gomoku 스킬 규칙 모듈로 거른다.
3. 수가 거절되면 새 판을 읽고 다시 엔진에 묻는다. 규칙 판정은 gomoku 스킬이 정본이다.
4. 둔 수는 「몇 수째·행 열」만 짧게. 끝나면 승패와 진 이유 한 줄.

## 엔진이 고르는 순서

내 5목 → 상대 5목 자리 막기 → 내 VCF(4로만 몰아 이기기) → 내 열린 4·44·43 → 상대 VCF·열린 3·33 막을 후보만 남겨 탐색 → 나머지는 상위 후보 알파베타(시간 안에서 깊이를 늘린다).

## 실력 확인·키우기

- `python3 omok.py test` — 4 막기·5목·44·렌주 금수·「시간이 끊겨도 판이 그대로」 시험
- `python3 omok.py bench --games 8 --time 2` — 1수 탐욕 상대로 이기는지(2026-11-25: 6승 1무 1패)
- `python3 omok.py play` — 터미널에서 직접 대국
- 진 판은 기보를 남기고 원인(막기 누락·VCF 못 찾음·깊이)을 고친 뒤 bench 를 다시 돌린다.
