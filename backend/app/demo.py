"""Canned answers for DEMO=1, so the whole pipeline can be seen without any key. It makes the railway reel."""
import re

from . import example
from .schemas import Built, Idea, Lessons, Listing, Review, Scene, Scenes, Scouting, Script, Theme, Verdict

SCRIPTS = [example.SCRIPT] + [example.SCRIPT.model_copy(update={"title": title, "question": question, "answer": answer}) for title, question, answer in (
    ("Cooker Ki Seeti", "Cooker seeti kyun maarta hai?", "Steam lifts the weight on the lid, escapes and lets it fall again"),
    ("Hawai Jahaz Ki Khidki", "Hawai jahaz ki khidki gol kyun hoti hai?", "Air pressure pulls hardest at sharp corners, and round windows have none"))]
MARKS = ("hook", "clarity", "surprise", "pictures", "hindi", "sharing")


def fake_answer(shape: type, task: str | list[dict]):
    if shape is Scouting:
        return Scouting(ideas=[
            Idea(question=s.question, wrong_guess=s.wrong_guess, answer=s.answer, surprise=s.surprise, picture=s.beats[0].picture,
                 search="railway track ballast", share_with=s.share_with) for s in SCRIPTS])
    if shape is Theme:
        return Theme(name=f"Raaz Number {task.count(' reels, ') + 1}", theme="Anything, because this is only the demo")
    if shape is Script:
        asked = re.search(r"^Question: (.+)$", task, re.M)
        return next((s for s in SCRIPTS if asked and s.question == asked[1]), example.SCRIPT).model_copy(deep=True)
    if shape is Review:
        count = len(re.findall(r"^### Draft \d+", task, re.M))
        scores = [8.7] if count == 1 else [7.6, 6.8, 7.1]
        return Review(verdicts=[
            Verdict(draft=i, mistakes=[], **dict.fromkeys(MARKS, scores[i % 3]), safe_to_publish=True, strengths="A wrong guess that everybody shares",
                    fixes=["Beat 3: compare the weight with something people know"]) for i in range(count)])
    if shape is Scenes:
        if "# What you have built" in str(task):  # the second time, and these scenes are good enough
            return Scenes(built=[], scenes=[])
        return Scenes(built=[Built(name=n, code=c) for n, c in example.BUILT.items()], scenes=[Scene(beat=i, idea="", code=c) for i, c in enumerate(example.SCENES, 1)])
    if shape is Listing:
        return Listing(title="Rail ki patri ke neeche nukeele patthar kyun hote hain?", hashtags=["#Shorts", "#HindiFacts", "#IndianRailways", "#Science"],
                       description="Hazaaron ton ki train, aur neeche sirf khule patthar.\n\nUs dost ko bhejo jise har safar mein khidki wali seat chahiye.")
    if shape is Lessons:
        return Lessons(what_works=["Questions about things people see every day"], what_to_avoid=["Slow openings"], next_experiment="Open on a bold claim")
    raise TypeError(shape)
