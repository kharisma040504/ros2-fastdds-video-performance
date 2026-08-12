import csv
import datetime
import os
import signal
import subprocess
import time


# =============================================================
# KONFIGURASI UTAMA
# =============================================================

PACKAGE_NAME = "smartclass_cv"
LAUNCH_FILE = "experiment.launch.py"

# Durasi aktif pengujian.
# Dihitung mulai dari T_in frame pertama.
DURATION_SECONDS = 60

# Jeda antar-run.
# Tetap dilakukan meskipun run gagal.
COOLDOWN_SECONDS = 30

# Batas waktu shutdown ROS secara normal.
SHUTDOWN_TIMEOUT_SECONDS = 20

# Setiap konfigurasi diulang 3 kali.
TOTAL_REPEATS = 3

# Batas menunggu frame pertama setelah ROS launch.
FIRST_FRAME_TIMEOUT_SECONDS = 30


# =============================================================
# DIREKTORI HASIL FINAL
# =============================================================

BASE_RESULT_DIR = (
    "~/smartclass_results/final_3repeat"
)

RAW_DIR = os.path.join(
    BASE_RESULT_DIR,
    "raw"
)

LOG_DIR = os.path.join(
    BASE_RESULT_DIR,
    "log"
)

SUMMARY_SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "make_summary.py"
)


# =============================================================
# 1. MEMBUAT 108 KONFIGURASI
# =============================================================

def build_scenarios():
    """
    Membuat seluruh kombinasi konfigurasi penelitian.

    2 arsitektur
    x 2 payload
    x 3 FPS
    x 3 queue
    x 3 jumlah node
    = 108 konfigurasi.
    """

    scenarios = []

    scenario_id = 1

    for architecture in [
        "sequential",
        "parallel"
    ]:

        for payload in [
            "1MP",
            "12MP"
        ]:

            for fps in [
                20,
                30,
                40
            ]:

                for queue in [
                    5,
                    10,
                    20
                ]:

                    for node_count in [
                        2,
                        3,
                        4
                    ]:

                        scenarios.append({
                            "scenario_id": scenario_id,
                            "architecture": architecture,
                            "payload": payload,
                            "fps": fps,
                            "queue": queue,
                            "node_count": node_count,
                        })

                        scenario_id += 1

    return scenarios


# =============================================================
# 2. MEMBUAT 324 RUN
# =============================================================

def build_runs():
    """
    Setiap konfigurasi dijalankan sebanyak 3 kali.

    108 konfigurasi x 3 repeat = 324 run.
    """

    scenarios = build_scenarios()

    runs = []

    for scenario in scenarios:

        for repeat in range(
            1,
            TOTAL_REPEATS + 1
        ):

            run = scenario.copy()

            run["repeat"] = repeat

            runs.append(
                run
            )

    return runs


# =============================================================
# 3. NAMA DASAR FILE
# =============================================================

def get_base_name(run):
    """
    Contoh:

    001_sequential_1MP_20fps_q5_2node_r1
    """

    return (
        f"{run['scenario_id']:03d}_"
        f"{run['architecture']}_"
        f"{run['payload']}_"
        f"{run['fps']}fps_"
        f"q{run['queue']}_"
        f"{run['node_count']}node_"
        f"r{run['repeat']}"
    )


# =============================================================
# 4. PATH FILE SATU RUN
# =============================================================

def get_file_paths(run):
    """
    Satu run mempunyai:

    *_sent.csv
    *_result.csv
    *_resource.csv
    *.log
    *_done.txt
    """

    base_name = get_base_name(
        run
    )

    sent_path = os.path.join(
        RAW_DIR,
        base_name + "_sent.csv"
    )

    result_path = os.path.join(
        RAW_DIR,
        base_name + "_result.csv"
    )

    resource_path = os.path.join(
        RAW_DIR,
        base_name + "_resource.csv"
    )

    log_path = os.path.join(
        LOG_DIR,
        base_name + ".log"
    )

    done_path = os.path.join(
        RAW_DIR,
        base_name + "_done.txt"
    )

    return (
        sent_path,
        result_path,
        resource_path,
        log_path,
        done_path
    )


# =============================================================
# 5. HITUNG BARIS DATA CSV
# =============================================================

