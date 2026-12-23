"""Splits the narration into captions of two or three words, and gives every word on the screen the time at which it is spoken.

The voice reads Devanagari and the screen shows the same words in Latin script. Mostly they match one to one, but "11" can stand for
one word and "22.9" for four, so the two are laid next to each other by their sound.
"""
import re

LONGEST = 17  # characters in one caption
MOST = 3  # words in one caption
BREAK = re.compile(r"[.,?!:;।]$")

# Only the consonants, because every writer spells Hindi vowels differently in Latin script.
_DEVANAGARI = str.maketrans({
    **dict.fromkeys("कखक़ख़", "k"), **dict.fromkeys("गघग़", "g"), **dict.fromkeys("चछ", "c"), **dict.fromkeys("जझज़झ़", "j"), **dict.fromkeys("टठतथ", "t"),
    **dict.fromkeys("डढदधड़ढ़", "d"), **dict.fromkeys("णनंँञङ", "n"), **dict.fromkeys("पफफ़", "p"), **dict.fromkeys("बभ", "b"), "म": "m", "य": "y", "र": "r", "ृ": "r",
    "ल": "l", "व": "v", **dict.fromkeys("शषस", "s"), "ह": "h",
})
_LATIN = [("chh", "c"), ("ch", "c"), ("sh", "s"), ("ck", "k"), ("ph", "p"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("gh", "g"), ("kh", "k"), ("jh", "j"),
          ("x", "ks"), ("w", "v"), ("z", "j"), ("f", "p"), ("q", "k")]
_NUMBERS = frozenset("""शून्य एक दो तीन चार पांच छह छः छे सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस
छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस
सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर
इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे
तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे सौ हजार लाख करोड़ अरब दशमलव पॉइंट आधा डेढ़ ढाई साढ़े सवा पौने प्रतिशत फीसदी परसेंट डिग्री""".split())


def _is_number(word: str) -> bool:
    plain = re.sub(r"[.,?!:;।]", "", word)
    return plain.replace("ज़", "ज").replace("ज़", "ज").replace("फ़", "फ").replace("फ़", "फ").replace("ँ", "ं") in _NUMBERS


def _sound(word: str) -> str:
    text = word.lower().translate(_DEVANAGARI)
    for old, new in _LATIN:
        text = text.replace(old, new)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[^bcdgjklmnprstv]", "", text))


def _distance(a: str, b: str) -> float:
    """0 when two words sound the same, 1 when they have nothing in common."""
    if not a or not b:
        return 0.6
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1] / max(len(a), len(b))


def pair(spoken: list[str], shown: list[str]) -> list[tuple[int, int]]:
    """For each shown word, the first and last spoken word it stands for."""
    n, m = len(shown), len(spoken)

    def price(some: list[str], words: list[str]) -> float:
        more = max(len(some), len(words))
        if any(c.isdigit() for w in some for c in w):
            return sum(0.02 if _is_number(w) else 0.9 for w in words)
        return _distance("".join(map(_sound, some)), "".join(map(_sound, words))) * more + 0.1 * (more - 1)

    best = [[float("inf")] * (m + 1) for _ in range(n + 1)]
    came: list[list[tuple[int, int]]] = [[(0, 0)] * (m + 1) for _ in range(n + 1)]
    best[0][0] = 0
    moves = [(1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (2, 1), (3, 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            for di, dj in moves:
                if i >= di and j >= dj and best[i - di][j - dj] < float("inf"):
                    total = best[i - di][j - dj] + price(shown[i - di:i], spoken[j - dj:j])
                    if total < best[i][j]:
                        best[i][j], came[i][j] = total, (di, dj)
    if best[n][m] == float("inf"):  # far too different; spread them evenly
        return [(i * m // n, max(i * m // n, (i + 1) * m // n - 1)) for i in range(n)]
    pairs, i, j = [], n, m
    while i:
        di, dj = came[i][j]
        pairs += [(j - dj, j - 1)] * di
        i, j = i - di, j - dj
    return pairs[::-1]


def differ(line: str, display: str) -> bool:
    """Whether the screen would show something else than the voice says. Spelling may vary a lot, so this only notices other words."""
    spoken, shown = line.split(), display.split()
    if not spoken or not shown:
        return True
    apart = [_distance(_sound(word), "".join(map(_sound, spoken[first:last + 1]))) for word, (first, last) in zip(shown, pair(spoken, shown), strict=True)
             if not any(c.isdigit() for c in word)]
    return bool(apart) and sum(apart) / len(apart) > 0.42


def timed(line: str, display: str, times: list[tuple[float, float]]) -> list[dict]:
    """The shown words with their times."""
    shown = display.split()
    pairs, words = pair(line.split(), shown), []
    for index, (first, last) in enumerate(pairs):
        start, end = times[first][0], times[last][1]
        sharing = [k for k, p in enumerate(pairs) if p == (first, last)]  # several shown words for one spoken word take turns
        part = (end - start) / len(sharing)
        begin = start + part * sharing.index(index)
        words.append({"text": shown[index], "start": round(begin, 3), "end": round(begin + part, 3)})
    return words


def captions(words: list[dict], until: float) -> list[dict]:
    """Group the words of one beat. Each caption stays until the next one, the last one until the beat ends."""
    groups: list[list[dict]] = []
    for word in words:
        group = groups[-1] if groups else []
        long = sum(len(w["text"]) + 1 for w in group) + len(word["text"])
        if not group or BREAK.search(group[-1]["text"]) or len(group) == MOST or long > LONGEST:
            groups.append([word])
        else:
            group.append(word)
    for before, group in zip(groups, groups[1:], strict=False):
        if len(group) == 1 and len(before) == MOST and not BREAK.search(before[-1]["text"]):
            group.insert(0, before.pop())  # nobody likes a lonely last word
    starts = [g[0]["start"] for g in groups[1:]] + [until]
    return [{"start": g[0]["start"], "end": round(max(end, g[0]["start"]), 3), "words": g} for g, end in zip(groups, starts, strict=True)]
