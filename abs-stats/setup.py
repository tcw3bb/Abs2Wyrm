from setuptools import find_packages, setup

setup(
    name="abs-stats",
    version="1.0.0",
    description="Spotify Wrapped-style statistics for Audiobookshelf",
    packages=find_packages(),
    python_requires=">=3.11",
    install_requires=[
        "httpx>=0.25.0",
        "rich>=13.0.0",
        "click>=8.1.0",
        "pydantic>=2.0.0",
    ],
    entry_points={
        "console_scripts": [
            "abs-stats=abs_stats.cli:main",
        ],
    },
)
