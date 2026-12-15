# Corvale NPS explainer site

A small React site (Vite, React 18, Recharts) that explains the October 2026 Corvale NPS figures to a
non-technical reader. It shows numbers but never works them out itself. Every figure comes from
`public/data/site.json`, which `python export_site.py` writes from the same Python code as the workbook and the
Streamlit app. If a figure is missing, add it to `tracker/story.py` and `export_site.py`, not to JavaScript.

## Run it locally

```bash
# from the project root: refresh the data first
python export_site.py

cd web
npm install
npm run dev        # http://localhost:5173 while you edit
npm run build      # production build into dist/
npm run preview    # serve dist/ at http://localhost:4173
```

The Ask tab needs the `/api/chat` serverless function, which only runs on Vercel (or with `vercel dev`).
Locally it says the chat is not available here.

## Deploy to Vercel

1. Push the project to a Git repository (GitHub, GitLab or Bitbucket), with `web/public/data/` committed.
2. In Vercel: **Add New → Project**, import the repository.
3. Settings:
   - **Root Directory:** `web`
   - **Framework Preset:** Vite
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
   - **Install Command:** leave the default (`npm install`)
4. Environment variables (optional): `NVIDIA_API_KEY` turns the Ask tab on; `NVIDIA_MODEL` overrides the
   default model (`nvidia/nemotron-3-ultra-550b-a55b`). The key is from build.nvidia.com.
5. **Deploy.** Share the `*.vercel.app` link.

Or from the command line: `cd web && npx vercel` (first time, accept the detected Vite settings), then
`npx vercel --prod`.

**About the chat:** every question counts against the NVIDIA key's free allowance, and anyone with the link can
ask. Leave `NVIDIA_API_KEY` unset unless the chat is needed; without it the Ask tab says "Chat is switched off
on this site" and costs nothing. The function accepts at most 12 messages of up to 1,000 characters each and
600 tokens per answer.

When the data changes, run `python export_site.py` again, commit `web/public/data/`, and Vercel redeploys.