def count_csv_data_rows(path):
    """
    Menghitung jumlah baris data CSV.

    Header tidak dihitung.
    """

    if not os.path.exists(path):
        return 0

    try:

        with open(
            path,
            mode="r",
            newline=""
        ) as file:

            reader = csv.reader(
                file
            )

            # Lewati header.
            next(
                reader,
                None
            )

            return sum(
                1
                for row in reader
                if row
            )

    except Exception as error:

        print(
            f"Gagal membaca {path}: "
            f"{error}"
        )

        return 0


# =============================================================
# 6. MENUNGGU FRAME PERTAMA
# =============================================================

def wait_for_first_frame(
    sent_path,
    process,
    timeout_seconds=FIRST_FRAME_TIMEOUT_SECONDS
):
    """
    Menunggu sampai frame pertama benar-benar
    tercatat pada sent.csv.

    Mengembalikan nilai T_in frame pertama.

    Durasi 60 detik akan dihitung dari T_in ini,
    bukan dari waktu ros2 launch dipanggil.
    """

    wait_start = time.monotonic()

    while True:

        # -----------------------------------------------------
        # PROCESS ROS MATI SEBELUM FRAME PERTAMA
        # -----------------------------------------------------

        if process.poll() is not None:

            print(
                "ROS berhenti sebelum "
                "frame pertama dikirim."
            )

            return None

        # -----------------------------------------------------
        # TIMEOUT STARTUP
        # -----------------------------------------------------

        elapsed_wait = (
            time.monotonic()
            - wait_start
        )

        if elapsed_wait > timeout_seconds:

            print(
                "Timeout menunggu "
                "frame pertama."
            )

            return None

        # -----------------------------------------------------
        # CEK SENT.CSV
        # -----------------------------------------------------

        if os.path.exists(
            sent_path
        ):

            try:

                with open(
                    sent_path,
                    mode="r",
                    newline=""
                ) as file:

                    reader = csv.DictReader(
                        file
                    )

                    first_row = next(
                        reader,
                        None
                    )

                    if first_row is not None:

                        first_t_in = float(
                            first_row[
                                "T_in"
                            ]
                        )

                        return first_t_in

            except (
                ValueError,
                KeyError,
                OSError
            ):

                # File mungkin sedang ditulis frame_node.
                # Tunggu lalu coba lagi.
                pass

        time.sleep(
            0.1
        )


# =============================================================
# 7. MENUNGGU DURASI AKTIF 60 DETIK
# =============================================================

def wait_until_test_finished(
    process,
    first_t_in
):
    """
    Menunggu sampai:

    T_in frame pertama + 60 detik.

    Dengan demikian startup ROS tidak dihitung
    sebagai durasi aktif penelitian.
    """

    test_end_time = (
        first_t_in
        + DURATION_SECONDS
    )

    while True:

        # -----------------------------------------------------
        # PROCESS MATI SENDIRI
        # -----------------------------------------------------

        if process.poll() is not None:

            print(
                "ROS launch berhenti "
                "sebelum durasi pengujian selesai."
            )

            return False

        # -----------------------------------------------------
        # HITUNG SISA DURASI
        # -----------------------------------------------------

        remaining = (
            test_end_time
            - time.time()
        )

        if remaining <= 0:

            return True

        time.sleep(
            min(
                0.2,
                remaining
            )
        )


# =============================================================
# 8. CEK APAKAH RUN SUDAH VALID
# =============================================================

def run_is_valid(run):
    """
    Digunakan untuk mode RESUME.

    Run dianggap selesai jika:

    1. _done.txt tersedia.
    2. sent.csv tersedia dan mempunyai data.
    3. result.csv tersedia.
    4. resource.csv tersedia dan mempunyai data.

    result.csv boleh hanya header apabila memang
    tidak ada FRAME_SUCCESS pada konfigurasi berat.
    """

    (
        sent_path,
        result_path,
        resource_path,
        _,
        done_path
    ) = get_file_paths(
        run
    )

    if not os.path.exists(
        done_path
    ):
        return False

    if not os.path.exists(
        sent_path
    ):
        return False

    if not os.path.exists(
        result_path
    ):
        return False

    if not os.path.exists(
        resource_path
    ):
        return False

    sent_rows = count_csv_data_rows(
        sent_path
    )

    resource_rows = count_csv_data_rows(
        resource_path
    )

    if sent_rows <= 0:
        return False

    if resource_rows <= 0:
        return False

    return True


