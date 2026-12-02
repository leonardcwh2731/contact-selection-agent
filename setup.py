"""Shim for older pip/setuptools editable installs. Metadata lives in pyproject.toml."""
from setuptools import find_packages, setup

setup(
    name="contact-selection-agent",
    package_dir={"": "src"},
    packages=find_packages("src"),
)
