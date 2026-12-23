"""Builds app/stage/models.tsv.xz: the models of the free library Objaverse that the director may use, with what is needed to find them.

    pip install httpx
    python tools/build_models.py /tmp/objaverse      # downloads about 0.8 GB into that folder, takes 10 to 20 minutes

It only has to run again to change the choice. What it reads, all of it under the Open Data Commons Attribution License 1.0:
Objaverse 1.0 (Allen Institute for AI), the captions of Cap3D (University of Michigan) and the marks of Objaverse++ (C. Lin and others).
Each model has a licence of its own. Only models under CC BY 4.0 and CC0 are taken, because the reels can earn money and change the models.
"""
import collections
import csv
import gzip
import json
import lzma
import math
import re
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import httpx

DATASETS = "https://huggingface.co/datasets"
FILES = {
    "captions.csv": f"{DATASETS}/tiange/Cap3D/resolve/main/Cap3D_automated_Objaverse_full.csv",
    "quality.json": f"{DATASETS}/cindyxl/ObjaversePlusPlus/resolve/main/annotated_800k.json",
    "paths.json.gz": f"{DATASETS}/allenai/objaverse/resolve/main/object-paths.json.gz",
    "lvis.json.gz": f"{DATASETS}/allenai/objaverse/resolve/main/lvis-annotations.json.gz",
    **{f"meta/000-{n:03}.json.gz": f"{DATASETS}/allenai/objaverse/resolve/main/metadata/000-{n:03}.json.gz" for n in range(160)},
}
TARGET = Path(__file__).parent.parent / "app" / "stage" / "models.tsv.xz"
SIZES, FACES = (3_000, 14_000_000), (60, 140_000)
ENOUGH = 30  # models for one word, fewer when they are not so good


def words(text: str) -> re.Pattern:
    return re.compile(rf"(?<![a-z])(?:{'|'.join(text.split(chr(10)))})(?![a-z])", re.I)


