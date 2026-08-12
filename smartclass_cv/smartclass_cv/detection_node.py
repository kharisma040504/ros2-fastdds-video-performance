import rclpy
from rclpy.node import Node

from smartclass_msgs.msg import FrameCv, BondingBoxCv


class DetectionNode(Node):
    """
    Node untuk proses detection.

    Fungsi utama:
    1. Menerima FrameCv dari input_topic.
    2. Membuat hasil detection dalam BondingBoxCv.
    3. Mempertahankan Frame_Sequence dari frame sumber.
    4. Menerbitkan hasil detection.
    5. Hanya meneruskan frame ke node berikutnya
       jika arsitektur sequential.
    """

    def __init__(self):
        super().__init__("detection_node")

        self.read_parameters()
        self.create_publishers_and_subscription()
        self.print_configuration()

    def read_parameters(self):
        """
        Membaca parameter node dari experiment.launch.py.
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
                "/cv/frame"
            ).value
        )

        self.forward_topic = str(
            self.declare_parameter(
                "forward_topic",
                "/cv/frame_detection"
            ).value
        )

    def create_publishers_and_subscription(self):
        """
        Membuat subscriber input frame,
        publisher hasil detection,
        dan publisher forward untuk sequential.
        """

        self.sub = self.create_subscription(
            FrameCv,
            self.input_topic,
            self.callback,
            self.queue
        )

        self.pub_result = self.create_publisher(
            BondingBoxCv,
            "/cv/bondingbox/person",
            self.queue
        )

        self.pub_forward = self.create_publisher(
            FrameCv,
            self.forward_topic,
            self.queue
        )

    def create_result_message(self, msg):
        """
        Membuat hasil detection dengan Frame_Sequence
        yang sama dengan frame sumber.
        """

        result_msg = BondingBoxCv()

        result_msg.frame_id = msg.frame_id
        result_msg.frame_sequence = msg.frame_sequence
        result_msg.frame_sampling = msg.frame_sampling

        result_msg.name = "detection"
        result_msg.label = "dummy_person"
        result_msg.confident_level = 0.99

        return result_msg

    def forward_frame_if_sequential(self, msg):
        """
        Sequential:
            frame diteruskan ke recognition_node.

        Parallel:
            frame tidak diteruskan karena recognition_node
            menerima /cv/frame langsung dari frame_node.
        """

        if self.architecture == "sequential":
            self.pub_forward.publish(msg)

    def callback(self, msg: FrameCv):
        """
        Callback utama saat frame diterima.
        """

        result_msg = self.create_result_message(msg)

        # Mengirim hasil detection.
        self.pub_result.publish(result_msg)

        # Forward hanya untuk sequential.
        self.forward_frame_if_sequential(msg)

        self.get_logger().info(
            f"Detection proses | "
            f"Frame={msg.frame_sequence.data}"
        )

    def print_configuration(self):
        """
        Menampilkan konfigurasi node saat mulai.
        """

        self.get_logger().info(
            f"Detection Node aktif | "
            f"Architecture={self.architecture} | "
            f"Input={self.input_topic} | "
            f"Forward={self.forward_topic} | "
            f"Queue={self.queue}"
        )


def main(args=None):
    rclpy.init(args=args)

    node = DetectionNode()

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