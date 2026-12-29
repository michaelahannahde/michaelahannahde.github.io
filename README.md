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
| `angel.js`              | ASCII angel: turning in the right margin, still in the footer. |
| `angel-renderer.js`     | Draws one angel frame as text; no browser code, so testable. |
| `angel-config.js`       | Angel frame size, shared by the page, generator and tests.   |
| `angel-front.js`        | The front view, pre-rendered. Generated: do not edit.        |
| `tests/`                | Unit tests for the renderer and front view (`node --test`).  |
| `assets/favicon.svg`    | Tab icon.                                                    |
| `assets/cv.pdf`         | Your CV. **Not added yet**: put your PDF here.               |
| `scripts/check_site.py` | Static checks (structure, CSP, links, placeholders).         |
| `scripts/check_angel.py`| Browser checks for the angel (needs Playwright and Chrome).  |
| `scripts/png_diff.py`   | Screenshot pixel comparison used by `check_angel.py`.        |
| `scripts/bake-angel-front.mjs` | Regenerates `angel-front.js` after renderer changes.  |
| `.nojekyll`             | Tells GitHub Pages to serve the files as they are.           |

## Preview locally

```bash
python3 -m http.server 8000 --bind 127.0.0.1
```

Then open <http://127.0.0.1:8000>. Opening `index.html` directly from the file
system also works, but without the angel statue: browsers do not load module
scripts from `file://`.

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
node --test                              # renderer unit tests (Node 22: no folder argument)
python3 scripts/check_angel.py           # angel in a real browser (optional, see below)
```

`scripts/check_angel.py` is optional and for development only: it needs
Playwright for Python (`pip install playwright`) and Google Chrome. It serves
the site on 127.0.0.1 itself and checks that the angel turns in the margin
from 1200 px and is visible there, is at full size at 1920 px (reached from
about 1660 px), always fits the window height (a short window shrinks it),
sits still in the footer below that (also at phone CPU speed), follows the
theme, stays still under reduced motion, stays behind the content, and causes
no long tasks, also on a laptop at half CPU speed. It fails only on long tasks
that contain the angel's work (`angel.js` marks it as `angel-work`); other long
tasks, such as the browser's own work on a slowed-down phone, are printed as
INFO. Nothing it uses is shipped with the site.

After changing `angel-renderer.js`, run `node scripts/bake-angel-front.mjs` to
regenerate the pre-rendered front view; `node --test` fails until you do.

`check_site.py` needs only Python 3. It checks:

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
notes out of it: `PLANNING.md` and `.harness/` are git-ignored for that reason.

## Design decisions

| Topic          | Decision                                                                                                                                                                                                                                                                                                                                                                                     |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Stack          | Static HTML, CSS and vanilla JavaScript. No server code, no database and no dependencies, so nothing needs patching and there is almost nothing to attack.                                                                                                                                                                                                                                   |
| Hosting        | GitHub Pages. It cannot send response headers, so the Content-Security-Policy is a `<meta>` tag in `index.html`. `frame-ancestors` does not work in a meta tag, and Pages offers no alternative.                                                                                                                                                                                             |
| Third parties  | None: no analytics, no web fonts, no CDN scripts. Fonts are the system's own monospace and sans-serif fonts.                                                                                                                                                                                                                                                                                 |
| Theme          | Colours are defined once with CSS `light-dark()`. The page follows the system theme; the toggle in `main.js` overrides it and remembers the choice in `localStorage`. Printing always uses light colours.                                                                                                                                                                                    |
| Display effect | None. An optional scanline overlay was removed after the visual polish (the owner's decision), so text is shown sharp with no glow. `main.js` deletes the old `micha-web-crt` setting from returning visitors' browsers. |
| Angel statue   | A 3D statue (pedestal, robe, praying arms, wings, halo) described by signed distance functions and ray-marched to ASCII in `angel-renderer.js`, like the classic spinning ASCII donut. From 1200px wide (the owner's choice; replaces the earlier 1440px decision) it sits fixed in the right margin and turns once from the top of the page to the bottom; its size follows the margin, so it shrinks to fit near 1200px, and grows on wider screens up to 12px characters (about 317 × 624px, from about 1660px wide; the owner asked for a bigger angel there). It never runs taller than the window: a short window shrinks it. Below 1200px (the owner's choice) it is one still front view in the footer. All 72 frames are rendered in idle time, a few rows per short task (at most 8 ms), never during page load, and a frame is shown only once complete, so scrolling only looks them up; the front view ships pre-rendered (`angel-front.js`), so phones render nothing. It sits behind the content (`z-index: -1`), so a browser minimum font size that enlarges it puts it behind the text, not over it; that case is accepted. Front view under `prefers-reduced-motion: reduce`; `aria-hidden`; hidden without JavaScript and in print. |
| JavaScript     | `main.js` is a classic script in `<head>` instead of an ES module, so a saved theme applies before the page renders (modules are always deferred). `angel.js` is an ES module: it is decoration and can wait until after render. |
| CSS            | One file, BEM class names, mobile first with breakpoints at 768px and 992px. Motion (smooth scrolling, button transition) only under `prefers-reduced-motion: no-preference`. The header has two rows at every width (name and theme button, then the links) and is not sticky, so it never covers headings after an in-page jump.                                                                                                                                                                                                                                                                             |
| Visual polish  | From an unslop audit (owner's choices): headings at weight 600, labels at 500; the accent only on links, the shell prompt and the CV button (`##` markers muted, timeline lines as hairlines); the hero keeps two actions, CV and GitHub, and email stays in Contact. |
| Content        | Placeholders only. No personal facts are invented; the owner fills them in.                                                                                                                                                                                                                                                                                                                  |
| Data and APIs  | Not applicable: the site stores nothing and calls no API.                                                                                                                                                                                                                                                                                                                                    |
| Authentication | Not applicable: there is no login and no form.                                                                                                                                                                                                                                                                                                                                               |
