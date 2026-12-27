from setuptools import find_packages, setup

package_name = "jikji_runtime_ros"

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
    description="Tier-2 real-time ROS 2 runtime wrapper for JIKJI Robot Runtime.",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "runtime_node = jikji_runtime_ros.runtime_node:main",
        ],
    },
)
