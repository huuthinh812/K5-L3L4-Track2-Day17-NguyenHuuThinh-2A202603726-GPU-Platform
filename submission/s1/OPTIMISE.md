# S1 — Tối ưu pipeline GPU

## Chẩn đoán trước khi sửa code

1. **Nút thắt của train và infer.** Train dành 8,45 ms/bước để chờ batch trong profile, khoảng 28,2% tổng hai thời gian median được báo, và 21,51 ms/bước cho chuyển dữ liệu cùng tính toán. Với infer, toàn pipeline mất trung bình 10,69 ms/batch, trong đó `infer_step` chiếm 3,80 ms (35,5%). Khoảng 6,89 ms còn lại gồm lấy và chuẩn bị batch, truyền lên GPU, đồng bộ và lấy dự đoán về CPU.
2. **Nguyên nhân trong `pipeline.py`.** `ParcelImages.__getitem__` resize 32×32 lên 64×64, đổi sang tensor và chuẩn hóa trên CPU. Với `NUM_WORKERS = 0`, tiến trình chính chuẩn bị batch, nên không có worker chuẩn bị batch kế tiếp song song. Trong train, `loss.item()` còn buộc CPU chờ kết quả CUDA ở mỗi bước, lặp 625 lần trong baseline. Infer hiện chạy forward với model FP32.
3. **Thử nghiệm đầu tiên.** Đổi riêng `NUM_WORKERS` từ 0 lên 1, giữ batch 16 và độ chính xác FP32. Trên Colab có 2 vCPU, dự đoán throughput tăng khoảng **1,15× train** và **1,20× infer** nhờ chuẩn bị trước batch, sau khi tính chi phí chạy worker và chuyển batch giữa các tiến trình. Đo với tag `workers1` để kiểm tra.

## Số đo baseline

Hai JSON gốc đã được nhập từ lượt Colab. Benchmark hợp lệ trên Tesla T4, 2 vCPU, batch 16 và 0 worker cho cả train lẫn infer. Hash pipeline `39106c29a962b173` khớp với bản code baseline trong repo. [Thông tin môi trường](../../results/env.json) · [Benchmark baseline](../../results/s1/bench_baseline.json) · [Profile baseline](../../results/s1/profile_baseline_summary.json)

| Chỉ số | Train | Infer |
| --- | ---: | ---: |
| Throughput | 767,8 img/s | 1.496,1 img/s |
| Thời gian toàn pipeline | 13,025 s/epoch, 625 bước (20,84 ms/bước) | 10,69 ms/batch, quy đổi từ throughput |
| Thời gian trong profile train | 8,45 ms chờ dữ liệu, 21,51 ms chuyển và tính | — |
| Trung bình trong `infer_step` | — | 3,80 ms/batch |
| p50 / p95 của `infer_step` | — | 3,597 / 4,789 ms |
| Kiểm tra tính đúng | Loss trung bình ở 20% bước cuối 1,8809, giới hạn 2,1630 | Agreement 1,000, yêu cầu tối thiểu 0,98 |
| Cold start | — | 0,2062 s |

Tỷ lệ chờ dữ liệu 28,2% mô tả lượt profile riêng. Benchmark train chạy nhanh hơn, nên tỷ lệ đó chỉ dùng để chọn thử nghiệm. p50 và p95 infer đo từ sau khi batch lên GPU đến lúc forward hoàn tất và GPU đã đồng bộ. Đồng hồ cold start bắt đầu sau khi đọc checkpoint từ đĩa và dừng sau batch đầu tiên. [Cách benchmark bấm giờ](../../lab/s1/bench.py)

## So sánh theo tag

| Tag | Nút thắt | Một thay đổi | Kết quả | Giải thích |
| --- | --- | --- | --- | --- |
| `baseline` | Train chờ batch và đồng bộ mỗi bước. Infer dành khoảng 64,5% thời gian ngoài `infer_step`. | Cấu hình gốc | 767,8 img/s train, 1.496,1 img/s infer | Dùng làm mốc so sánh cho các thử nghiệm trên cùng T4. |
| `workers1` (dự kiến) | Chuẩn bị batch bằng tiến trình chính | `NUM_WORKERS = 1` | Chờ đo | Kiểm tra liệu chuẩn bị batch song song có bù được chi phí chạy worker. |
| `loss_sync` (dự kiến) | `loss.item()` đồng bộ CUDA ở mỗi bước | Gom các loss đã detach thành tensor và đưa về CPU vào lúc in tiến độ | Chờ đo | Dự kiến tăng throughput train. Infer giữ cùng cấu hình với `workers1`. |
| `infer_batch64` (dự kiến) | Batch 16 khiến chi phí gọi forward và đồng bộ lặp nhiều lần | Tăng riêng `INFER_BATCH` lên 64 | Chờ đo | Dự kiến tăng throughput infer. Cần đo lại p95 theo batch vì kích thước batch tăng. |
| `workers4` (dự kiến) | Tiền xử lý có thể vẫn chiếm thời gian khi tăng batch infer | Tăng riêng số worker từ 1 lên 4 | Chờ đo | Có thể chậm hơn `infer_batch64` do tranh CPU và chi phí chuyển batch trên runtime có 2 vCPU. |
| `infer_amp` (dự kiến) | Forward infer dùng FP32 | Dùng autocast FP16 trong forward CUDA | Chờ đo | Dự kiến giảm thời gian forward trên T4. Kiểm tra agreement từ 0,98 trở lên. |

Đo từng phiên bản theo thứ tự và so với phiên bản ngay trước nó. Chỉ chọn tag đáp ứng agreement và loss guard. Cần ít nhất ba lượt hợp lệ và giữ cả lượt có số đo cho thấy thay đổi không giúp ích. Khi runtime mới khác máy baseline ban đầu, đo lại cấu hình gốc trên chính runtime mới trước khi so sánh.
