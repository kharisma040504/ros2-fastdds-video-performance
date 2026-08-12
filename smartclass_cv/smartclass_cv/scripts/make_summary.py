import glob
import os
import re
import sys

import pandas as pd


# =============================================================
# KONFIGURASI
# =============================================================

DURATION_SECONDS = 60.0

BASE_RESULT_DIR = os.path.expanduser(
    "~/smartclass_results/final_3repeat"
)

RAW_DIR = os.path.join(
    BASE_RESULT_DIR,
    "raw"
)

SUMMARY_PER_RUN_PATH = os.path.join(
    BASE_RESULT_DIR,
    "summary_per_run.csv"
)

SUMMARY_AGGREGATE_PATH = os.path.join(
    BASE_RESULT_DIR,
    "summary_aggregate.csv"
)


# =============================================================
# POLA NAMA FILE
# =============================================================

SENT_PATTERN = re.compile(
    r"^(?P<no>\d{3})_"
    r"(?P<architecture>sequential|parallel)_"
    r"(?P<payload>1MP|12MP)_"
    r"(?P<fps>\d+)fps_"
    r"q(?P<queue>\d+)_"
    r"(?P<node>\d+)node_"
    r"r(?P<repeat>\d+)_sent\.csv$"
)


# =============================================================
# 1. PARSE NAMA FILE
# =============================================================

def parse_filename(path):
    """
    Mengambil metadata konfigurasi dari nama file.

    Contoh:
    001_sequential_1MP_20fps_q5_2node_r1_sent.csv
    """

    filename = os.path.basename(
        path
    )

    match = SENT_PATTERN.match(
        filename
    )

    if match is None:

        raise ValueError(
            f"Format nama file tidak dikenali: "
            f"{filename}"
        )

    data = match.groupdict()

    return {
        "No": int(data["no"]),
        "Arsitektur": data["architecture"],
        "Resolusi": data["payload"],
        "FPS": int(data["fps"]),
        "Queue_Size": int(data["queue"]),
        "Node_Aktif": int(data["node"]),
        "Repeat": int(data["repeat"]),
    }


# =============================================================
# 2. BACA CSV DENGAN AMAN
# =============================================================

def read_csv_safe(path):
    """
    Membaca CSV.

    File harus tersedia.
    """

    if not os.path.exists(
        path
    ):

        raise FileNotFoundError(
            f"File tidak ditemukan: {path}"
        )

    return pd.read_csv(
        path
    )


# =============================================================
# 3. KONVERSI NUMERIK
# =============================================================

def numeric_series(
    dataframe,
    column
):
    """
    Mengubah kolom menjadi numeric.

    Nilai yang tidak valid menjadi NaN.
    """

    if column not in dataframe.columns:

        return pd.Series(
            dtype="float64"
        )

    return pd.to_numeric(
        dataframe[column],
        errors="coerce"
    )


# =============================================================
# 4. RINGKAS SATU RUN
# =============================================================

