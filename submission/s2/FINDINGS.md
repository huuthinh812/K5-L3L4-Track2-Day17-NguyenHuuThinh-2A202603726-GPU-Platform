# S2 — Kết quả CP3 và CP4

Matrix chạy trên Windows 11, Python 3.14.3, với 8 worker trên laptop có 12 luồng CPU. Dự đoán được commit tại `b8db28a` trước matrix. Hash của file dự đoán khớp `predictions_sha` trong kết quả đo. [Kiểm tra laptop](../../results/local.json) · [Dự đoán ban đầu](predictions.yaml) · [Matrix](../../results/s2/matrix.json)

## Dự đoán và số đo

Lượt starter hỏng ba ô processes do `lambda` cục bộ không pickle được và hỏng ô W3 async vì runner chưa triển khai. Demo spawn cũng tạo pool lúc module được import. Đưa phần tạo pool vào `__main__`, dùng hàm cấp module cho process runner, và giới hạn số coroutine đang làm IO bằng semaphore. Sau khi sửa, kiểm tra spawn, thứ tự kết quả và giới hạn concurrency đều đạt, matrix chạy được 12/12 ô. [Demo spawn](../../lab/s2/demo_spawn.py) · [Executors](../../lab/s2/executors.py)

Speed-up bằng thời gian tuần tự của cùng workload chia cho thời gian của mode đang xét. Tỷ lệ được tính từ số giây gốc và làm tròn hai chữ số.

| Việc | Mode | Dự đoán | Thời gian đo (s) | Speed-up đo | Đo trừ dự đoán |
| --- | --- | ---: | ---: | ---: | ---: |
| W1 | Sequential | — | 4,700 | 1,00× | — |
| W1 | Threads | 0,95× | 5,677 | 0,83× | −0,12 |
| W1 | Processes | 2,80× | 1,586 | 2,96× | +0,16 |
| W1 | Async | 0,99× | 5,091 | 0,92× | −0,07 |
| W2 | Sequential | — | 1,532 | 1,00× | — |
| W2 | Threads | 3,00× | 0,248 | 6,18× | +3,18 |
| W2 | Processes | 2,10× | 0,916 | 1,67× | −0,43 |
| W2 | Async | 0,99× | 1,785 | 0,86× | −0,13 |
| W3 | Sequential | — | 7,381 | 1,00× | — |
| W3 | Threads | 7,10× | 0,906 | 8,15× | +1,05 |
| W3 | Processes | 5,80× | 1,690 | 4,37× | −1,43 |
| W3 | Async | 7,40× | 0,918 | 8,04× | +0,64 |

- **W1.** Vòng lặp Python giữ GIL. Threads đạt 0,83× và async đạt 0,92×. Cả hai có thêm chi phí điều phối và W1 async tính trực tiếp trên event loop. Processes thực thi đồng thời trong các interpreter riêng và đạt 2,96×, gần dự đoán 2,80×.
- **W2.** `sha256` nhả GIL trên khối dữ liệu lớn nên threads đạt 6,18×, cao hơn dự đoán 3,00×. Processes đạt 1,67×, thấp hơn dự đoán 2,10×. Phép đo gồm tạo và đóng pool, nên overhead của spawn có thể đáng kể khi chỉ có 16 tác vụ. Async thực hiện phép băm trong event loop và đo được 0,86×.
- **W3.** Threads và async chồng thời gian chờ socket, lần lượt đo 8,15× và 8,04×. Hai thời gian chỉ chênh khoảng 12 ms trong một lượt đo. Tỷ lệ tính từ cả lượt tuần tự cũng chứa chi phí từng vòng socket và lập lịch. Processes đạt 4,37×. Thời gian khởi tạo và đóng pool là một nguyên nhân hợp lý khiến kết quả dưới dự đoán 5,80×.

## Scaling W1 bằng process và định luật Amdahl

