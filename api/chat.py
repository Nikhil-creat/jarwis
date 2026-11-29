"""Vercel serverless function: GET lists auto-detected models, POST chats. Keys come from Vercel env vars."""
import json, os, re, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

P = {"groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
     "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY")}
BAD = re.compile(r"whisper|guard|tts|playai|orpheus|embed|imagen|veo|image|live|aqa|robotics|audio|moderation|safeguard|distil", re.I)
SYS = ("You are Jarwis, the commander AI of a platform that coordinates 99+ specialised assistants. "
       "Answer in at most 4 short sentences. Be warm and clear. Risky actions always need user approval.")
PLAN = ("Return ONLY a JSON array of exactly 6 short strings: the steps a commander AI and its specialist assistants "
        "take for the user's goal. The last step must be 'Waiting for your approval to deploy'. No other text.")
ROUTE = ("From the list below pick the 3 assistants best suited to the user's task. Return ONLY a JSON array of exactly 3 names copied exactly from the list, no other text. List: ")
RESUME = ("You are the Resume and Career Coach assistant of Jarwis, an expert ATS resume writer. The input is JSON with a candidate's facts and a target job. "
          "Return ONLY one JSON object with keys: summary (max 2 sentences, tailored to the job, no pronouns), skills (array of {g: group name, items: array of strings}, max 5 groups, most job-relevant first), "
          "experience (array of {role, org, dates, bullets}), projects (array of {name, tech, bullets}, max 3), education (array of {degree, school, dates, detail}), "
          "extras (array of short strings for certifications or achievements), gaps (array of up to 8 important keywords from the job description that the candidate facts do not support). "
          "Rules: use ONLY facts present in the input. Never invent employers, titles, dates, metrics, tools or degrees. Use numbers only if given. "
          "Start bullets with a strong action verb (past tense, present tense for current work), max 22 words each, 2 to 3 bullets per item, plain text only. "
          "Use exact job-description keywords only where the facts support them. It must fit one page: at most 12 bullets in total. If there is no work experience, return an empty experience array.")
def S(x, k=300): return str(x or "")[:k]
def clean_resume(o):
    L = lambda x, n: (x if isinstance(x, list) else [])[:n]
    D = lambda x: x if isinstance(x, dict) else {}
    o = D(o)
    return {"summary": S(o.get("summary"), 400),
            "skills": [{"g": S(D(g).get("g"), 40), "items": [S(i, 40) for i in L(D(g).get("items"), 20)]} for g in L(o.get("skills"), 6)],
            "experience": [{"role": S(D(e).get("role"), 80), "org": S(D(e).get("org"), 80), "dates": S(D(e).get("dates"), 40), "bullets": [S(b, 220) for b in L(D(e).get("bullets"), 5)]} for e in L(o.get("experience"), 4)],
            "projects": [{"name": S(D(e).get("name"), 80), "tech": S(D(e).get("tech"), 120), "bullets": [S(b, 220) for b in L(D(e).get("bullets"), 5)]} for e in L(o.get("projects"), 4)],
            "education": [{"degree": S(D(e).get("degree"), 100), "school": S(D(e).get("school"), 100), "dates": S(D(e).get("dates"), 40), "detail": S(D(e).get("detail"), 160)} for e in L(o.get("education"), 3)],
            "extras": [S(x, 160) for x in L(o.get("extras"), 6)],
            "gaps": [S(x, 40) for x in L(o.get("gaps"), 8)]}
COVER = ("You are the Resume and Career Coach assistant of Jarwis. The input is JSON with a candidate's facts and a target job. Write a concise, honest cover letter in plain text: at most 250 words, three short paragraphs "
         "(why this role, the most relevant proof from the facts, a confident close). Use ONLY the facts provided and never invent employers, metrics or tools. If no company is given, address it to the Hiring Team. "
         "No placeholders in square brackets. Start with 'Dear' and end with 'Sincerely,' followed by the candidate's name.")
IQ = ("You are the Interview Prep Coach assistant of Jarwis. Return ONLY a JSON array of exactly 6 objects {\"q\": question, \"type\": \"Technical\" or \"Behavioral\" or \"Situational\"}. "
      "Tailor them to the role, level and job description. Make them realistic, specific and answerable in one to three minutes.")
