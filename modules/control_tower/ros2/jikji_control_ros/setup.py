from setuptools import find_packages, setup

package_name = "jikji_control_ros"

setup(
    name=package_name,
    version="1.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Team 6 JIKJI",
    maintainer_email="team6@jikji.local",
    description="Tier-1 ROS 2 single-window control tower bridge for Team 6 JIKJI.",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "control_tower_node = jikji_control_ros.control_tower_node:main",
        ],
    },
)
