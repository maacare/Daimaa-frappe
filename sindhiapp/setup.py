from setuptools import setup, find_packages

with open("requirements.txt") as f:
	install_requires = f.read().strip().split("\n")

# get version from __version__ variable in sindhiapp/__init__.py
from sindhiapp import __version__ as version

setup(
	name="sindhiapp",
	version=version,
	description="React App",
	author="Akshat Sharma",
	author_email="akshat@katsamsoft.com",
	packages=find_packages(),
	zip_safe=False,
	include_package_data=True,
	install_requires=install_requires
)