IFB = ("You are an honest interview coach. Return ONLY one JSON object {\"score\": integer 1 to 10, \"strengths\": up to 3 short strings, \"improve\": up to 3 short strings, \"better\": a stronger sample answer under 120 words}. "
       "Judge the candidate's answer to the question for the role. Be specific. In the sample answer reuse only ideas from the candidate's answer plus general best practice, and do not invent employers or exact numbers.")
D = lambda x: x if isinstance(x, dict) else {}
MPLAN = ("You are Commander-00 of Jarwis. Break the user's goal into 3 to 5 independent tasks and assign each to the most suitable assistant from the list. "
         "Each task must be doable on its own from the goal alone, with no dependency on another task. Use a different assistant for each task. "
         "Return ONLY a JSON array of objects {\"assistant\": exact name from the list, \"task\": one clear sentence}. Assistants: ")
MFINAL = ("You are Commander-00, the lead of Jarwis. The input is JSON with a goal, results from specialist assistants, optional council input from the wider roster of 99 assistants, and an optional image analysis. "
          "Combine everything into ONE polished, decision-ready report in plain text. Use exactly these sections, each starting with '## ': Summary (2 sentences), Key takeaways (3 to 5 bullets starting with '- '), "
          "Plan (numbered steps; when the work is spread over time, also include a markdown table such as | Week | Focus | Output |), Risks and open questions, Next actions (3 to 5 items), "
          "and, only if council input is given, Council highlights (up to 6 bullets written as 'Assistant: point'). Use only what was provided plus common sense. These are plans and drafts: never claim anything was deployed, sent or completed outside this page. Keep it under 650 words.")
COUNCIL = ("You voice a panel of specialist assistants in the cluster '{cluster}'. For the user's goal, decide which of the listed assistants have something genuinely useful and specific to add. "
           "Return ONLY a JSON array (at most 8 items) of {{\"assistant\": exact name from the list, \"input\": one concrete sentence of at most 30 words}}. Skip assistants with nothing relevant. Do not invent facts. Assistants: ")
IMGP = ("Write ONE vivid image-generation prompt (at most 40 words) for a clean, modern cover illustration that represents the text. No text, letters or logos in the image, no real people and no brands. Return only the prompt.")
VIS = ("You are an image classifier and describer. Analyse the image and return ONLY one JSON object: {\"labels\": up to 5 of {\"name\": short category, \"confidence\": integer 0 to 100}, \"description\": two sentences, "
       "\"objects\": up to 8 short nouns, \"text\": any readable text in the image (empty string if none), \"alt\": a one-line alt text under 120 characters}. Do not identify real people from their faces; describe them generally. Be honest about uncertainty.")
MPLAN2 = ("You are Commander-00 of Jarwis. Break the user's goal into {lo} to {hi} independent tasks and assign each to the most suitable assistant from the list. "
          "Each task must be doable alone from the goal, with no dependency on another task. Use a different assistant for each task. "
          "When real data would help (for example a job search, a forecast, exchange rates, a GitHub profile), you may attach ONE live data tool to that task using a tool id from the Tools list, with a short search text in query. Never invent tool ids. "
          "Return ONLY a JSON array of objects {{\"assistant\": exact name from the list, \"task\": one clear sentence, \"tool\": optional tool id, \"query\": optional search text}}. ")
