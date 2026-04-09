import os
import re
import requests
from flask import Flask, render_template, request
from bs4 import BeautifulSoup

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB

LABELS = {"assignment": "Assignment", "notes": "Study Notes", "summary": "Summary"}
ICONS  = {"assignment": "📝", "notes": "📚", "summary": "💡"}


# ── Text helpers ────────────────────────────────────────────────────────────

def split_sentences(text):
    parts = re.split(r'(?<=[.!?])\s+', text.strip())
    return [p.strip() for p in parts if len(p.strip()) > 25]


def extractive_summary(text, n=12):
    """Frequency-based extractive summarisation — no external ML needed."""
    sentences = split_sentences(text)
    if not sentences:
        return []
    if len(sentences) <= n:
        return sentences

    STOP = {
        'the','and','for','are','but','not','you','all','can','was','has',
        'had','with','from','this','that','they','been','have','its','also',
        'more','into','than','which','when','who','what','how','where','their',
        'there','will','would','could','should','may','might','shall','both',
        'each','such','then','just','like','over','some','very','even',
    }
    words = re.findall(r'\b[a-z]{3,}\b', text.lower())
    freq = {}
    for w in words:
        if w not in STOP:
            freq[w] = freq.get(w, 0) + 1

    scored = []
    for i, sent in enumerate(sentences):
        score = sum(freq.get(w, 0) for w in re.findall(r'\b[a-z]{3,}\b', sent.lower()))
        if i < 4:           # first sentences are usually most important
            score *= 1.4
        scored.append((score, i, sent))

    top = sorted(scored, reverse=True)[:n]
    top.sort(key=lambda x: x[1])            # restore reading order
    return [s for _, _, s in top]


