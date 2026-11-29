import os
from setuptools import setup, find_namespace_packages

_here = os.path.abspath(os.path.dirname(__file__))
with open(os.path.join(_here, "cli_anything/mitti/README.md"), encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="cli-anything-mitti",
    version="1.0.0",
    description="cli-anything harness for Mitti (app.mitti.com): read-only training, inductions and org data",
    long_description=long_description,
    long_description_content_type="text/markdown",
    python_requires=">=3.10",
    packages=find_namespace_packages(include=["cli_anything.*"]),
    package_data={"cli_anything.mitti": ["skills/SKILL.md", "README.md", "data/*.json"]},
    install_requires=["click>=8.0", "requests>=2.28", "prompt-toolkit>=3.0", "openpyxl>=3.1"],
    extras_require={"dev": ["pytest>=7.0"]},
    entry_points={"console_scripts": ["cli-anything-mitti=cli_anything.mitti.mitti_cli:main", "mitti=cli_anything.mitti.mitti_cli:main"]},
)