Lượt scaling dùng `T(1)` của chính process runner làm mốc. Với từng `n > 1`, dùng `S(n) = T(1)/T(n)` và `s = (n/S(n) − 1)/(n − 1)`. [Số đo scaling](../../results/s2/scale_w1_processes.json)

| Process | Thời gian (s) | S(n) | Hiệu suất S(n)/n | s suy ra |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 3,882 | 1,000 | 100,0% | — |
| 2 | 1,989 | 1,952 | 97,6% | 0,025 |
| 4 | 1,535 | 2,529 | 63,2% | 0,194 |
| 8 | 1,321 | 2,939 | 36,7% | 0,246 |

Fit bình phương tối thiểu trên dạng `T(n)/T(1) − 1/n = s · (1 − 1/n)` cho ba mốc 2, 4 và 8 process cho **s hiệu dụng ≈ 0,192**. `s` suy ra từ từng mốc tăng từ 0,025 lên 0,246, cho thấy mô hình với một `s` cố định chỉ xấp xỉ các phép đo. Hệ số fit gom cả thời gian tuần tự và các ảnh hưởng phụ thuộc số worker, chẳng hạn chi phí tạo pool, điều phối và tốc độ khác nhau của 2 nhân P và 8 nhân E. Dữ liệu hiện tại chưa tách các ảnh hưởng này để ước lượng tỷ lệ code chạy tuần tự. Từ 4 lên 8 process, thời gian chỉ giảm khoảng 0,214 s.

## CP4 — Shard và so sánh policy

Chia theo ID kiện đầy đủ và hash BLAKE2b để mọi process tính cùng một rank. Với 6.000 kiện, bốn worker lần lượt nhận 1.525, 1.447, 1.481 và 1.547 kiện. Cả 6.000 kiện được xử lý đúng một lần. Imbalance bằng `1.547 / (6.000/4) = 1,0313`. [Kết quả shard](../../results/s2/shard.json)

Replay dùng cùng trace seed `1733`, công suất 8 tác vụ/giây mỗi worker và cold start **0,7204 s** đo trên T4 ở tag `workers4`. Cả hai policy phục vụ tổng cộng 1.609 tác vụ. Chi phí mô phỏng bằng worker-giây cộng `0,2 × số giây-tác vụ chờ quá SLO 2 s`. [S1 export](../../results/s1.json) · [CPU replay](../../results/s2/autoscale_cpu_sim.json) · [Queue replay](../../results/s2/autoscale_queue_sim.json)

| Chỉ số | CPU | Queue |
| --- | ---: | ---: |
| p95 chờ (s) | 121 | 1 |
| Worker-giây | 203 | 335 |
| Tỷ lệ chờ quá SLO 2 s | 92,67% | 0,00% |
| Giây-tác vụ chờ quá SLO | 96.338 | 0 |
| Chi phí mô phỏng | 19.470,6 | 335,0 |
| Số lần thay đổi số worker | 0 | 11 |

Policy CPU giữ một worker vì worker IO-bound chỉ dùng khoảng 15% CPU ngay cả khi bận. Policy queue dùng độ dài hàng đợi, tốc độ tăng backlog và công suất mỗi worker để thêm worker. Worker đang khởi động được tính trong tổng đã yêu cầu, còn worker Ready mới phục vụ. Hàng đợi phải trống đủ lâu trước khi giảm dần worker. Trên trace này, policy queue tốn thêm 132 worker-giây, giảm p95 khoảng 99,2% và giảm chi phí mô phỏng khoảng 98,3%. Với cold start dưới một giây và bước mô phỏng một giây, worker mới có thể phục vụ vào tick kế tiếp. Kết quả phụ thuộc trace và cold start. Cả sáu lượt tự kiểm với seed công khai và cold start 10 hoặc 40 giây đạt mức chi phí tối đa 1,25× tham chiếu. [Code policy](../../lab/s2/policy.py)
