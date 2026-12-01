# Báo cáo cá nhân · Lab 17

> S1 đo trên Colab T4. S2 dùng cold start từ tag `workers4` để replay hai policy. S3 dùng thông lượng đo được để tính công suất thiết kế.

## 1. Thông tin học viên

- Họ và tên: Nguyễn Hữu Thịnh
- MSSV:2A202603726
- Lớp:L3/L4
- Email:26ai.thinhnh2@vinuni.edu.vn
- Link repo bài nộp:https://github.com/huuthinh812/K5-L3L4-Track2-Day17-NguyenHuuThinh-2A202603726-GPU-Platform.git
- Ngày học Day17 theo lịch lớp: Chờ xác nhận từ lịch lớp hoặc LMS.
- Môi trường S1 và laptop S2: S1 dùng Google Colab, Tesla T4 (15.360 MiB, compute capability 7.5, `sm_75`), 2 vCPU, Linux 6.6.159+, Python 3.13.16, driver NVIDIA 580.82.07, PyTorch 2.14.1+cu130, CUDA build 13.0 và cuDNN 92800. S2 dùng Windows 11, Intel Core i5-1235U (10 nhân, 12 luồng) và Python 3.14.3. [S1 env.json](../../results/env.json) · [S2 local.json](../../results/local.json)
- Nguồn S1: Lượt Colab T4 đo lại baseline và cả năm tag tối ưu trên cùng runtime. Chọn `workers4` vì có throughput infer cao nhất trong các lượt hợp lệ. Export dùng làm đầu vào S2 và S3. Baseline ban đầu giữ trong commit `5b3b09a` và thư mục `original/`. [Baseline đo lại](../../results/s1/bench_baseline.json) · [Baseline ban đầu](../../results/s1/original/bench_baseline.json) · [S1 export](../../results/s1.json)

## 2. Tóm tắt cách làm

CP1 đã có bằng chứng môi trường GPU và laptop, cùng CIFAR-10 đã chuẩn bị. CP2 đo baseline, profile và năm cấu hình tối ưu trên T4. CP3 đo đủ 12 ô matrix ở 8 worker và đường scaling W1. CP4 chia đều 6.000 kiện và so hai policy trên cùng trace. CP5 dùng throughput đo trên GPU, cold start và p95 replay S2 để lập thiết kế phân loại kiện qua camera cho 100 trạm kho.

## 3. Kết quả và bằng chứng

### S1 — GPU

Hai commit CP1 là `4a64cc9` (setup) và `a7c3536` (môi trường GPU). Commit `5b3b09a` lưu hai JSON baseline đầu tiên và chẩn đoán trước khi sửa code. Lượt đo lại trên runtime tối ưu có baseline **757,1 img/s train** và **1.778,7 img/s infer**. Năm lượt tối ưu dùng các commit `c4403e8`, `525992b`, `59bd494`, `ff4cfbc` và `6b00149`. `workers4` đạt **2.356,6 img/s infer**, **20,493 ms p95 theo batch** và **0,7204 s cold start**, agreement **1,0000**. Merge `abdbcf0` đưa đúng pipeline của `workers4` vào nhánh nộp. [Benchmark baseline](../../results/s1/bench_baseline.json) · [Profile](../../results/s1/profile_baseline_summary.json) · [Tag và commit](../../results/s1/cp2_revisions.json) · [STACK.md](../../submission/s1/STACK.md) · [OPTIMISE.md](../../submission/s1/OPTIMISE.md)

### S2 — Cụm worker

Commit `b8db28a` lưu chín dự đoán cho 8 worker trước khi đo. Sau khi sửa spawn và executors, matrix đạt 12/12 ô. W1 nhanh nhất với processes (2,96×), W2 với threads (6,18×), còn W3 với threads và async đều khoảng 8×. Đường scaling W1 cho ước lượng Amdahl hiệu dụng `s ≈ 0,192`. [Dự đoán ban đầu](../../submission/s2/predictions.yaml) · [Matrix](../../results/s2/matrix.json) · [Scaling W1](../../results/s2/scale_w1_processes.json) · [FINDINGS.md](../../submission/s2/FINDINGS.md)

Shard xử lý đúng 6.000 kiện, mất 0, trùng 0 và imbalance 1,0313×. Trên cùng trace seed `1733` và cold start đo được 0,7204 s, policy queue giảm p95 từ 121 s xuống 1 s và giảm chi phí từ 19.470,6 xuống 335,0 đơn vị mô phỏng. [Shard](../../results/s2/shard.json) · [CPU replay](../../results/s2/autoscale_cpu_sim.json) · [Queue replay](../../results/s2/autoscale_queue_sim.json) · [S2 export](../../results/s2.json)

### S3 — Thiết kế scale

LogiX-VN gợi ý làn phân loại từ ảnh kiện cho 100 trạm kho. Với tải giả định 1.200 request/s và công suất suy từ tag `workers4`, thiết kế tính 5 API replica và 2 replica T4 ở peak. SLO end-to-end đặt ở p95 300 ms và một GPU được giữ ấm ngoài peak. [design.yaml](../../submission/s3/design.yaml) · [DESIGN.md](../../submission/s3/DESIGN.md) · [Namespace và quota](../../submission/s3/manifests/00-namespace.yaml) · [API](../../submission/s3/manifests/10-api.yaml) · [GPU](../../submission/s3/manifests/20-gpu.yaml) · [GPU autoscaler](../../submission/s3/manifests/30-gpu-scale.yaml)