# =============================================================
# 9. HAPUS FILE RUN PARSIAL / TIDAK VALID
# =============================================================

def delete_old_run_files(run):
    """
    Jika suatu run belum mempunyai status valid,
    file lama milik run tersebut dihapus sebelum
    dijalankan ulang.

    Tujuan:
    mencegah data dari dua percobaan tercampur.
    """

    paths = get_file_paths(
        run
    )

    for path in paths:

        if not os.path.exists(
            path
        ):
            continue

        try:

            os.remove(
                path
            )

            print(
                "Hapus file lama: "
                f"{os.path.basename(path)}"
            )

        except Exception as error:

            print(
                f"Gagal menghapus "
                f"{path}: {error}"
            )


# =============================================================
# 10. MEMBUAT COMMAND ROS 2
# =============================================================

def build_launch_command(run):
    """
    Membuat command ros2 launch.

    PENTING:
    repeat diteruskan ke experiment.launch.py
    sehingga r1/r2/r3 mempunyai file berbeda.
    """

    return [
        "ros2",
        "launch",
        PACKAGE_NAME,
        LAUNCH_FILE,

        (
            f"architecture:="
            f"{run['architecture']}"
        ),

        (
            f"node_count:="
            f"{run['node_count']}"
        ),

        (
            f"fps:="
            f"{run['fps']}"
        ),

        (
            f"queue:="
            f"{run['queue']}"
        ),

        (
            f"payload:="
            f"{run['payload']}"
        ),

        (
            f"scenario_id:="
            f"{run['scenario_id']}"
        ),

        (
            f"repeat:="
            f"{run['repeat']}"
        ),

        (
            f"result_dir:="
            f"{RAW_DIR}"
        ),
    ]


# =============================================================
# 11. MENGHENTIKAN ROS 2
# =============================================================

def stop_process(process):
    """
    Menghentikan seluruh process group ROS 2.

    Urutan:
    SIGINT
    -> tunggu
    -> SIGTERM
    -> SIGKILL bila benar-benar diperlukan.
    """

    if process is None:
        return

    if process.poll() is not None:
        return

    # ---------------------------------------------------------
    # SIGINT
    # ---------------------------------------------------------

    print(
        "Mengirim SIGINT..."
    )

    try:

        os.killpg(
            os.getpgid(
                process.pid
            ),
            signal.SIGINT
        )

    except ProcessLookupError:

        return

    try:

        process.wait(
            timeout=(
                SHUTDOWN_TIMEOUT_SECONDS
            )
        )

        print(
            "ROS berhenti normal."
        )

        return

    except subprocess.TimeoutExpired:

        print(
            "ROS belum berhenti setelah "
            f"{SHUTDOWN_TIMEOUT_SECONDS} detik."
        )

    # ---------------------------------------------------------
    # SIGTERM
    # ---------------------------------------------------------

    print(
        "Mengirim SIGTERM..."
    )

    try:

        os.killpg(
            os.getpgid(
                process.pid
            ),
            signal.SIGTERM
        )

    except ProcessLookupError:

        return

    try:

        process.wait(
            timeout=10
        )

        print(
            "ROS berhenti setelah SIGTERM."
        )

        return

    except subprocess.TimeoutExpired:

        print(
            "ROS masih belum berhenti."
        )

    # ---------------------------------------------------------
    # SIGKILL
    # ---------------------------------------------------------

    print(
        "Mengirim SIGKILL..."
    )

    try:

        os.killpg(
            os.getpgid(
                process.pid
            ),
            signal.SIGKILL
        )

    except ProcessLookupError:

        pass

    try:

        process.wait(
            timeout=5
        )

    except subprocess.TimeoutExpired:

        pass


# =============================================================
# 12. COOLDOWN
# =============================================================

def perform_cooldown():
    """
    Cooldown dilakukan setelah run VALID maupun GAGAL.

    Tujuan:
    memberi jeda sebelum ROS berikutnya diluncurkan.
    """

    print(
        f"Cooldown "
        f"{COOLDOWN_SECONDS} detik..."
    )

    time.sleep(
        COOLDOWN_SECONDS
    )


# =============================================================
# 13. MEMBUAT DONE MARKER
# =============================================================

