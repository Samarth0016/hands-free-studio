"""Canned answers for DEMO=1, so the whole pipeline can be seen without any key."""
import re

from .schemas import (
    Angle, Character, Lessons, Line, Listing, PartListing, Review, Scouting, Shot, ShotList, Story, StoryPart, Verdict,
)

L = Line


def _story(title: str, topic: str, message: str) -> Story:
    return Story(
        expectation="The father walked out on them", payoff="He was waiting behind an unlocked door", emotion="tender regret",
        share_with="The person you still owe an apology",
        hook_options=["Yeh chitthi bees saal pehle likhi gayi thi", "Maa ne ek chitthi chhupayi thi", "Papa kabhi gaye hi nahi the"],
        hook_type="mid_crisis", series_title=title, topic=topic, core_message=message,
        characters=[
            Character(key="aarav", appearance="24, warm brown skin, messy black hair, mustard hoodie, blue jeans, old brass key"),
            Character(key="meera", appearance="52, warm brown skin, greying bun, teal cotton saree, thin round glasses"),
        ],
        parts=[
            StoryPart(hook="Yeh chitthi bees saal pehle likhi gayi thi", moral_line="Jo baat aaj keh sakte ho, use kal par mat chhodo.", dialogue=[
                L(speaker="AARAV", voice_role="hero", emotion="shocked", line="माँ, ये चिट्ठी बीस साल पहले लिखी गई थी!", display="Maa, yeh chitthi bees saal pehle likhi gayi thi!"),
                L(speaker="MEERA", voice_role="female", emotion="scared", line="इसे वहीं रख दो, आरव। अभी।", display="Ise wahin rakh do, Aarav. Abhi."),
                L(speaker="NARRATOR", voice_role="narrator", emotion="mystery", line="लिफ़ाफ़े पर उसके पिता की लिखावट थी।", display="Lifafe par uske pita ki likhawat thi."),
                L(speaker="AARAV", voice_role="hero", emotion="angry", line="आपने कहा था, वो हमें छोड़कर चले गए।", display="Aapne kaha tha, woh humein chhodkar chale gaye."),
                L(speaker="MEERA", voice_role="female", emotion="twist", line="वो गए नहीं थे। मैंने उन्हें रोका नहीं था।", display="Woh gaye nahi the. Maine unhein roka nahi tha."),
            ]),
            StoryPart(hook="Ek darwaza, bees saal ki khamoshi", moral_line="Maafi der se aaye, tab bhi ghar ka raasta khol deti hai.", dialogue=[
                L(speaker="NARRATOR", voice_role="narrator", emotion="suspense", line="उस रात आरव उसी पते पर पहुँचा।", display="Us raat Aarav usi pate par pahuncha."),
                L(speaker="AARAV", voice_role="hero", emotion="sad", line="माँ, दरवाज़े पर आज भी हमारा नाम लिखा है।", display="Maa, darwaze par aaj bhi hamara naam likha hai."),
                L(speaker="MEERA", voice_role="female", emotion="realization", line="मेरा ग़ुरूर बीस साल से इस दरवाज़े के बाहर खड़ा है।", display="Mera guroor bees saal se is darwaze ke bahar khada hai."),
                L(speaker="AARAV", voice_role="hero", emotion="hopeful", line="तो आज उसे यहीं छोड़ दो। अंदर चलो।", display="Toh aaj use yahin chhod do. Andar chalo."),
                L(speaker="MEERA", voice_role="female", emotion="resolved", line="दरवाज़ा खुला था। बस किसी ने खटखटाया नहीं था।", display="Darwaza khula tha. Bas kisi ne khatkhataya nahi tha."),
            ]),
        ])


STORIES = [
    _story("Bees Saal Ki Chitthi", "A son finds the letter his mother hid for twenty years", "Pride keeps a door shut that was never locked"),
    _story("Aakhri Bus", "A conductor waits every night for one passenger", "Some promises are kept without being seen"),
    _story("Chhat Wali Patang", "Two feuding brothers share one kite string", "Winning an argument can cost you a brother"),
]
MOODS = ["punch_in", "drift", "dolly_in", "tilt_up", "shake_impact", "pull_out", "pan_reveal", "dolly_in"]
CAST = [["aarav"], ["meera"], [], ["aarav", "meera"], ["meera"], ["aarav"], ["aarav", "meera"], []]
MARKS = ("hook", "payoff", "progress", "heart", "hindi", "sharing")
_next = 0


def fake_answer(shape: type, task: str):
    global _next
    if shape is Scouting:
        _next = 0
        return Scouting(angles=[
            Angle(premise=s.topic, human_truth=s.core_message, expectation=s.expectation, payoff=s.payoff, emotion=s.emotion,
                  share_with=s.share_with, setting="A rainy old city lane", vibe="quiet mystery") for s in STORIES])
    if shape is Story:
        if task.startswith("Rewrite"):
            return STORIES[0].model_copy(deep=True)
        _next += 1
        return STORIES[(_next - 1) % len(STORIES)].model_copy(deep=True)
    if shape is Review:
        count = len(re.findall(r"^### Story \d+", task, re.M))
        scores = [8.7] if count == 1 else [7.6, 6.8, 7.1]
        return Review(verdicts=[
            Verdict(story_index=i, **dict.fromkeys(MARKS, scores[i % 3]), safe_to_publish=True, strengths="Clear human truth",
                    fixes=["Part 1, turn 2: let her fear show before she speaks"]) for i in range(count)])
    if shape is ShotList:
        turns = len(set(re.findall(r"^Turn (\d+) \|", task.rsplit("one for each turn:", 1)[-1], re.M)))
        return ShotList(shots=[
            Shot(turn_index=i, ref_chars=CAST[i % 8], camera_mood=MOODS[i % 8], image_prompt="Rainy lane at night, warm lamp light",
                 motion_prompt="Rain falls, cloth moves, slow push in") for i in range(turns)])
    if shape is Listing:
        return Listing(parts=[
            PartListing(title="Maa ne yeh chitthi kyun chhupayi?", description="Ek chitthi, bees saal ka raaz. Aap hote toh kya karte?",
                        hashtags=["#Shorts", "#HindiStory", "#Maa", "#3DAnimation"]),
            PartListing(title="Darwaza aaj bhi khula tha", description="Kabhi kabhi bas ek dastak baaki hoti hai. Aap kisse maafi maangna chahte ho?",
                        hashtags=["#Shorts", "#HindiStory", "#Family", "#HeartTouching"])])
    if shape is Lessons:
        return Lessons(what_works=["Family stories"], what_to_avoid=["Slow openings"], next_experiment="Open on a question")
    raise TypeError(shape)
