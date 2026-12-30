"""Record the narrated demo video (Windows; needs Chrome, `pip install playwright imageio-ffmpeg`).

    python scripts/demo_video.py demo.mp4

Uses its own server and temporary database. Speech is made offline by Windows voices.
"""
import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import wave
from pathlib import Path

import imageio_ffmpeg
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
VOICE = os.getenv("DEMO_VOICE", "Microsoft Zira Desktop")

SAY = {
    "title": "InvoiceReady. An e-invoice needs correct customer data. In many companies that data is incomplete, "
             "and somebody has to chase customers one by one.",
    "load": "We load one hundred synthetic customers and their invoices. Plain code checks every record. "
            "Twenty customers have problems, so readiness is eighty percent.",
    "run": "Now the agent takes over. It writes to the customers and reads their simulated replies. "
           "Seventeen corrections are ready for review. Three cases go to a person.",
    "talk": "Here is one conversation. The agent asked for the tax number, in English and in Arabic. "
            "The first reply had a wrong number. The agent noticed, explained the problem, and asked again.",
    "approve": "The second reply passed every check. But nothing changes until a person approves it. "
               "We see the value before and after, and approve.",
    "rest": "We review the other proposals in the same way.",
    "result": "Readiness rises from eighty to ninety-seven percent.",
    "human": "This customer never replied, even after a reminder. So the agent stopped, and says why.",
    "dups": "A machine learning model finds possible duplicates. These two records are the same company, so we merge them.",
    "keep": "This pair only looks similar, so we keep both. The model suggests. A person decides.",
    "metrics": "On synthetic test data, the model beats a simple similarity threshold, in both precision and recall.",
    "export": "Every step is in the journal, and the result is exported to Excel.",
    "end": "InvoiceReady is a prototype, and it runs entirely on your own computer. Thank you for watching.",
}
CAPTION = {
    "load": "100 synthetic customers. Plain code checks every record: 20 have problems.",
    "run": "The agent writes to customers and reads simulated replies: 17 corrections, 3 cases for a person.",
    "talk": "Wrong tax number in the first reply. The agent explains the problem and asks again.",
    "approve": "Nothing changes until a person approves it.",
    "rest": "A person reviews the other proposals the same way.",
    "result": "Readiness: 80% before, 97% after.",
    "human": "No reply after a reminder. The agent stops and says why.",
    "dups": "The model finds the same company typed differently. A person merges the records.",
    "keep": "Similar name, different company: a person keeps both.",
    "metrics": "Better than a simple threshold. Metrics are on synthetic distortions.",
    "export": "Every step is in the journal. The result goes to Excel or CSV.",
}
OVERLAY = r"""
window.demo = (() => {
  const css = document.createElement('style')
  css.textContent = `
  #d-cap{position:fixed;left:50%;bottom:26px;transform:translateX(-50%);max-width:820px;z-index:9999;background:#0f1b2d;color:#fff;
    border-left:5px solid #257de0;border-radius:8px;padding:13px 22px;font:600 20px/1.35 'Segoe UI';box-shadow:0 8px 30px #0005;transition:opacity .3s;pointer-events:none}
  #d-cur{position:fixed;left:0;top:0;z-index:10001;pointer-events:none;transition:transform .55s cubic-bezier(.4,0,.2,1)}
  .d-rip{position:fixed;z-index:10000;width:44px;height:44px;margin:-22px;border-radius:50%;background:#257de066;animation:rip .5s forwards;pointer-events:none}
  @keyframes rip{from{transform:scale(.2)}to{transform:scale(1.3);opacity:0}}
  #d-card{position:fixed;inset:0;z-index:10002;background:#0b1626;color:#fff;display:flex;flex-direction:column;justify-content:center;padding:0 110px;
    font-family:'Segoe UI';transition:opacity .45s}
  #d-card h1{font-size:60px;font-weight:700;margin:20px 0 4px} #d-card h2{font-size:25px;color:#6cb0ff;font-weight:600;margin-bottom:26px}
  #d-card p{font-size:23px;line-height:1.5;color:#dce6f2;margin:5px 0;max-width:940px}`
  document.head.append(css)
  const cap = document.createElement('div'); cap.id = 'd-cap'; cap.style.opacity = 0
  const cur = document.createElement('div'); cur.id = 'd-cur'; cur.style.transform = 'translate(640px,400px)'
  cur.innerHTML = '<svg width="26" height="30" viewBox="0 0 26 30"><path d="M2 2v22l6-5 4 9 4-2-4-8h8z" fill="#111" stroke="#fff" stroke-width="2"/></svg>'
  const card = document.createElement('div'); card.id = 'd-card'
  document.body.append(cap, cur, card)
  return {
    caption: (t) => { cap.style.opacity = t ? 1 : 0; if (t) cap.textContent = t },
    move: (x, y) => { cur.style.transform = `translate(${x}px,${y}px)` },
    fast: (on) => { cur.style.transitionDuration = on ? '.15s' : '.55s' },
    ripple: (x, y) => { const r = document.createElement('div'); r.className = 'd-rip'; r.style.left = x + 'px'; r.style.top = y + 'px'; document.body.append(r); setTimeout(() => r.remove(), 600) },
    card: (html) => { card.style.pointerEvents = html ? 'auto' : 'none'; card.style.opacity = html ? 1 : 0; if (html) card.innerHTML = html },
  }
})()
"""
LOGO = ('<svg width="76" height="76" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#257de0"/>'
        '<path d="M9 17l5 5 9-12" stroke="white" stroke-width="3.5" fill="none"/></svg>')
