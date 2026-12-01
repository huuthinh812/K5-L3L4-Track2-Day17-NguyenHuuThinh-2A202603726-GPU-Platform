# S1 — Tối ưu pipeline GPU

## Chẩn đoán trước khi sửa code

1. **Nút thắt của train và infer.** Train dành 8,45 ms/bước để chờ batch trong profile, khoảng 28,2% tổng hai thời gian median được báo, và 21,51 ms/bước cho chuyển dữ liệu cùng tính toán. Với infer, toàn pipeline mất trung bình 10,69 ms/batch, trong đó `infer_step` chiếm 3,80 ms (35,5%). Khoảng 6,89 ms còn lại gồm lấy và chuẩn bị batch, truyền lên GPU, đồng bộ và lấy dự đoán về CPU.
2. **Nguyên nhân trong `pipeline.py`.** `ParcelImages.__getitem__` resize 32×32 lên 64×64, đổi sang tensor và chuẩn hóa trên CPU. Với `NUM_WORKERS = 0`, tiến trình chính chuẩn bị batch, nên không có worker chuẩn bị batch kế tiếp song song. Trong train, `loss.item()` còn buộc CPU chờ kết quả CUDA ở mỗi bước, lặp 625 lần trong baseline. Infer hiện chạy forward với model FP32.
3. **Thử nghiệm đầu tiên.** Đổi riêng `NUM_WORKERS` từ 0 lên 1, giữ batch 16 và độ chính xác FP32. Trên Colab có 2 vCPU, dự đoán throughput tăng khoảng **1,15× train** và **1,20× infer** nhờ chuẩn bị trước batch, sau khi tính chi phí chạy worker và chuyển batch giữa các tiến trình. Đo với tag `workers1` để kiểm tra.

## Số đo baseline

Chẩn đoán ban đầu dùng lượt Colab đầu tiên, lưu trong commit `5b3b09a`. Colab cấp runtime khác khi đo tối ưu, nên notebook đo lại baseline bằng đúng hash pipeline `39106c29a962b173`. Bảng dưới dùng **baseline đo lại trên cùng Tesla T4** với cả năm lượt tối ưu. Runtime có 2 vCPU, train và infer dùng batch 16, 0 worker ở baseline. [Môi trường lượt đo](../../results/env.json) · [Benchmark gốc](../../results/s1/original/bench_baseline.json) · [Profile gốc](../../results/s1/original/profile_baseline_summary.json) · [Benchmark đo lại](../../results/s1/bench_baseline.json) · [Profile đo lại](../../results/s1/profile_baseline_summary.json)

| Chỉ số | Train | Infer |
| --- | ---: | ---: |
| Throughput | 757,1 img/s | 1.778,7 img/s |
| Thời gian toàn pipeline | 13,208 s/epoch, 625 bước (21,13 ms/bước) | 9,00 ms/batch, quy đổi từ throughput |
| Thời gian trong profile train | 6,33 ms chờ dữ liệu, 17,62 ms chuyển và tính | — |
| Trung bình trong `infer_step` | — | 3,53 ms/batch |
| p50 / p95 của `infer_step` | — | 3,475 / 4,094 ms |
| Kiểm tra tính đúng | Loss trung bình ở 20% bước cuối 1,8978, giới hạn 2,1824 | Agreement 1,000, yêu cầu tối thiểu 0,98 |
| Cold start | — | 0,2028 s |

Thời gian chờ dữ liệu chiếm khoảng 26,4% tổng hai trung vị ở lượt profile đo lại, so với 28,2% ở profile ban đầu. Benchmark train chạy nhanh hơn profile. p50 và p95 infer đo từ sau khi batch lên GPU đến lúc forward hoàn tất và GPU đã đồng bộ. Đồng hồ cold start bắt đầu sau khi đọc checkpoint từ đĩa và dừng sau batch đầu tiên. [Cách benchmark bấm giờ](../../lab/s1/bench.py)

## Kết luận nút thắt bổ sung sau khi đo

**Train.** Chuyển dữ liệu và tính toán chiếm phần lớn thời gian trong profile, khoảng 73,6% tổng hai trung vị ở baseline đo lại. Chờ CPU chuẩn bị batch chiếm khoảng 26,4% còn lại và là một nút thắt phụ. `loss.item()` đồng bộ mỗi bước là một ứng viên tối ưu trong vòng train. Profile hiện gộp thời gian truyền và tính toán nên chưa xác định được chi phí riêng của từng phần.

**Infer.** Nút thắt chính ở phần ngoài `infer_step` trong baseline. Lượt đo lại mất khoảng 9,00 ms/batch toàn pipeline, trong đó 3,53 ms nằm trong `infer_step` và khoảng 5,47 ms (61%) nằm ở phần lấy batch, truyền dữ liệu, đồng bộ và trả dự đoán. Phép đo tổng hợp chưa tách riêng chi phí của từng khâu. [Benchmark baseline](../../results/s1/bench_baseline.json) · [Profile baseline](../../results/s1/profile_baseline_summary.json)

## So sánh theo tag

