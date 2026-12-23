"""Looks a question up in Wikipedia, so that the writer works from facts and the critic can check them."""
import logging
import re

import httpx

log = logging.getLogger(__name__)
URL = "https://en.wikipedia.org/w/api.php"
ARTICLES, LONGEST = 2, 5000  # how many articles for one question, and how many characters of each


def look_up(words: str, question: str, client: httpx.Client | None = None) -> list[dict]:
    """The parts of the best articles that speak about the question. Without an answer the list is empty, and the run goes on."""
    try:
        with client or httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": "shorts-swarm/1.0"}) as http:
            def ask(**query: str | int) -> dict:
                answer = http.get(URL, params={"action": "query", "format": "json", "formatversion": 2, **query})
                answer.raise_for_status()
                return answer.json().get("query", {})

            titles = [hit["title"] for hit in ask(list="search", srsearch=words, srlimit=ARTICLES, srprop="").get("search", [])]
            found = []
            for title in titles:
                page = next(iter(ask(prop="extracts", explaintext=1, redirects=1, titles=title).get("pages", [])), {})
                if text := _best_part(page.get("extract", ""), f"{words} {question}"):
                    found.append({"title": page["title"], "url": f"https://en.wikipedia.org/wiki/{page['title'].replace(' ', '_')}", "text": text})
            return found
    except (httpx.HTTPError, ValueError, KeyError) as error:
        log.warning("Wikipedia gave no answer for %r: %s", words, error)
        return []


def _best_part(article: str, about: str) -> str:
    """The introduction, and then the paragraphs that share the most words with the question, in their own order."""
    article = re.split(r"\n== (?:See also|References|Notes|Further reading|External links) ==", article)[0]
    paragraphs = [p.strip() for p in article.split("\n") if len(p.strip()) > 60]
    if not paragraphs:
        return ""
    wanted = {w for w in re.findall(r"[a-z]{4,}", about.lower())}
    order = sorted(range(1, len(paragraphs)), key=lambda i: -len(wanted & set(re.findall(r"[a-z]{4,}", paragraphs[i].lower()))))
    kept, size = [0], len(paragraphs[0])
    for i in order:
        if size + len(paragraphs[i]) <= LONGEST:
            kept.append(i)
            size += len(paragraphs[i])
    return "\n".join(paragraphs[i][:LONGEST] for i in sorted(kept))