TITLE = (LOGO + "<h1>InvoiceReady</h1><h2>AI agent that gets customer data ready for UAE e-invoicing</h2>"
         "<p>Tax numbers, addresses and totals are often incomplete.</p><p>Fixing them means writing to customers one by one.</p>")
END = (LOGO + "<h1>A person stays in control</h1><h2>github.com/shootermount/invoiceready</h2>"
       "<p>The agent asks, reads replies and proposes. A person approves every change.</p>"
       "<p>Runs on your own computer, with an optional local LLM.</p>"
       "<p>Prototype: synthetic data, simulated messages, a simplified subset of checks, not a full PINT AE validation.</p>")


def make_speech(folder: Path) -> dict[str, float]:
    (folder / "say.json").write_text(json.dumps(SAY), encoding="utf-8")
    subprocess.run(["powershell", "-NoProfile", "-Command", f"""
      Add-Type -AssemblyName System.Speech
      $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SelectVoice('{VOICE}'); $s.Rate = 0
      $j = Get-Content '{folder}\\say.json' -Raw | ConvertFrom-Json
      foreach ($p in $j.PSObject.Properties) {{ $s.SetOutputToWaveFile('{folder}\\' + $p.Name + '.wav'); $s.Speak($p.Value) }}
      $s.Dispose()"""], check=True)
    lengths = {}
    for key in SAY:
        with wave.open(str(folder / f"{key}.wav")) as w:
            lengths[key] = w.getnframes() / w.getframerate()
    return lengths


class Recorder:
    def __init__(self, page, folder: Path, lengths: dict[str, float]):
        self.page, self.folder, self.lengths = page, folder, lengths
        self.frames: list[tuple[float, Path]] = []
        self.marks: dict[str, float] = {}

    async def start(self):
        self.cdp = await self.page.context.new_cdp_session(self.page)
        self.cdp.on("Page.screencastFrame", lambda e: asyncio.ensure_future(self._frame(e)))
        await self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": 1920, "maxHeight": 1080})

    async def _frame(self, e):
        path = self.folder / f"f{len(self.frames):06d}.jpg"
        self.frames.append((e["metadata"]["timestamp"], path))
        path.write_bytes(base64.b64decode(e["data"]))
        await self.cdp.send("Page.screencastFrameAck", {"sessionId": e["sessionId"]})

    def scene(self, key: str):
        recorder = self

        class Scene:
            async def __aenter__(self):
                await recorder.page.evaluate("t => demo.caption(t)", CAPTION.get(key, ""))
                recorder.marks[key] = time.time()

            async def __aexit__(self, *error):
                if not error[0]:  # let the sentence finish
                    left = recorder.marks[key] + recorder.lengths[key] + 0.55 - time.time()
                    await asyncio.sleep(max(left, 0.2))
        return Scene()

    async def at(self, key: str, share: float):
        """Wait until the given share of the sentence has been spoken."""
        await asyncio.sleep(max(0, self.marks[key] + self.lengths[key] * share - time.time()))

    async def point(self, locator, pause=0.6):
        await locator.wait_for()
        await locator.evaluate("e => { const r = e.getBoundingClientRect(); if (r.top < 70 || r.bottom > innerHeight - 110)"
                               " e.scrollIntoView({block: 'center', behavior: 'smooth'}) }")
        await asyncio.sleep(min(pause, 0.5))
        box = await locator.bounding_box()
        x, y = box["x"] + min(box["width"] / 2, 120), box["y"] + box["height"] / 2
        await self.page.evaluate("([x, y]) => demo.move(x, y)", [x, y])
        await asyncio.sleep(pause)
        return x, y

    async def click(self, locator, pause=0.6):
        x, y = await self.point(locator, pause)
        await self.page.evaluate("([x, y]) => demo.ripple(x, y)", [x, y])
        await locator.click()

    async def scroll(self, y):
        await self.page.evaluate("y => scrollTo({top: y, behavior: 'smooth'})", y)


