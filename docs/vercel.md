# Deploying the viewer on Vercel

The viewer in `web/` is a static, read-only site. The agent never runs on Vercel, and there is no
backend, API key or environment secret. Vercel builds it from Git: every PR gets a preview and
`main` goes to production. No Vercel token is stored in GitHub.

Production: [patchgate-two.vercel.app](https://patchgate-two.vercel.app/).

## Connect the project (once, in the Vercel dashboard)

1. Sign in at vercel.com and choose **Add New… → Project**.
2. Under **Import Git Repository**, pick `weblinkify/patchgate`. If it is not listed, choose
   **Adjust GitHub App Permissions** and give the Vercel app access to this repository only.
3. On **Configure Project**:
   - **Project Name**: `patchgate` (or any name; it decides the `*.vercel.app` address).
   - **Framework Preset**: Vite.
   - **Root Directory**: click **Edit** and choose `web`.
   - **Build and Output Settings**: leave the defaults. `web/vercel.json` already sets
     `npm ci`, `npm run build` and the `dist` output folder.
   - **Environment Variables**: add none. The site needs no secrets.
4. Click **Deploy**. The first production build starts from `main`.
5. In the project, open **Settings → Git** and check that **Production Branch** is `main`.
6. Optional: **Settings → Deployment Protection**. Leave **Vercel Authentication** on for previews
   if you want only signed-in team members to see PR previews; production stays public.

## What happens after that

- Each PR gets a preview deployment, linked from the PR.
- Each push to `main` deploys to production.
- Vercel reports every deployment to GitHub as a commit status named **Vercel**.
  `.github/workflows/smoke.yml` runs when that status turns successful on `main` (a production
  deployment) and checks the production address with Playwright: the page loads, the "Recorded run"
  label is shown, and the Content Security Policy header is present. It also accepts a GitHub
  deployment status, if Vercel is set to create those. You can start it by hand too
  (**Actions → Smoke → Run workflow**) with a URL.

## Security headers

`web/vercel.json` sets a strict Content Security Policy (`default-src 'none'`, scripts, styles and
data only from the site itself, no inline code, no `eval`), plus `nosniff`, `no-referrer`, HSTS and
frame blocking. `vite preview` serves the same headers, so the Playwright tests in CI check the
real policy.

## Updating the recorded data

The data in `web/public/data/` is committed. To refresh it after a new run:

```bash
uv run patchgate export run <run-id> --out web/public/data/runs/<name>.json
uv run patchgate export evals --out web/public/data/evals.json
uv run patchgate export index web/public/data
cd web && npm run validate:data
```

Add a plain title and one sentence for each new run to `web/run-notes.json` before you run `export index`. If the run
comes from an eval case, name it as `eval_case`, so a cheat that passed every gate is not listed as a good run.

`patchgate export` refuses to write a file that contains a possible secret or a local home path.
