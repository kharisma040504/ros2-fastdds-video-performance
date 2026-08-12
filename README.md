# ROS 2 Fast DDS Video Performance Testing

Source code pengujian skripsi:

**Karakteristik End-to-End Delay, Jitter, Frame Drop, Penggunaan CPU dan Memori terhadap Perubahan Frame Rate, Jumlah Node dan Panjang Antrean pada Fast DDS ROS 2**

## Deskripsi

Repository ini berisi source code pengujian performa sistem pemrosesan video multi-node menggunakan ROS 2 Humble dan Fast DDS.

Pengujian menggunakan dua arsitektur:

- Sequential
- Parallel dengan mekanisme fork-join

Pada arsitektur Parallel, sebuah frame dinyatakan `FRAME_SUCCESS` setelah seluruh cabang aktif dengan `Frame_Sequence` yang sama diterima oleh `merge_node`. Waktu akhir (`T_out`) ditentukan oleh cabang yang selesai terakhir.

## Lingkungan Pengujian

- Ubuntu 22.04 LTS
- ROS 2 Humble
- Fast DDS
- Python 3
- OpenCV
- rclpy
- cv_bridge
- psutil
- pandas

## Parameter Pengujian

- Payload: 1MP dan 12MP
- Input FPS: 20, 30, dan 40 FPS
- Queue Size: 5, 10, dan 20
- Jumlah Node: 2, 3, dan 4
- Arsitektur: Sequential dan Parallel
- Durasi: 60 detik per run
- Pengulangan: 3 kali

Total pengujian:

- 108 konfigurasi
- 324 run

## File Utama

- `frame_node.py`
- `detection_node.py`
- `recognition_node.py`
- `expression_node.py`
- `activity_node.py`
- `merge_node.py`
- `experiment.launch.py`
- `run_experiment.py`
- `make_summary.py`

## Hasil Pengujian

Data pengujian terdiri dari:

- `sent.csv`
- `result.csv`
- `resource.csv`
- `summary_per_run.csv`
- `summary_aggregate.csv`

## Custom Message

Package `smartclass_msgs` digunakan untuk komunikasi antar-node ROS 2, terutama:

- `FrameCv`
- `BondingBoxCv`

## Catatan

Repository ini menggunakan kode pengujian final dengan:

- 3 pengulangan setiap konfigurasi
- mekanisme fork-join pada arsitektur Parallel
- `FRAME_SUCCESS`
- `Last_Branch`
- 108 konfigurasi
- 324 run