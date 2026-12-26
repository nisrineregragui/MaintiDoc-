import io

import pytest
from PIL import Image

from maintidoc.ranking import fuse
from maintidoc.vision import MAX_BYTES, BadImage, open_photo


def fichier(size=(400, 300), fmt="JPEG", **kw):
    b = io.BytesIO()
    Image.new("RGB", size, "gray").save(b, fmt, **kw)
    return b.getvalue()


def test_photo_reduite_et_sans_metadonnees():
    exif = Image.Exif()
    exif[0x010F] = "marque"
    img = open_photo(fichier((3000, 2000), exif=exif))
    assert max(img.size) == 1600 and not img.getexif()


@pytest.mark.parametrize("data", [b"pas une image", b"", fichier((20, 20)), fichier(fmt="GIF"), b"x" * (MAX_BYTES + 1)])
def test_fichiers_refuses(data):
    with pytest.raises(BadImage):
        open_photo(data)


def test_fusion_favorise_les_accords():
    assert fuse([["a", "b", "c"], ["b", "d"]])[0] == "b"
    assert fuse([[], ["x"]]) == ["x"]