def create_done_marker(run):
    """
    _done.txt hanya merupakan penanda untuk RESUME.

    File ini tidak menjadi data penelitian.
    """

    (
        _,
        _,
        _,
        _,
        done_path
    ) = get_file_paths(
        run
    )

    with open(
        done_path,
        mode="w"
    ) as file:

        file.write(
            "RUN_COMPLETED\n"
        )

        file.write(
            f"Duration_Seconds="
            f"{DURATION_SECONDS}\n"
        )

        file.write(
            "Completed_At="
            f"{datetime.datetime.now().isoformat()}\n"
        )


# =============================================================
# 14. VALIDASI HASIL SATU RUN
# =============================================================

def validate_completed_run(run):
    """
    Validasi dasar satu run.

    SENT:
    harus mempunyai data.

    RESULT:
    file harus tersedia.
    Boleh 0 FRAME_SUCCESS untuk kondisi ekstrem.

    RESOURCE:
    harus mempunyai sampel.

    Jumlah success tidak boleh lebih besar
    daripada jumlah sent.
    """

    (
        sent_path,
        result_path,
        resource_path,
        _,
        _
    ) = get_file_paths(
        run
    )

    # ---------------------------------------------------------
    # FILE WAJIB ADA
    # ---------------------------------------------------------

    if not os.path.exists(
        sent_path
    ):

        print(
            "INVALID: sent.csv "
            "tidak ditemukan."
        )

        return False

    if not os.path.exists(
        result_path
    ):

        print(
            "INVALID: result.csv "
            "tidak ditemukan."
        )

        return False

    if not os.path.exists(
        resource_path
    ):

        print(
            "INVALID: resource.csv "
            "tidak ditemukan."
        )

        return False

    # ---------------------------------------------------------
    # HITUNG DATA
    # ---------------------------------------------------------

    sent_rows = count_csv_data_rows(
        sent_path
    )

    result_rows = count_csv_data_rows(
        result_path
    )

    resource_rows = count_csv_data_rows(
        resource_path
    )

    print(
        f"Data SENT     : "
        f"{sent_rows}"
    )

    print(
        f"Data RESULT   : "
        f"{result_rows}"
    )

    print(
        f"Data RESOURCE : "
        f"{resource_rows}"
    )

    # ---------------------------------------------------------
    # VALIDASI
    # ---------------------------------------------------------

    if sent_rows <= 0:

        print(
            "INVALID: sent.csv "
            "tidak mempunyai data."
        )

        return False

    if resource_rows <= 0:

        print(
            "INVALID: resource.csv "
            "tidak mempunyai data."
        )

        return False

    if result_rows > sent_rows:

        print(
            "INVALID: jumlah FRAME_SUCCESS "
            "melebihi FRAME_SENT."
        )

        return False

    return True


# =============================================================
# 15. MENJALANKAN SATU RUN
# =============================================================