def target_sentences(word_limit):
    return max(4, int(word_limit) // 18)


# ── Source fetchers ─────────────────────────────────────────────────────────

WIKI_HEADERS = {
    "User-Agent": "StudyAssistant/1.0 (educational tool; python-requests) github.com/study-assistant"
}

def fetch_wikipedia(topic):
    """Use Wikipedia's public JSON API — completely free, no key needed."""
    api = "https://en.wikipedia.org/w/api.php"
    try:
        # Step 1: find the best-matching page title
        r = requests.get(api, headers=WIKI_HEADERS, params={
            "action": "query", "list": "search",
            "srsearch": topic, "format": "json", "srlimit": 3,
        }, timeout=8)
        results = r.json().get("query", {}).get("search", [])
        if not results:
            return None
        title = results[0]["title"]

        # Step 2: get full plain-text extract
        r2 = requests.get(api, headers=WIKI_HEADERS, params={
            "action": "query", "titles": title,
            "prop": "extracts", "explaintext": True,
            "format": "json",
        }, timeout=12)
        pages = r2.json().get("query", {}).get("pages", {})
        page  = list(pages.values())[0]
        if "missing" in page:
            return None
        content = page.get("extract", "")
        if len(content) < 200:
            return None
        return {"title": title, "content": content}
    except Exception:
        return None


def parse_wiki_sections(content):
    """Split Wikipedia plain-text into {section: text} dict."""
    SKIP = {"see also", "references", "external links", "notes",
            "bibliography", "further reading", "footnotes", "citations"}
    sections = {}
    current  = "Overview"
    buf      = []

    for line in content.split('\n'):
        line = line.strip()
        if not line:
            continue
        if re.match(r'^={2,3}[^=]', line):          # == Section == or === Sub ===
            text = ' '.join(buf).strip()
            if text and current.lower() not in SKIP:
                sections[current] = text
            current = line.strip('= ').strip()
            buf = []
        else:
            buf.append(line)

    text = ' '.join(buf).strip()
    if text and current.lower() not in SKIP:
        sections[current] = text
    return sections


def scrape_url(url):
    """Scrape readable text from any URL."""
    headers = {"User-Agent": "Mozilla/5.0 (compatible; StudyAssistant/1.0)"}
    try:
        resp = requests.get(url, headers=headers, timeout=12)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        els  = soup.find_all(["p", "h1", "h2", "h3", "h4", "li"])
        text = " ".join(el.get_text(strip=True) for el in els)
        return " ".join(text.split())[:9000]
    except Exception:
        return ""


def search_web(query, n=4):
    """DuckDuckGo search → scrape top results. Free, no API key."""
    try:
        from duckduckgo_search import DDGS
        parts = []
        with DDGS() as ddgs:
            hits = list(ddgs.text(query, max_results=n))
        for h in hits:
            t = scrape_url(h.get("href", ""))
            if t:
                parts.append(t)
        return " ".join(parts)[:10000]
    except Exception:
        return ""


def read_uploaded_file(file):
    name = file.filename.lower()
    if name.endswith(".pdf"):
        import pdfplumber
        with pdfplumber.open(file) as pdf:
            return "\n".join(p.extract_text() or "" for p in pdf.pages)[:9000]
    if name.endswith(".docx"):
        from docx import Document
        return "\n".join(p.text for p in Document(file).paragraphs)[:9000]
    if name.endswith(".txt"):
        return file.read().decode("utf-8")[:9000]
    raise ValueError("Unsupported file type. Please upload PDF, DOCX, or TXT.")


# ── Output formatters ───────────────────────────────────────────────────────

def fmt_summary(topic, text, word_limit):
    n   = target_sentences(word_limit)
    sel = extractive_summary(text, n)
    mid = max(1, len(sel) // 2)

    lines = [
        f"SUMMARY: {topic.title()}",
        "═" * 52, "",
        " ".join(sel[:mid]), "",
        " ".join(sel[mid:]), "",
        "KEY TAKEAWAYS",
        "─" * 30,
    ]
    for s in sel[:4]:
        lines.append(f"• {s}")
    return "\n".join(lines)


def fmt_notes(topic, wiki_data, text, word_limit):
    lines = [f"STUDY NOTES: {topic.title()}", "═" * 52, ""]

    if wiki_data:
        sections = parse_wiki_sections(wiki_data["content"])
        count = 0
        for sec_name, sec_text in sections.items():
            if len(sec_text.strip()) < 60:
                continue
            lines += [f"■ {sec_name.upper()}", "─" * 30]
            sents = split_sentences(sec_text)[:4]
            for s in sents:
                lines.append(f"  • {s}")
            lines.append("")
            count += 1
            if count >= 8:          # limit depth
                break
    else:
        n    = target_sentences(word_limit)
        sels = extractive_summary(text, n)
        lines += ["KEY POINTS", "─" * 30]
        for s in sels:
            lines.append(f"  • {s}")
        lines.append("")

    lines += ["─" * 52, f"Topic: {topic.title()}"]
    return "\n".join(lines)


def fmt_assignment(topic, word_limit):
    lines = [
        f"ASSIGNMENT: {topic.title()}",
        "═" * 52, "",
        "LEARNING OBJECTIVES",
        "─" * 30,
        "By the end of this assignment you will be able to:",
        f"1. Define and explain the core concepts of {topic}",
        "2. Identify and describe the key characteristics and components",
        f"3. Analyse real-world applications of {topic}",
        "4. Evaluate different perspectives and draw informed conclusions",
        "",
        "ASSIGNMENT QUESTIONS",
        "─" * 30, "",
        f'Q1. Define "{topic}" in your own words. Why is it important, '
        f'and what field(s) does it belong to? (≈150 words)', "",
        f'Q2. What are the main components, stages, or characteristics of '
        f'{topic}? Describe each clearly. (≈200 words)', "",
        f'Q3. How has {topic} developed or changed over time? '
        f'Mention any key milestones or turning points. (≈150 words)', "",
        f'Q4. Describe a real-world application or case study involving '
        f'{topic}. What lessons can be learnt? (≈200 words)', "",
        f'Q5. What are the main challenges or limitations of {topic}? '
        f'How might they be overcome? (≈150 words)', "",
        f'Q6. In your opinion, what is the most important or fascinating '
        f'aspect of {topic}? Justify your view with evidence. (≈150 words)', "",
        "SUBMISSION GUIDELINES",
        "─" * 30,
        "• Typed document — PDF or Word, 12 pt font, double-spaced",
        "• Include a title page (name, student ID, date, topic)",
        "• Bibliography with at least 3 credible sources (APA format)",
        "• Deadline: as announced by your instructor",
    ]
    return "\n".join(lines)


# ── Route ───────────────────────────────────────────────────────────────────

@app.route("/", methods=["GET", "POST"])
def index():
    output       = None
    error        = None
    topic        = ""
    mode         = "notes"
    word_limit   = "300"
    source_type  = "topic"
    url_val      = ""
    source_label = ""

    if request.method == "POST":
        topic       = request.form.get("topic", "").strip()
        mode        = request.form.get("mode", "notes")
        word_limit  = request.form.get("word_limit", "300")
        source_type = request.form.get("source_type", "topic")
        url_val     = request.form.get("url", "").strip()

        text      = ""
        wiki_data = None

        try:
            # ── Gather source text ──────────────────────────────
            if source_type == "file":
                f = request.files.get("document")
                if f and f.filename:
                    text = read_uploaded_file(f)
                    source_label = f"Uploaded: {f.filename}"
                else:
                    error = "Please select a file to upload."

            elif source_type == "url":
                if not url_val:
                    error = "Please enter a URL."
                else:
                    text = scrape_url(url_val)
                    source_label = f"Scraped: {url_val}"
                    if not text:
                        error = "Could not extract text from that URL. Try another page."

            else:   # topic-based: Wikipedia → DuckDuckGo fallback
                if not topic:
                    error = "Please enter a topic."
                else:
                    wiki_data = fetch_wikipedia(topic)
                    if wiki_data:
                        text = wiki_data["content"]
                        source_label = f"Wikipedia: {wiki_data['title']}"
                    else:
                        text = search_web(f"{topic} explained overview")
                        source_label = "Web search (DuckDuckGo)"
                    if not text:
                        error = ("No information found. "
                                 "Try a different topic or use the URL / file option.")

            # ── Generate output ─────────────────────────────────
            if not error:
                if not topic:
                    error = "Please enter a topic name (used for headings and questions)."
                elif not text:
                    error = "No source text available — please check your input."
                else:
                    if mode == "summary":
                        output = fmt_summary(topic, text, word_limit)
                    elif mode == "notes":
                        output = fmt_notes(topic, wiki_data, text, word_limit)
                    else:
                        output = fmt_assignment(topic, word_limit)

        except Exception as exc:
            error = f"Something went wrong: {exc}"

    return render_template(
        "index.html",
        output=output, error=error,
        topic=topic, mode=mode,
        labels=LABELS, icons=ICONS,
        word_limit=word_limit,
        source_type=source_type,
        url_val=url_val,
        source_label=source_label,
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV") != "production"
    app.run(host="0.0.0.0", port=port, debug=debug)