# Copies of characters and things from films and games, whoever says that they are free.
OTHERS = words(r"""pokemon|pokémon|pikachu|kanto|johto|hoenn|sinnoh|unova|kalos|\w+-type|pokeball|nintendo|super ?mario|mario|luigi|bowser|yoshi|kirby|zelda|hyrule
majora|metroid|samus|splatoon|animal ?crossing|sonic(?:_?the_?hedgehog|generations)?|sega|star ?-?wars|jedi|sith|lightsaber|mandalorian|darth|vader
stormtrooper|droideka|x-?wing|tie[ -]fighter|millennium falcon|star ?-?trek|starfleet|klingon|enterprise ncc|marvel|avengers?|iron ?-?man|spider-?man
thanos|hulk|deadpool|wolverine|x-?men|captain america|mjolnir|batman|batmobile|superman|joker|dc ?comics|justice league|wonder woman|flash dc|disney
pixar|mickey|frozen elsa|toy ?story|buzz ?lightyear|lightning mcqueen|minions?|shrek|dreamworks|simpsons?|homer simpson|futurama|family ?guy
sponge ?bob\w*|patrick star|veggie ?tales|adventure ?time|rick ?(?:and|&) ?morty|ben ?10|scooby\w*|looney|tom and jerry|garfield|snoopy|peppa
paw patrol|my little pony|mlp|pony|hello ?kitty|sanrio|teletubbies|gummi?bar|garten of banban|poppy playtime|huggy|anime|manga|naruto|sasuke
one ?piece|luffy|dragon ?-?ball\w*|goku|vegeta|saiyan|saint ?seiya|sailor moon|evangelion|gundam|zaku|kamen ?rider|ultraman|godzilla|kaiju|jojo
bleach ichigo|demon ?slayer|kimetsu|tanjiro|attack ?on ?titan|shingeki|my hero|hatsune|miku|vocaloid|hololive|vtuber|genshin\w*|honkai|touhou|mmd
chibi|waifu|digimon|yu-?gi-?oh|hentai|ecchi|minecraft\w*|mineways|roblox|fortnite\w*|among ?us\w*|sus|fnaf\w*|fnati|five_?nights\w*|freddys?|fazbear
springtrap|foxy|bonnie|chica|fnf\w*|friday ?night ?funkin\w*|dave ?and ?bambi\w*|bambi\w*|bendy|cuphead|undertale|deltarune|sans|hello ?neighbor
secret ?neighbor|siren ?-?head\w*|slender ?man|trevor.henderson|scp\w*|granny|piggy|half-?life\w*|portal ?2?|aperture|tf2|team ?fortress\w*|csgo\w*
cs ?go|counter-?strike\w*|valorant|overwatch|league ?of ?legends|lol|dota|warcraft|worldofwarcraft|wow|starcraft|diablo|hearthstone|blizzard
warhammer\w*|40k|space marine|warframe|destiny|halo|master ?chief|doom|quake|fallout|vault ?-?tec|skyrim|elder ?scrolls|oblivion|morrowind|witcher
geralt|dark ?souls|bloodborne|elden|sekiro|resident evil|silent hill|metal gear|megaman|mega ?man|kingdom ?hearts|final ?fantasy|crash bandicoot|spyro
kratos|god ?of ?war|assassins? ?creed|gta\w*|grand theft|pubg|free ?fire\w*|garena|brawl ?stars|clash ?(?:of|royale)\w*|apex ?legends|call ?of ?duty
battlefield|rainbow ?six|stalker|metro 2033|bioshock|borderlands|mass effect|dead ?space|no man'?s ?sky|terraria|stardew|subnautica|cyberpunk ?2077
arknights|smash ?bros|tekken|street fighter|mortal kombat|soul ?calibur|payday|rust game|unturned|garry'?s? ?mod|gmod|sfm|source filmmaker|beamng
cities ?-?skylines|flightgear|fanart\w*|fan ?-?art\w*|vrchat|furry|anthro|fursona|harry ?potter|hogwarts|dumbledore|lord ?of ?the ?rings|lotr|hobbit
gandalf|sauron|game ?of ?thrones|transformers?|optimus|bumblebee autobot|autobot|decepticon|terminator|t-?800|alien xenomorph|xenomorph|predator
jurassic\w*|ghostbusters?|doctor who|dr who|tardis|dalek|back to the future|delorean|stranger things|squid ?game|money heist|breaking bad
the last of us|walking dead|matrix|avatar movie|na'?vi|pennywise|chucky|annabelle|jason voorhees|freddy krueger|hazbin|steven universe|gravity falls
ninjago|bionicle|lego\w*|bricklink\w*|playmobil|barbie|hot ?wheels|nerf|beyblade|funko|squishmallow
thomas (?:the )?tank|tank ?engine|spirit ?tracks|wind ?waker|ocarina|runescape|space ?engineers|kerbal|ksp|war ?thunder|world ?of ?tanks|planet ?coaster
dead ?by ?daylight|hollow ?knight|sea ?of ?thieves|sim ?city|rocket ?league|just ?cause|far ?cry|uncharted|tomb ?raider|lara ?croft|hitman|splinter ?cell
thomas (?:&|and) friends|jack sparrow|pirates of the caribbean|golbat|widowmaker|venom|gotham|gcpd|homestar|fight ?club|killer tomato\w*|mortal combat|the doctor
dr\.? ?plague|dr\.?pla?uge|plague doctor|doctor plague|dracula|frankenstein\w*|stargate|battlestar|cylon\w*|robocop|rambo|ghost ?face|ice scream|wall-?e|nemo|olaf|elsa
moana|maleficent|lilo|mulan|simba|popeye|tweety|smurfs?|asterix|obelix|moomin|tintin|muppets?|kermit|elmo|betty boop|gremlins?|gollum|sméagol|yoda|grogu|at-?at
at-?st|death star|r2-?d2|bb-?8|they live|bob'?s burgers?|rocky balboa|e\.t\.|gizmo|chewbacca|ewok|wookiee""")
BRANDS = words(r"""bmw|audi|mercedes|benz|porsche|ferrari|lamborghini|bugatti|mclaren|koenigsegg|pagani|toyota|honda|nissan|mazda|subaru|mitsubishi|suzuki|hyundai|kia
ford|mustang|chevrolet|chevy|corvette|camaro|dodge|chrysler|jeep|cadillac|buick|pontiac|tesla|volkswagen|vw|volvo|renault|peugeot|citroen|fiat
alfa romeo|maserati|bentley|rolls.royce|aston martin|jaguar car|land ?rover|range ?rover|lexus|infiniti|acura|skoda|lada|uaz|scania|harley|ducati
yamaha|kawasaki|vespa|coca|coke|cola|pepsi|sprite|fanta|red ?bull|monster ?energy|heineken|budweiser|corona ?(?:beer|extra)|jack daniels?|nutella|oreo
kitkat|doritos|pringles|lays|mcdonalds?|kfc|burger king|starbucks|dominos|nike|adidas|puma|reebok|jordan|gucci|prada|chanel|louis vuitton|supreme
versace|rolex|casio|omega|apple (?:logo|watch|mac\w*|store|inc|pencil|tv)|iphone\w*|ipad|macbook|airpods?|samsung|galaxy s\d+|xiaomi|huawei|oneplus
nokia|google (?:logo|pixel|home|nest)|pixel \d|microsoft|xbox|playstation\w*|ps[1-5x]|dualshock|gameboy|game ?boy|nes|snes|nintendo switch|joy-?con
oculus|meta quest|sony|canon|nikon|gopro|dji|ikea\w*|herman miller|eames|dyson|bosch|makita|dewalt|zippo|marlboro|visa|mastercard|facebook|instagram
youtube|tiktok|twitter|whatsapp|discord|twitch|netflix|spotify|logo|nvidia|geforce|intel|amd|razer|logitech|spacex|starlink|blue ?origin|vfu|kamado
juul|vape\w*
petronas|pemex|esso|exxon\w*|texaco|chevron|shell (?:gas|petrol|logo)|total gas|colgate|gillette|lipton|nescafe|nestle|kellogg\w*|heinz\w*|maggi|amul|mahindra|maruti
bajaj|7-?up|mountain ?dew|mtn ?dew|dr\.? pepper|gatorade|philips|panasonic|toshiba|siemens|hitachi|dell(?!['’])|lenovo|asus|acer (?:\w+ )?(?:laptop|monitor|pc)|laptop acer
fujifilm|polaroid|leica|kodak|garmin|fitbit|bose|jbl|sennheiser|marshall[_ ]amp\w*|marshall stack|gibson|stratocaster|telecaster|les paul|john deere|komatsu|jcb|liebherr
massey ferguson|peterbilt|kenworth|iveco|fedex|dhl|usps|alexa|amazon|walmart|costco|dunkin\w*|hershey\w*|ree[sc]es?|skittles|haribo|toblerone|ferrero|kinder|lindt|milka
nesquik|cheerios|campbell\w*|tabasco|sriracha|smirnoff|johnnie walker|jameson|carlsberg|durex|nivea|old spices?|maybelline|crocs|converse|chuck taylor|timberland|lacoste
hilfiger|balenciaga|ray-?bans?|oakley|hublot|cartier|cadbury|kors|nbc|snickers|twix|milky way bar|mc ?cafe|mcdonald'?s?|big mac|stanley (?:cup|hammer|fatmax)|pfizer""")
# Weapons, nudity, gore, drugs, politics, living people and religion.
UNFIT = words(r"""guns?|pistols?|rifles?|revolvers?|shotguns?|smg|submachine\w*|machine ?guns?|sniper\w*|carbine|handgun|firearms?|glock|ak-?\d+\w*|m4a?\d*\w*|ar-?15
m16|mp[57]|uzi|colt|desert eagle|beretta|p90|awp|ammo|ammunition|silencer|bullets? ?belt|grenades?|c4 explosive|suicide|naked|nudes?|nudity|nsfw|sexy
sex|erotic|lingerie|bikini|boobs?|breasts?|penis|dildo|vagina|butt|ass|thong|stripper|pole ?dance\w*|bdsm|fetish|pregnant|gore|gory|bloody
dismember\w*|corpse|severed|decapitat\w*|torture|hanging man|swastika|nazi|hitler|third reich|wehrmacht|waffen|ss officer|kkk|isis|terrorist|taliban
osama|weed|cannabis|marijuana|bong|cocaine|heroin|syringe drug|meme\w*|troll ?face|shit|poop|fart|fuck\w*|dick|trump|biden|obama|putin|zelensky|stalin
lenin|mao|kim jong\w*|modi|gandhi|nehru|ambedkar|elon|musk|zuckerberg|bezos|steve jobs|bill gates|messi|ronaldo|neymar|kohli|dhoni|tendulkar|lebron
kobe|michael jackson|elvis|eminem|drake|kanye|kardashian|rihanna|beyonce|billie eilish|bts|blackpink|pewdiepie|mrbeast|einstein|celebrity|jesus|christ
crucifix\w*|mary virgin|virgin mary|madonna|allah|muhammad|kaaba|buddha|shiva|ganesh\w*|krishna|vishnu|hanuman|durga|kali|lakshmi|saraswati
ram ?mandir|pope|priest|nun|rabbi|satan\w*|devil|demon\w*|pentagram|god|goddess|deity|flag|palestine|israel|confederate|protest|election|vote
zombies?|undead|fk yourself|reproductive|uterus|genital\w*|genetalia|sperm(?! whale)|condoms?|p250|amputat\w*""")
# A look at its picture shows what its words don't say: a real politician.
SKIP = {"a14cd297acee4b90ba00a7bc855db5b5"}
# The description says that the model isn't the uploader's to give away.
NOT_FREE = re.compile("|".join(r"""non[- ]?commercial|not for commercial|no commercial|personal use|not (?:to be )?(?:re)?(?:sell|sold|use[d]?)
do not (?:re)?(?:use|upload|sell|distribut)|don'?t (?:re)?(?:use|upload|sell|steal)|all rights reserved|rights? (?:reserved|belongs?)|copyright|©|™|®
trademark|credits? (?:to|goes|go to|for)|original (?:model|author|creator|artist|work)|not (?:mine|my (?:model|work|own))
(?:do|did)(?: not|n'?t) (?:own|make|create)|belongs? to|property of|\brip(?:ped|s)?\b|ripper|extracted from|\bported\b|\bport from|made by (?!me\b)
modell?ed by .{3,40} for|from the game|taken from|based on (?:a |the )?(?:design|concept|art|work|drawing|character|model)|concept (?:art )?by
(?:for )?purchase|buy (?:this|the|it)|paid version|full version|for sale|turbosquid|cgtrader|cubebrush|artstation\.com/.{0,40}marketplace
unity asset store|sketchup|3d ?warehouse|thingiverse|grabcad|mixamo|daz ?3d|makehuman|reallusion|character creator|adobe fuse|quixel|megascans|poser""".split("\n")), re.I)
ROUGH = re.compile(r"voxel|pixel ?art|blockbench|magicavoxel|tilt ?-?brush|gravity ?sketch|\bdraft|\bwip\b|\btest\b|homework|assignment|unfinished|practice|sketch\b|"
                   r"block ?out|low quality|\bbad\b|first model|beginner|speed ?model|sculptgl|\bprint", re.I)
