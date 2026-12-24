# Practice chats in six languages

168 invented chats in Spanish, Portuguese, French, German, Italian and Dutch. AI writers that were not shown the program wrote them. Nobody in them exists, and no message was sent by a real person.

- `scam_learn.json`, `honest_learn.json`: open for improving the word lists in `abroad.txt` and `tongues.py`.
- `scam_closed.json`, `honest_closed.json`: kept closed and scored once, when the program was finished. The results are in the main README. The seven German scam chats were read afterwards, so a new exam needs new chats.
- `split.py` made the halves. `python3 score.py ../.. scam_learn.json` scores a version of the program: the first argument is its folder, `-v` lists every chat.