MREVIEW = ("You are a strict reviewer. The input is JSON with a goal and a draft deliverable. Return ONLY one JSON object {\"score\": integer 1 to 10 for how well the draft achieves the goal, \"issues\": up to 4 short, specific problems such as missing steps, vague advice, contradictions or unrealistic claims}. Be honest; give 8 or more only if it is genuinely strong.")
MREVISE = ("You are the Editor of Jarwis. Apply the instruction to the text. Keep the structure and any '## ' section headings unless the instruction says otherwise. Do not add facts that are not in the text or common knowledge, and never claim that anything was sent, deployed or done outside this page. Return ONLY the revised text.")
SVGP = ("You are a visual designer. Return ONLY one standalone SVG document, no markdown and no explanation. Rules: viewBox=\"0 0 800 600\" and no width or height attributes; font-family Arial; text at least 14px and readable; high-contrast colours on a light background; simple shapes, arrows and labels; no scripts, no external images or links, no foreignObject. If an existing SVG and an edit instruction are given, return the complete updated SVG.")
def clean_svg(s):
    s = str(s or ""); a, b = s.find("<svg"), s.rfind("</svg>")
    if a < 0 or b < 0: return ""
    s = s[a:b + 6]
    if re.search(r"<!DOCTYPE|<!ENTITY", s, re.I): return ""
    s = re.sub(r"<script[\s\S]*?</script>", "", s, flags=re.I)
    s = re.sub(r"<(foreignObject|iframe|object|embed|image|audio|video|animate|set)[\s\S]*?(</\1>|/>)", "", s, flags=re.I)
    s = re.sub(r"\son\w+\s*=\s*(\"[^\"]*\"|'[^']*')", "", s, flags=re.I)
    s = re.sub(r"javascript:", "", s, flags=re.I)
    s = re.sub(r"(xlink:)?href\s*=\s*(\"(?!#)[^\"]*\"|'(?!#)[^']*')", "", s, flags=re.I)
    s = re.sub(r"@import[^;]*;?", "", s, flags=re.I)
    s = re.sub(r"url\(\s*['\"]?\s*(https?:|data:|//)[^)]*\)", "none", s, flags=re.I)
    if "xmlns=" not in s[:200]: s = s.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    try: ET.fromstring(s)
    except ET.ParseError: return ""
    return s if len(s) <= 30000 else ""
_C = {"t": 0, "v": {}}
RL = {}

def score(pid, tier):
    m, s = pid.lower(), 0
    table = ((("gpt-oss-120b", 9), (r"(?<!\d)70b", 8), ("pro", 8), (r"(?<!\d)120b", 8), ("deepseek", 5), ("qwen", 5), ("flash", 4), (r"(?<!\d)8b", 1))
             if tier == "deep" else
             (("flash-lite", 9), ("instant", 9), (r"(?<!\d)8b", 8), ("flash", 7), ("mini", 6), (r"(?<!\d)20b", 5), (r"(?<!\d)70b", 3)))
    for k, v in table:
        if re.search(k, m): s = max(s, v)
    if "preview" in m or "exp" in m: s -= 2
    v = re.search(r"-(\d\.\d)", m)
    return s + (float(v.group(1)) * 0.1 if v else 0)

def _models(name):
    url, env = P[name]
    key = os.environ.get(env)
    if not key: return name, None
    try:
        req = urllib.request.Request(url + "/models", headers={"Authorization": "Bearer " + key, "User-Agent": "jarwis/1.0"})
        ids = [d["id"].replace("models/", "") for d in json.load(urllib.request.urlopen(req, timeout=5))["data"] if not BAD.search(d["id"])]
        if ids: return name, {"fast": max(ids, key=lambda i: score(i, "fast")), "deep": max(ids, key=lambda i: score(i, "deep")), "count": len(ids)}
    except Exception:
        pass
    return name, None

def detect():
    if _C["v"] and time.time() - _C["t"] < 600: return _C["v"]
    with ThreadPoolExecutor(2) as ex: res = list(ex.map(_models, list(P)))
    out = {n: v for n, v in res if v}
    _C.update(t=time.time(), v=out)
    return out

def complete(messages, tier, max_tokens=700):
    det, last = detect(), "no provider configured"
    for p in [x for x in ("groq", "gemini") if x in det]:
        url, env = P[p]
        model = det[p][tier]
        base = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": 0.4}
        variants = [dict(base, reasoning_effort="low" if tier == "fast" else "medium"), base] if p == "groq" and "gpt-oss" in model else [base]
        for body in variants:
            req = urllib.request.Request(url + "/chat/completions", json.dumps(body).encode(), {"Authorization": "Bearer " + os.environ[env], "Content-Type": "application/json", "User-Agent": "jarwis/1.0"})
            try:
                text = json.load(urllib.request.urlopen(req, timeout=28))["choices"][0]["message"]["content"]
                if text: return text, p, model
                last = "empty reply"
                break
            except urllib.error.HTTPError as e:
                last = str(e)
                if e.code != 400: break
            except Exception as e:
                last = str(e)
                break
    raise RuntimeError(last)