FILLER = set(
    "the and with for low poly lowpoly model free game ready asset old new small large big high prop props pack set version final textured texture detailed style stylized "
    "simple material materials various made day part design download downloadable object objects animated rigged from white black red blue green brown gray grey yellow "
    "wooden metal metallic dark light featuring its has two three four one several multiple including left right".split())


def download(folder: Path) -> None:
    (folder / "meta").mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=300, follow_redirects=True, headers={"User-Agent": "shorts-swarm/1.0"}) as http:
        def one(item: tuple[str, str]) -> None:
            path = folder / item[0]
            if path.exists():
                return
            with http.stream("GET", item[1]) as answer, open(path.with_suffix(".part"), "wb") as file:
                answer.raise_for_status()
                for block in answer.iter_bytes():
                    file.write(block)
            path.with_suffix(".part").rename(path)

        with ThreadPoolExecutor(8) as pool:
            list(pool.map(one, FILES.items()))


def read(path: Path) -> list[dict]:
    """The models of one metadata file that are free to use and of a sensible size."""
    found = []
    for uid, m in json.load(gzip.open(path)).items():
        file = (m.get("archives") or {}).get("glb") or {}
        model = {
            "uid": uid, "name": m.get("name") or "", "tags": " ".join(t["name"] for t in m.get("tags") or []), "about": (m.get("description") or "")[:600],
            "licence": m.get("license") or "", "views": m.get("viewCount") or 0, "likes": m.get("likeCount") or 0, "staff": bool(m.get("staffpickedAt")),
            "clips": m.get("animationCount") or 0, "faces": file.get("faceCount") or m.get("faceCount") or 0, "bytes": file.get("size") or 0,
            "textures": file.get("textureCount") or 0, "author": (m.get("user") or {}).get("displayName") or (m.get("user") or {}).get("username") or ""}
        if model["licence"] in ("by", "cc0") and not m.get("isAgeRestricted") and SIZES[0] < model["bytes"] < SIZES[1] and FACES[0] < model["faces"] < FACES[1]:
            found.append(model)
    return found


