import csv
import datetime
import os
import time

import cv2
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from std_msgs.msg import Int64

from smartclass_msgs.msg import FrameCv


class FramePublisher(Node):
    """
    Node sumber frame untuk pengujian.

    Fungsi utama:
    1. Membaca video pengujian.
    2. Mengubah ukuran frame sesuai payload.
    3. Membuat Frame_Sequence.
    4. Mengubah frame OpenCV menjadi ROS message.
    5. Mencatat T_in tepat sebelum frame dipublikasikan.
    6. Menerbitkan FrameCv ke /cv/frame.
    7. Mencatat frame yang dikirim ke sent.csv.
    """

    def __init__(self):
        super().__init__("frame_node")

        self.read_parameters()
        self.validate_configuration()
        self.create_sent_file()
        self.create_publishers()
        self.open_video()

        # Nomor frame dimulai dari 1.
        self.frame_sequence = 1
        self.frame_sampling = 1

        # Timer mengikuti FPS pengujian.
        self.timer = self.create_timer(
            1.0 / self.fps,
            self.publish_frame
        )

        self.print_configuration()

    # =========================================================
    # 1. MEMBACA PARAMETER
    # =========================================================

    def read_parameters(self):
        """
        Membaca parameter skenario dari
        experiment.launch.py.
        """

        self.fps = int(
            self.declare_parameter(
                "fps",
                20
            ).value
        )

        self.queue = int(
            self.declare_parameter(
                "queue",
                5
            ).value
        )

        self.payload = str(
            self.declare_parameter(
                "payload",
                "1MP"
            ).value
        )

        self.scenario_id = int(
            self.declare_parameter(
                "scenario_id",
                1
            ).value
        )

        self.architecture = str(
            self.declare_parameter(
                "architecture",
                "sequential"
            ).value
        ).lower()

        self.node_count = int(
            self.declare_parameter(
                "node_count",
                2
            ).value
        )

        self.repeat = int(
            self.declare_parameter(
                "repeat",
                1
            ).value
        )

        self.result_dir = str(
            self.declare_parameter(
                "result_dir",
                os.path.expanduser(
                    "~/smartclass_results/raw"
                )
            ).value
        )

    # =========================================================
    # 2. VALIDASI KONFIGURASI
    # =========================================================

    def validate_configuration(self):
        """
        Memastikan parameter frame_node sesuai
        dengan konfigurasi penelitian.
        """

        if self.fps not in [20, 30, 40]:
            raise ValueError(
                "fps harus 20, 30, atau 40"
            )

        if self.queue not in [5, 10, 20]:
            raise ValueError(
                "queue harus 5, 10, atau 20"
            )

        if self.payload not in [
            "1MP",
            "12MP"
        ]:
            raise ValueError(
                "payload harus 1MP atau 12MP"
            )

        if self.architecture not in [
            "sequential",
            "parallel"
        ]:
            raise ValueError(
                "architecture harus sequential "
                "atau parallel"
            )

        if self.node_count not in [
            2,
            3,
            4
        ]:
            raise ValueError(
                "node_count harus 2, 3, atau 4"
            )

        if self.repeat not in [
            1,
            2,
            3
        ]:
            raise ValueError(
                "repeat harus 1, 2, atau 3"
            )

    # =========================================================
    # 3. MEMBUAT FILE SENT
    # =========================================================

    def create_sent_file(self):
        """
        Membuat file sent.csv.

        File ini digunakan untuk menghitung
        Total_Frame_Dikirim berdasarkan
        Frame_Sequence unik.
        """

        os.makedirs(
            self.result_dir,
            exist_ok=True
        )

        base_name = (
            f"{self.scenario_id:03d}_"
            f"{self.architecture}_"
            f"{self.payload}_"
            f"{self.fps}fps_"
            f"q{self.queue}_"
            f"{self.node_count}node_"
            f"r{self.repeat}"
        )

        self.sent_csv_path = os.path.join(
            self.result_dir,
            base_name + "_sent.csv"
        )

        with open(
            self.sent_csv_path,
            mode="w",
            newline=""
        ) as file:

            writer = csv.writer(file)

            writer.writerow([
                "Timestamp_System",
                "Frame_Sequence",
                "T_in",
                "Status"
            ])

    # =========================================================
    # 4. MEMBUAT PUBLISHER
    # =========================================================

    def create_publishers(self):
        """
        Membuat publisher utama /cv/frame
        dan publisher /cv/stream.
        """

        self.pub_frame = self.create_publisher(
            FrameCv,
            "/cv/frame",
            self.queue
        )

        self.pub_stream = self.create_publisher(
            Int64,
            "/cv/stream",
            self.queue
        )

        self.bridge = CvBridge()

    # =========================================================
    # 5. MEMBUKA VIDEO
    # =========================================================

    def open_video(self):
        """
        Membuka video sumber pengujian.
        """

        self.video_path = os.path.expanduser(
            "~/smartclass_ws/test_video.mp4"
        )

        self.cap = cv2.VideoCapture(
            self.video_path
        )

        if not self.cap.isOpened():

            raise RuntimeError(
                f"Video tidak dapat dibuka: "
                f"{self.video_path}"
            )

    # =========================================================
    # 6. MENGATUR PAYLOAD
    # =========================================================

    def resize_payload(self, frame):
        """
        Mengubah ukuran frame sesuai payload.

        1MP  = 1280 x 720
             = 921.600 pixel ≈ 0,92 MP

        12MP = 4000 x 3000
             = 12.000.000 pixel
        """

        if self.payload == "1MP":

            return cv2.resize(
                frame,
                (1280, 720)
            )

        return cv2.resize(
            frame,
            (4000, 3000)
        )

    # =========================================================
    # 7. MEMBACA FRAME VIDEO
    # =========================================================

    def read_video_frame(self):
        """
        Membaca satu frame.

        Jika video sudah habis,
        video diulang kembali dari awal.
        """

        ret, frame = self.cap.read()

        if not ret:

            self.cap.set(
                cv2.CAP_PROP_POS_FRAMES,
                0
            )

            ret, frame = self.cap.read()

        if not ret:
            return None

        return frame

    # =========================================================
    # 8. MEMBUAT ROS MESSAGE
    # =========================================================

    def create_frame_message(self, frame):
        """
        Membuat FrameCv.

        Konversi OpenCV -> ROS Image dilakukan
        SEBELUM pencatatan T_in.

        T_in belum diisi di fungsi ini.
        """

        msg = FrameCv()

        msg.frame_image = (
            self.bridge.cv2_to_imgmsg(
                frame,
                encoding="bgr8"
            )
        )

        msg.camera_id = "1"

        msg.frame_sequence.data = (
            self.frame_sequence
        )

        msg.frame_sampling.data = (
            self.frame_sampling
        )

        current_time = (
            datetime.datetime.now()
        )

        msg.frame_id = (
            current_time.strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            +
            f".{current_time.microsecond // 1000:03d}"
        )

        return msg

    # =========================================================
    # 9. MENULIS FRAME SENT
    # =========================================================

    def write_sent_result(
        self,
        timestamp_system,
        t_in
    ):
        """
        Mencatat frame yang telah dipublikasikan
        ke sent.csv.
        """

        with open(
            self.sent_csv_path,
            mode="a",
            newline=""
        ) as file:

            writer = csv.writer(file)

            writer.writerow([
                timestamp_system,
                self.frame_sequence,
                round(t_in, 6),
                "FRAME_SENT"
            ])

    # =========================================================
    # 10. PUBLIKASI FRAME
    # =========================================================

    def publish_frame(self):
        """
        Proses utama publikasi:

        1. Membaca frame video.
        2. Resize sesuai payload.
        3. Konversi menjadi ROS message.
        4. Mencatat T_in.
        5. Memasukkan T_in ke message.
        6. Publish frame.
        7. Mencatat FRAME_SENT.
        8. Menambah Frame_Sequence.
        """

        frame = self.read_video_frame()

        if frame is None:

            self.get_logger().warning(
                "Gagal membaca frame video."
            )

            return

        # Resize dilakukan sebelum T_in.
        frame = self.resize_payload(
            frame
        )

        # Konversi citra ke ROS message
        # juga dilakukan sebelum T_in.
        msg = self.create_frame_message(
            frame
        )

        # -----------------------------------------------------
        # TITIK AWAL PENGUKURAN
        # -----------------------------------------------------
        #
        # T_in dicatat tepat sebelum publish.
        #
        # Dengan demikian proses baca video,
        # resize, dan konversi citra tidak masuk
        # ke End-to-End Delay.
        # -----------------------------------------------------

        t_in = float(
            time.time()
        )

        msg.t_in = t_in

        stream_msg = Int64()

        stream_msg.data = (
            self.frame_sequence
        )

        # Publish frame ke pipeline.
        self.pub_frame.publish(
            msg
        )

        self.pub_stream.publish(
            stream_msg
        )

        timestamp_system = (
            datetime.datetime.now()
            .strftime(
                "%H:%M:%S.%f"
            )
        )

        # Catat frame yang telah dikirim.
        self.write_sent_result(
            timestamp_system,
            t_in
        )

        self.get_logger().info(
            f"FRAME_SENT | "
            f"Frame={self.frame_sequence}"
        )

        self.frame_sequence += 1
        self.frame_sampling += 1

    # =========================================================
    # 11. MENAMPILKAN KONFIGURASI
    # =========================================================

    def print_configuration(self):
        """
        Menampilkan konfigurasi frame_node
        pada terminal/log.
        """

        self.get_logger().info(
            f"Frame Node aktif | "
            f"Scenario={self.scenario_id} | "
            f"Architecture={self.architecture} | "
            f"Payload={self.payload} | "
            f"FPS={self.fps} | "
            f"Queue={self.queue} | "
            f"Node={self.node_count} | "
            f"Repeat={self.repeat}"
        )

        self.get_logger().info(
            f"Video={self.video_path}"
        )

        self.get_logger().info(
            f"Sent CSV="
            f"{self.sent_csv_path}"
        )

    # =========================================================
    # 12. MENUTUP VIDEO
    # =========================================================

    def destroy_node(self):
        """
        Menutup VideoCapture ketika
        frame_node dihentikan.
        """

        if (
            hasattr(self, "cap")
            and self.cap.isOpened()
        ):
            self.cap.release()

        super().destroy_node()


def main(args=None):
    """
    Menjalankan frame_node.
    """

    rclpy.init(args=args)

    node = FramePublisher()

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