Mỗi dòng đổi một yếu tố so với dòng ngay trước nó. Hai cột throughput ghi số trước → sau theo img/s. p95 đo theo batch của lượt sau.

Mỗi tag chỉ chạy một lần. Sai khác giữa các dòng có thể gồm cả ảnh hưởng của thay đổi và dao động runtime. Bốn giả thuyết của `loss_sync`, `infer_batch64`, `workers4` và `infer_amp` đã được ghi trước các lượt đo. [Giả thuyết trong commit `88615df`](https://github.com/huuthinh812/K5-L3L4-Track2-Day17-NguyenHuuThinh-2A202603726-GPU-Platform/blob/88615df/submission/s1/OPTIMISE.md#so-sánh-theo-tag)

| Tag và commit | Nút thắt và thay đổi | Train trước → sau | Infer trước → sau | Infer p95 (ms) | Agreement |
| --- | --- | ---: | ---: | ---: | ---: |
| [`workers1`](../../results/s1/bench_workers1.json) `c4403e8` | CPU chuẩn bị batch tuần tự. Tăng worker 0 → 1. | 757,1 → 776,1 | 1.778,7 → 1.620,3 | 7,973 | 1,0000 |
| [`loss_sync`](../../results/s1/bench_loss_sync.json) `525992b` | Đồng bộ từng bước qua `loss.item()`. Gom loss đã detach và đưa về CPU khi in tiến độ. | 776,1 → 893,1 | 1.620,3 → 1.070,2 | 12,516 | 1,0000 |
| [`infer_batch64`](../../results/s1/bench_infer_batch64.json) `59bd494` | Batch nhỏ lặp nhiều lần gọi forward và đồng bộ. Tăng batch infer 16 → 64. | 893,1 → 864,4 | 1.070,2 → 2.247,1 | 8,919 | 1,0000 |
| [`workers4`](../../results/s1/bench_workers4.json) `ff4cfbc` | Bổ sung khả năng nạp batch lớn. Tăng worker 1 → 4. | 864,4 → 884,3 | 2.247,1 → 2.356,6 | 20,493 | 1,0000 |
| [`infer_amp`](../../results/s1/bench_infer_amp.json) `6b00149` | Forward infer dùng FP32. Dùng autocast FP16 trên CUDA. | 884,3 → 852,2 | 2.356,6 → 2.319,1 | 29,839 | 0,9985 |

- `workers1` đo được **1,025× train** và **0,911× infer** so với baseline đo lại. Cả hai thấp hơn dự đoán **1,15× train** và **1,20× infer**. Chi phí khởi động, truyền batch giữa các process và tranh CPU là các giả thuyết cho phần chênh lệch.
- `loss_sync` ghi nhận train cao hơn `workers1` 15,1%, cùng chiều với giả thuyết giảm đồng bộ loss. Code infer và cấu hình loader infer giống `workers1`, nhưng throughput infer giảm khoảng 34% từ 1.620,3 xuống 1.070,2 img/s. Chênh lệch lớn khi đường infer giữ nguyên cho thấy cần đo lặp trước khi quy mức thay đổi cho code.
- `infer_batch64` đạt **2,10×** so với `loss_sync`, lượt có infer thấp bất thường, **1,39×** so với `workers1` và **1,26×** so với baseline đo lại. Các mốc đều cùng chiều với giả thuyết tăng throughput khi gom batch lớn. p95 theo batch cao hơn baseline batch 16.
- `workers4` ghi nhận throughput infer cao hơn `infer_batch64` 4,9% trong một lần đo. P95 theo batch tăng từ 8,919 lên 20,493 ms và cold start từ 0,289 lên 0,720 s, cũng chỉ đo một lần. DataLoader cảnh báo runtime có 2 vCPU. Chưa đủ lần đo để xác nhận lợi ích throughput hoặc độ lớn của đánh đổi latency và cold start.
- `infer_amp` **chưa cho thấy lợi ích trong lượt đo này**. So với `workers4`, throughput infer thấp hơn khoảng 1,6% và p95 theo batch cao hơn, từ 20,493 lên 29,839 ms. Agreement vẫn đạt 0,9985. Overhead đổi kiểu khi autocast là một giả thuyết chưa được đo riêng. Cần lặp hai cấu hình để xác định chênh lệch throughput có tái lập được hay không.

## Lượt được chọn

Cả năm lượt đều chạy trên GPU, agreement ≥ 0,98 và loss ≤ 2,1824. Export `workers4` vì có throughput infer **cao nhất quan sát được**, **2.356,6 img/s (1,32× baseline)**. Train của cùng tag là **884,3 img/s (1,17×)**, loss **1,9195**, p95 infer theo batch **20,493 ms** và cold start **0,7204 s**. Lượt train cao nhất quan sát được là `loss_sync` với **893,1 img/s (1,18×)**. Ngưỡng speed-up T4 3,0× infer và 1,8× train là mục tiêu tự kiểm tạm thời theo rubric. [S1 export](../../results/s1.json) · [Đối chiếu commit theo tag](../../results/s1/cp2_revisions.json) · [Rubric](../../RUBRIC.md)
