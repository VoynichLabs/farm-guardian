"""Collect current human reactions on Farm Guardian gem images."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import time
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

CHANNEL = "1572675202096173146"
POSTER = "1572680672869359717"
API = f"https://discord.com/api/v10/channels/{CHANNEL}"
MAX_IMAGE_BYTES = 8 * 1024 * 1024


def get_json(path, token, **params):
    url = f"{API}/{path}?{urlencode(params)}"
    request = Request(url, headers={
        "Authorization": "Bot " + token,
        "User-Agent": "DiscordBot (https://discord.com, 1.0)",
    })
    for attempt in range(5):
        try:
            with urlopen(request, timeout=20) as reply:
                return json.load(reply)
        except HTTPError as error:
            if error.code == 429 and attempt < 4:
                time.sleep(float(json.load(error)["retry_after"]) + 0.1)
            elif error.code >= 500 and attempt < 4:
                time.sleep(2 ** attempt)
            else:
                raise
        except (URLError, TimeoutError):
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)


def reactors(message, reaction, token):
    emoji = reaction["emoji"]
    key = f"{emoji['name']}:{emoji['id']}" if emoji["id"] else emoji["name"]
    path = f"messages/{message['id']}/reactions/{quote(key, safe='')}"
    details = reaction.get("count_details", {})
    for kind in (0, 1):
        if kind == 1 and not details.get("burst"):
            continue
        after = "0"
        while True:
            users = get_json(path, token, type=kind, limit=100, after=after)
            yield from users
            if len(users) < 100:
                break
            after = users[-1]["id"]


def download(attachment, directory):
    url = attachment["url"]
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "cdn.discordapp.com":
        raise ValueError("Unexpected Discord attachment origin")
    if attachment["size"] > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds byte limit")
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=25) as reply:
        data = reply.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds byte limit")
    digest = hashlib.sha256(data).hexdigest()
    filename = f"{digest}.jpg"
    path = directory / filename
    if not path.exists():
        with NamedTemporaryFile(dir=directory, delete=False) as temporary:
            temporary.write(data)
        Path(temporary.name).replace(path)
    return filename


def inspect(message, attachment, rater, token, images):
    votes = {}
    for reaction in message["reactions"]:
        emoji = reaction["emoji"]
        key = f"{emoji['name']}:{emoji['id']}" if emoji["id"] else emoji["name"]
        for user in reactors(message, reaction, token):
            if not user.get("bot") and (rater is None or user["id"] == rater):
                votes.setdefault(user["id"], set()).add(key)
    if not votes:
        return None, None
    row = {"message_id": message["id"], "timestamp": message["timestamp"],
           "camera": attachment["filename"].removesuffix("-gem.jpg"),
           "votes": votes}
    try:
        row["image"] = download(attachment, images)
    except (URLError, TimeoutError, ValueError) as error:
        return row, {"message_id": message["id"],
                     "error": getattr(error, "code", type(error).__name__)}
    return row, None


def collect(args):
    token = os.environ["DISCORD_BOT_TOKEN"]
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    images = args.output / "images"
    images.mkdir(exist_ok=True)
    rows = []
    failed = []
    counts = Counter()
    rater_numbers = {}
    before = None
    oldest = newest = None
    for _ in range(args.pages):
        cursor = {} if before is None else {"before": before}
        messages = get_json("messages", token, limit=100, **cursor)
        if not messages:
            break
        newest = newest or messages[0]["timestamp"]
        oldest = messages[-1]["timestamp"]
        before = messages[-1]["id"]
        counts["messages"] += len(messages)
        candidates = []
        for message in messages:
            if message["author"]["id"] != POSTER:
                continue
            attachments = [item for item in message["attachments"]
                           if item["filename"].endswith("-gem.jpg")]
            if len(attachments) == 1:
                counts["gem_images"] += 1
                if message.get("reactions"):
                    candidates.append((message, attachments[0]))
        with ThreadPoolExecutor(max_workers=6) as pool:
            outcomes = pool.map(lambda candidate: inspect(*candidate, args.rater, token, images),
                                candidates)
            for row, error in outcomes:
                if row is not None:
                    row["votes"] = {
                        str(rater_numbers.setdefault(user, len(rater_numbers) + 1)): sorted(emojis)
                        for user, emojis in sorted(row["votes"].items())
                    }
                    rows.append(row)
                if error is not None:
                    failed.append(error)
        report = {"channel_id": CHANNEL, "rater_id": args.rater,
                  "human_raters": len(rater_numbers),
                  "counts": dict(counts),
                  "oldest": oldest, "newest": newest, "download_failures": failed,
                  "rows": rows}
        temporary = args.output / "labels.partial"
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        temporary.replace(args.output / "labels.json")
        print(f"Scanned {counts['messages']} messages, found {len(rows)} rated gems",
              flush=True)
        if len(messages) < 100:
            break
    print(Counter(emoji for row in rows for emojis in row["votes"].values() for emoji in emojis))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rater", help="Limit to one Discord user ID (default: all humans)")
    parser.add_argument("--pages", type=int, default=20, choices=range(1, 31),
                        metavar="1..30")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output is None:
        args.output = Path("data_all" if args.rater is None else "data")
    collect(args)
