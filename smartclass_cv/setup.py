import os
from glob import glob
from setuptools import find_packages, setup

package_name = 'smartclass_cv'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'),
         glob('launch/*.launch.py')),
    ],
    package_data={'': ['py.typed']},
    install_requires=[
        'setuptools',
        'torch',
        'ultralytics',
    ],
    zip_safe=True,
    maintainer='agung',
    maintainer_email='agung@todo.todo',
    description='ROS2 Smartclass Delay Benchmark',
    license='Apache-2.0',
    extras_require={
        'test': ['pytest'],
    },
    entry_points={
        'console_scripts': [
            'frame_node = smartclass_cv.frame_node:main',
            'detection_node = smartclass_cv.detection_node:main',
            'recognition_node = smartclass_cv.recognition_node:main',
            'expression_node = smartclass_cv.expression_node:main',
            'activity_node = smartclass_cv.activity_node:main',
            'merge_node = smartclass_cv.merge_node:main',
            # dipakai kalau memang masih diperlukan
            'activate = smartclass_cv.wakeon_node:main',
        ],
    },
)