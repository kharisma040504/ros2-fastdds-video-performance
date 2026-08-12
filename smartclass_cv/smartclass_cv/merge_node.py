import csv
import datetime
import os
import threading
import time

import psutil
import rclpy
from rclpy.node import Node

from smartclass_msgs.msg import FrameCv, BondingBoxCv


class MergeNode(Node):
    """
    Node penggabungan dan pengukuran performa.

    Mekanisme:

    SEQUENTIAL
    - Frame diproses secara berurutan.
    - Merge hanya menunggu keluaran node aktif terakhir.
    - T_out berasal dari waktu keluaran node terakhir tersebut.

    PARALLEL
    - Semua node aktif menerima frame yang sama.
    - Merge mencocokkan hasil berdasarkan Frame_Sequence.
    - FRAME_SUCCESS hanya terjadi jika seluruh node aktif
      untuk Frame_Sequence tersebut telah menghasilkan output.
    - T_out berasal dari cabang yang selesai paling akhir.
    - Last_Branch dapat berbeda pada setiap frame.

    RESOURCE
    - CPU dan RAM mulai diukur setelah frame pertama diterima.
    - Sampling dilakukan setiap sekitar 1 detik.
    - Sampling tidak bergantung pada FRAME_SUCCESS.
    """

    # =========================================================
    # TOPIC OUTPUT NODE ANALISIS
    # =========================================================

    BRANCH_TOPICS = {
        "detection": "/cv/bondingbox/person",
        "recognition": "/cv/bondingbox/face_identity",
        "expression": "/cv/bondingbox/face_emotion",
        "activity": "/cv/bondingbox/activity",
    }

    def __init__(self):
        super().__init__("merge_node")

        # Membaca konfigurasi pengujian.
        self.read_parameters()

        # Memastikan konfigurasi valid.
        self.validate_configuration()

        # Menentukan node aktif.
        self.active_branches = (
            self.get_active_branches()
        )

        # Menentukan output yang harus ditunggu.
        self.expected_branches = (
            self.get_expected_branches()
        )

        # Menyiapkan penyimpanan data.
        self.initialize_storage()

        # Membuat file hasil.
        self.create_result_files()

        # Membuat subscription ROS 2.
        self.create_subscriptions()

        # Menampilkan konfigurasi.
        self.print_configuration()

    # =========================================================
    # 1. MEMBACA PARAMETER
    # =========================================================

    def read_parameters(self):
        """
        Membaca parameter pengujian dari launch file.
        """

        self.queue = int(
            self.declare_parameter(
                "queue",
                5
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

        self.fps = int(
            self.declare_parameter(
                "fps",
                20
            ).value
        )

        self.payload = str(
            self.declare_parameter(
                "payload",
                "1MP"
            ).value
        )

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
        Memastikan parameter sesuai ruang pengujian.
        """

        if self.architecture not in [
            "sequential",
            "parallel"
        ]:
            raise ValueError(
                "architecture harus "
                "'sequential' atau 'parallel'"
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
    # 3. MENENTUKAN NODE AKTIF
    # =========================================================

    def get_active_branches(self):
        """
        Menentukan node analisis aktif.

        2 node:
        detection + recognition

        3 node:
        detection + recognition + expression

        4 node:
        detection + recognition + expression + activity
        """

        branches = [
            "detection",
            "recognition"
        ]

        if self.node_count >= 3:
            branches.append(
                "expression"
            )

        if self.node_count >= 4:
            branches.append(
                "activity"
            )

        return branches

    # =========================================================
    # 4. MENENTUKAN OUTPUT YANG HARUS DITUNGGU
    # =========================================================

    def get_expected_branches(self):
        """
        Menentukan node yang harus selesai sebelum
        satu frame dinyatakan FRAME_SUCCESS.

        Sequential:
        hanya node aktif terakhir.

        Parallel:
        seluruh node aktif.
        """

        if self.architecture == "parallel":

            return list(
                self.active_branches
            )

        return [
            self.active_branches[-1]
        ]

    # =========================================================
    # 5. MENYIAPKAN PENYIMPANAN
    # =========================================================

    def initialize_storage(self):
        """
        Menyiapkan penyimpanan sementara berdasarkan
        Frame_Sequence.
        """

        # Menyimpan T_in setiap frame.
        self.frame_t_in = {}

        # Menyimpan node yang sudah selesai
        # pada setiap Frame_Sequence.
        self.received_branches = {}

        # Menyimpan waktu kedatangan output
        # setiap node.
        self.branch_arrival_times = {}

        # Mencegah satu Frame_Sequence
        # ditulis lebih dari sekali.
        self.success_sequences = set()

        # Delay FRAME_SUCCESS sebelumnya
        # untuk perhitungan jitter.
        self.previous_delay_ms = None

        # -----------------------------------------------
        # RESOURCE SAMPLING
        # -----------------------------------------------

        # False sampai frame pertama diterima.
        self.resource_sampling_started = False

        # Waktu awal pengukuran resource.
        self.resource_start_monotonic = None

        # Digunakan untuk menghentikan thread
        # secara bersih saat node ditutup.
        self.resource_stop_event = (
            threading.Event()
        )

        # Thread belum dibuat.
        self.resource_thread = None

    # =========================================================
    # 6. MEMBUAT FILE HASIL
    # =========================================================

    def create_result_files(self):
        """
        Membuat:

        result.csv
        - Frame SUCCESS
        - T_in
        - T_out
        - Last_Branch
        - Delay
        - Jitter

        resource.csv
        - CPU
        - RAM
        - waktu sampling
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

        self.result_csv_path = os.path.join(
            self.result_dir,
            base_name + "_result.csv"
        )

        self.resource_csv_path = os.path.join(
            self.result_dir,
            base_name + "_resource.csv"
        )

        # -----------------------------------------------------
        # RESULT CSV
        # -----------------------------------------------------

        with open(
            self.result_csv_path,
            mode="w",
            newline=""
        ) as file:

            writer = csv.writer(
                file
            )

            writer.writerow([
                "Timestamp_System",
                "Frame_Sequence",
                "T_in",
                "T_out",
                "Last_Branch",
                "End_to_End_Delay_ms",
                "Jitter_ms",
                "Status"
            ])

        # -----------------------------------------------------
        # RESOURCE CSV
        # -----------------------------------------------------

        with open(
            self.resource_csv_path,
            mode="w",
            newline=""
        ) as file:

            writer = csv.writer(
                file
            )

            writer.writerow([
                "Timestamp_System",
                "Elapsed_Seconds",
                "CPU_Percent",
                "RAM_Percent"
            ])

    # =========================================================
    # 7. MEMBUAT SUBSCRIPTION
    # =========================================================

    def create_subscriptions(self):
        """
        Membuat subscription ke frame sumber
        dan output node analisis.

        Sequential:
        hanya subscribe output node terakhir.

        Parallel:
        subscribe semua output node aktif.
        """

        self.sub_frame = (
            self.create_subscription(
                FrameCv,
                "/cv/frame",
                self.frame_callback,
                self.queue
            )
        )

        self.branch_subscriptions = []

        for branch_name in (
            self.expected_branches
        ):

            topic = self.BRANCH_TOPICS[
                branch_name
            ]

            subscription = (
                self.create_subscription(
                    BondingBoxCv,
                    topic,
                    lambda msg,
                    branch=branch_name:
                        self.branch_callback(
                            msg,
                            branch
                        ),
                    self.queue
                )
            )

            self.branch_subscriptions.append(
                subscription
            )

    # =========================================================
    # 8. CALLBACK FRAME SUMBER
    # =========================================================

    def frame_callback(
        self,
        msg: FrameCv
    ):
        """
        Menerima frame sumber dan menyimpan T_in.

        Pada frame pertama:
        sampling CPU/RAM mulai dijalankan.

        Frame yang belum lengkap tetap disimpan
        selama run berlangsung.
        """

        seq = int(
            msg.frame_sequence.data
        )

        if seq in self.success_sequences:
            return

        # -----------------------------------------------
        # MULAI RESOURCE SAMPLING
        # -----------------------------------------------

        self.start_resource_sampling_if_needed()

        # -----------------------------------------------
        # SIMPAN T_IN
        # -----------------------------------------------

        self.frame_t_in[seq] = float(
            msg.t_in
        )

        # Jika output cabang datang lebih dahulu,
        # coba finalisasi kembali.
        self.try_finalize_frame(
            seq
        )

    # =========================================================
    # 9. CALLBACK HASIL NODE
    # =========================================================

    def branch_callback(
        self,
        msg: BondingBoxCv,
        branch_name: str
    ):
        """
        Menerima hasil salah satu node analisis
        dan mencocokkannya berdasarkan Frame_Sequence.
        """

        seq = int(
            msg.frame_sequence.data
        )

        if seq in self.success_sequences:
            return

        self.save_branch_arrival(
            seq,
            branch_name
        )

        self.try_finalize_frame(
            seq
        )

    # =========================================================
    # 10. MENYIMPAN WAKTU KEDATANGAN CABANG
    # =========================================================

    def save_branch_arrival(
        self,
        seq,
        branch_name
    ):
        """
        Menyimpan nama cabang yang selesai dan
        waktu kedatangan outputnya.

        Output duplikat dari cabang yang sama
        untuk Frame_Sequence yang sama diabaikan.
        """

        if seq not in self.received_branches:

            self.received_branches[
                seq
            ] = set()

        if seq not in self.branch_arrival_times:

            self.branch_arrival_times[
                seq
            ] = {}

        if (
            branch_name
            in self.received_branches[seq]
        ):
            return

        arrival_time = float(
            time.time()
        )

        self.received_branches[
            seq
        ].add(
            branch_name
        )

        self.branch_arrival_times[
            seq
        ][
            branch_name
        ] = arrival_time

    # =========================================================
    # 11. MEMERIKSA KELENGKAPAN FRAME
    # =========================================================

    def is_frame_complete(
        self,
        seq
    ):
        """
        Sequential:
        output node terakhir harus tersedia.

        Parallel:
        seluruh output node aktif harus tersedia.
        """

        received = (
            self.received_branches.get(
                seq,
                set()
            )
        )

        expected = set(
            self.expected_branches
        )

        return expected.issubset(
            received
        )

    # =========================================================
    # 12. MENENTUKAN LAST_BRANCH DAN T_OUT
    # =========================================================

    def get_last_branch_and_t_out(
        self,
        seq
    ):
        """
        Menentukan cabang yang selesai paling akhir.

        Pada parallel 2, 3, maupun 4 node:
        tidak ada node yang otomatis menjadi akhir.

        T_out berasal dari waktu kedatangan
        cabang paling akhir pada frame tersebut.
        """

        arrival_times = (
            self.branch_arrival_times[
                seq
            ]
        )

        last_branch = max(
            self.expected_branches,
            key=lambda branch:
                arrival_times[branch]
        )

        t_out = arrival_times[
            last_branch
        ]

        return (
            last_branch,
            t_out
        )

    # =========================================================
    # 13. MENGHITUNG DELAY DAN JITTER
    # =========================================================

    def calculate_delay_and_jitter(
        self,
        t_in,
        t_out
    ):
        """
        End-to-End Delay:

        (T_out - T_in) x 1000 ms

        Jitter:

        |Delay sekarang - Delay SUCCESS sebelumnya|
        """

        delay_ms = (
            t_out - t_in
        ) * 1000.0

        if self.previous_delay_ms is None:

            jitter_ms = 0.0

        else:

            jitter_ms = abs(
                delay_ms
                - self.previous_delay_ms
            )

        self.previous_delay_ms = (
            delay_ms
        )

        return (
            delay_ms,
            jitter_ms
        )

    # =========================================================
    # 14. FINALISASI FRAME
    # =========================================================

    def try_finalize_frame(
        self,
        seq
    ):
        """
        Frame dinyatakan SUCCESS jika:

        1. T_in tersedia.
        2. Seluruh output wajib tersedia.
        3. Frame belum pernah ditulis sebelumnya.
        """

        if seq in self.success_sequences:
            return

        if seq not in self.frame_t_in:
            return

        if not self.is_frame_complete(
            seq
        ):
            return

        (
            last_branch,
            t_out
        ) = self.get_last_branch_and_t_out(
            seq
        )

        t_in = self.frame_t_in[
            seq
        ]

        (
            delay_ms,
            jitter_ms
        ) = self.calculate_delay_and_jitter(
            t_in,
            t_out
        )

        self.write_success_result(
            seq=seq,
            t_in=t_in,
            t_out=t_out,
            last_branch=last_branch,
            delay_ms=delay_ms,
            jitter_ms=jitter_ms
        )

        self.success_sequences.add(
            seq
        )

        # Data sementara baru dibersihkan
        # setelah frame benar-benar SUCCESS.
        self.cleanup_frame_data(
            seq
        )

        self.get_logger().info(
            f"FRAME_SUCCESS | "
            f"Frame={seq} | "
            f"Last={last_branch} | "
            f"Delay={delay_ms:.2f} ms | "
            f"Jitter={jitter_ms:.2f} ms"
        )

    # =========================================================
    # 15. MENULIS FRAME SUCCESS
    # =========================================================

    def write_success_result(
        self,
        seq,
        t_in,
        t_out,
        last_branch,
        delay_ms,
        jitter_ms
    ):
        """
        Menulis satu FRAME_SUCCESS ke result.csv.
        """

        timestamp_system = (
            datetime.datetime.now()
            .strftime(
                "%H:%M:%S.%f"
            )
        )

        with open(
            self.result_csv_path,
            mode="a",
            newline=""
        ) as file:

            writer = csv.writer(
                file
            )

            writer.writerow([
                timestamp_system,
                seq,
                round(
                    t_in,
                    6
                ),
                round(
                    t_out,
                    6
                ),
                last_branch,
                round(
                    delay_ms,
                    4
                ),
                round(
                    jitter_ms,
                    4
                ),
                "FRAME_SUCCESS"
            ])

    # =========================================================
    # 16. MEMULAI RESOURCE SAMPLING
    # =========================================================

    def start_resource_sampling_if_needed(self):
        """
        Memulai sampling CPU/RAM satu kali,
        ketika frame pertama diterima merge_node.

        Dengan demikian sampel sebelum pengujian
        dimulai tidak masuk ke resource.csv.
        """

        if self.resource_sampling_started:
            return

        self.resource_sampling_started = True

        self.resource_start_monotonic = (
            time.monotonic()
        )

        self.resource_thread = (
            threading.Thread(
                target=self.resource_sampling_loop,
                name="resource_sampler",
                daemon=True
            )
        )

        self.resource_thread.start()

        self.get_logger().info(
            "Resource sampling dimulai "
            "setelah frame pertama diterima."
        )

    # =========================================================
    # 17. LOOP SAMPLING CPU/RAM
    # =========================================================

    def resource_sampling_loop(self):
        """
        Loop khusus pengukuran CPU dan RAM.

        Sampling dilakukan oleh thread terpisah
        sehingga tidak bergantung pada callback
        FRAME_SUCCESS.

        Tahapan:
        1. Inisialisasi psutil.
        2. Tunggu 1 detik.
        3. Ambil CPU dan RAM.
        4. Simpan ke resource.csv.
        5. Ulangi setiap sekitar 1 detik.
        """

        # Inisialisasi pembacaan CPU dilakukan
        # DI THREAD YANG SAMA dengan sampling.
        #
        # Hasil panggilan pertama tidak ditulis.
        psutil.cpu_percent(
            interval=None
        )

        while not self.resource_stop_event.wait(
            1.0
        ):

            self.sample_resources()

    # =========================================================
    # 18. MENGAMBIL CPU DAN RAM
    # =========================================================

    def sample_resources(self):
        """
        Mengambil satu sampel CPU dan RAM.

        Fungsi ini tidak dipanggil oleh
        FRAME_SUCCESS.
        """

        cpu_usage = psutil.cpu_percent(
            interval=None
        )

        ram_usage = (
            psutil.virtual_memory().percent
        )

        elapsed_seconds = (
            time.monotonic()
            - self.resource_start_monotonic
        )

        timestamp_system = (
            datetime.datetime.now()
            .strftime(
                "%H:%M:%S.%f"
            )
        )

        self.write_resource_sample(
            timestamp_system,
            elapsed_seconds,
            cpu_usage,
            ram_usage
        )

    # =========================================================
    # 19. MENULIS SAMPEL CPU/RAM
    # =========================================================

    def write_resource_sample(
        self,
        timestamp_system,
        elapsed_seconds,
        cpu_usage,
        ram_usage
    ):
        """
        Menulis satu sampel sumber daya
        ke resource.csv.
        """

        with open(
            self.resource_csv_path,
            mode="a",
            newline=""
        ) as file:

            writer = csv.writer(
                file
            )

            writer.writerow([
                timestamp_system,
                round(
                    elapsed_seconds,
                    4
                ),
                round(
                    cpu_usage,
                    2
                ),
                round(
                    ram_usage,
                    2
                )
            ])

    # =========================================================
    # 20. MEMBERSIHKAN FRAME SUCCESS
    # =========================================================

    def cleanup_frame_data(
        self,
        seq
    ):
        """
        Menghapus data sementara HANYA setelah
        Frame_Sequence dinyatakan SUCCESS.

        Frame yang belum lengkap tidak dibuang.
        """

        self.frame_t_in.pop(
            seq,
            None
        )

        self.received_branches.pop(
            seq,
            None
        )

        self.branch_arrival_times.pop(
            seq,
            None
        )

    # =========================================================
    # 21. MENAMPILKAN KONFIGURASI
    # =========================================================

    def print_configuration(self):
        """
        Menampilkan konfigurasi merge_node
        untuk validasi saat pengujian.
        """

        self.get_logger().info(
            f"Merge Node aktif | "
            f"Scenario={self.scenario_id} | "
            f"Architecture={self.architecture} | "
            f"Payload={self.payload} | "
            f"FPS={self.fps} | "
            f"Queue={self.queue} | "
            f"Node={self.node_count} | "
            f"Repeat={self.repeat}"
        )

        self.get_logger().info(
            f"Active Branches="
            f"{self.active_branches}"
        )

        self.get_logger().info(
            f"Expected Branches="
            f"{self.expected_branches}"
        )

        self.get_logger().info(
            f"Result CSV="
            f"{self.result_csv_path}"
        )

        self.get_logger().info(
            f"Resource CSV="
            f"{self.resource_csv_path}"
        )

    # =========================================================
    # 22. SHUTDOWN RESOURCE SAMPLING
    # =========================================================

    def stop_resource_sampling(self):
        """
        Menghentikan thread sampling CPU/RAM
        secara bersih ketika merge_node ditutup.
        """

        self.resource_stop_event.set()

        if (
            self.resource_thread is not None
            and self.resource_thread.is_alive()
        ):

            self.resource_thread.join(
                timeout=2.0
            )

    # =========================================================
    # 23. DESTROY NODE
    # =========================================================

    def destroy_node(self):
        """
        Menghentikan resource sampler sebelum
        merge_node dihancurkan.
        """

        self.stop_resource_sampling()

        super().destroy_node()


def main(args=None):
    """
    Menjalankan merge_node.
    """

    rclpy.init(
        args=args
    )

    node = MergeNode()

    try:

        rclpy.spin(
            node
        )

    except KeyboardInterrupt:

        pass

    finally:

        node.destroy_node()

        if rclpy.ok():

            rclpy.shutdown()


if __name__ == "__main__":
    main()