def run_one_experiment(
    run,
    run_number,
    total_runs
):
    """
    Alur satu run:

    1. Hapus file parsial milik run.
    2. Jalankan ros2 launch.
    3. Tunggu sent.csv dan frame pertama.
    4. Ambil T_in pertama.
    5. Jalankan periode aktif 60 detik.
    6. Stop ROS.
    7. Validasi CSV.
    8. Buat _done.txt jika valid.
    9. Cooldown.
    """

    # ---------------------------------------------------------
    # PASTIKAN FOLDER ADA
    # ---------------------------------------------------------

    os.makedirs(
        RAW_DIR,
        exist_ok=True
    )

    os.makedirs(
        LOG_DIR,
        exist_ok=True
    )

    (
        sent_path,
        _,
        _,
        log_path,
        _
    ) = get_file_paths(
        run
    )

    # ---------------------------------------------------------
    # HAPUS FILE LAMA RUN YANG BELUM VALID
    # ---------------------------------------------------------

    delete_old_run_files(
        run
    )

    command = build_launch_command(
        run
    )

    print()
    print(
        "=" * 80
    )

    print(
        f"RUN {run_number}/{total_runs}"
    )

    print(
        f"Scenario "
        f"{run['scenario_id']:03d} | "
        f"Repeat r{run['repeat']} | "
        f"{run['architecture']} | "
        f"{run['payload']} | "
        f"{run['fps']}fps | "
        f"q{run['queue']} | "
        f"{run['node_count']}node"
    )

    print(
        f"Log: {log_path}"
    )

    print(
        "=" * 80
    )

    # ---------------------------------------------------------
    # ENVIRONMENT FAST DDS
    # ---------------------------------------------------------

    env = os.environ.copy()

    env[
        "RMW_IMPLEMENTATION"
    ] = "rmw_fastrtps_cpp"

    process = None

    completed_full_duration = False

    try:

        with open(
            log_path,
            mode="w"
        ) as log_file:

            # -------------------------------------------------
            # ROS2 LAUNCH
            # -------------------------------------------------

            process = subprocess.Popen(
                command,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env=env
            )

            print(
                f"PID launch: "
                f"{process.pid}"
            )

            # -------------------------------------------------
            # TUNGGU FRAME PERTAMA
            # -------------------------------------------------

            print(
                "Menunggu frame pertama..."
            )

            first_t_in = (
                wait_for_first_frame(
                    sent_path,
                    process
                )
            )

            if first_t_in is None:

                print(
                    "ERROR: frame pertama "
                    "tidak berhasil dideteksi."
                )

                completed_full_duration = False

            else:

                print(
                    "Frame pertama terdeteksi."
                )

                print(
                    f"T_in pertama = "
                    f"{first_t_in}"
                )

                print(
                    f"Mulai periode pengujian "
                    f"{DURATION_SECONDS} detik..."
                )

                # ---------------------------------------------
                # PERIODE AKTIF
                # ---------------------------------------------

                completed_full_duration = (
                    wait_until_test_finished(
                        process,
                        first_t_in
                    )
                )

            # -------------------------------------------------
            # STOP ROS
            # -------------------------------------------------

            stop_process(
                process
            )

    except KeyboardInterrupt:

        print()
        print(
            "Pengujian dihentikan pengguna."
        )

        stop_process(
            process
        )

        raise

    except Exception as error:

        print(
            f"ERROR pada Scenario "
            f"{run['scenario_id']:03d} "
            f"r{run['repeat']}: "
            f"{error}"
        )

        stop_process(
            process
        )

        completed_full_duration = False

    # =========================================================
    # RUN GAGAL MENYELESAIKAN 60 DETIK
    # =========================================================

    if not completed_full_duration:

        print(
            "RUN TIDAK VALID karena "
            f"durasi {DURATION_SECONDS} detik "
            "tidak selesai."
        )

        # PENTING:
        # cooldown tetap dilakukan jika gagal.
        perform_cooldown()

        print(
            f"SELESAI TIDAK VALID | "
            f"Scenario "
            f"{run['scenario_id']:03d} "
            f"r{run['repeat']}"
        )

        return False

    # =========================================================
    # VALIDASI FILE
    # =========================================================

    valid = validate_completed_run(
        run
    )

    if valid:

        create_done_marker(
            run
        )

        print(
            f"VALID | "
            f"Scenario "
            f"{run['scenario_id']:03d} "
            f"r{run['repeat']}"
        )

    else:

        print(
            f"WARNING | "
            f"Scenario "
            f"{run['scenario_id']:03d} "
            f"r{run['repeat']} "
            f"TIDAK VALID"
        )

    # =========================================================
    # COOLDOWN SELALU DILAKUKAN
    # =========================================================

    perform_cooldown()

    print(
        f"SELESAI | "
        f"Scenario "
        f"{run['scenario_id']:03d} "
        f"r{run['repeat']}"
    )

    return valid


# =============================================================
# 16. HITUNG RUN VALID
# =============================================================

def count_valid_runs(runs):
    """
    Menghitung seluruh run yang sudah
    mempunyai hasil valid.
    """

    return sum(
        1
        for run in runs
        if run_is_valid(
            run
        )
    )


# =============================================================
# 17. MEMBUAT SUMMARY
# =============================================================

def create_summary():
    """
    Menjalankan make_summary.py setelah
    seluruh 324 run valid.

    Output utama:

    summary_per_run.csv
    summary_aggregate.csv
    """

    print()
    print(
        "Membuat summary..."
    )

    try:

        result = subprocess.run(
            [
                "python3",
                SUMMARY_SCRIPT
            ],
            check=False
        )

        if result.returncode == 0:

            print(
                "Summary berhasil dibuat."
            )

        else:

            print(
                "WARNING: make_summary.py "
                "selesai dengan error."
            )

    except Exception as error:

        print(
            f"Gagal menjalankan summary: "
            f"{error}"
        )


# =============================================================
# 18. PROGRAM UTAMA
# =============================================================

