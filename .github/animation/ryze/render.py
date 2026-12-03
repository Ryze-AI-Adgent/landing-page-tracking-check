"""Render Ryze comparison scenes in a single Chrome process and verify layout."""
from base64 import b64decode
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
import argparse
import json
import os
import re
import subprocess
import time

from PIL import Image, ImageChops
from websocket import create_connection

WIDTH, HEIGHT = 1280, 640
FRAMES = [(0.0, 200), (0.2, 1200), (1.4, 1000), (2.4, 800),
          (3.2, 1400), (4.6, 2700), (7.3, 1500)]


class Chrome:
    def __init__(self, socket):
        self.socket = socket
        self.sequence = 0

    def send(self, method, **params):
        self.sequence += 1
        self.socket.send(json.dumps(dict(id=self.sequence, method=method, params=params)))
        while True:
            result = json.loads(self.socket.recv())
            if result.get("id") != self.sequence:
                continue
            if "error" in result:
                raise RuntimeError(result["error"])
            return result.get("result", {})

    def evaluate(self, expression):
        result = self.send("Runtime.evaluate", expression=expression,
                           awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result["result"].get("value")


@contextmanager
def browser(executable, temporary):
    with TemporaryDirectory(prefix="ryze-animation-", dir=temporary) as profile:
        proc = subprocess.Popen(
            [str(executable), "--headless=new", "--disable-gpu",
             "--disable-background-networking", "--disable-extensions",
             "--disable-component-update", "--disable-sync", "--no-first-run",
             "--no-default-browser-check", "--mute-audio", "--disable-dev-shm-usage",
             "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        socket = None
        try:
            active_port = Path(profile) / "DevToolsActivePort"
            for _ in range(250):
                try:
                    port = active_port.read_text().splitlines()[0]
                    break
                except (FileNotFoundError, PermissionError, IndexError):
                    pass
                if proc.poll() is not None:
                    raise RuntimeError("Chrome closed before opening DevTools")
                time.sleep(0.10)
            else:
                raise RuntimeError("Chrome DevTools port file is unavailable")
            with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=10) as response:
                target = next(x for x in json.load(response) if x["type"] == "page")
            socket = create_connection(target["webSocketDebuggerUrl"], timeout=25,
                                       suppress_origin=True)
            chrome = Chrome(socket)
            chrome.send("Emulation.setDeviceMetricsOverride", width=WIDTH, height=HEIGHT,
                        deviceScaleFactor=1, mobile=False)
            yield chrome
        finally:
            if socket:
                try:
                    chrome.send("Browser.close")
                except (OSError, RuntimeError):
                    pass
                socket.close()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=8)


def prepare_page(scene, template, output):
    reference = (template / "google-ads-reference.html").read_text(encoding="utf-8-sig")
    style = re.search(r"<style>(.+?)</style>", reference, re.S)[1]
    style += """
    .scene-heading { min-height: 46px; }
    .scene-heading h1 { max-width: 700px; }
    .scene-heading span { max-width: 405px; text-align: right; }
    .note { line-height: 1.2; }
    .reply td + td { padding-left: 14px; }
    """
    body = (template / "body.html").read_text(encoding="utf-8-sig")
    body = body.replace("__SCENE_JSON__", json.dumps(scene, ensure_ascii=False).replace("<", "\\u003c"))
    html = ('<!doctype html><html lang="en"><meta charset="utf-8">'
            f'<title>Ryze demo</title><style>{style}</style><body>{body}</body></html>')
    output.write_text(html, encoding="utf-8")


CHECK_LAYOUT = """
[...document.querySelectorAll('img, .scene-heading, .reply, li, .note')].flatMap(element => {
  const box = element.getBoundingClientRect();
  const panel = element.closest('section')?.getBoundingClientRect();
  let bad = box.right > 1280 || box.bottom > 640;
  if (panel) bad ||= box.bottom > panel.bottom - 5 || box.right > panel.right - 5;
  if (element instanceof HTMLImageElement) bad ||= !element.complete || element.naturalWidth === 0;
  if (element.tagName === 'LI' || element.className === 'note') {
    bad ||= element.scrollWidth > element.clientWidth + 1 || element.scrollHeight > element.clientHeight + 1;
  }
  return bad ? [element.tagName + ' ' + element.textContent.trim().slice(0, 120)] : [];
})
"""


def capture(page, chrome):
    chrome.send("Page.navigate", url=page.as_uri())
    for _ in range(80):
        if chrome.evaluate("document.readyState === 'complete' && typeof renderScene === 'function'"):
            break
        time.sleep(0.08)
    else:
        raise RuntimeError(f"Scene did not load: {page}")
    frames = []
    for seconds, _ in FRAMES:
        faults = chrome.evaluate(
            f"(async () => {chr(123)}renderScene({seconds}); await document.fonts.ready;"
            "await Promise.all([...document.images].map(img => img.decode().catch(() => {})));"
            f"return {CHECK_LAYOUT};}})()"
        )
        if faults:
            raise ValueError(f"{page.name} at {seconds}s: {faults}")
        shot = chrome.send("Page.captureScreenshot", format="png", captureBeyondViewport=False)
        with Image.open(BytesIO(b64decode(shot["data"]))) as frame:
            frames.append(frame.convert("RGB"))
    return frames


def save_gif(frames, output):
    sample = Image.new("RGB", (WIDTH, 3 * HEIGHT))
    for index, frame in enumerate((frames[0], frames[len(frames) // 2], frames[-1])):
        sample.paste(frame, (0, index * HEIGHT))
    palette = sample.quantize(colors=255, dither=Image.Dither.NONE)
    quantized = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    quantized[0].save(output, save_all=True, append_images=quantized[1:],
                      duration=[duration for _, duration in FRAMES], loop=0)
    with Image.open(output) as gif:
        assert gif.size == (WIDTH, HEIGHT) and gif.n_frames >= 6, output
        gif.seek(gif.n_frames - 1)
        assert gif.info["duration"] >= 1400 and not ImageChops.difference(
            frames[0], frames[-1]).getbbox() is None, output
    return output.stat().st_size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenes", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--temp", type=Path, required=True)
    parser.add_argument("--chrome", default=os.environ.get(
        "CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.temp.mkdir(parents=True, exist_ok=True)
    template = Path(__file__).resolve().parent
    with browser(args.chrome, args.temp) as chrome:
        for path in args.scenes:
            scene = json.loads(path.read_text(encoding="utf-8-sig"))
            page = template / f"_frame-{path.stem}.html"
            prepare_page(scene, template, page)
            try:
                frames = capture(page, chrome)
                length = save_gif(frames, args.out / f"{path.stem}.gif")
                print(f"{path.stem}: {length} bytes")
            finally:
                page.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
