"""The ONE pre-written Manim scene. It never runs AI-written code: it only
replays the checked step list from render_plan.json (path in $ALGO_RENDER_PLAN).

Run by hand for debugging:
    ALGO_RENDER_PLAN=outputs/<job>/render_plan.json manim -ql explainer/scene.py AlgorithmScene
"""
import json
import os
import textwrap

from manim import (
    BLUE_D, DOWN, GREEN, GREY, ORANGE, PI, PURPLE, UP, WHITE, YELLOW,
    ApplyMethod, FadeIn, Rectangle, Scene, Text, VGroup,
)

BASE, DIM = BLUE_D, GREY
SPEED = {"slow": 1.4, "normal": 1.0, "fast": 0.55}

BOTTOM_Y = -1.7      # baseline of the bars
MAX_BAR_H = 3.0
INDEX_Y = -2.2
CAPTION_Y = -3.3


class BarGroup(VGroup):
    """Rectangle + number label that can move AND change colour in ONE animation.
    (Animating the same rectangle twice in one step makes the label drift off.)"""

    def go(self, x, color):
        self.set_x(x)
        self[0].set_fill(color, opacity=0.9)
        return self


class Bar:
    def __init__(self, value, x, width, height):
        self.value = value
        self.base = BASE
        self.rect = Rectangle(width=width, height=height, fill_color=BASE, fill_opacity=0.9,
                              stroke_color=WHITE, stroke_width=2)
        self.rect.move_to([x, BOTTOM_Y + height / 2, 0])
        self.label = Text(str(value), font_size=28).next_to(self.rect, UP, buff=0.1)
        self.group = BarGroup(self.rect, self.label)

    def color_to(self, color):
        return self.rect.animate.set_fill(color, opacity=0.9)


class AlgorithmScene(Scene):
    def construct(self):
        with open(os.environ["ALGO_RENDER_PLAN"], encoding="utf-8") as fh:
            plan = json.load(fh)

        values = plan["array"]
        n = len(values)
        self.k = SPEED[plan.get("speed", "normal")]
        pitch = min(1.3, 11.0 / n)
        self.xs = [(i - (n - 1) / 2) * pitch for i in range(n)]
        scale = MAX_BAR_H / max(values)

        title_text = plan.get("title") or plan["algorithm"].replace("_", " ").title()
        title = Text(title_text, font_size=40).to_edge(UP, buff=0.35)
        self.add(title)
        if plan.get("target") is not None:
            self.add(Text(f"Target: {plan['target']}", font_size=30, color=YELLOW)
                     .next_to(title, DOWN, buff=0.25))

        self.bars = [Bar(v, self.xs[i], pitch * 0.8, v * scale) for i, v in enumerate(values)]
        for i, x in enumerate(self.xs):
            self.add(Text(str(i + 1), font_size=20, color=GREY).move_to([x, INDEX_Y, 0]))
        self.play(*[FadeIn(b.group) for b in self.bars], run_time=0.8 * self.k)

        self.transient = []   # bars highlighted for one step only
        self.marked = None    # bar highlighted until further notice (min / picked item)
        self.caption = None

        for step in plan["steps"]:
            self.run_step(step)
        self.wait(1.5)

    # ------------------------------------------------------------------ #
    def set_caption(self, text):
        if self.caption is not None:
            self.remove(self.caption)
        cap = Text(textwrap.fill(text, 78), font_size=26, line_spacing=0.8)
        if cap.width > 12.5:
            cap.scale_to_fit_width(12.5)
        cap.to_edge(DOWN, buff=0.3)  # pinned to the bottom so long lines can't fall off-screen
        self.caption = cap
        self.add(cap)

    def revert_transient(self, skip=()):
        anims = [b.color_to(b.base) for b in self.transient if b not in skip]
        self.transient = []
        return anims

    def run_step(self, step):
        kind = step["type"]
        k = self.k
        self.set_caption(step.get("text", ""))
        if step.get("audio"):
            self.add_sound(step["audio"])
        bars = self.bars
        # a swapping pair is recoloured by the swap itself, so don't also revert it
        skip = (bars[step["i"]], bars[step["j"]]) if kind == "swap" else ()
        anims = self.revert_transient(skip)
        move_time, hold = 0.5 * k, 0.5 * k

        if kind == "compare":
            for idx in (step["i"], step["j"]):
                anims.append(bars[idx].color_to(YELLOW))
                self.transient.append(bars[idx])
            hold = 0.6 * k
        elif kind == "swap":
            i, j = step["i"], step["j"]
            a, b = bars[i], bars[j]
            xa, xb = self.xs[i], self.xs[j]
            anims += [ApplyMethod(a.group.go, xb, ORANGE, path_arc=PI / 2),
                      ApplyMethod(b.group.go, xa, ORANGE, path_arc=PI / 2)]
            bars[i], bars[j] = b, a
            self.transient += [a, b]
            move_time, hold = 0.9 * k, 0.3 * k
        elif kind == "mark":
            if self.marked is not None and self.marked.base == PURPLE:
                self.marked.base = BASE
                anims.append(self.marked.color_to(BASE))
            bar = bars[step["i"]]
            bar.base = PURPLE
            self.marked = bar
            anims.append(bar.color_to(PURPLE))
        elif kind == "sorted":
            for idx in step["indices"]:
                bar = bars[idx]
                bar.base = GREEN
                anims.append(bar.color_to(GREEN))
                if bar is self.marked:
                    self.marked = None
            hold = 0.7 * k
        elif kind == "range":
            lo, hi, mid = step["lo"], step["hi"], step["mid"]
            for idx, bar in enumerate(bars):
                bar.base = BASE if lo <= idx <= hi else DIM
                anims.append(bar.color_to(YELLOW if idx == mid else bar.base))
            self.transient.append(bars[mid])
            hold = 0.8 * k
        elif kind == "found":
            bar = bars[step["i"]]
            bar.base = GREEN
            anims.append(bar.color_to(GREEN))
            hold = 1.0 * k
        elif kind in ("intro", "note", "not_found", "done"):
            hold = (1.0 if kind in ("intro", "done") else 0.6) * k

        elapsed = 0.0
        if anims:
            self.play(*anims, run_time=move_time)
            elapsed += move_time
        self.wait(hold)
        elapsed += hold
        spoken = step.get("audio_seconds", 0.0)
        if spoken:  # let the voice finish before the next step starts
            self.wait(max(0.0, spoken + 0.25 - elapsed))
