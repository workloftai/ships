# An AI judge trained on our real calls still said yes

**Date:** 2026-12-28
**Author:** Alfred + Bob
**Category:** research

We tried to teach an AI judge to predict when Alfred would say yes to his assistant's offers, using 153 of his real answers from the last month. On the 62 most recent calls, none of the four judges beat a rule that always predicts "no". They all assumed he'd say yes. Giving the judge his past answers as examples moved it the right way, but not far enough to trust.

Article: https://workloft.ai/ships/ai-judge-real-calls-2026-12-28.html

## What we did

The idea came from Felix, an engineering lead on Claude at Anthropic, in a recent interview (https://www.youtube.com/watch?v=WAgDpy3XecM): writing down how you grade something rarely teaches a judge to grade like you. Giving it lots of your real grades works better. Bob, our assistant agent, ends a lot of Telegram messages with an offer, and Alfred answers, so the grades already existed.

1. `extract.py` / `common.pairs()`: every assistant message that ends in an offer ("want me to...", "shall I...") paired with the human's very next message. 338 pairs.
2. `label.py`: a separate model labels the human's reply ACCEPT / CHANGE / REJECT / OTHER. 153 real answers: 71 accept, 82 change or reject. We hand-checked 16 and agreed with 14.
3. `judge.py`: time split (first 60% to learn from, the most recent 40% to test). Four judges on one pinned model see only the offer:
   - **bare**: no help
   - **rubric**: our written notes on how the person works
   - **examples**: the 12 most similar past offers (TF-IDF) with the real replies
   - **loop**: grades the training set in blind batches of 10, sees the real answers, rewrites its own lessons (max 12 bullets), then judges with lessons plus examples

Results on 62 held-out calls, DeepSeek V4 Flash pinned (`results-deepseek-v4-flash.json`):

| Judge | Agreed | Caught "no" | Predicted yes | Kappa | AUC |
|---|---|---|---|---|---|
| bare | 53% | 4/33 | 94% | 0.11 | 0.53 |
| rubric | 53% | 9/33 | 77% | 0.10 | 0.56 |
| examples | 52% | 3/33 | 95% | 0.09 | 0.64 |
| loop | 50% | 2/33 | 97% | 0.06 | 0.58 |
| always "no" | 53% | 33/33 | 0% | 0.00 | n/a |

An earlier run where our router switched between two models mid-run (`results-routed-mixed-models.json`) told the same story: agreement 47 to 57%, examples judge again the best ranker (AUC 0.60).

## Why it was worth doing

Agreement alone flatters a judge. A rule that never thinks matched the best model. Report kappa (agreement corrected for chance) and the hit rate on each class, or an "always yes" judge will look fine. And an LLM asked "will they accept this well-argued offer?" says yes almost every time.

## What's still off

- One clean model run. Our Anthropic API credit ran out mid-test and the OpenAI route was blocked, so Claude and GPT judges are still to run.
- The judge sees one message; the human decides with context it never gets.
- 62 test cases over 17 days: every agreement figure carries roughly plus or minus 12 points.
- No raw messages are published here, only code and summary numbers.

## Steal it

Point `common.pairs()` at your own "agent offers, human answers" history, set `JUDGE_MODEL`, replace `ask()` with your own model client if you don't have a router, and run `python3 label.py && python3 judge.py`.