def summarize_one_run(
    sent_path
):
    """
    Membuat ringkasan satu run.

    Data berasal dari:

    sent.csv
        -> total frame dikirim

    result.csv
        -> success
        -> delay
        -> jitter

    resource.csv
        -> CPU
        -> RAM
    """

    # ---------------------------------------------------------
    # PATH PASANGAN
    # ---------------------------------------------------------

    result_path = sent_path.replace(
        "_sent.csv",
        "_result.csv"
    )

    resource_path = sent_path.replace(
        "_sent.csv",
        "_resource.csv"
    )

    # ---------------------------------------------------------
    # METADATA
    # ---------------------------------------------------------

    meta = parse_filename(
        sent_path
    )

    # ---------------------------------------------------------
    # BACA DATA
    # ---------------------------------------------------------

    sent_df = read_csv_safe(
        sent_path
    )

    result_df = read_csv_safe(
        result_path
    )

    resource_df = read_csv_safe(
        resource_path
    )

    # ---------------------------------------------------------
    # VALIDASI SENT
    # ---------------------------------------------------------

    if "Frame_Sequence" not in sent_df.columns:

        raise ValueError(
            "Kolom Frame_Sequence tidak ada "
            f"pada {os.path.basename(sent_path)}"
        )

    sent_df[
        "Frame_Sequence"
    ] = pd.to_numeric(
        sent_df["Frame_Sequence"],
        errors="coerce"
    )

    sent_df = sent_df.dropna(
        subset=["Frame_Sequence"]
    )

    sent_df = sent_df.drop_duplicates(
        subset=["Frame_Sequence"],
        keep="first"
    )

    total_sent = (
        sent_df["Frame_Sequence"]
        .nunique()
    )

    # ---------------------------------------------------------
    # FRAME SUCCESS
    # ---------------------------------------------------------

    if (
        "Status" in result_df.columns
        and
        "Frame_Sequence" in result_df.columns
    ):

        result_df[
            "Frame_Sequence"
        ] = pd.to_numeric(
            result_df[
                "Frame_Sequence"
            ],
            errors="coerce"
        )

        success_df = result_df[
            result_df["Status"]
            == "FRAME_SUCCESS"
        ].copy()

        success_df = (
            success_df
            .dropna(
                subset=["Frame_Sequence"]
            )
            .drop_duplicates(
                subset=["Frame_Sequence"],
                keep="first"
            )
        )

    else:

        success_df = pd.DataFrame()

    total_success = len(
        success_df
    )

    # ---------------------------------------------------------
    # TOTAL DROP
    # ---------------------------------------------------------

    total_drop = max(
        int(total_sent)
        - int(total_success),
        0
    )

    # ---------------------------------------------------------
    # FRAME DROP %
    # ---------------------------------------------------------

    if total_sent > 0:

        frame_drop_percent = (
            total_drop
            / total_sent
            * 100.0
        )

    else:

        frame_drop_percent = float(
            "nan"
        )

    # ---------------------------------------------------------
    # DELAY
    # ---------------------------------------------------------

    if (
        not success_df.empty
        and
        "End_to_End_Delay_ms"
        in success_df.columns
    ):

        delay_values = numeric_series(
            success_df,
            "End_to_End_Delay_ms"
        )

        avg_delay = (
            delay_values.mean()
        )

    else:

        avg_delay = float(
            "nan"
        )

    # ---------------------------------------------------------
    # JITTER
    # ---------------------------------------------------------

    if (
        not success_df.empty
        and
        "Jitter_ms"
        in success_df.columns
    ):

        jitter_values = numeric_series(
            success_df,
            "Jitter_ms"
        )

        avg_jitter = (
            jitter_values.mean()
        )

    else:

        avg_jitter = float(
            "nan"
        )

    # ---------------------------------------------------------
    # CPU
    # CPU berasal dari RESOURCE CSV.
    # ---------------------------------------------------------

    cpu_values = numeric_series(
        resource_df,
        "CPU_Percent"
    )

    avg_cpu = (
        cpu_values.mean()
        if not cpu_values.empty
        else float("nan")
    )

    # ---------------------------------------------------------
    # RAM
    # RAM berasal dari RESOURCE CSV.
    # ---------------------------------------------------------

    ram_values = numeric_series(
        resource_df,
        "RAM_Percent"
    )

    avg_ram = (
        ram_values.mean()
        if not ram_values.empty
        else float("nan")
    )

    # ---------------------------------------------------------
    # JUMLAH SAMPEL RESOURCE
    # ---------------------------------------------------------

    resource_sample_count = len(
        resource_df
    )

    # ---------------------------------------------------------
    # OUTPUT FPS
    #
    # METODE FINAL:
    #
    # Total Frame Sukses / 60 detik
    # ---------------------------------------------------------

    output_fps = (
        total_success
        / DURATION_SECONDS
    )

    # ---------------------------------------------------------
    # RETURN
    # ---------------------------------------------------------

    return {
        **meta,

        "Rata_Rata_End_to_End_Delay_ms":
            round(avg_delay, 4)
            if pd.notna(avg_delay)
            else float("nan"),

        "Rata_Rata_Jitter_ms":
            round(avg_jitter, 4)
            if pd.notna(avg_jitter)
            else float("nan"),

        "Total_Frame_Dikirim":
            int(total_sent),

        "Total_Frame_Sukses":
            int(total_success),

        "Total_Frame_Drop":
            int(total_drop),

        "Frame_Drop_Persen":
            round(
                frame_drop_percent,
                4
            )
            if pd.notna(
                frame_drop_percent
            )
            else float("nan"),

        "Rata_Rata_CPU_Persen":
            round(avg_cpu, 4)
            if pd.notna(avg_cpu)
            else float("nan"),

        "Rata_Rata_RAM_Persen":
            round(avg_ram, 4)
            if pd.notna(avg_ram)
            else float("nan"),

        "Output_FPS":
            round(
                output_fps,
                4
            ),

        "Jumlah_Sampel_Resource":
            int(
                resource_sample_count
            ),
    }