async def record(url: str, folder: Path, lengths: dict[str, float]) -> Recorder:
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome")
        page = await browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5, locale="en-GB")
        page.set_default_timeout(20_000)
        page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await page.goto(url)
        await page.get_by_text("Get customer data ready").wait_for()
        await page.evaluate(OVERLAY)
        await page.evaluate("h => demo.card(h)", TITLE)
        await asyncio.sleep(0.8)
        r = Recorder(page, folder, lengths)
        await r.start()
        button = lambda name, **k: page.get_by_role("button", name=name, **k)  # noqa: E731
        nav = lambda name: page.get_by_role("navigation").get_by_role("link", name=name)  # noqa: E731

        async with r.scene("title"):
            pass
        await page.evaluate("demo.card('')")
        async with r.scene("load"):
            await asyncio.sleep(0.6)
            await r.click(button("Load demo data").last)
            await page.get_by_text("80 of 100 customers ready").first.wait_for()
            await r.at("load", 0.72)
            await r.point(page.get_by_text("80 of 100 customers ready").first)
        async with r.scene("run"):
            await asyncio.sleep(0.8)
            await r.click(button("Run agent"))
            review = page.get_by_role("link", name="Review 17 proposal(s)")
            await review.wait_for()
            await r.at("run", 0.6)
            await r.point(review)
        async with r.scene("talk"):
            await r.click(nav("Customers"), 0.4)
            await r.click(page.get_by_role("link", name="Hudusol Printing LLC"), 0.5)
            messages = page.locator("ul.space-y-3 > li")
            await messages.first.wait_for()
            await messages.first.evaluate("e => scrollTo({top: e.getBoundingClientRect().top + scrollY - 90, behavior: 'smooth'})")
            await r.at("talk", 0.32)
            await r.click(messages.first.get_by_role("button", name="ar", exact=True), 0.5)
            await r.at("talk", 0.52)
            await messages.nth(1).evaluate("e => scrollTo({top: e.getBoundingClientRect().top + scrollY - 90, behavior: 'smooth'})")
            await r.at("talk", 0.72)
            await r.point(messages.nth(2).get_by_text("Note:"), 0.5)
        async with r.scene("approve"):
            await messages.nth(3).evaluate("e => scrollTo({top: e.getBoundingClientRect().top + scrollY - 200, behavior: 'smooth'})")
            await r.at("approve", 0.27)
            await r.scroll(0)
            await r.at("approve", 0.6)
            await r.point(page.locator("tbody tr").first)
            await r.at("approve", 0.88)
            await r.click(button("Approve", exact=True), 0.5)
            await page.get_by_text("approved, all checks pass").wait_for()
        async with r.scene("rest"):
            await r.click(nav("Customers"), 0.3)
            await r.click(page.locator("tbody a").first, 0.3)
            await page.evaluate("demo.fast(true)")
            for _ in range(16):
                before = page.url
                await r.click(button("Approve and open next"), 0.12)
                await page.wait_for_function("u => location.href !== u", arg=before)
            await page.evaluate("demo.fast(false)")
            await page.get_by_text("97 of 100 customers ready").wait_for()
        async with r.scene("result"):
            await r.point(page.get_by_text("97 of 100 customers ready"))
        async with r.scene("human"):
            await r.click(nav("Customers"), 0.3)
            await r.click(page.get_by_role("link", name="Karajur Foodstuff Trading FZCO"), 0.4)
            await r.point(page.get_by_text("No reply after 2 messages").first)
            await r.at("human", 0.8)
            await r.point(page.locator("form input").first)
        async with r.scene("dups"):
            await r.click(nav("Duplicates"), 0.4)
            merge = button("Merge C100 into C039")
            await merge.wait_for()
            await r.scroll(120)
            await r.at("dups", 0.75)
            await r.click(merge, 0.6)
            await page.get_by_text("was merged into").wait_for()
        async with r.scene("keep"):
            pair = page.locator("section").filter(has_text="Zahulur Point")
            await pair.evaluate("e => scrollTo({top: e.getBoundingClientRect().top + scrollY - 90, behavior: 'smooth'})")
            await r.at("keep", 0.6)
            await r.click(pair.get_by_role("button", name="Different companies"), 0.6)
        async with r.scene("metrics"):
            card = page.locator("section").filter(has_text="How good is the model?")
            await card.evaluate("e => e.scrollIntoView({block: 'center', behavior: 'smooth'})")
            await asyncio.sleep(1)
            await r.point(card.get_by_text("LogisticRegression"))
        async with r.scene("export"):
            await r.click(nav("Journal"), 0.4)
            await page.locator("tbody tr").first.wait_for()
            await r.at("export", 0.5)
            await r.click(nav("Export"), 0.4)
            await r.point(page.get_by_role("link", name="invoiceready.xlsx"))
        await page.evaluate("h => { demo.caption(''); demo.card(h) }", END)
        async with r.scene("end"):
            await asyncio.sleep(max(0, 9 - lengths["end"]) + lengths["end"])
        r.end = time.time()
        await r.cdp.send("Page.stopScreencast")
        await browser.close()
        return r