def collect(folder: Path) -> list[dict]:
    """Every model that may be used, with what the other two data sets know about it."""
    csv.field_size_limit(10**8)
    with open(folder / "captions.csv", newline="") as file:
        captions = {row[0]: row[1] for row in csv.reader(file) if len(row) > 1}
    marks = {m["UID"]: m for m in json.loads((folder / "quality.json").read_text())}
    paths = json.load(gzip.open(folder / "paths.json.gz"))
    kinds = collections.defaultdict(list)
    for kind, uids in json.load(gzip.open(folder / "lvis.json.gz")).items():
        for uid in uids:
            kinds[uid].append(re.sub(r"_?\(.*?\)", "", kind).replace("_", " "))
    with ProcessPoolExecutor() as pool:
        models = [m for found in pool.map(read, sorted((folder / "meta").glob("*.json.gz"))) for m in found]
    left = []
    for m in models:
        mark = marks.get(m["uid"])
        if not mark or m["uid"] not in captions or m["uid"] not in paths or int(mark["score"]) < 2:
            continue
        m |= {"caption": captions[m["uid"]], "folder": int(paths[m["uid"]].split("/")[1].split("-")[1]), "kinds": kinds.get(m["uid"], []), "score": int(mark["score"]),
              "style": mark["style"], **{k: str(mark[f"is_{k}"]).lower() == "true" for k in ("multi_object", "scene", "figure", "single_color")}}
        said = f"{m['name']} {m['caption']} {m['tags']}".replace("_", " ")
        person = m["figure"] and m["style"] in ("anime", "scanned")  # drawn characters, and real people
        if not (person or m["uid"] in SKIP or NOT_FREE.search(m["about"]) or any(rule.search(said) for rule in (OTHERS, BRANDS, UNFIT))):
            left.append(m)
    return left


