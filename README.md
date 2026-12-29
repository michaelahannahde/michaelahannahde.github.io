# micha_web

A one-page portfolio for a master's application. Its readers are admissions
committees and possible supervisors, so research interests and education come
before projects and experience.

The page is plain HTML, CSS and JavaScript: no framework, no npm, no build step.
It is hosted on GitHub Pages.

## Files

| Path                    | What it is                                                   |
| ----------------------- | ------------------------------------------------------------ |
| `index.html`            | The whole page. Every `[text in brackets]` is a placeholder. |
| `styles.css`            | All styles: colour tokens, layout, components, print.        |
| `main.js`               | Optional theme toggle. The page works fully without it.      |
| `assets/favicon.svg`    | Tab icon.                                                    |
| `assets/cv.pdf`         | Your CV. **Not added yet**: put your PDF here.               |
| `scripts/check_site.py` | Static checks (structure, CSP, links, placeholders).         |
| `.nojekyll`             | Tells GitHub Pages to serve the files as they are.           |

## Preview locally

```bash
python3 -m http.server 8000 --bind 127.0.0.1
```

Then open <http://127.0.0.1:8000>. Opening `index.html` directly from the file
system also works.

## Fill in your content

1. Replace every `[placeholder]` in `index.html`, including the `<title>` and
   the `<meta name="description">` in `<head>`.
2. Add your CV as `assets/cv.pdf`.
3. Remove what you do not need, for example the "Publications and awards"
   section, or a project card. Remove the matching link in the navigation too.
4. To add a project, copy one `<article class="card">` block.
5. Run the checks (below) until the publish check passes.

## Checks

```bash
python3 scripts/check_site.py            # while editing: placeholders are warnings
python3 scripts/check_site.py --publish  # before deploying: must end with 0 errors
node --check main.js                     # JavaScript syntax, if Node.js is installed
```

The script needs only Python 3. It checks:

- `lang`, one `<h1>`, no skipped heading levels, `alt` on images
- nothing the Content-Security-Policy would block: no inline scripts or styles,
  no `on*` handlers, no scripts or stylesheets from other sites
- every local link and file exists, every `#anchor` matches an `id`
- leftover `[placeholders]`

Not covered by the script, so check by hand in a browser before deploying:

- the page at 320px width (browser dev tools, responsive mode)
- the page with JavaScript disabled (the theme button disappears, the rest stays)
- the browser console shows no Content-Security-Policy errors
- light and dark theme, and the print preview

## Deploy to GitHub Pages

1. Create a repository on GitHub and push this folder to its `main` branch.
2. In the repository: **Settings → Pages → Build and deployment**, choose
   **Deploy from a branch**, branch `main`, folder `/ (root)`.
3. The site appears at `https://<username>.github.io/<repository>/`. Name the
   repository `<username>.github.io` to get `https://<username>.github.io/`.
4. Optional: a custom domain under the same Pages settings, with
   **Enforce HTTPS** turned on.

Everything in the repository is public, including this README. Keep private
notes out of it: `PLANNING.md` is git-ignored for that reason.

## Design decisions

| Topic          | Decision                                                                                                                                                                                                                                                                                                                                                                                     |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Stack          | Static HTML, CSS and vanilla JavaScript. No server code, no database and no dependencies, so nothing needs patching and there is almost nothing to attack.                                                                                                                                                                                                                                   |
| Hosting        | GitHub Pages. It cannot send response headers, so the Content-Security-Policy is a `<meta>` tag in `index.html`. `frame-ancestors` does not work in a meta tag, and Pages offers no alternative.                                                                                                                                                                                             |
| Third parties  | None: no analytics, no web fonts, no CDN scripts. Fonts are the system's own monospace and sans-serif fonts.                                                                                                                                                                                                                                                                                 |
| Theme          | Colours are defined once with CSS `light-dark()`. The page follows the system theme; the toggle in `main.js` overrides it and remembers the choice in `localStorage`. Printing always uses light colours.                                                                                                                                                                                    |
| CRT effect     | Pure CSS: scanlines, an RGB phosphor mask and a vignette in fixed `body::before`/`::after` layers that ignore the pointer, plus glow on headings and accent text. Body text gets no glow and nothing is animated, so long reading stays comfortable. On by default (the owner's decision); the "CRT effect" button turns it off and `main.js` remembers that. Off for `prefers-contrast: more`, forced colours and print. Its strength is capped so all text keeps 4.5:1 contrast. |
| JavaScript     | A classic script in `<head>` instead of an ES module, so a saved theme applies before the page renders (modules are always deferred).                                                                                                                                                                                                                                                        |
| CSS            | One file, BEM class names, mobile first with breakpoints at 768px and 992px. Motion (smooth scrolling, button transition) only under `prefers-reduced-motion: no-preference`. The header is not sticky, because it wraps to several rows and would cover headings after an in-page jump.                                                                                                                                                                                                                                                                             |
| Content        | Placeholders only. No personal facts are invented; the owner fills them in.                                                                                                                                                                                                                                                                                                                  |
| Data and APIs  | Not applicable: the site stores nothing and calls no API.                                                                                                                                                                                                                                                                                                                                    |
| Authentication | Not applicable: there is no login and no form.                                                                                                                                                                                                                                                                                                                                               |