def main():
    """
    Menjalankan seluruh 324 run.

    RESUME:
    - run valid dilewati
    - run tidak valid dijalankan
    - run parsial dibersihkan sebelum diulang
    """

    # ---------------------------------------------------------
    # BUAT DIREKTORI
    # ---------------------------------------------------------

    os.makedirs(
        RAW_DIR,
        exist_ok=True
    )

    os.makedirs(
        LOG_DIR,
        exist_ok=True
    )

    # ---------------------------------------------------------
    # MEMBUAT DAFTAR RUN
    # ---------------------------------------------------------

    runs = build_runs()

    total_runs = len(
        runs
    )

    # ---------------------------------------------------------
    # INFORMASI AWAL
    # ---------------------------------------------------------

    print(
        "=" * 80
    )

    print(
        "SMARTCLASS AUTOMATIC EXPERIMENT"
    )

    print(
        "=" * 80
    )

    print(
        "Konfigurasi          : 108"
    )

    print(
        f"Pengulangan          : "
        f"{TOTAL_REPEATS}"
    )

    print(
        f"Total run            : "
        f"{total_runs}"
    )

    print(
        f"Durasi per run       : "
        f"{DURATION_SECONDS} detik"
    )

    print(
        f"Cooldown per run     : "
        f"{COOLDOWN_SECONDS} detik"
    )

    print(
        f"Timeout frame awal   : "
        f"{FIRST_FRAME_TIMEOUT_SECONDS} detik"
    )

    print(
        "Awal durasi          : "
        "T_in frame pertama"
    )

    print(
        "Middleware           : "
        "Fast DDS"
    )

    print(
        "Mode                 : "
        "RESUME"
    )

    print(
        f"Raw result           : "
        f"{RAW_DIR}"
    )

    print(
        "=" * 80
    )

    skipped_count = 0
    executed_count = 0

    # ---------------------------------------------------------
    # LOOP SELURUH RUN
    # ---------------------------------------------------------

    try:

        for index, run in enumerate(
            runs,
            start=1
        ):

            # =================================================
            # SKIP RUN VALID
            # =================================================

            if run_is_valid(
                run
            ):

                print(
                    f"SKIP "
                    f"{index}/{total_runs} | "
                    f"Scenario "
                    f"{run['scenario_id']:03d} | "
                    f"r{run['repeat']} | "
                    f"sudah valid"
                )

                skipped_count += 1

                continue

            # =================================================
            # JALANKAN RUN
            # =================================================

            executed_count += 1

            run_one_experiment(
                run,
                index,
                total_runs
            )

    except KeyboardInterrupt:

        print()
        print(
            "=" * 80
        )

        print(
            "EKSPERIMEN DIHENTIKAN."
        )

        print(
            "Run yang sudah mempunyai "
            "_done.txt tetap tersimpan."
        )

        print(
            "Jalankan kembali script yang sama "
            "untuk melanjutkan mode RESUME."
        )

        print(
            "=" * 80
        )

        return

    # =========================================================
    # CEK SEMUA RUN
    # =========================================================

    final_valid_count = (
        count_valid_runs(
            runs
        )
    )

    invalid_count = (
        total_runs
        - final_valid_count
    )

    print()
    print(
        "=" * 80
    )

    print(
        "PROSES EKSPERIMEN SELESAI"
    )

    print(
        f"Run valid/skip awal : "
        f"{skipped_count}"
    )

    print(
        f"Run dijalankan      : "
        f"{executed_count}"
    )

    print(
        f"Total run valid     : "
        f"{final_valid_count}/"
        f"{total_runs}"
    )

    print(
        f"Run belum valid     : "
        f"{invalid_count}"
    )

    print(
        "=" * 80
    )

    # =========================================================
    # SUMMARY HANYA JIKA 324 VALID
    # =========================================================

    if final_valid_count == total_runs:

        print(
            "SELURUH 324 RUN VALID."
        )

        create_summary()

    else:

        print(
            "Summary belum dibuat karena "
            "masih ada run yang belum valid."
        )

        print(
            "Jalankan kembali "
            "run_experiment.py."
        )

        print(
            "Mode RESUME akan melewati "
            "run yang sudah valid dan "
            "mengulang run yang belum valid."
        )

    print()
    print(
        "SELESAI TOTAL"
    )


# =============================================================
# ENTRY POINT
# =============================================================

if __name__ == "__main__":
    main()