"""Compress opaque loading art, preserving its dimensions and all alpha values."""

from io import BytesIO
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image


def encode_opaque(image, source):
    if image.getchannel('A').getextrema() != (255, 255):
        return None, None

    bundled = Path('D:/APDC_ArtTools/directxtex-may2026/texconv.exe')
    converter = shutil.which('texconv') or (bundled if bundled.is_file() else None)
    if converter:
        with TemporaryDirectory(prefix='apdc-loading-bc1-') as folder:
            subprocess.run([converter, '-f', 'BC1_UNORM', '-m', '1', '-o', folder, source],
                           check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            encoded = (Path(folder) / (source.stem + '.dds')).read_bytes()
    else:
        stream = BytesIO()
        image.convert('RGB').save(stream, format='DDS', pixel_format='DXT1')
        encoded = stream.getvalue()
    assert encoded[84:88] == b'DXT1'
    with Image.open(BytesIO(encoded)) as texture:
        result = texture.convert('RGBA')
    assert result.size == image.size and result.getchannel('A').getextrema() == (255, 255)
    source = np.asarray(image, dtype=np.int16)[..., :3]
    error = source - np.asarray(result, dtype=np.int16)[..., :3]
    mse = float(np.mean(error.astype(np.float32) ** 2))
    abs_error = np.abs(error)
    dark = source.max(axis=-1) < 48
    metrics = {
        'psnr_db': round(10 * math.log10(255 ** 2 / mse), 3) if mse else None,
        'p99_max_channel_error': int(np.percentile(abs_error.max(axis=-1), 99)),
        'dark_mean_channel_error': round(float(abs_error[dark].mean()), 3) if dark.any() else 0,
    }
    # Keep the original when a screen has poor color fidelity in BC1.
    if (metrics['psnr_db'] is not None and metrics['psnr_db'] < 35
            or metrics['p99_max_channel_error'] > 20
            or metrics['dark_mean_channel_error'] > 2.75):
        return None, metrics
    return encoded, metrics
