"""Prepare the four exact retail Venus firmware properties for a test boot."""
from hashlib import sha256
from pathlib import Path

IMAGE_BYTES = 0x500000
IMAGE_SHA256 = '1611d5f0e8990989dace9c04ec45e248aa0b0c207531faf1867a767e3e91fe23'
FILES = (
    ('river-venus-mdt', 'venus.mdt', 6812, 0,
     '9a9de45a0dbb7f202a7ca47238e8f7ce088e24bfa18d32a89539fd9144e4944d'),
    ('river-venus-segment-2', 'venus.b02', 928492, 0,
     '23c2a7752482d3678e62cc2109dec4cdfd3a942e8d6ca3f12cea9d33ccaab71b'),
    ('river-venus-segment-3', 'venus.b03', 29456, 0x100000,
     '07f99822ed7c4f08a1c03544db5bca679c89aaba2d675c594bf144c32ee0f2b8'),
    ('river-venus-segment-4', 'venus.b04', 32, 0x4ff000,
     '43b09596e1496809aaa964b34c146580f0566c86bc9d7218a1288fd15fb93424'),
)


def stock_properties(stock_directory):
    stock = Path(stock_directory).resolve(strict=True)
    properties = []
    image = bytearray(IMAGE_BYTES)
    for index, (property_name, name, size, offset, digest) in enumerate(FILES):
        path = stock / name
        if path.resolve(strict=True) != path or path.stat().st_size != size:
            raise ValueError(f'Unexpected retail firmware input {name}')
        data = path.read_bytes()
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise ValueError(f'Retail firmware fingerprint mismatch for {name}')
        properties.append((property_name, 0, data))
        if index:
            image[offset:offset + size] = data
    if sha256(image).hexdigest() != IMAGE_SHA256:
        raise ValueError('Assembled firmware differs from the native reserved-memory stager')
    return properties
