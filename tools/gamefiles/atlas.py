"""Pictures of the menus: big sheets with many small ones, and a list of what is where."""
import xml.etree.ElementTree as ET

from . import containers

SHEETS = "/menu/hi/01_common.tpf.dcx"
LAYOUTS = "/menu/hi/01_common.sblytbnd.dcx"


class Atlas:
    def __init__(self, archives, only=None):
        """`only`: read just the sheets of these names."""
        self.places, self._pictures = {}, {}            # sprite name -> (sheet, box)
        self._sheets = containers.textures(containers.unpack(archives.read(SHEETS)))
        for name, layout in containers.bundle(archives.read(LAYOUTS)).items():
            sheet, _, kind = name.rpartition(".")
            if kind.lower() == "layout" and (only is None or sheet in only):
                for sprite in ET.fromstring(layout).iter("SubTexture"):
                    x, y, w, h = (int(sprite.get(key)) for key in ("x", "y", "width", "height"))
                    self.places[sprite.get("name").rpartition(".")[0]] = (sheet, (x, y, x + w, y + h))

    def __contains__(self, sprite):
        return sprite in self.places

    def picture(self, sprite):
        """-> RGBA image. KeyError when the game has no such sprite or sheet."""
        sheet, box = self.places[sprite]
        if sheet not in self._pictures:
            self._pictures[sheet] = containers.picture(self._sheets[sheet])
        return self._pictures[sheet].crop(box)
