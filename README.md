# 오목 엔진

위협 우선 + VCF + 알파베타 오목(자유·렌주) 엔진. 판·세션은 gomoku 스킬(smturtle2/codex-skills)을 쓰고, 수 고르기만 이 엔진이 한다.

```
python3 omok.py test                       # 전술 시험
python3 omok.py bench --games 8 --time 2   # 1수 탐욕 상대 대전
python3 omok.py play [--renju]             # 터미널 대국
python3 omok.py move --me W --board "<판>" # 다음 수(1부터 행 열)
```

렌주 금수 판정은 `~/.claude/skills/gomoku/scripts/gomoku_rules.py` 를 불러 쓴다(없으면 자유 규칙만).
`skill/` = Claude 스킬(`~/.claude/skills/omok` 으로 링크).
