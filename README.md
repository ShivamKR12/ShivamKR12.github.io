# Shivam Kumar — Portfolio

Personal portfolio of **Shivam Kumar ([@ShivamKR12](https://github.com/ShivamKR12))**, a Computer Science & Engineering student at Chandigarh University.

**Live site:** [https://shivamkr12.github.io/](https://shivamkr12.github.io/)

## About

A single-file, dependency-free static portfolio covering:

- **Home** — introduction, focus areas, and links to every platform.
- **Code** — GitHub activity, featured engineering work, and curated repositories.
- **Games** — itch.io releases, browser-playable builds, and screenshots.
- **Community** — Google Developer Program, GDG involvement, and a Hall of Fame of Google Skills and Credly-verified badges.
- **About** — education, tools and stack, current work, and community roles.

The site is intentionally self-contained: all HTML, CSS, and JavaScript live in `index.html`, with no build step, framework, or bundler. Fonts are system fonts; the only remote requests are public badge/cover images and GitHub stats cards.

## Tech

- Semantic HTML5 with accessible navigation, skip link, and ARIA state
- Modern CSS (custom properties, grid/flex, responsive layouts)
- Vanilla JavaScript for view routing, filters, search, and the Hall of Fame
- Light/dark-aware styling and reduced-motion support
- JSON-LD structured data and Open Graph metadata

## Run locally

No installation is required. Either open `index.html` directly in a browser, or serve the directory:

```bash
python -m http.server 8000
```

Then visit <http://localhost:8000>.

## Project structure

```text
.
├── index.html   # The complete portfolio (HTML + CSS + JS)
├── README.md
├── LICENSE
└── .gitignore
```

`data/` and `tools/` also exist in the local working copy but are intentionally ignored by Git. They contain generated exports (GitHub repositories, itch.io games, Google Skills/Credly badges) and the Python scripts that produce them. The site does not depend on them at runtime — the relevant content is embedded in `index.html`.

## Deployment

The repository is named `ShivamKR12.github.io`, so GitHub Pages serves the site from the root of the `main` branch. Any push to `main` publishes the updated `index.html` automatically.

## License

Released under the [MIT License](LICENSE). The portfolio content, personal text, and images are © Shivam Kumar.

## Links

- GitHub: <https://github.com/ShivamKR12>
- itch.io: <https://shivamkr12.itch.io/>
- Google Developer: <https://g.dev/ShivamKR12>
- LinkedIn: <https://www.linkedin.com/in/shivam-kumar-45783a430/>
