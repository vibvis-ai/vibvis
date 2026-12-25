# Components and distribution

The source distribution uses Apache-2.0. It contains original code, tests and procedural fixture definitions. The lock lists PyPI URLs, exact versions and hashes. Dependency wheels, system codecs, generated clips and model weights are excluded.

| Direct dependency | Locked version | Upstream licensing reference |
| --- | --- | --- |
| NumPy | 2.2.6 | [BSD-3-Clause and bundled notices](https://pypi.org/project/numpy/2.2.6/) |
| opencv-python-headless | 4.12.0.88 | [Packaging, OpenCV and third-party notices](https://pypi.org/project/opencv-python-headless/4.12.0.88/) |
| Pydantic | 2.14.4 | [MIT](https://pypi.org/project/pydantic/2.14.4/) |
| scikit-image | 0.25.2 | [BSD and file-specific terms](https://pypi.org/project/scikit-image/0.25.2/) |

FFmpeg and ffprobe are external executables. Consult [FFmpeg licensing](https://ffmpeg.org/legal.html) for your build, especially when enabling libx264. The Python wheel does not bundle these executables. Review all bundled library terms before distributing a combined environment.

The fixture manifest grants local evaluation by default. Source licensing does not grant rights to external footage, provider outputs, trademarks or generated reports. Separate authorization is needed for uploading or publishing media.