# =============================================================
# 5. VALIDASI PER-RUN
# =============================================================

def validate_per_run(
    dataframe
):
    """
    Validasi bahwa hasil final mempunyai:

    108 konfigurasi
    x 3 repeat
    = 324 run.
    """

    print()
    print(
        "=" * 80
    )
    print(
        "VALIDASI SUMMARY PER RUN"
    )
    print(
        "=" * 80
    )

    total_rows = len(
        dataframe
    )

    unique_config = (
        dataframe["No"]
        .nunique()
    )

    duplicate_run = (
        dataframe.duplicated(
            subset=[
                "No",
                "Repeat"
            ]
        )
        .sum()
    )

    print(
        f"Jumlah run       : "
        f"{total_rows}"
    )

    print(
        f"Jumlah konfigurasi: "
        f"{unique_config}"
    )

    print(
        f"Duplikat No+Repeat: "
        f"{duplicate_run}"
    )

    # ---------------------------------------------------------
    # CEK REPEAT PER KONFIGURASI
    # ---------------------------------------------------------

    repeat_counts = (
        dataframe
        .groupby("No")["Repeat"]
        .nunique()
    )

    incomplete = repeat_counts[
        repeat_counts != 3
    ]

    if not incomplete.empty:

        print()
        print(
            "KONFIGURASI DENGAN REPEAT "
            "TIDAK LENGKAP:"
        )

        print(
            incomplete.to_string()
        )

        return False

    if total_rows != 324:

        print(
            "ERROR: jumlah run bukan 324."
        )

        return False

    if unique_config != 108:

        print(
            "ERROR: jumlah konfigurasi "
            "bukan 108."
        )

        return False

    if duplicate_run != 0:

        print(
            "ERROR: terdapat duplikat "
            "No + Repeat."
        )

        return False

    print()
    print(
        "VALIDASI PER RUN: OK"
    )

    return True


# =============================================================
# 6. SAMPLE STANDARD DEVIATION
# =============================================================

def sample_sd(series):
    """
    Standar deviasi sampel.

    ddof=1 karena setiap konfigurasi
    memiliki 3 pengulangan.
    """

    values = pd.to_numeric(
        series,
        errors="coerce"
    ).dropna()

    if len(values) < 2:

        return float(
            "nan"
        )

    return values.std(
        ddof=1
    )


# =============================================================
# 7. MEMBUAT SATU BARIS AGGREGATE
# =============================================================