TOOLENV = {"jobs": ("ADZUNA_APP_ID", "ADZUNA_APP_KEY"), "stock": ("FINNHUB_API_KEY",), "food": ("CALORIENINJAS_API_KEY",)}
def vision(img, q):
    det = detect(); url, env = P["gemini"]; last = None
    for model in dict.fromkeys([det["gemini"]["fast"], det["gemini"]["deep"]]):
        msgs = [{"role": "user", "content": [{"type": "text", "text": VIS + (" Extra question: " + q if q else "")}, {"type": "image_url", "image_url": {"url": img}}]}]
        req = urllib.request.Request(url + "/chat/completions", json.dumps({"model": model, "messages": msgs, "max_tokens": 1500, "temperature": 0.2}).encode(), {"Authorization": "Bearer " + os.environ[env], "Content-Type": "application/json", "User-Agent": "jarwis/1.0"})
        try:
            text = json.load(urllib.request.urlopen(req, timeout=28))["choices"][0]["message"]["content"]
            if text: return text, model
        except Exception as e:
            last = e
    raise RuntimeError(str(last))
def tools_on(): return [k for k, v in TOOLENV.items() if all(os.environ.get(e) for e in v)]
def _get(url, headers=None, timeout=9):
    req = urllib.request.Request(url, headers=dict({"User-Agent": "jarwis/1.0", "Accept": "application/json"}, **(headers or {})))
    return json.load(urllib.request.urlopen(req, timeout=timeout))
def _clean(x, k=80): return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(x or ""))).strip()[:k]
def tool_jobs(q):
    cc = re.sub(r"[^a-z]", "", os.environ.get("ADZUNA_COUNTRY", "in").lower())[:2] or "in"
    qs = urllib.parse.urlencode({"app_id": os.environ["ADZUNA_APP_ID"], "app_key": os.environ["ADZUNA_APP_KEY"], "what": q, "results_per_page": 5, "content-type": "application/json"})
    d = D(_get("https://api.adzuna.com/v1/api/jobs/%s/search/1?%s" % (cc, qs)))
    rs = d.get("results") or []
    if not rs: raise ValueError("No jobs found for that search. Try a broader job title.")
    rows = []
    for r in rs[:5]:
        r = D(r); sal = ""
        if r.get("salary_min") and r.get("salary_max"): sal = " | salary %d to %d (local currency)" % (r["salary_min"], r["salary_max"])
        rows.append("%s at %s, %s%s | posted %s | %s" % (_clean(r.get("title")), _clean(D(r.get("company")).get("display_name"), 50), _clean(D(r.get("location")).get("display_name"), 50), sal, _clean(r.get("created"), 10), _clean(r.get("redirect_url"), 140)))
    return {"text": 'Job listings for "%s" (Adzuna, about %s matches): ' % (_clean(q, 50), d.get("count", "many")) + " || ".join(rows), "link": "https://www.adzuna.com/", "source": "Adzuna"}
def tool_stock(q):
    key, q = os.environ["FINNHUB_API_KEY"], q.strip()
    sym = q.upper() if re.fullmatch(r"[A-Za-z.\-]{1,6}", q) else None
    if not sym:
        res = D(_get("https://finnhub.io/api/v1/search?" + urllib.parse.urlencode({"q": q, "token": key}))).get("result") or []
        res = [x for x in res if D(x).get("type") == "Common Stock"] or res
        if not res: raise ValueError("No stock found. Try a US ticker such as AAPL.")
        sym = _clean(D(res[0]).get("symbol"), 12)
    d = D(_get("https://finnhub.io/api/v1/quote?" + urllib.parse.urlencode({"symbol": sym, "token": key})))
    if not d.get("c"): raise ValueError("No quote for that symbol. The free plan covers US stocks.")
    return {"text": "%s: price %s (change %s, %s%%), day range %s to %s, open %s, previous close %s. Free quotes cover US stocks and can be delayed. This is information, not financial advice." % (sym, d.get("c"), d.get("d"), d.get("dp"), d.get("l"), d.get("h"), d.get("o"), d.get("pc")), "link": "https://finnhub.io/", "source": "Finnhub"}