def quality(m: dict) -> float:
    """About -1 to 6. How well it is made, and how well it stands on its own."""
    good = 1.2 * (m["score"] - 2) + 0.9 * math.log10(1 + m["likes"]) + 0.15 * math.log10(1 + m["views"]) + 0.8 * bool(m["kinds"])
    good += 0.5 * m["staff"] + 0.35 * (m["textures"] > 0) + 0.15 * (m["clips"] > 0)
    good -= 0.6 * m["single_color"] + 0.4 * m["scene"] + 0.3 * m["multi_object"] + 0.9 * (m["style"] == "arcade") + 0.4 * (m["style"] in ("anime", "other"))
    good -= 0.35 * (m["bytes"] > 9e6) + 0.4 * (m["faces"] < 250 and not m["textures"]) + 1.0 * bool(ROUGH.search(f"{m['name']} {m['tags']}"))
    return good - 0.5 * (not re.search(r"[a-z]{3}", m["name"].lower()))


def plain(text: str) -> list[str]:
    return re.findall(r"[a-z]{3,}", text.lower().replace("_", " "))


def stem(word: str) -> str:
    for ending, instead in (("ies", "y"), ("sses", "ss"), ("shes", "sh"), ("ches", "ch"), ("xes", "x"), ("s", "")):
        if word.endswith(ending) and len(word) - len(ending) > 2 and not word.endswith("ss"):
            return word[:-len(ending)] + instead
    return word


def choose(models: list[dict]) -> list[dict]:
    """The best few for every word, so that there is something for almost everything and not a thousand swords."""
    for m in models:
        first = re.split(r",| with | featuring | on | in ", m["caption"])[0]
        m["quality"], m["terms"] = quality(m), {stem(w) for w in plain(f"{m['name']} {first} {' '.join(m['kinds'])}")} - FILLER
    common = collections.Counter(w for m in models for w in m["terms"])
    have, by_author, kept = collections.Counter(), collections.Counter(), []
    for m in sorted(models, key=lambda m: -m["quality"]):
        terms = {w for w in m["terms"] if common[w] >= 4}  # a word that nobody else uses is mostly a name
        if not terms:
            continue
        rarest = min(terms, key=lambda w: (have[w], w))
        limit = next((n for least, n in ((1.8, ENOUGH), (1.2, ENOUGH // 2), (0.4, 8), (-0.2, 3)) if m["quality"] >= least), 0)
        if have[rarest] >= limit or by_author[m["author"], rarest] >= 4:
            continue
        have.update(terms)
        by_author[m["author"], rarest] += 1
        kept.append(m)
    return kept


def line(m: dict) -> str:
    def short(text: str, most: int) -> str:
        return " ".join(text.split())[:most]

    known = f"{m['name']} {m['caption']}".lower()
    tags = [t for t in dict.fromkeys(plain(m["tags"])) if t not in FILLER and t not in known][:8]
    return "\t".join(map(str, (
        m["uid"], m["folder"], short(m["name"], 70), short(m["caption"], 150), " ".join(tags), short(", ".join(m["kinds"]), 60), short(m["author"], 40), m["licence"],
        m["faces"], m["bytes"] // 1000, m["clips"], f"{m['quality']:.1f}")))


if __name__ == "__main__":
    source = Path(sys.argv[1])
    download(source)
    usable = collect(source)
    chosen = choose(usable)
    TARGET.write_bytes(lzma.compress("\n".join(sorted(map(line, chosen), key=lambda t: t.split("\t")[2].lower())).encode(), preset=9 | lzma.PRESET_EXTREME))
    print(f"{len(chosen):,} of {len(usable):,} usable models, {TARGET.stat().st_size / 1e6:.1f} MB")
