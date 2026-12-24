from setuptools import find_packages, setup

# pyproject.toml is what pip reads. This repeats the basics for setuptools older than 61.
setup(name="opportunity-radar", version="0.2.0", package_dir={"": "src"}, packages=find_packages("src"),
      package_data={"opportunity_radar": ["examples/*.json"]},
      entry_points={"console_scripts": ["opportunity-radar=opportunity_radar.cli:main"]})
