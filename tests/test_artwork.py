import io
import zlib

from PIL import Image

from vcinject import art, artwork

DAT = '''
game (
	name "Metroid Fusion (USA)"
	serial "AMTE"
	rom ( name "Metroid Fusion (USA).gba" size 8388608 crc 11111111 serial "AMTE" )
)

game (
	name "Metroid Fusion (Europe) (En,Fr,De,Es,It)"
	serial "AMTP"
	rom ( name "Metroid Fusion (Europe) (En,Fr,De,Es,It).gba" size 8388608 crc 22222222 serial "AMTP" )
)

game (
	name "Pokemon - Emerald Version (USA, Europe) (Beta)"
	serial "BPEE"
	rom ( name "x.gba" size 1 crc 33333333 serial "BPEE" )
)

game (
	name "Pokemon - Emerald Version (USA, Europe)"
	serial "BPEE"
	rom ( name "y.gba" size 1 crc 44444444 serial "BPEE" )
)
'''


def test_identify_by_crc_serial_and_name():
    db = artwork.ReleaseDatabase(DAT)
    rom = b"some rom"
    db.by_crc[f"{zlib.crc32(rom):08X}"] = "Metroid Fusion (USA)"
    assert db.identify(rom) == artwork.Match("Metroid Fusion (USA)", "crc")
    # hacks keep the serial: prefer the retail release over the beta
    assert db.identify(b"hack", "BPEE").name == "Pokemon - Emerald Version (USA, Europe)"
    # file name: the region in the name wins, otherwise World > Europe > USA
    assert db.identify(b"x", "", "Metroid Fusion (USA).gba").name == "Metroid Fusion (USA)"
    assert db.identify(b"x", "", "Metroid Fusion.gba").name.startswith("Metroid Fusion (Europe)")
    assert db.identify(b"x", "ZZZZ", "unknown.gba") is None


def test_thumbnail_url_escapes_names():
    url = artwork.thumbnail_url("Zelda: A/B & C", "boxart")
    assert url.endswith("/Named_Boxarts/Zelda_%20A_B%20_%20C.png")


def test_styles_fall_back_when_art_missing():
    found = artwork.Artwork(images={"boxart": Image.new("RGB", (512, 512), "red")})
    assert artwork.available(artwork.ICON_STYLES, found) == ["boxart-full", "boxart", "generated"]
    assert artwork.available(artwork.BANNER_STYLES, found) == ["boxart", "generated"]
    icon, banner = artwork.default_art(found, "Game")
    assert icon.size == (192, 192)
    assert banner.size == art.BANNER_SIZE
    # asking for a style without its artwork yields generated art, not an error
    assert artwork.render_banner("logo", artwork.Artwork(), "Game").size == art.BANNER_SIZE


def test_siblings_are_other_regions_of_the_same_game():
    db = artwork.ReleaseDatabase(DAT)
    # AMTE / AMTP: same serial family, so USA and Europe are the same game
    assert db.siblings("Metroid Fusion (USA)") == ["Metroid Fusion (Europe) (En,Fr,De,Es,It)"]
    assert "Pokemon - Emerald Version (USA, Europe)" in db.siblings("Pokemon - Emerald Version (USA, Europe) (Beta)")
    assert "Metroid Fusion (USA)" not in db.siblings("Pokemon - Emerald Version (USA, Europe)")


def test_thumbnails_come_from_github_first():
    urls = artwork.thumbnail_urls("Metroid Fusion (USA)", "title", "Nintendo - Game Boy Advance")
    assert urls[0] == ("https://raw.githubusercontent.com/libretro-thumbnails/Nintendo_-_Game_Boy_Advance"
                       "/master/Named_Titles/Metroid%20Fusion%20%28USA%29.png")
    assert urls[1].startswith("https://thumbnails.libretro.com/Nintendo%20-%20Game%20Boy%20Advance/")


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (8, 8), "blue").save(out, "PNG")
    return out.getvalue()


def test_link_files_are_followed_once(monkeypatch):
    png = _png()
    asked = []

    def get(url, etag=None):
        asked.append(url)
        if url.endswith("/Game%20%28USA%29.png"):
            return b"Game (Europe).png", None
        if url.endswith("/Game%20%28Europe%29.png"):
            return png, "e1"
        if url.endswith("/Loop.png"):
            return b"Loop.png", None
        return None, None

    monkeypatch.setattr(artwork, "conditional_get", get)
    assert artwork.thumbnail_get("https://x/Named_Logos/Game%20%28USA%29.png") == (png, "e1")
    assert asked[-1] == "https://x/Named_Logos/Game%20%28Europe%29.png"
    assert artwork.thumbnail_get("https://x/Named_Logos/Loop.png") == (None, None)


def test_fetch_image_falls_back_to_the_thumbnail_server(tmp_path, monkeypatch):
    png = _png()
    asked = []

    def get(url, etag=None):
        asked.append(url)
        return (png, None) if "thumbnails.libretro.com" in url else (None, None)

    monkeypatch.setattr(artwork, "_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(artwork, "conditional_get", get)
    img = artwork.fetch_image("Some Game (USA)", "boxart")
    assert img is not None and img.size == (8, 8)
    assert "githubusercontent" in asked[0] and "thumbnails.libretro.com" in asked[1]