def aggregate_one_configuration(
    group
):
    """
    Menggabungkan r1, r2, r3 berdasarkan
    nilai run-level.

    Tidak menggabungkan seluruh frame mentah
    menjadi satu perhitungan.
    """

    first = group.iloc[0]

    # Jumlah repeat yang benar-benar mempunyai
    # minimal satu FRAME_SUCCESS.
    repeats_with_success = int(
        (
            group["Total_Frame_Sukses"]
            > 0
        ).sum()
    )

    return pd.Series({

        "No":
            int(first["No"]),

        "Arsitektur":
            first["Arsitektur"],

        "Resolusi":
            first["Resolusi"],

        "FPS":
            int(first["FPS"]),

        "Queue_Size":
            int(first["Queue_Size"]),

        "Node_Aktif":
            int(first["Node_Aktif"]),

        "Jumlah_Repeat":
            int(len(group)),

        "Repeat_Dengan_Success":
            repeats_with_success,

        # -----------------------------------------------------
        # DELAY
        # -----------------------------------------------------

        "Mean_End_to_End_Delay_ms":
            group[
                "Rata_Rata_End_to_End_Delay_ms"
            ].mean(),

        "SD_End_to_End_Delay_ms":
            sample_sd(
                group[
                    "Rata_Rata_End_to_End_Delay_ms"
                ]
            ),

        # -----------------------------------------------------
        # JITTER
        # -----------------------------------------------------

        "Mean_Jitter_ms":
            group[
                "Rata_Rata_Jitter_ms"
            ].mean(),

        "SD_Jitter_ms":
            sample_sd(
                group[
                    "Rata_Rata_Jitter_ms"
                ]
            ),

        # -----------------------------------------------------
        # SENT
        # -----------------------------------------------------

        "Mean_Total_Frame_Dikirim":
            group[
                "Total_Frame_Dikirim"
            ].mean(),

        "SD_Total_Frame_Dikirim":
            sample_sd(
                group[
                    "Total_Frame_Dikirim"
                ]
            ),

        # -----------------------------------------------------
        # SUCCESS
        # -----------------------------------------------------

        "Mean_Total_Frame_Sukses":
            group[
                "Total_Frame_Sukses"
            ].mean(),

        "SD_Total_Frame_Sukses":
            sample_sd(
                group[
                    "Total_Frame_Sukses"
                ]
            ),

        # -----------------------------------------------------
        # DROP
        # -----------------------------------------------------

        "Mean_Total_Frame_Drop":
            group[
                "Total_Frame_Drop"
            ].mean(),

        "SD_Total_Frame_Drop":
            sample_sd(
                group[
                    "Total_Frame_Drop"
                ]
            ),

        "Mean_Frame_Drop_Persen":
            group[
                "Frame_Drop_Persen"
            ].mean(),

        "SD_Frame_Drop_Persen":
            sample_sd(
                group[
                    "Frame_Drop_Persen"
                ]
            ),

        # -----------------------------------------------------
        # CPU
        # -----------------------------------------------------

        "Mean_CPU_Persen":
            group[
                "Rata_Rata_CPU_Persen"
            ].mean(),

        "SD_CPU_Persen":
            sample_sd(
                group[
                    "Rata_Rata_CPU_Persen"
                ]
            ),

        # -----------------------------------------------------
        # RAM
        # -----------------------------------------------------

        "Mean_RAM_Persen":
            group[
                "Rata_Rata_RAM_Persen"
            ].mean(),

        "SD_RAM_Persen":
            sample_sd(
                group[
                    "Rata_Rata_RAM_Persen"
                ]
            ),

        # -----------------------------------------------------
        # OUTPUT FPS
        # -----------------------------------------------------

        "Mean_Output_FPS":
            group[
                "Output_FPS"
            ].mean(),

        "SD_Output_FPS":
            sample_sd(
                group[
                    "Output_FPS"
                ]
            ),

        # -----------------------------------------------------
        # RESOURCE SAMPLE
        # -----------------------------------------------------

        "Mean_Jumlah_Sampel_Resource":
            group[
                "Jumlah_Sampel_Resource"
            ].mean(),
    })


# =============================================================
# 8. MAIN
# =============================================================

