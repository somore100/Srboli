# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""curl_cffi lets yt-dlp pose as a web browser. It is not built here: its makers
publish a ready wheel for 64-bit Android, and 32-bit phones have to do without."""
from pythonforandroid.logger import info
from pythonforandroid.recipe import PyProjectRecipe


class CurlCffiRecipe(PyProjectRecipe):
    name = "curl_cffi"
    version = "0.17.1"
    url = None
    depends = ["python3", "cffi"]

    def build_arch(self, arch):
        if arch.arch != "arm64-v8a":
            info("curl_cffi: no wheel for {}, leaving it out".format(arch.arch))
            return
        # only the ready wheel: there is no source to fall back on
        if not self.install_prebuilt_wheel(arch):
            raise RuntimeError("curl_cffi: could not install the ready wheel")


recipe = CurlCffiRecipe()
