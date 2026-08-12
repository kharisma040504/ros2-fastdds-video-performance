import rclpy
from rclpy.node import Node

from smartclass_msgs.msg import FrameCv, BondingBoxCv


class ExpressionNode(Node):
    """
    Node untuk proses expression.

    Fungsi utama:
    1. Menerima FrameCv.
    2. Membuat hasil expression.
    3. Mempertahankan Frame_Sequence.
    4. Menerbitkan hasil expression.
    5. Meneruskan frame ke activity hanya pada sequential.
    """

    def __init__(self):
        super().__init__("expression_node")

        self.read_parameters()
        self.create_publishers_and_subscription()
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
                "/cv/frame_recognition"
            ).value
        )

        self.forward_topic = str(
            self.declare_parameter(
                "forward_topic",
                "/cv/frame_expression"
            ).value
        )

    def create_publishers_and_subscription(self):
        """
        Membuat subscriber dan publisher expression.
        """

        self.sub = self.create_subscription(
            FrameCv,
            self.input_topic,
            self.callback,
            self.queue
        )

        self.pub_result = self.create_publisher(
            BondingBoxCv,
            "/cv/bondingbox/face_emotion",
            self.queue
        )

        self.pub_forward = self.create_publisher(
            FrameCv,
            self.forward_topic,
            self.queue
        )

    def create_result_message(self, msg):
        """
        Membuat hasil expression dan mempertahankan
        Frame_Sequence dari frame sumber.
        """

        result_msg = BondingBoxCv()

        result_msg.frame_id = msg.frame_id
        result_msg.frame_sequence = msg.frame_sequence
        result_msg.frame_sampling = msg.frame_sampling

        result_msg.name = "expression"
        result_msg.label = "dummy_happy"
        result_msg.confident_level = 0.99

        return result_msg

    def forward_frame_if_sequential(self, msg):
        """
        Pada sequential, frame diteruskan
        ke activity_node.

        Pada parallel, activity_node menerima
        /cv/frame langsung dari frame_node.
        """

        if self.architecture == "sequential":
            self.pub_forward.publish(msg)

    def callback(self, msg: FrameCv):
        """
        Callback utama expression.
        """

        result_msg = self.create_result_message(msg)

        self.pub_result.publish(result_msg)

        self.forward_frame_if_sequential(msg)

        self.get_logger().info(
            f"Expression proses | "
            f"Frame={msg.frame_sequence.data}"
        )

    def print_configuration(self):
        """
        Menampilkan konfigurasi node.
        """

        self.get_logger().info(
            f"Expression Node aktif | "
            f"Architecture={self.architecture} | "
            f"Input={self.input_topic} | "
            f"Forward={self.forward_topic} | "
            f"Queue={self.queue}"
        )


def main(args=None):
    rclpy.init(args=args)

    node = ExpressionNode()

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