def encode(r: Recorder, folder: Path, output: Path) -> None:
    start = r.marks["title"] - 0.4
    frames = [(max(t, start), p) for t, p in sorted(r.frames)]
    listing = []
    for (t, path), (following, _) in zip(frames, frames[1:] + [(r.end, None)]):
        if following > t:
            listing += [f"file '{path.as_posix()}'", f"duration {following - t:.4f}"]
    listing.append(f"file '{frames[-1][1].as_posix()}'")
    (folder / "frames.txt").write_text("\n".join(listing), encoding="utf-8")
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(folder / "frames.txt")]
    mix = []
    for i, key in enumerate(SAY, 1):
        command += ["-i", str(folder / f"{key}.wav")]
        delay = int((r.marks[key] - start + 0.15) * 1000)
        mix.append(f"[{i}:a]aresample=48000,adelay={delay}:all=1[a{i}]")
    mix.append("".join(f"[a{i}]" for i in range(1, len(SAY) + 1)) + f"amix=inputs={len(SAY)}:normalize=0,loudnorm=I=-16:TP=-1.5[a]")
    command += ["-filter_complex", ";".join(mix), "-map", "0:v", "-map", "[a]",
                "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease:in_range=pc:out_range=tv:out_color_matrix=bt709,pad=1920:1080:-1:-1,fps=30,format=yuv420p",
                "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-color_range", "tv", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                "-t", f"{r.end - start:.2f}", "-movflags", "+faststart", str(output)]
    subprocess.run(command, check=True)


def main() -> None:
    output = Path(sys.argv[1] if len(sys.argv) > 1 else "demo.mp4").resolve()
    folder = Path(tempfile.mkdtemp(prefix="invoiceready-video-"))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = os.environ | {"PORT": str(port), "INVOICEREADY_DB": str(folder / "video.db")}
    server = subprocess.Popen([sys.executable, str(ROOT / "app.py")], cwd=ROOT, env=env, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL)
    try:
        lengths = make_speech(folder)
        print(f"Speech: {sum(lengths.values()):.0f}s", {k: round(v, 1) for k, v in lengths.items()}, flush=True)
        for _ in range(240):
            try:
                urllib.request.urlopen(f"{url}/api/summary", timeout=5)
                break
            except OSError:
                time.sleep(0.25)
        # Warm-up: model wording is prepared once, then everything is deleted.
        for path in ("demo", "agent/run-all", "reset"):
            urllib.request.urlopen(urllib.request.Request(f"{url}/api/{path}", method="POST"), timeout=300).read()
        r = asyncio.run(record(url, folder, lengths))
        start = r.marks["title"] - 0.4
        print(f"Recorded {r.end - start:.0f}s, {len(r.frames)} frames", {k: round(v - start, 1) for k, v in r.marks.items()}, flush=True)
        encode(r, folder, output)
        print(f"{output} ({output.stat().st_size / 1e6:.1f} MB)")
    finally:
        server.terminate()
        server.wait()
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
