# Put the Streamlit app on Streamlit Community Cloud

The report pages need nothing secret. Only the AI chat needs a key (step 5). The app reads the bundled synthetic file in `data/`, the template in
`inputs/` and `output/cleaning_steps.txt`, all of which must be committed.

1. Push this folder (`corvale-tracker/`) to a GitHub repository, as its root. Keep `data/`, `inputs/`,
   `output/`, `.streamlit/config.toml` and `views/`. `.gitignore` already leaves out `.venv/` and caches.
2. Go to https://share.streamlit.io, sign in with GitHub and choose **Create app > Deploy a public app from GitHub**.
3. Repository: the one above. Branch: `main`. Main file path: `app.py`.
4. **Advanced settings > Python version: 3.12** (the versions in `requirements.txt` are tested on 3.12).
5. **Advanced settings > Secrets** (or later: app menu > Settings > Secrets). Paste, with your own key:
   ```toml
   NVIDIA_API_KEY = "nvapi-..."
   NVIDIA_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"   # optional
   ```
   Never put the key in the repository. Locally it lives in `.streamlit/secrets.toml`, which git ignores.
   Without a key the chat page says it is off and everything else works.
6. Deploy. The first build takes a few minutes. The theme comes from `.streamlit/config.toml`.
7. Sharing: a public app is visible to anyone with the link. To limit it, set the app to private in
   its settings and invite viewers by email.

Uploaded files stay in the visitor's session only; nothing is written to the server.
After a data change, run `python export_site.py` and push; the app redeploys on each push.

## Chat memory

Conversations and notes are saved in `chat_memory.db` (SQLite) under a random private key kept in the page
address (`?u=...`). Reloading or bookmarking the page brings them back. Streamlit Community Cloud's disk is
reset when the app is rebuilt or rebooted, so use "Export conversations" on the chat page to keep a copy.
Conversations untouched for 90 days are deleted. Questions and the figures are sent to NVIDIA's API to be answered.
