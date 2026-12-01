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

## So sánh theo tag

Mỗi dòng đổi một yếu tố so với dòng ngay trước nó. Hai cột throughput ghi số trước → sau theo img/s. p95 đo theo batch của lượt sau.

| Tag và commit | Nút thắt và thay đổi | Train trước → sau | Infer trước → sau | Infer p95 (ms) | Agreement |
| --- | --- | ---: | ---: | ---: | ---: |
| [`workers1`](../../results/s1/bench_workers1.json) `c4403e8` | CPU chuẩn bị batch tuần tự. Tăng worker 0 → 1. | 757,1 → 776,1 | 1.778,7 → 1.620,3 | 7,973 | 1,0000 |
| [`loss_sync`](../../results/s1/bench_loss_sync.json) `525992b` | Đồng bộ từng bước qua `loss.item()`. Gom loss đã detach và đưa về CPU khi in tiến độ. | 776,1 → 893,1 | 1.620,3 → 1.070,2 | 12,516 | 1,0000 |
| [`infer_batch64`](../../results/s1/bench_infer_batch64.json) `59bd494` | Batch nhỏ lặp nhiều lần gọi forward và đồng bộ. Tăng batch infer 16 → 64. | 893,1 → 864,4 | 1.070,2 → 2.247,1 | 8,919 | 1,0000 |
| [`workers4`](../../results/s1/bench_workers4.json) `ff4cfbc` | Bổ sung khả năng nạp batch lớn. Tăng worker 1 → 4. | 864,4 → 884,3 | 2.247,1 → 2.356,6 | 20,493 | 1,0000 |
| [`infer_amp`](../../results/s1/bench_infer_amp.json) `6b00149` | Forward infer dùng FP32. Dùng autocast FP16 trên CUDA. | 884,3 → 852,2 | 2.356,6 → 2.319,1 | 29,839 | 0,9985 |

- `workers1` cải thiện train 2,5% nhưng giảm infer 8,9% so với baseline đo lại. Chi phí khởi động, truyền batch giữa các process và tranh CPU là các khả năng. Kết quả infer thấp hơn mức dự đoán 1,20×.
- `loss_sync` tăng train 15,1% so với `workers1` và đạt train cao nhất. Giảm số lần đồng bộ loss là lý do hợp lý. Forward và loader infer giữ cùng cấu hình nên mức giảm infer của lượt này chưa thể quy cho thay đổi train.
- `infer_batch64` tăng throughput infer 2,10× so với lượt liền trước, phù hợp với việc chia chi phí cố định trên nhiều ảnh. p95 theo batch vẫn cao hơn baseline batch 16.
- `workers4` tăng infer thêm 4,9% so với `infer_batch64`, với p95 tăng từ 8,919 lên 20,493 ms và cold start tăng từ 0,289 lên 0,720 s. Runtime chỉ có 2 vCPU và DataLoader đã in cảnh báo về số worker. Nếu ưu tiên latency và khởi động nhanh, `infer_batch64` là một lựa chọn để kiểm tra thêm.
- `infer_amp` là lượt **không giúp ích về throughput infer**. So với `workers4`, throughput giảm khoảng 1,6% và p95 tăng từ 20,493 lên 29,839 ms, dù agreement vẫn đạt 0,9985. Autocast tạo thêm chi phí đổi kiểu trong mỗi forward và pipeline còn làm việc ngoài forward. Một lượt đo chưa đủ để tách overhead này khỏi dao động runtime.

## Lượt được chọn

Cả năm lượt đều chạy trên GPU, agreement ≥ 0,98 và loss ≤ 2,1824. Chọn `workers4` vì có throughput infer cao nhất, **2.356,6 img/s (1,32× baseline)**. Train của cùng tag là **884,3 img/s (1,17×)**, loss **1,9195**, p95 infer theo batch **20,493 ms** và cold start **0,7204 s**. Lượt train nhanh nhất là `loss_sync` với **893,1 img/s (1,18×)**. Ngưỡng speed-up T4 3,0× infer và 1,8× train là mục tiêu tự kiểm tạm thời theo rubric. [S1 export](../../results/s1.json) · [Đối chiếu commit theo tag](../../results/s1/cp2_revisions.json) · [Rubric](../../RUBRIC.md)
