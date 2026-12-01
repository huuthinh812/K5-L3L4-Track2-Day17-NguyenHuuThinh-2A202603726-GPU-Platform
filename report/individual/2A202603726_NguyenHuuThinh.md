# Báo cáo cá nhân · Lab 17

> Báo cáo tiến độ. Các kết luận về tối ưu, chạy song song và sizing sẽ cập nhật sau khi có kết quả tương ứng.

## 1. Thông tin học viên

- Họ và tên: Nguyễn Hữu Thịnh
- MSSV:2A202603726
- Lớp:L3/L4
- Email:26ai.thinhnh2@vinuni.edu.vn
- Link repo bài nộp:https://github.com/huuthinh812/K5-L3L4-Track2-Day17-NguyenHuuThinh-2A202603726-GPU-Platform.git
- Ngày học Day17 theo lịch lớp: Chờ xác nhận từ lịch lớp hoặc LMS.
- Môi trường S1 và laptop S2: S1 dùng Google Colab, Tesla T4 (15.360 MiB, compute capability 7.5, `sm_75`), 2 vCPU, Linux 6.6.159+, Python 3.13.16, driver NVIDIA 580.82.07, PyTorch 2.14.1+cu130, CUDA build 13.0 và cuDNN 92800. S2 dùng Windows 11, Intel Core i5-1235U (10 nhân, 12 luồng) và Python 3.14.3. [S1 env.json](../../results/env.json) · [S2 local.json](../../results/local.json)
- Nguồn S1: Hai JSON baseline gốc từ lượt Colab trên Tesla T4 đã có trong commit `5b3b09a`. Nguồn số đo dùng cho S3 sẽ ghi sau khi chọn và export tag CP2.

## 2. Tóm tắt cách làm

CP1 đã có bằng chứng môi trường GPU và laptop, cùng dữ liệu CIFAR-10 đã chuẩn bị. CP2 đã chốt baseline và chuẩn bị lượt `workers1` để đo trên T4. CP3 đã chạy matrix đủ 12 ô ở 8 worker và đo đường scaling W1. CP4 sẽ so sánh hai policy scale trên cùng trace, rồi CP5 dùng throughput, cold start và p95 đã export để tính số replica.

## 3. Kết quả và bằng chứng

### S1 — GPU

Hai commit CP1 là `4a64cc9` (setup) và `a7c3536` (môi trường GPU). Lượt `baseline` ghi nhận 767,8 img/s train và 1.496,1 img/s infer. Commit `5b3b09a` lưu hai JSON gốc và chẩn đoán trước khi sửa code. Commit `c4403e8` đổi riêng `NUM_WORKERS` thành 1 cho lượt `workers1`, đang chờ đo trên T4. [Benchmark](../../results/s1/bench_baseline.json) · [Profile](../../results/s1/profile_baseline_summary.json) · [STACK.md](../../submission/s1/STACK.md) · [OPTIMISE.md](../../submission/s1/OPTIMISE.md)

### S2 — Cụm worker

Commit `b8db28a` lưu chín dự đoán cho 8 worker trước khi đo. Sau khi sửa spawn và executors, matrix đạt 12/12 ô. W1 nhanh nhất với processes (2,96×), W2 với threads (6,18×), còn W3 với threads và async đều khoảng 8×. Đường scaling W1 cho ước lượng Amdahl hiệu dụng `s ≈ 0,192`. [Dự đoán ban đầu](../../submission/s2/predictions.yaml) · [Matrix](../../results/s2/matrix.json) · [Scaling W1](../../results/s2/scale_w1_processes.json) · [FINDINGS.md](../../submission/s2/FINDINGS.md)

### S3 — Thiết kế scale

Chờ `results/s1.json` và `results/s2.json` để tính công suất, số replica và headroom. Hồ sơ thiết kế và manifest sẽ được bổ sung khi có các đầu vào đó.

## 4. Quyết định kỹ thuật

Thử 1 worker trước vì profile train ghi nhận trung vị 8,45 ms/bước chờ batch, và Colab có 2 vCPU. Giữ batch 16 để kiểm tra liệu chuẩn bị batch song song có cải thiện throughput. S2 dùng hàm cấp module để process con có thể pickle lời gọi, và dùng semaphore để giữ số coroutine IO đang chạy trong giới hạn đã dự đoán. [Số baseline và giả thuyết](../../submission/s1/OPTIMISE.md) · [Executors](../../lab/s2/executors.py)

## 5. Khó khăn và cách xử lý

Hai JSON baseline đã được chuyển về repo và hash pipeline khớp lượt đo. Laptop dùng Intel Iris Xe, nên các lượt CP2 tiếp theo cần runtime GPU. Trong S2, lượt starter gặp `PicklingError` ở ba ô processes và `NotImplementedError` ở W3 async. Sau khi sửa runner, kiểm tra spawn, thứ tự trả kết quả và giới hạn concurrency đều đạt, và matrix chạy đủ 12 ô.

## 6. Tự đánh giá

- CP1 đã có kiểm tra GPU, kiểm tra laptop và `data/cifar10k.npz`.
- CP2 có commit baseline và commit `workers1`. Còn đo các tag tối ưu trên GPU và export tag được chọn.
- CP3 đã commit dự đoán trước khi đo, chạy `s2 spawn`, đo matrix và scaling, rồi đối chiếu kết quả trong `FINDINGS.md`.
- CP4 và CP5 chờ số đo. Các kết quả `status`, `s3 check` và `grade` sẽ được ghi khi chạy tự kiểm.
- Đã dùng ChatGPT/Codex để đọc đề, chuẩn bị môi trường và notebook CP1, đối chiếu cách benchmark tính các chỉ số, ghi chẩn đoán S1, xây dựng chín dự đoán S2, sửa spawn và executors, chạy đo CP3 và viết phân tích. Baseline S1 đến từ lượt Colab của học viên, còn kết quả CP3 do CLI sinh trực tiếp trên laptop.

## 7. Tài liệu tham khảo

Đối chiếu tiền xử lý ảnh, cách bấm giờ và đặc điểm ba workload với code của lab. [Pipeline S1](../../lab/s1/pipeline.py) · [Benchmark S1](../../lab/s1/bench.py) · [Workload S2](../../lab/s2/workloads.py) · [Harness S2](../../lab/s2/measure.py)

Nguồn dùng trong [STACK.md](../../submission/s1/STACK.md)

- Yêu cầu tương thích giữa CUDA runtime và driver, cùng các mã lỗi khi khởi tạo CUDA hoặc gọi kernel. [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html) · [CUDA Runtime API](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html)
- Điều kiện tương thích của mã GPU và PTX trên Turing và Hopper. [NVIDIA Turing Compatibility Guide](https://docs.nvidia.com/cuda/turing-compatibility-guide/) · [NVIDIA Hopper Compatibility Guide](https://docs.nvidia.com/cuda/hopper-compatibility-guide/)
- Cách PyTorch báo lỗi driver cũ và cách xem danh sách kiến trúc của wheel. [PyTorch CUDAFunctions.cpp](https://github.com/pytorch/pytorch/blob/main/c10/cuda/CUDAFunctions.cpp) · [PyTorch `torch.cuda.get_arch_list()`](https://docs.pytorch.org/docs/main/generated/torch.cuda.get_arch_list.html)