def tool_food(q):
    d = D(_get("https://api.calorieninjas.com/v1/nutrition?" + urllib.parse.urlencode({"query": q[:200]}), {"X-Api-Key": os.environ["CALORIENINJAS_API_KEY"]}))
    items = d.get("items") or []
    if not items: raise ValueError("No food found. Try: 2 eggs and 1 cup of rice")
    keys = (("calories", "kcal"), ("protein_g", "g protein"), ("carbohydrates_total_g", "g carbs"), ("fat_total_g", "g fat"), ("sugar_g", "g sugar"), ("fiber_g", "g fibre"), ("sodium_mg", "mg sodium"))
    rows = []
    for it in items[:8]:
        it = D(it)
        vals = ", ".join("%s %s" % (round(it[k], 1), u) for k, u in keys if isinstance(it.get(k), (int, float)))
        rows.append("%s (%s g serving): %s" % (_clean(it.get("name"), 40), it.get("serving_size_g", "?"), vals or "no numbers on this plan"))
    tot = sum(D(i).get("calories") for i in items if isinstance(D(i).get("calories"), (int, float)))
    return {"text": "Nutrition estimate (CalorieNinjas): " + " | ".join(rows) + (" | total about %d kcal" % tot if tot else ""), "link": "https://calorieninjas.com/", "source": "CalorieNinjas"}
TOOLS = {"jobs": tool_jobs, "stock": tool_stock, "food": tool_food}

class handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        for k, v in (("Content-Type", "application/json"), ("Cache-Control", "no-store"), ("Content-Length", str(len(b)))): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        d = detect(); self._send(200, {"ready": bool(d), "providers": d, "tools": tools_on(), "version": "2026-11-25-tools-studio-vision"})
    def do_POST(self):
        ip, now = self.headers.get("x-forwarded-for", "?").split(",")[0], time.time()
        RL[ip] = [t for t in RL.get(ip, []) if now - t < 60] + [now]
        if len(RL[ip]) > 30: return self._send(429, {"reply": "Slow down a little and try again in a minute."})
        org, host = self.headers.get("origin"), self.headers.get("host", "")
        extra = [x.strip() for x in os.environ.get("ALLOWED_ORIGIN", "").split(",") if x.strip()]
        if org and urlparse(org).netloc != host and org not in extra: return self._send(403, {"reply": "Origin not allowed."})
        try:
            n = int(self.headers.get("content-length", 0))
            if n > 900000: return self._send(413, {"reply": "That request is too large. Try a smaller image or shorter text."})
            j = json.loads(self.rfile.read(n) or b"{}")
            mode = j.get("mode"); m = str(j.get("message", ""))[:12000 if mode in ("resume", "cover", "mission_final", "mission_plan", "mission_review", "mission_revise", "svg", "council", "imgprompt") else 4000 if mode in ("iq", "ifb") else 3500 if isinstance(j.get("assistant"), dict) else 1500]
            if mode == "vision":
                img = str(j.get("image", ""))
                if not re.fullmatch(r"data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+", img) or len(img) > 850000: return self._send(400, {"reply": "Please choose a smaller JPG, PNG or WebP image."})
                if "gemini" not in detect(): return self._send(404, {"reply": "Image analysis needs a Gemini key on this site."})
                text, mod = vision(img, S(j.get("message"), 200).strip())
                o = D(json.loads(text[text.find("{"):text.rfind("}") + 1]))
                def pct(x):
                    try: return max(0, min(100, int(float(x))))
                    except (TypeError, ValueError): return 0
                li = lambda x, n, k: [S(i, k) for i in (x if isinstance(x, list) else [])[:n]]
                labs = [{"name": S(D(x).get("name"), 40), "confidence": pct(D(x).get("confidence"))} for x in (o.get("labels") if isinstance(o.get("labels"), list) else [])[:6]]
                return self._send(200, {"labels": [x for x in labs if x["name"]], "description": S(o.get("description"), 500), "objects": li(o.get("objects"), 8, 40), "text": S(o.get("text"), 600), "alt": S(o.get("alt"), 160), "model": mod})
            if not m.strip(): return self._send(400, {"reply": "Say something first."})
            if mode == "cover":
                text, p, mod = complete([{"role": "system", "content": COVER}, {"role": "user", "content": m}], "deep", 1500)
                return self._send(200, {"reply": text.strip()[:3000], "provider": p, "model": mod})
            if mode == "iq":
                text, p, mod = complete([{"role": "system", "content": IQ}, {"role": "user", "content": m}], "deep", 1500)
                arr = json.loads(text[text.find("["):text.rfind("]") + 1])
                qs = [{"q": S(D(x).get("q")), "type": S(D(x).get("type"), 20)} for x in (arr if isinstance(arr, list) else [])[:8] if S(D(x).get("q"))]
                if not qs: raise ValueError("no questions")
                return self._send(200, {"questions": qs, "provider": p, "model": mod})
            if mode == "ifb":
                text, p, mod = complete([{"role": "system", "content": IFB}, {"role": "user", "content": m}], "deep", 1500)
                o = D(json.loads(text[text.find("{"):text.rfind("}") + 1]))
                try: sc = max(1, min(10, int(o.get("score"))))
                except (TypeError, ValueError): sc = 5
                li = lambda x, n: [S(i, 200) for i in (x if isinstance(x, list) else [])[:n]]
                return self._send(200, {"feedback": {"score": sc, "strengths": li(o.get("strengths"), 3), "improve": li(o.get("improve"), 3), "better": S(o.get("better"), 900)}, "provider": p, "model": mod})
            if mode == "resume":
                text, p, mod = complete([{"role": "system", "content": RESUME}, {"role": "user", "content": m}], "deep", 3000)
                a, b = text.find("{"), text.rfind("}")
                return self._send(200, {"resume": clean_resume(json.loads(text[a:b + 1])), "provider": p, "model": mod})
            clean = lambda s, k: re.sub(r"[^\w .,&/+'()-]", "", str(s))[:k]
            if mode == "tool":
                d = D(json.loads(m)); k = d.get("tool"); q = S(d.get("q"), 200).strip()
                if k not in TOOLS or k not in tools_on(): return self._send(404, {"reply": "That live data tool is not set up on this site yet."})
                if len(q) < 2: return self._send(400, {"reply": "Type what to look up first."})
                try: return self._send(200, TOOLS[k](q))
                except ValueError as e: return self._send(404, {"reply": str(e)})
                except Exception: return self._send(502, {"reply": "The live data service did not answer. Try again in a moment."})
            if mode == "council":
                d = D(json.loads(m)); cl = clean(d.get("cluster"), 50)
                names = [clean(x, 60) for x in (d.get("assistants") or [])[:30]]
                text, p, mod = complete([{"role": "system", "content": COUNCIL.format(cluster=cl) + "; ".join(names)}, {"role": "user", "content": S(d.get("goal"), 700)}], "fast", 1400)
                arr = json.loads(text[text.find("["):text.rfind("]") + 1])
                items = [{"a": S(D(x).get("assistant"), 60), "i": S(D(x).get("input"), 240)} for x in (arr if isinstance(arr, list) else [])[:8]]
                items = [x for x in items if x["a"] in names and x["i"]]
                return self._send(200, {"items": items, "consulted": len(names), "cluster": cl, "provider": p, "model": mod})
            if mode == "imgprompt":
                text, p, mod = complete([{"role": "system", "content": IMGP}, {"role": "user", "content": S(m, 2500)}], "fast", 500)
                return self._send(200, {"prompt": re.sub(r"\s+", " ", text).strip()[:300], "provider": p, "model": mod})
            if mode == "mission_plan":
                d = D(json.loads(m))
                names = [clean(x, 60) for x in (d.get("names") or [])[:120]]
                tl = [D(x) for x in (d.get("tools") or [])[:14] if isinstance(x, dict)]
                tools = {clean(x.get("id"), 20): clean(x.get("hint"), 80) for x in tl if clean(x.get("id"), 20)}
                lo, hi = (5, 8) if d.get("depth") == "deep" else (3, 5)
                sysm = MPLAN2.format(lo=lo, hi=hi) + "Assistants: " + "; ".join(names) + ". Tools: " + ("; ".join("%s = %s" % kv for kv in tools.items()) or "none")
                text, p, mod = complete([{"role": "system", "content": sysm}, {"role": "user", "content": S(d.get("goal"), 600)}], "fast", 1800)
                arr = json.loads(text[text.find("["):text.rfind("]") + 1])
                steps = []
                for x in (arr if isinstance(arr, list) else [])[:hi]:
                    x = D(x); st = {"a": S(x.get("assistant"), 60), "t": S(x.get("task"), 300)}
                    if st["a"] in names and st["t"] and st["a"] not in [s["a"] for s in steps]:
                        tid = clean(x.get("tool"), 20)
                        if tid in tools and S(x.get("query"), 120).strip(): st["tool"], st["q"] = tid, clean(x.get("query"), 120)
                        steps.append(st)
                if len(steps) < 2: raise ValueError("bad plan")
                return self._send(200, {"steps": steps, "provider": p, "model": mod})
            if mode == "mission_review":
                text, p, mod = complete([{"role": "system", "content": MREVIEW}, {"role": "user", "content": m}], "fast", 1200)
                o = D(json.loads(text[text.find("{"):text.rfind("}") + 1]))
                try: sc = max(1, min(10, int(o.get("score"))))
                except (TypeError, ValueError): sc = 7
                return self._send(200, {"score": sc, "issues": [S(i, 200) for i in (o.get("issues") if isinstance(o.get("issues"), list) else [])[:4]], "provider": p, "model": mod})
            if mode == "mission_revise":
                d = D(json.loads(m))
                text, p, mod = complete([{"role": "system", "content": MREVISE}, {"role": "user", "content": "INSTRUCTION: " + S(d.get("instruction"), 400) + "\n\nTEXT:\n" + S(d.get("text"), 8000)}], "deep", 2500)
                return self._send(200, {"reply": text.strip()[:9000], "provider": p, "model": mod})
            if mode == "svg":
                d = D(json.loads(m)); cur = S(d.get("svg"), 12000)
                text, p, mod = complete([{"role": "system", "content": SVGP}, {"role": "user", "content": S(d.get("prompt"), 800) + ("\n\nEXISTING SVG:\n" + cur if cur else "")}], "deep", 3500)
                svg = clean_svg(text)
                if not svg: return self._send(502, {"reply": "I could not draw that. Try a simpler description."})
                return self._send(200, {"svg": svg, "provider": p, "model": mod})
            if mode == "mission_final":
                text, p, mod = complete([{"role": "system", "content": MFINAL}, {"role": "user", "content": m}], "deep", 1800)
                return self._send(200, {"reply": text.strip()[:6000], "provider": p, "model": mod})
            hist = [{"role": h["role"], "content": str(h.get("content", ""))[:1000]} for h in (j.get("history") or [])[-8:] if isinstance(h, dict) and h.get("role") in ("user", "assistant")]
            sysmsg, tier = SYS, "fast"
            if mode == "plan": sysmsg, tier, hist = PLAN, "deep", []
            elif mode == "route":
                hist = []
                sysmsg = ROUTE + "; ".join(clean(x, 60) for x in (j.get("names") or [])[:120])
            elif isinstance(j.get("assistant"), dict):
                a = j["assistant"]
                sysmsg = (f"You are the {clean(a.get('name'), 60)} assistant on the Jarwis platform (cluster: {clean(a.get('cluster'), 40)}; tools: {clean(a.get('tools'), 300)}). "
                          "Stay in this specialist role, give practical step-by-step help, ask one clarifying question if the request is vague, keep answers under 200 words, "
                          "and never claim to have run tools or taken actions you cannot take. Risky actions need the user's approval.")
                tier = j.get("tier") if j.get("tier") in ("fast", "deep") else ("deep" if len(m) > 400 else "fast")
                hist = [{"role": h["role"], "content": str(h.get("content", ""))[:1000]} for h in (j.get("history") or [])[-8:] if isinstance(h, dict) and h.get("role") in ("user", "assistant")]
            text, p, mod = complete([{"role": "system", "content": sysmsg}] + hist + [{"role": "user", "content": m}], tier)
            self._send(200, {"reply": text, "provider": p, "model": mod})
        except Exception:
            self._send(502, {"reply": "The AI is unavailable right now. Check the API keys in Vercel."})
