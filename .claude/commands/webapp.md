---
description: Start the local web app (browser UI + LLM-in-the-loop server)
---

Start the local web app:

1. Run in the background: `python3 scripts/webapp.py --port 8799` (or a chosen port), via bg_run.
2. The server prints a URL and a one-time token. Tell the user to open the URL and paste the token.
3. The UI lets the user type a request; the server dispatches it to a child LLM which executes the
   commands and returns results (STL paths, images, text). Report the URL and token clearly.
