from glob import glob
from setuptools import find_packages, setup

package_name = "jikji_bringup"

setup(
    name=package_name,
    version="1.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
        (f"share/{package_name}/launch", glob("launch/*.launch.py")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Team 6 JIKJI",
    maintainer_email="team6@jikji.local",
    description="Unified host x mode ROS 2 launch package for Team 6 JIKJI.",
    license="Apache-2.0",
)
