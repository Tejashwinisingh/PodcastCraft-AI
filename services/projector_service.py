import math
import re
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


class ProjectorService:

    WIDTH = 960
    HEIGHT = 540

    COLORS = [
        "#2563EB",
        "#F59E0B",
        "#16A34A",
        "#EF4444",
        "#8B5CF6",
        "#06B6D4"
    ]

    @staticmethod
    def font(size):
        try:
            return ImageFont.truetype(
                "DejaVuSans.ttf", size
            )
        except OSError:
            return ImageFont.load_default(size=size)

    def sphere(self, draw, x, y, radius, color):

        base = tuple(
            int(color[i:i+2], 16)
            for i in (1, 3, 5)
        )

        for r in range(radius, 0, -1):

            light = 0.55 + 0.45 * (
                1 - r / radius
            )

            shade = tuple(
                min(255, int(c * light))
                for c in base
            )

            offset = (radius - r) * 0.25

            draw.ellipse(
                (
                    x-r-offset,
                    y-r-offset,
                    x+r-offset,
                    y+r-offset
                ),
                fill=shade
            )

    def solar_system(self, draw, t, labels=None):

        cx, cy = 480, 300

        self.sphere(
            draw, cx, cy, 55, "#FBBF24"
        )

        catalog = [
            ("Mercury", 90, 12, "#A8A29E"),
            ("Venus", 145, 19, "#D97706"),
            ("Earth", 205, 23, "#2563EB"),
            ("Mars", 270, 18, "#EF4444"),
            ("Jupiter", 330, 28, "#D97706"),
            ("Saturn", 390, 24, "#F59E0B"),
        ]

        requested = {
            str(label).lower()
            for label in (labels or [])
        }

        planets = [
            planet for planet in catalog
            if planet[0].lower() in requested
        ]

        if not planets:
            planets = [catalog[2]]

        for i, (name, orbit, size, color) in enumerate(planets):

            draw.ellipse(
                (
                    cx-orbit,
                    cy-orbit*0.48,
                    cx+orbit,
                    cy+orbit*0.48
                ),
                outline="#94A3B8",
                width=2
            )

            angle = t * (0.5 / (i+1)) + i*1.5

            x = cx + orbit * math.cos(angle)
            y = cy + orbit*0.48 * math.sin(angle)

            self.sphere(
                draw, x, y, size, color
            )

            draw.text(
                (x, y+size+8),
                name,
                font=self.font(19),
                fill="#FFFFFF",
                anchor="mt"
            )

    def concept_cards(self, draw, labels, kids):

        labels = labels[:6]

        if not labels:
            return

        columns = 2
        rows = math.ceil(len(labels)/columns)

        card_width = 390
        card_height = min(110, 320 // rows)

        for i, label in enumerate(labels):

            x = 70 + (i % columns)*430
            y = 150 + (i // columns)*(card_height+15)

            color = (
                self.COLORS[i % len(self.COLORS)]
                if kids else "#1E3A5F"
            )

            draw.rounded_rectangle(
                (
                    x, y,
                    x+card_width,
                    y+card_height
                ),
                radius=18,
                fill=color
            )

            wrapped = textwrap.fill(
                str(label)[:90], width=23
            )

            draw.multiline_text(
                (
                    x+card_width/2,
                    y+card_height/2
                ),
                wrapped,
                font=self.font(23),
                fill="#FFFFFF",
                anchor="mm",
                align="center"
            )

    def flowchart(self, draw, labels):

        labels = labels[:4]

        if not labels:
            return

        width = 190
        gap = 30

        total = len(labels)*width + (
            len(labels)-1
        )*gap

        start = (self.WIDTH-total)/2

        for i, label in enumerate(labels):

            x = start+i*(width+gap)

            draw.rounded_rectangle(
                (x, 230, x+width, 350),
                radius=14,
                fill="#DBEAFE",
                outline="#2563EB",
                width=3
            )

            draw.multiline_text(
                (x+width/2, 290),
                textwrap.fill(str(label)[:65], 14),
                font=self.font(20),
                fill="#172554",
                anchor="mm",
                align="center"
            )

            if i < len(labels)-1:

                end = x+width+gap

                draw.line(
                    (x+width, 290, end, 290),
                    fill="#2563EB",
                    width=4
                )

                draw.polygon(
                    [
                        (end, 290),
                        (end-10, 282),
                        (end-10, 298)
                    ],
                    fill="#2563EB"
                )

    def counting(self, draw, labels):

        amounts = []

        words = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        }

        for label in labels or []:

            text = str(label).lower()
            match = re.search(r"\d+", text)

            if match:
                amounts.append(min(10, int(match.group())))
            elif text in words:
                amounts.append(words[text])

        if not amounts:
            self.concept_cards(draw, labels, True)
            return

        slot = self.WIDTH / (len(amounts[:5]) + 0.4)

        for index, count in enumerate(amounts[:5]):

            x = 70 + index * slot

            draw.text(
                (x + 40, 170),
                str(count),
                font=self.font(42),
                fill="#172554",
                anchor="mt"
            )

            for dot in range(count):

                column = dot % 5
                row = dot // 5

                dx = x + column * 22
                dy = 250 + row * 22

                draw.ellipse(
                    (dx, dy, dx+16, dy+16),
                    fill=self.COLORS[index % len(self.COLORS)]
                )

    def animals(self, draw, labels):

        labels = [str(label)[:24] for label in (labels or [])][:4]

        if not labels:
            return

        gap = 40
        width = (self.WIDTH - 80 - gap * (len(labels) - 1)) / len(labels)

        for index, label in enumerate(labels):

            x = 40 + index * (width + gap)
            color = self.COLORS[index % len(self.COLORS)]

            draw.rounded_rectangle(
                (x, 160, x+width, 460),
                radius=24,
                fill="#FFFFFF",
                outline=color,
                width=6
            )

            cx = x + width / 2

            draw.ellipse(
                (cx-34, 210, cx+34, 278),
                fill=color
            )

            draw.ellipse(
                (cx-52, 270, cx+52, 360),
                fill=color
            )

            draw.text(
                (cx, 410),
                label,
                font=self.font(26),
                fill="#172554",
                anchor="mt"
            )

    def diagram(self, draw, labels):

        labels = [str(label)[:48] for label in (labels or [])][:4]

        if not labels:
            return

        top = 160

        for index, label in enumerate(labels):

            y = top + index * 78

            draw.rounded_rectangle(
                (180, y, 780, y+62),
                radius=14,
                fill="#DBEAFE",
                outline="#2563EB",
                width=3
            )

    def network_diagram(self, draw, labels):
        labels = [str(label)[:34] for label in (labels or [])][:5]
        if len(labels) < 2:
            self.concept_cards(draw, labels, False)
            return

        centers = [
            (150 + index * (660 / (len(labels) - 1)), 300)
            for index in range(len(labels))
        ]
        for (x1, y1), (x2, y2) in zip(centers, centers[1:]):
            draw.line((x1 + 55, y1, x2 - 55, y2), fill="#60A5FA", width=5)
            draw.polygon(
                [(x2 - 58, y2 - 8), (x2 - 44, y2), (x2 - 58, y2 + 8)],
                fill="#60A5FA",
            )

        for index, (label, (x, y)) in enumerate(zip(labels, centers)):
            color = self.COLORS[index % len(self.COLORS)]
            draw.ellipse((x - 58, y - 58, x + 58, y + 58), fill=color)
            draw.multiline_text(
                (x, y),
                textwrap.fill(label, width=12),
                font=self.font(18),
                fill="#FFFFFF",
                anchor="mm",
                align="center",
            )

            draw.text(
                (480, y+31),
                textwrap.fill(label, 32),
                font=self.font(22),
                fill="#172554",
                anchor="mm"
            )

    def chart(self, draw, labels):

        values = []

        for label in labels or []:

            match = re.search(r"\d+(?:\.\d+)?", str(label))

            if match:
                values.append((str(label)[:16], float(match.group())))

        if len(values) < 2:
            self.concept_cards(draw, labels, False)
            return

        peak = max(value for _, value in values) or 1
        slot = 760 / len(values)

        for index, (label, value) in enumerate(values):

            height = 40 + 220 * (value / peak)
            x = 100 + index * slot

            draw.rounded_rectangle(
                (x, 420-height, x+slot*0.55, 420),
                radius=8,
                fill=self.COLORS[index % len(self.COLORS)]
            )

            draw.text(
                (x+slot*0.27, 440),
                label,
                font=self.font(16),
                fill="#172554",
                anchor="mt"
            )

    def shapes(self, draw, t):

        self.sphere(
            draw, 200, 290, 80, "#2563EB"
        )

        draw.rounded_rectangle(
            (400, 210, 560, 370),
            radius=12,
            fill="#F59E0B"
        )

        draw.polygon(
            [
                (760, 200),
                (670, 370),
                (850, 370)
            ],
            fill="#16A34A"
        )

        for x, label in [
            (200, "Sphere"),
            (480, "Square"),
            (760, "Triangle")
        ]:
            draw.text(
                (x, 410),
                label,
                font=self.font(28),
                fill="#172554",
                anchor="mt"
            )

    def render(self, scene, environment, t=0):

        kids = (
            environment["host_style"]
            == "cartoon_3d"
        )

        visual = scene["visual_type"]

        background = (
            "#0F172A"
            if visual == "solar_system"
            else "#FFF7ED"
            if kids
            else "#F8FAFC"
        )

        image = Image.new(
            "RGB",
            (self.WIDTH, self.HEIGHT),
            background
        )

        draw = ImageDraw.Draw(image)

        accent = environment["accent"]

        draw.rectangle(
            (0, 0, self.WIDTH, 105),
            fill=accent
        )

        title = textwrap.fill(
            scene["title"][:100], width=40
        )

        draw.multiline_text(
            (480, 52),
            title,
            font=self.font(30),
            fill="#FFFFFF",
            anchor="mm",
            align="center"
        )

        labels = scene.get("labels", [])

        if visual == "solar_system":

            self.solar_system(draw, t, labels)

        elif visual == "shapes":

            self.shapes(draw, t)

        elif visual == "flowchart":

            self.flowchart(draw, labels)

        elif visual == "counting":

            self.counting(draw, labels)

        elif visual == "animals":

            self.animals(draw, labels)

        elif visual == "diagram":

            self.diagram(draw, labels)

        elif visual == "network":

            self.network_diagram(draw, labels)

        elif visual == "chart":

            self.chart(draw, labels)

        else:

            self.concept_cards(
                draw,
                labels or [scene["title"]],
                kids
            )

        draw.rectangle(
            (0, 495, self.WIDTH, 540),
            fill="#172554"
        )

        draw.text(
            (480, 517),
            environment["name"],
            font=self.font(19),
            fill="#FFFFFF",
            anchor="mm"
        )

        return image

    def save(self, scene, environment, output, t=0):

        output = Path(output)

        output.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        image = self.render(
            scene, environment, t
        )

        image.save(output)

        return str(output)
