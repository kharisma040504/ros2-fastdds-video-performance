import rclpy
from rclpy.node import Node

from smartclass_msgs.msg import FrameCv, BondingBoxCv


class ActivityNode(Node):
    """
    Node untuk proses activity.

    Fungsi utama:
    1. Menerima FrameCv.
    2. Membuat hasil activity.
    3. Mempertahankan Frame_Sequence.
    4. Menerbitkan hasil activity.

    Activity merupakan node analisis terakhir
    pada sequential 4 node, sehingga tidak
    mempunyai forward_topic.
    """

    def __init__(self):
        super().__init__("activity_node")

        self.read_parameters()
        self.create_publisher_and_subscription()
        self.print_configuration()

    def read_parameters(self):
        """
        Membaca parameter node dari launch.
        """

        self.queue = int(
            self.declare_parameter(
                "queue",
                5
            ).value
        )

        self.architecture = str(
            self.declare_parameter(
                "architecture",
                "sequential"
            ).value
        ).lower()

        self.input_topic = str(
            self.declare_parameter(
                "input_topic",
                "/cv/frame_expression"
            ).value
        )

    def create_publisher_and_subscription(self):
        """
        Membuat subscriber frame dan
        publisher hasil activity.
        """

        self.sub = self.create_subscription(
            FrameCv,
            self.input_topic,
            self.callback,
            self.queue
        )

        self.pub_result = self.create_publisher(
            BondingBoxCv,
            "/cv/bondingbox/activity",
            self.queue
        )

    def create_result_message(self, msg):
        """
        Membuat hasil activity dengan Frame_Sequence
        yang sama dengan frame sumber.
        """

        result_msg = BondingBoxCv()

        result_msg.frame_id = msg.frame_id
        result_msg.frame_sequence = msg.frame_sequence
        result_msg.frame_sampling = msg.frame_sampling

        result_msg.name = "activity"
        result_msg.label = "dummy_writing"
        result_msg.confident_level = 0.99

        return result_msg

    def callback(self, msg: FrameCv):
        """
        Callback utama activity.
        """

        result_msg = self.create_result_message(msg)

        self.pub_result.publish(result_msg)

        self.get_logger().info(
            f"Activity proses | "
            f"Frame={msg.frame_sequence.data}"
        )

    def print_configuration(self):
        """
        Menampilkan konfigurasi activity_node.
        """

        self.get_logger().info(
            f"Activity Node aktif | "
            f"Architecture={self.architecture} | "
            f"Input={self.input_topic} | "
            f"Queue={self.queue}"
        )


def main(args=None):
    rclpy.init(args=args)

    node = ActivityNode()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()