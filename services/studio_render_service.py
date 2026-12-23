import math
import json
import textwrap
from pathlib import Path
from functools import lru_cache
from collections import OrderedDict

from PIL import Image, ImageDraw, ImageFilter, ImageOps
from backend import config

from services.projector_service import ProjectorService
from services.character_animation_service import animate_character


class _ScaledDraw:
    """Scale legacy 1280x720 drawing coordinates onto a smaller canvas."""

    def __init__(self, image, scale_x, scale_y):
        self.draw = ImageDraw.Draw(image)
        self.scale_x = scale_x
        self.scale_y = scale_y
        self.scale = min(scale_x, scale_y)

    def _points(self, values):
        if values and isinstance(values[0], (tuple, list)):
            return [
                (round(x * self.scale_x), round(y * self.scale_y))
                for x, y in values
            ]
        return tuple(
            round(value * (self.scale_x if index % 2 == 0 else self.scale_y))
            for index, value in enumerate(values)
        )

    def _width(self, value):
        return max(1, round(value * self.scale))

    def rectangle(self, xy, **kwargs):
        return self.draw.rectangle(self._points(xy), **kwargs)

    def ellipse(self, xy, **kwargs):
        return self.draw.ellipse(self._points(xy), **kwargs)

    def pieslice(self, xy, *args, **kwargs):
        return self.draw.pieslice(self._points(xy), *args, **kwargs)

    def rounded_rectangle(self, xy, radius=0, **kwargs):
        kwargs["width"] = self._width(kwargs.get("width", 1))
        return self.draw.rounded_rectangle(
            self._points(xy), radius=self._width(radius), **kwargs
        )

    def line(self, xy, **kwargs):
        kwargs["width"] = self._width(kwargs.get("width", 1))
        return self.draw.line(self._points(xy), **kwargs)

    def polygon(self, xy, **kwargs):
        kwargs["width"] = self._width(kwargs.get("width", 1))
        return self.draw.polygon(self._points(xy), **kwargs)

    def text(self, xy, text, **kwargs):
        return self.draw.text(self._points(xy), text, **kwargs)

    def multiline_text(self, xy, text, **kwargs):
        if "spacing" in kwargs:
            kwargs["spacing"] = self._width(kwargs["spacing"])
        return self.draw.multiline_text(self._points(xy), text, **kwargs)

