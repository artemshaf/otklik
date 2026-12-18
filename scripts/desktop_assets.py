"""Build clean assets. Never read a developer's real account or profiles."""
from pathlib import Path
import shutil
from PIL import Image, ImageDraw

seed = Path("build/seed")
if seed.exists():
    shutil.rmtree(seed)
profile = seed / "profiles" / "personal"
profile.mkdir(parents=True)
shutil.copyfile("templates/profile.env", profile / "settings.env")
im = Image.new("RGBA", (1024, 1024))
draw = ImageDraw.Draw(im)
draw.rounded_rectangle((62, 62, 962, 962), radius=205, fill="#087868")
draw.polygon([(200, 492), (803, 213), (571, 815), (453, 573)], fill="white")
draw.polygon([(453, 573), (803, 213), (369, 537), (369, 716)], fill="#80e4c2")
draw.polygon([(369, 716), (453, 573), (505, 674)], fill="#37ae96")
im.save("build/Otklik.icns")
im.save(
    "build/Otklik.ico",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