## 4. Quyết định kỹ thuật

Thử 1 worker trước vì profile train ban đầu ghi nhận trung vị 8,45 ms/bước chờ batch. Lượt `workers1` chỉ tăng train 2,5% và giảm infer 8,9% trên baseline đo lại. `workers4` được chọn theo throughput infer. Cấu hình `infer_batch64` với một worker có p95 và cold start thấp hơn, nên phù hợp để kiểm tra thêm nếu ưu tiên hai chỉ số đó. S2 dùng BLAKE2b của toàn bộ ID kiện để chia ổn định và dùng backlog để scale. **1 s** là phân vị 95 của thời gian từ lúc tác vụ vào queue tới lúc được worker lấy trong replay một giây mỗi tick. Nếu cold start tăng, p95 có thể tăng theo lượng việc đến trước khi worker bổ sung Ready. [Phân tích S1](../../submission/s1/OPTIMISE.md) · [Policy](../../lab/s2/policy.py) · [Queue replay](../../results/s2/autoscale_queue_sim.json)

## 5. Khó khăn và cách xử lý

Laptop dùng Intel Iris Xe nên CP2 chạy trên Colab. Colab cấp một runtime T4 khác, do đó notebook đo lại baseline và profile cùng phiên với các tag tối ưu. Khi nhập ZIP, hash pipeline của sáu lượt được đối chiếu với Git và số trong export được đối chiếu với raw benchmark. Trong S2, lượt starter gặp `PicklingError` ở ba ô processes và `NotImplementedError` ở W3 async. Sau khi sửa runner, kiểm tra spawn, thứ tự trả kết quả và giới hạn concurrency đều đạt, matrix chạy đủ 12 ô. [Notebook Colab](../../notebooks/cp2_trials_colab.ipynb)

## 6. Tự đánh giá

- CP1 đã có kiểm tra GPU, kiểm tra laptop và `data/cifar10k.npz`.
- CP2 có benchmark và profile baseline, năm lượt hợp lệ và export `workers4`. `infer_amp` làm throughput infer giảm và p95 tăng so với `workers4`.
- CP3 đã commit dự đoán trước khi đo, chạy `s2 spawn`, đo matrix và scaling, rồi đối chiếu kết quả trong `FINDINGS.md`.
- CP4 có shard, hai policy replay và `s2.json`. CP5 có thiết kế, bốn manifest mẫu và đạt `s3 check` **19/19**, đối chiếu được với số GPU và replay đã export. Triển khai cụm thực cần image, dịch vụ và kiểm tải nêu trong thiết kế.
- `status` báo **14/14** và `grade` báo **61/67** điểm script. S1 đạt 19/25, S2 đạt 30/30 và S3 đạt 12/12. Speed-up tốt nhất là 1,32× infer và 1,18× train, dưới mục tiêu tự kiểm tạm thời của T4 là 3,0× infer và 1,8× train. Điểm chính thức còn phụ thuộc rubric và vấn đáp. [Điểm tự kiểm](../../results/score_public.json)
- Đã dùng ChatGPT/Codex để đọc đề, chuẩn bị môi trường và notebook, ghi chẩn đoán S1, xây dựng dự đoán S2, sửa code CP2–CP4, chạy CLI trên laptop, phân tích số đo và soạn S3. Học viên chạy notebook trên Colab T4 và cung cấp ZIP. Codex kiểm hash và số liệu sau khi nhận ZIP. Kết quả CP3, CP4 và tự kiểm do CLI sinh trực tiếp.

## 7. Tài liệu tham khảo

Đối chiếu tiền xử lý ảnh, cách bấm giờ và đặc điểm ba workload với code của lab. [Pipeline S1](../../lab/s1/pipeline.py) · [Benchmark S1](../../lab/s1/bench.py) · [Workload S2](../../lab/s2/workloads.py) · [Harness S2](../../lab/s2/measure.py)

Nguồn dùng trong [STACK.md](../../submission/s1/STACK.md)

- Yêu cầu tương thích giữa CUDA runtime và driver, cùng các mã lỗi khi khởi tạo CUDA hoặc gọi kernel. [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html) · [CUDA Runtime API](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html)
- Điều kiện tương thích của mã GPU và PTX trên Turing và Hopper. [NVIDIA Turing Compatibility Guide](https://docs.nvidia.com/cuda/turing-compatibility-guide/) · [NVIDIA Hopper Compatibility Guide](https://docs.nvidia.com/cuda/hopper-compatibility-guide/)
- Cách PyTorch báo lỗi driver cũ và cách xem danh sách kiến trúc của wheel. [PyTorch CUDAFunctions.cpp](https://github.com/pytorch/pytorch/blob/main/c10/cuda/CUDAFunctions.cpp) · [PyTorch `torch.cuda.get_arch_list()`](https://docs.pytorch.org/docs/main/generated/torch.cuda.get_arch_list.html)

Nguồn triển khai S3

- Giá T4 on-demand và cách chỉ định T4 cho node pool. [Bảng giá Google Cloud](https://cloud.google.com/products/compute/pricing/accelerator-optimized) · [GPU trên GKE](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/gpus)
- Tín hiệu hàng đợi, lịch giữ replica và các probe của pod. [KEDA Prometheus](https://keda.sh/docs/2.21/scalers/prometheus/) · [KEDA Cron](https://keda.sh/docs/2.21/scalers/cron/) · [Kubernetes probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
