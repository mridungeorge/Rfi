# Put the Streamlit app on Streamlit Community Cloud

The app needs nothing secret: it reads the bundled synthetic file in `data/`, the template in
`inputs/` and `output/cleaning_steps.txt`, all of which must be committed.

1. Push this folder (`corvale-tracker/`) to a GitHub repository, as its root. Keep `data/`, `inputs/`,
   `output/`, `.streamlit/config.toml` and `views/`. `.gitignore` already leaves out `.venv/` and caches.
2. Go to https://share.streamlit.io, sign in with GitHub and choose **Create app > Deploy a public app from GitHub**.
3. Repository: the one above. Branch: `main`. Main file path: `app.py`.
4. **Advanced settings > Python version: 3.12** (the versions in `requirements.txt` are tested on 3.12).
5. Deploy. The first build takes a few minutes. The theme comes from `.streamlit/config.toml`.
6. Sharing: a public app is visible to anyone with the link. To limit it, set the app to private in
   its settings and invite viewers by email.

Uploaded files stay in the visitor's session only; nothing is written to the server.
After a data change, run `python export_site.py` and push; the app redeploys on each push.
