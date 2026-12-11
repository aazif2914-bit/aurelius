# Security & responsible use

AURELIUS runs locally and talks to services *you* configure. Keep these rules:

- API keys live only in `config/keys.json` (git-ignored) or environment
  variables. Never commit them, never share the folder with keys filled in.
- **Approvals:** reversible/small actions (fetching, drafting, storing
  memory) run automatically. Publishing, price changes, sending messages,
  payments, and deletes always require your explicit approval in the queue.
- **Screen awareness** is on-demand or sampled on change; screenshots are
  processed and discarded (only OCR text / hashed thumbnails are kept in
  memory when you ask). Review what is on screen before asking it to look.
- **Account watching:** only add YouTube channels and public accounts you are
  entitled to follow. Instagram watching uses your own logged-in browser
  profile with conservative caps; automated access may violate a platform's
  terms — use at your own discretion and keep cadence human.
- Report vulnerabilities privately to the maintainer; do not open public
  issues with secrets or proof-of-concept exploits.
