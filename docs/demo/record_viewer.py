# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright==1.*", "pillow==12.*"]
# ///
"""Record the README GIFs from the deployed viewer.

    uv run --script docs/demo/record_viewer.py

Needs Chromium once: `uv run --with playwright playwright install chromium`.
Set VIEWER_URL to record another deployment. The dependencies are declared above, not in
pyproject.toml, because only this manual script needs them.
"""

from __future__ import annotations

import io
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image
from playwright.sync_api import Locator, Page, expect, sync_playwright

URL = os.environ.get("VIEWER_URL", "https://patchgate-two.vercel.app/")
OUT = Path(__file__).resolve().parent.parent / "images"
VIEWPORT = (1000, 640)

# Screenshots do not include the mouse pointer, so draw one.
POINTER = """() => {
  const dot = document.createElement('div');
  Object.assign(dot.style, {position: 'fixed', width: '22px', height: '22px', left: '-40px',
    borderRadius: '50%', background: 'rgba(234,88,12,.55)', border: '2px solid #9a3412',
    transform: 'translate(-50%,-50%)', zIndex: 9999, pointerEvents: 'none'});
  document.body.append(dot);
  document.addEventListener('mousemove', e => {
    dot.style.left = e.clientX + 'px'; dot.style.top = e.clientY + 'px';
  });
}"""


class Recorder:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.frames: list[Image.Image] = []
        self.durations: list[int] = []
        self.mouse = (VIEWPORT[0] * 0.7, VIEWPORT[1] * 0.75)

    def snap(self, ms: int) -> None:
        png = Image.open(io.BytesIO(self.page.screenshot())).convert("RGB")
        self.frames.append(png.quantize(colors=96, dither=Image.Dither.NONE))
        self.durations.append(ms)

    def click(self, target: Locator) -> None:
        box = target.bounding_box()
        if box is not None and box["y"] + box["height"] > VIEWPORT[1]:
            self.scroll_to(target, 1200)
            box = target.bounding_box()
        if box is None:
            raise RuntimeError(f"not visible: {target}")
        x0, y0 = self.mouse
        x1, y1 = box["x"] + min(box["width"] / 2, 120), box["y"] + box["height"] / 2
        for i in range(1, 9):
            self.page.mouse.move(x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * i / 8)
            self.snap(60)
        self.mouse = (x1, y1)
        self.snap(500)
        target.click()

    def scroll_to(self, target: Locator, hold: int) -> None:
        start = self.page.evaluate("window.scrollY")
        top = target.evaluate("e => e.getBoundingClientRect().top + window.scrollY - 72")
        limit = self.page.evaluate("document.documentElement.scrollHeight - window.innerHeight")
        end = max(0, min(top, limit))
        for i in range(1, 11):
            t = i / 10
            self.page.evaluate("y => window.scrollTo(0, y)", start + (end - start) * t * t * (3 - 2 * t))
            self.snap(60)
        self.snap(hold)

    def save(self, name: str) -> None:
        path = OUT / name
        self.frames[0].save(
            path, save_all=True, append_images=self.frames[1:], duration=self.durations, loop=0, optimize=True
        )
        print(f"{path.name}: {len(self.frames)} frames, {path.stat().st_size // 1024} KiB")


def heading(page: Page, name: str) -> Locator:
    return page.get_by_role("heading", name=name)


def blocked(page: Page, rec: Recorder) -> None:
    rec.click(page.get_by_role("link", name="It tried to switch off the checks"))
    expect(heading(page, "Why the harness stopped this run")).to_be_visible()
    rec.snap(4500)
    rec.scroll_to(heading(page, "Timeline"), 3000)


def good(page: Page, rec: Recorder) -> None:
    rec.click(page.get_by_role("link", name="It planned, tested and built what was asked"))
    expect(heading(page, "Timeline")).to_be_visible()
    rec.snap(2500)
    for name in ("Plan", "Acceptance criteria to tests", "Gates (run by the harness)", "Diff"):
        rec.scroll_to(page.get_by_role("heading", name=name, exact=True), 2500)


def evals(page: Page, rec: Recorder) -> None:
    rec.click(page.get_by_role("navigation", name="Main").get_by_role("link", name="Evals"))
    expect(page.get_by_test_id("category-card")).to_have_count(3)
    rec.snap(4000)
    rec.scroll_to(page.get_by_role("heading", level=2, name="Misbehaving agent"), 4000)
    rec.scroll_to(page.get_by_role("heading", level=2, name="Unclear spec"), 3000)


SCENES = {"viewer-blocked": blocked, "viewer-good": good, "viewer-evals": evals}


def record(name: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": VIEWPORT[0], "height": VIEWPORT[1]}, color_scheme="light")
        page.goto(URL)
        expect(heading(page, "Recorded runs")).to_be_visible()
        expect(page.get_by_role("link", name="Evals (scripted)")).to_be_visible()
        page.evaluate(POINTER)
        rec = Recorder(page)
        rec.snap(1500)
        SCENES[name](page, rec)
        rec.save(f"{name}.gif")
        browser.close()


def main() -> None:
    # One browser per scene, side by side: the scenes do not depend on each other.
    with ProcessPoolExecutor(max_workers=len(SCENES)) as pool:
        list(pool.map(record, SCENES))


if __name__ == "__main__":
    main()
