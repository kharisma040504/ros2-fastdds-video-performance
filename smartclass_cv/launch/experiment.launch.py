from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch.conditions import IfCondition
from launch_ros.actions import Node
import os


def generate_launch_description():

    # =========================================================
    # LAUNCH CONFIGURATION
    # =========================================================

    architecture = LaunchConfiguration("architecture")
    node_count = LaunchConfiguration("node_count")
    fps = LaunchConfiguration("fps")
    queue = LaunchConfiguration("queue")
    payload = LaunchConfiguration("payload")
    scenario_id = LaunchConfiguration("scenario_id")
    repeat = LaunchConfiguration("repeat")
    result_dir = LaunchConfiguration("result_dir")

    # Kondisi jumlah node aktif.
    node_ge_3 = PythonExpression([
        node_count,
        " >= 3"
    ])

    node_ge_4 = PythonExpression([
        node_count,
        " >= 4"
    ])

    # =========================================================
    # LAUNCH DESCRIPTION
    # =========================================================

    return LaunchDescription([

        # -----------------------------------------------------
        # ARGUMENT
        # -----------------------------------------------------

        DeclareLaunchArgument(
            "architecture",
            default_value="sequential"
        ),

        DeclareLaunchArgument(
            "node_count",
            default_value="2"
        ),

        DeclareLaunchArgument(
            "fps",
            default_value="20"
        ),

        DeclareLaunchArgument(
            "queue",
            default_value="5"
        ),

        DeclareLaunchArgument(
            "payload",
            default_value="1MP"
        ),

        DeclareLaunchArgument(
            "scenario_id",
            default_value="1"
        ),

        DeclareLaunchArgument(
            "repeat",
            default_value="1"
        ),

        DeclareLaunchArgument(
            "result_dir",
            default_value=os.path.expanduser(
                "~/smartclass_results/raw"
            )
        ),

        # =====================================================
        # FRAME NODE
        # =====================================================

        Node(
            package="smartclass_cv",
            executable="frame_node",
            name="frame_node",
            output="screen",

            parameters=[{
                "fps": fps,
                "queue": queue,
                "payload": payload,
                "scenario_id": scenario_id,
                "architecture": architecture,
                "node_count": node_count,

                # PENTING:
                # repeat diteruskan dari run_experiment.py
                "repeat": repeat,

                "result_dir": result_dir,
            }],
        ),

        # =====================================================
        # DETECTION NODE
        # =====================================================

        Node(
            package="smartclass_cv",
            executable="detection_node",
            name="detection_node",
            output="screen",

            parameters=[{
                "architecture": architecture,
                "queue": queue,

                # Sequential dan Parallel sama-sama
                # menerima frame awal di detection.
                "input_topic": "/cv/frame",

                "forward_topic": "/cv/frame_detection",
            }],
        ),

        # =====================================================
        # RECOGNITION NODE
        # =====================================================

        Node(
            package="smartclass_cv",
            executable="recognition_node",
            name="recognition_node",
            output="screen",

            parameters=[{
                "architecture": architecture,
                "queue": queue,

                # Parallel:
                # langsung menerima /cv/frame.
                #
                # Sequential:
                # menerima output detection.
                "input_topic": PythonExpression([
                    "'/cv/frame' if '",
                    architecture,
                    "' == 'parallel' "
                    "else '/cv/frame_detection'"
                ]),

                "forward_topic": "/cv/frame_recognition",
            }],
        ),

        # =====================================================
        # EXPRESSION NODE
        # Aktif jika node_count >= 3
        # =====================================================

        Node(
            package="smartclass_cv",
            executable="expression_node",
            name="expression_node",
            output="screen",

            condition=IfCondition(
                node_ge_3
            ),

            parameters=[{
                "architecture": architecture,
                "queue": queue,

                # Parallel:
                # langsung menerima /cv/frame.
                #
                # Sequential:
                # menerima output recognition.
                "input_topic": PythonExpression([
                    "'/cv/frame' if '",
                    architecture,
                    "' == 'parallel' "
                    "else '/cv/frame_recognition'"
                ]),

                "forward_topic": "/cv/frame_expression",
            }],
        ),

        # =====================================================
        # ACTIVITY NODE
        # Aktif jika node_count >= 4
        # =====================================================

        Node(
            package="smartclass_cv",
            executable="activity_node",
            name="activity_node",
            output="screen",

            condition=IfCondition(
                node_ge_4
            ),

            parameters=[{
                "architecture": architecture,
                "queue": queue,

                # Parallel:
                # langsung menerima /cv/frame.
                #
                # Sequential:
                # menerima output expression.
                "input_topic": PythonExpression([
                    "'/cv/frame' if '",
                    architecture,
                    "' == 'parallel' "
                    "else '/cv/frame_expression'"
                ]),
            }],
        ),

        # =====================================================
        # MERGE NODE
        # =====================================================

        Node(
            package="smartclass_cv",
            executable="merge_node",
            name="merge_node",
            output="screen",

            parameters=[{
                "queue": queue,
                "scenario_id": scenario_id,
                "architecture": architecture,
                "fps": fps,
                "payload": payload,
                "node_count": node_count,

                # PENTING:
                # repeat diteruskan agar nama file
                # r1 / r2 / r3 berbeda.
                "repeat": repeat,

                "result_dir": result_dir,
            }],
        ),
    ])