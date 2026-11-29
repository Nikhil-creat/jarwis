# Jarwis

One commander, 99 specialist AI assistants. Jarwis plans a mission, routes work to the right assistants, and waits for your approval before anything risky happens.

![Jarwis](og.png)

**Live site:** https://jarwis-six.vercel.app

Designed and developed by **Nikhil Chary Sriramoju**.

## Features

| Area | Details |
|---|---|
| Home | Scanner belt: product cards dissolve into the compact code an AI agent reads (canvas particles, hover, drag) |
| Assistants | Commander-00 plus 99 assistants in six clusters. Search, filter, chat with any of them, route a task with AI, or forge your own |
| AI | Vercel function `api/chat.py`. Auto-detects Groq and Gemini models, picks a fast and a deep model, falls back between providers |
| Resume builder | Asks for a few details, then writes a one-page, ATS-friendly resume tailored to a pasted job description. Shows a keyword match score and an ATS checklist, exports PDF, .doc and .txt, and has an offline quick draft |
| Mission control | Agentic loop: the Commander picks 3 to 8 specialists from the 99 and gives some of them live data tools, they work in parallel (with one automatic retry), a reviewer scores the result and fixes weak spots, then you copy, edit, revise with AI, export or approve it |
| Cover letter | One click from the resume page: a short honest cover letter written from the same facts |
| Interview practice | Six tailored questions, you type answers, and get a score plus specific improvements |
| Live data tools | 34 assistants can fetch real data from free, keyless public APIs before answering (42 with optional keyed sources: Adzuna jobs, Finnhub US stocks, CalorieNinjas nutrition): GitHub profiles, weather (Open-Meteo), currency rates (Frankfurter), Hacker News, Crossref papers and Wikipedia |
| Studio | Edit a document with AI (shorten, simplify, formal, translate), export to PDF, Word-compatible .doc, Markdown and text, draw diagrams as SVG or PNG, generate art (free Pollinations service), and edit photos fully in the browser |
| Council of 99 | Council mode consults all 99 assistants through 6 cluster panels (one AI call per panel), keeps the useful contributions, and feeds them into the final report |
| Image classifier | Vision AI (Gemini): labels with confidence, description, objects, visible text and alt text; usable inside Studio and as an image attachment on a mission |
| Professional exports | Styled PDF report (cover band, callouts, tables, embedded diagram, appendix, page numbers), real Word .docx, standalone web page, Markdown and text |
| Command center | Plan a mission with AI, run it with checkpoints, a token budget governor, an approval gate and saved missions |
| Chat dock | Multi-turn, voice input, spoken replies, saved history with Clear |
| Experience | Dark mode, Ctrl/Cmd+K page jumper, installable offline app (PWA), responsive mobile menu |
| Pages | Home, Assistants, Command center, Architecture, Security, Roadmap, Status, Builder, FAQ, Contact, Privacy, Terms, custom 404 |
| SEO | Titles, descriptions, canonical tags, one H1 per page, breadcrumbs, Open Graph and Twitter cards, JSON-LD (WebSite, Organization and local business, Person, FAQPage, BreadcrumbList), sitemap, robots, llms.txt, humans.txt, security.txt, favicons |

## Run locally

```
python3 build.py                  # regenerate all pages
python3 -m http.server 8080       # open http://localhost:8080
```

Build with your own details:

```
DOMAIN=https://yourdomain.com CONTACT_EMAIL=you@example.com \
BIZ_LOCALITY=City BIZ_REGION=State BIZ_COUNTRY=IN BIZ_PHONE=+91... python3 build.py
```

`CONTACT_EMAIL` enables the contact form and security.txt. The `BIZ_*` values add the business address to the structured data. Leave any of them out and that part is skipped.

## AI keys

Set these in Vercel (Settings, Environment Variables). Never commit keys.

- `GROQ_API_KEY` from console.groq.com/keys
- `GEMINI_API_KEY` from aistudio.google.com/app/apikey
- `ALLOWED_ORIGIN` optional, extra allowed site addresses separated by commas. The site's own address is always allowed.

Open `/status/` to see which models were detected.

## Project layout

```
index.html, */index.html   generated pages (edit build.py, then rebuild)
assets/                    site.css, belt.js (scanner), ai.js (chat, palette, theme), assistants.js
api/chat.py                Vercel serverless AI endpoint
backend/                   optional FastAPI, LangGraph commander and Docker sandbox starters
build.py                   page generator
```

## Privacy

No accounts and no trackers. Chats are sent to the AI provider only to answer you and are not stored in a database. Chat history, saved missions, custom assistants and the theme stay in your browser.

## License

MIT. See `LICENSE`.