def main():

    print(
        "=" * 80
    )

    print(
        "SMARTCLASS FINAL SUMMARY"
    )

    print(
        "=" * 80
    )

    print(
        f"Raw directory:"
    )

    print(
        RAW_DIR
    )

    # ---------------------------------------------------------
    # CARI SENT CSV
    # ---------------------------------------------------------

    sent_files = sorted(
        glob.glob(
            os.path.join(
                RAW_DIR,
                "*_sent.csv"
            )
        )
    )

    print()

    print(
        f"Jumlah *_sent.csv ditemukan: "
        f"{len(sent_files)}"
    )

    if not sent_files:

        print(
            "ERROR: Tidak ada file "
            "*_sent.csv."
        )

        sys.exit(
            1
        )

    # ---------------------------------------------------------
    # SUMMARY PER RUN
    # ---------------------------------------------------------

    rows = []

    failed_files = []

    for index, sent_path in enumerate(
        sent_files,
        start=1
    ):

        try:

            row = summarize_one_run(
                sent_path
            )

            rows.append(
                row
            )

            print(
                f"[{index:03d}/"
                f"{len(sent_files):03d}] "
                f"OK | "
                f"{os.path.basename(sent_path)}"
            )

        except Exception as error:

            failed_files.append({
                "file":
                    os.path.basename(
                        sent_path
                    ),

                "error":
                    str(error),
            })

            print(
                f"[{index:03d}/"
                f"{len(sent_files):03d}] "
                f"GAGAL | "
                f"{os.path.basename(sent_path)} "
                f"-> {error}"
            )

    # ---------------------------------------------------------
    # JIKA ADA FILE GAGAL
    # ---------------------------------------------------------

    if failed_files:

        print()
        print(
            "=" * 80
        )

        print(
            "ADA FILE YANG GAGAL DIRINGKAS"
        )

        print(
            "=" * 80
        )

        for item in failed_files:

            print(
                f"{item['file']} "
                f"-> {item['error']}"
            )

        sys.exit(
            1
        )

    # ---------------------------------------------------------
    # DATAFRAME PER RUN
    # ---------------------------------------------------------

    per_run = pd.DataFrame(
        rows
    )

    per_run = per_run.sort_values(
        by=[
            "No",
            "Repeat"
        ]
    ).reset_index(
        drop=True
    )

    # ---------------------------------------------------------
    # VALIDASI 324 RUN
    # ---------------------------------------------------------

    if not validate_per_run(
        per_run
    ):

        print(
            "SUMMARY DIBATALKAN "
            "karena data belum lengkap."
        )

        sys.exit(
            1
        )

    # ---------------------------------------------------------
    # SIMPAN PER RUN
    # ---------------------------------------------------------

    per_run.to_csv(
        SUMMARY_PER_RUN_PATH,
        index=False
    )

    # ---------------------------------------------------------
    # AGGREGATE 3 REPEAT
    # ---------------------------------------------------------

    aggregate_rows = []

    for no, group in per_run.groupby(
        "No",
        sort=True
    ):

        aggregate_rows.append(
            aggregate_one_configuration(
                group
            )
        )

    aggregate = pd.DataFrame(
        aggregate_rows
    )

    aggregate = aggregate.sort_values(
        by="No"
    ).reset_index(
        drop=True
    )

    # ---------------------------------------------------------
    # VALIDASI AGGREGATE
    # ---------------------------------------------------------

    if len(aggregate) != 108:

        print(
            "ERROR: jumlah aggregate "
            f"= {len(aggregate)}, "
            "seharusnya 108."
        )

        sys.exit(
            1
        )

    if (
        aggregate["No"].min() != 1
        or
        aggregate["No"].max() != 108
    ):

        print(
            "ERROR: nomor konfigurasi "
            "bukan 1 sampai 108."
        )

        sys.exit(
            1
        )

    # ---------------------------------------------------------
    # ROUND KOLOM NUMERIK FLOAT
    # ---------------------------------------------------------

    for column in aggregate.columns:

        if column in [
            "No",
            "FPS",
            "Queue_Size",
            "Node_Aktif",
            "Jumlah_Repeat",
            "Repeat_Dengan_Success",
        ]:

            continue

        if pd.api.types.is_numeric_dtype(
            aggregate[column]
        ):

            aggregate[column] = (
                aggregate[column]
                .round(4)
            )

    # ---------------------------------------------------------
    # SIMPAN AGGREGATE
    # ---------------------------------------------------------

    aggregate.to_csv(
        SUMMARY_AGGREGATE_PATH,
        index=False
    )

    # ---------------------------------------------------------
    # INFORMASI AKHIR
    # ---------------------------------------------------------

    print()
    print(
        "=" * 80
    )

    print(
        "SUMMARY FINAL BERHASIL DIBUAT"
    )

    print(
        "=" * 80
    )

    print(
        f"Per-run rows : "
        f"{len(per_run)}"
    )

    print(
        f"Aggregate rows: "
        f"{len(aggregate)}"
    )

    print()

    print(
        "SUMMARY PER RUN:"
    )

    print(
        SUMMARY_PER_RUN_PATH
    )

    print()

    print(
        "SUMMARY AGGREGATE:"
    )

    print(
        SUMMARY_AGGREGATE_PATH
    )

    print(
        "=" * 80
    )


# =============================================================
# ENTRY POINT
# =============================================================

if __name__ == "__main__":
    main()