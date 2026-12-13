from setuptools import find_packages, setup
setup(name="opportunity-radar", version="0.1.0", package_dir={"": "src"}, packages=find_packages("src"), entry_points={"console_scripts": ["opportunity-radar=opportunity_radar.cli:main"]})