class StudioRenderService:

    WIDTH = config.VIDEO_WIDTH
    HEIGHT = config.VIDEO_HEIGHT
    LAYOUT_WIDTH = 1280
    LAYOUT_HEIGHT = 720

    ROOT = Path(__file__).resolve().parents[1]

    def __init__(self):

        self.projector = ProjectorService()
        self.scale_x = self.WIDTH / self.LAYOUT_WIDTH
        self.scale_y = self.HEIGHT / self.LAYOUT_HEIGHT
        self.scale = min(self.scale_x, self.scale_y)
        self.avatar_cache = OrderedDict()
        self.background_cache = OrderedDict()

    def font(self, size):

        return self.projector.font(max(1, round(size * self.scale)))

    @staticmethod
    def _remember(cache, key, image, limit):
        cache[key] = image
        cache.move_to_end(key)
        while len(cache) > limit:
            cache.popitem(last=False)
        return image

    def _paste_point(self, x, y):
        return round(x * self.scale_x), round(y * self.scale_y)

    def load_avatar(self, host):

        name = host["name"]

        if name not in self.avatar_cache:

            path = self.ROOT / host["avatar"]

            with Image.open(path) as image:

                avatar = ImageOps.fit(
                    image.convert("RGB"),
                    (round(220 * self.scale_x), round(280 * self.scale_y))
                )

            self._remember(self.avatar_cache, name, avatar, 8)

        return self.avatar_cache[name]


    def load_kids_character(self, host):

        name = host["name"].lower()
        key = "kids_" + name

        if key not in self.avatar_cache:

            path = (
                self.ROOT
                / "assets"
                / "characters"
                / "kids"
                / f"{name}.png"
            )

            with Image.open(path) as image:

                character = image.convert("RGBA")

                bounds = character.getbbox()

                if bounds:
                    character = character.crop(bounds)

                character.thumbnail(
                    (round(290 * self.scale_x), round(440 * self.scale_y)),
                    Image.Resampling.LANCZOS
                )

                self._remember(self.avatar_cache, key, character, 8)

        return self.avatar_cache[key]

    def load_background(self, config):

        environment = config["environment"]
        key = "background_" + environment

        if key not in self.background_cache:

            photos = {
                "kids_classroom": "kids_classroom.png",
                "professional_studio": "professional_studio.png",
                "technology_studio": "professional_studio.png",
                "research_studio": "professional_studio.png",
            }

            filename = photos.get(environment)
            path = (
                self.ROOT / "assets" / "environments" / filename
                if filename else None
            )

            if path is None or not path.is_file():

                self._remember(
                    self.background_cache, key, self.painted_plate(config), 4
                )
                return self.background_cache[key]

            with Image.open(path) as image:

                self._remember(self.background_cache, key, (
                    image.convert("RGB").resize(
                        (self.WIDTH, self.HEIGHT),
                        Image.Resampling.LANCZOS
                    )
                ), 4)

        self.background_cache.move_to_end(key)
        return self.background_cache[key]

    @lru_cache(maxsize=4)
    def _prepared_studio(self, image_path):
        with Image.open(image_path) as source:
            return ImageOps.fit(
                source.convert("RGB"),
                (self.WIDTH, self.HEIGHT),
                method=Image.Resampling.LANCZOS,
            )

    @lru_cache(maxsize=8)
    def _static_integrated_frame(self, scene_json, environment_json, image_path):
        scene = json.loads(scene_json)
        environment = json.loads(environment_json)
        image = self._prepared_studio(image_path).copy()
        screen_box = tuple(
            round(value * (self.WIDTH / self.LAYOUT_WIDTH))
            if index % 2 == 0
            else round(value * (self.HEIGHT / self.LAYOUT_HEIGHT))
            for index, value in enumerate((485, 24, 785, 193))
        )
        projected_size = (screen_box[2] - screen_box[0], screen_box[3] - screen_box[1])
        projected = self.render_projector(scene, environment, 0, projected_size)
        image.paste(
            Image.blend(image.crop(screen_box), projected, 0.84),
            screen_box[:2],
        )
        return image

    @lru_cache(maxsize=4)
    def _static_projector(self, scene_json, environment_json, width, height):
        scene = json.loads(scene_json)
        environment = json.loads(environment_json)
        return self.projector.render(scene, environment, 0).resize(
            (width, height), Image.Resampling.BILINEAR
        )

    def render_projector(self, scene, environment, t, size):
        if scene.get("visual_type") == "solar_system":
            return self.projector.render(scene, environment, t).resize(
                size, Image.Resampling.BILINEAR
            )
        return self._static_projector(
            json.dumps(scene, sort_keys=True),
            json.dumps(environment, sort_keys=True),
            size[0], size[1],
        )

    def painted_plate(self, config):

        """Flat studio plate for environments that have no photograph."""

        image = Image.new(
            "RGB",
            (self.WIDTH, self.HEIGHT),
            config["background"]
        )

        draw = _ScaledDraw(image, self.scale_x, self.scale_y)

        draw.rectangle(
            (0, 500, 1280, 720),
            fill=config["floor"]
        )

        draw.rectangle(
            (0, 0, 1280, 12),
            fill=config["accent"]
        )

        return image

    def draw_environment(self, draw, config):

        draw.rectangle(
            (0, 0, 1280, 720),
            fill=config["background"]
        )

        draw.polygon(
            [
                (0, 490),
                (1280, 490),
                (1280, 720),
                (0, 720)
            ],
            fill=config["floor"]
        )

        for x in range(0, 1280, 160):

            draw.line(
                (640, 490, x, 720),
                fill=config["accent"],
                width=1
            )

        draw.rectangle(
            (0, 0, 1280, 8),
            fill=config["accent"]
        )

        draw.text(
            (640, 30),
            config["name"],
            font=self.font(24),
            fill=(
                "#172554"
                if config["host_style"] in {
                    "cartoon_3d", "corporate"
                }
                else "#FFFFFF"
            ),
            anchor="mm"
        )

    def draw_cartoon_host(
        self, draw, host, x, y, active, t
    ):

        female = host["gender"] == "female"

        skin = "#F2BD96"
        hair = "#513521"

        shirt = (
            "#EC4899" if female else "#2563EB"
        )

        draw.ellipse(
            (x-65, y+180, x+65, y+200),
            fill="#94A3B8"
        )

        draw.rounded_rectangle(
            (x-43, y+100, x+43, y+180),
            radius=20,
            fill="#334155"
        )

        draw.rounded_rectangle(
            (x-60, y+10, x+60, y+125),
            radius=30,
            fill=shirt
        )

        gesture = (
            math.sin(t*5)*18 if active else 0
        )

        draw.line(
            (
                x+48, y+35,
                x+85, y+10+gesture
            ),
            fill=skin,
            width=20
        )

        draw.ellipse(
            (x-52, y-92, x+52, y+12),
            fill=hair
        )

        draw.ellipse(
            (x-44, y-75, x+44, y+15),
            fill=skin
        )

        draw.pieslice(
            (x-48, y-88, x+48, y-15),
            180, 360,
            fill=hair
        )

        for eye in [-17, 17]:

            draw.ellipse(
                (
                    x+eye-5, y-39,
                    x+eye+5, y-29
                ),
                fill="#FFFFFF"
            )

            draw.ellipse(
                (
                    x+eye-2, y-37,
                    x+eye+2, y-31
                ),
                fill="#172554"
            )

        mouth = (
            4 + abs(math.sin(t*12))*9
            if active else 3
        )

        draw.ellipse(
            (
                x-12, y-13,
                x+12, y-13+mouth
            ),
            fill="#9F1239"
        )

    def draw_host(
        self, image, host, x, active, config, t
    , speech_level=None, animation_time=None):

        draw = _ScaledDraw(image, self.scale_x, self.scale_y)

        if config["host_style"] in {"cartoon_3d", "academic"}:

            character = self.load_kids_character(host)
            character = animate_character(
                character, host['name'], active,
                0.55 if speech_level is None else speech_level,
                t if animation_time is None else animation_time
            )

            movement = (
                0
            )
            animated = character
            width, height = character.size

            draw.ellipse(
                (x-75, 542, x+75, 562),
                fill="#64748B"
            )

            paste_x, paste_y = self._paste_point(x, 550 + movement)
            image.paste(
                animated,
                (paste_x - width // 2, paste_y - height),
                animated
            )

        else:

            avatar = self.load_avatar(host)

            y = 265

            draw.rounded_rectangle(
                (
                    x-116, y-6,
                    x+116, y+286
                ),
                radius=20,
                fill=(
                    config["accent"]
                    if active else "#64748B"
                )
            )

            image.paste(
                avatar,
                self._paste_point(x-110, y)
            )

        draw.rounded_rectangle(
            (x-85, 565, x+85, 605),
            radius=12,
            fill=(
                config["accent"]
                if active else "#334155"
            )
        )

        draw.text(
            (x, 585),
            host["name"],
            font=self.font(23),
            fill="#FFFFFF",
            anchor="mm"
        )

        if active:

            for i in range(5):

                height = 8 + abs(
                    math.sin(t*9+i)
                )*18

                draw.rounded_rectangle(
                    (
                        x-30+i*13,
                        620-height,
                        x-23+i*13,
                        620
                    ),
                    radius=3,
                    fill=config["accent"]
                )

    def draw_subtitle(self, draw, scene):

        subtitle = scene.get(
            "subtitle", ""
        )

        subtitle = textwrap.fill(
            subtitle[:300],
            width=95
        )

        draw.rectangle(
            (0, 640, 1280, 720),
            fill="#101827"
        )

        draw.multiline_text(
            (640, 680),
            subtitle,
            font=self.font(20),
            fill="#FFFFFF",
            anchor="mm",
            align="center",
            spacing=4
        )

    def render(
        self,
        scene,
        environment,
        host_config,
        t=0
    , speech_level=None, animation_time=None,
        studio_image=None, studio_face_frames=None, viseme_pose=None):

        host_names = {
            host["name"] for host in host_config.get("hosts", [])
        }
        integrated_studio = (
            studio_image is not None
            and host_names == {"Alex", "Sarah"}
            and environment.get("environment") in {
                "professional_studio",
                "technology_studio",
                "research_studio",
            }
        )

        if integrated_studio:
            return self.render_integrated_studio(
                scene,
                environment,
                t,
                studio_image,
                studio_face_frames or {},
            )

        background = self.load_background(environment)
        image = background.copy()
        draw = _ScaledDraw(image, self.scale_x, self.scale_y)

        draw.rectangle(
            (0, 0, 1280, 42),
            fill="#101827"
        )

        draw.text(
            (640, 21),
            environment["name"],
            font=self.font(23),
            fill="#FFFFFF",
            anchor="mm"
        )

        hosts = host_config["hosts"]

        if len(hosts) == 1:

            px, py = 330, 70
            pw, ph = 900, 506
            positions = [165]

        else:

            px, py = 310, 85
            pw, ph = 660, 371
            positions = [155, 1125]

        draw.rounded_rectangle(
            (
                px-8, py-8,
                px+pw+8, py+ph+8
            ),
            radius=12,
            fill="#111827"
        )

        projector_size = (
            max(1, round(pw * self.scale_x)),
            max(1, round(ph * self.scale_y)),
        )
        projector = self.render_projector(
            scene, environment, t, projector_size
        )

        image.paste(
            projector, self._paste_point(px, py)
        )

        for host, x in zip(hosts, positions):

            active = (
                host["name"]
                == scene["speaker"]
            )

            self.draw_host(
                image, host, x,
                active, environment, t
            , speech_level=speech_level, animation_time=animation_time)

        self.draw_subtitle(
            _ScaledDraw(image, self.scale_x, self.scale_y),
            scene
        )

        return image

    def render_integrated_studio(
        self, scene, environment, t, studio_image, face_frames,
    ):
        """Use the original studio photo and optional generated face frames."""
        if not face_frames and scene.get("visual_type") != "solar_system":
            return self._static_integrated_frame(
                json.dumps(scene, sort_keys=True),
                json.dumps(environment, sort_keys=True),
                str(studio_image),
            ).copy()

        # The prepared background stays immutable in the bounded cache.
        image = self._prepared_studio(str(studio_image)).copy()

        for speaker, data in face_frames.items():
            patch = data["frame"]
            if patch.mode != "RGB":
                patch = patch.convert("RGB")
            x1, y1, x2, y2 = data["box"]
            x1, x2 = round(x1 * self.scale_x), round(x2 * self.scale_x)
            y1, y2 = round(y1 * self.scale_y), round(y2 * self.scale_y)
            expected = (x2 - x1, y2 - y1)
            if patch.size != expected:
                patch = patch.resize(expected, Image.Resampling.LANCZOS)
            image.paste(
                patch,
                (x1, y1),
                self.face_blend_mask(*expected),
            )

        # Project content onto the wall display in the existing studio scene.
        # Keep it small so the hosts remain the focus of the composition.
        scale_x = self.WIDTH / 1280
        scale_y = self.HEIGHT / 720
        screen_box = tuple(round(value * scale_x) for value in (485, 24, 785, 193))
        projected_size = (max(1, round(300 * scale_x)), max(1, round(169 * scale_y)))
        projected = self.render_projector(
            scene, environment, t, projected_size
        )
        screen = image.crop(screen_box)
        image.paste(
            Image.blend(screen, projected, 0.84),
            screen_box[:2],
        )
        return image

    @staticmethod
    @lru_cache(maxsize=8)
    def face_blend_mask(width, height):
        mask = Image.new("L", (width, height), 0)
        draw = ImageDraw.Draw(mask)
        draw.ellipse((8, 4, width - 8, height - 4), fill=255)
        return mask.filter(ImageFilter.GaussianBlur(12))

    def save(
        self,
        scene,
        environment,
        host_config,
        output,
        t=0
    ):

        output = Path(output)

        output.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.render(
            scene,
            environment,
            host_config,
            t
        ).save(output)

        return str(output)
