# Practice chats in seven languages

228 invented chats in English, Spanish, Portuguese, French, German, Italian and Dutch. AI writers that were not shown the program wrote them. Nobody in them exists, and no message was sent by a real person.
"asks" marks honest chats in which a friend or relative asks for a loan.

- `scam_a.json` (62), `honest_a.json` (61): scored once with `tricks.txt`, then read. The plots in `plots.txt` were built with them.
- `scam_b.json` (49), `honest_b.json` (56): scored once after that. The results are in the main README. Some were read afterwards, so a new exam needs new chats.

`python3 ../six/score.py ../.. scam_b.json` scores the word rules. `python3 ../read.py answers.jsonl scam_b.json` lets the second reader read them, which takes about ten minutes per fifty chats without a graphics card.
