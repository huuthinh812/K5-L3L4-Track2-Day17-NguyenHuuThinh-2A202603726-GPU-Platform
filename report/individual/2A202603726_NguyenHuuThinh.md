# Báo cáo cá nhân · Lab 17

> Baseline S1 đo trên Colab T4. Phần autoscale và thiết kế dùng fixture S1 trong lúc chờ các lượt tối ưu GPU.

## 1. Thông tin học viên

- Họ và tên: Nguyễn Hữu Thịnh
- MSSV:2A202603726
- Lớp:L3/L4
- Email:26ai.thinhnh2@vinuni.edu.vn
- Link repo bài nộp:https://github.com/huuthinh812/K5-L3L4-Track2-Day17-NguyenHuuThinh-2A202603726-GPU-Platform.git
- Ngày học Day17 theo lịch lớp: Chờ xác nhận từ lịch lớp hoặc LMS.
- Môi trường S1 và laptop S2: S1 dùng Google Colab, Tesla T4 (15.360 MiB, compute capability 7.5, `sm_75`), 2 vCPU, Linux 6.6.159+, Python 3.13.16, driver NVIDIA 580.82.07, PyTorch 2.14.1+cu130, CUDA build 13.0 và cuDNN 92800. S2 dùng Windows 11, Intel Core i5-1235U (10 nhân, 12 luồng) và Python 3.14.3. [S1 env.json](../../results/env.json) · [S2 local.json](../../results/local.json)
- Nguồn S1: Hai JSON baseline gốc từ lượt Colab trên Tesla T4 nằm trong commit `5b3b09a`. `results/s1.json` là bản sao nguyên gốc của fixture dự phòng (`valid: false`), dùng để chạy CP4 và sizing CP5 trong lúc chờ số tối ưu GPU. [Baseline](../../results/s1/bench_baseline.json) · [Fixture](../../results/s1.json)

## 2. Tóm tắt cách làm

CP1 đã có bằng chứng môi trường GPU và laptop, cùng CIFAR-10 đã chuẩn bị. CP2 có benchmark, profile và năm phiên bản tối ưu để chạy trên GPU. CP3 đã đo đủ 12 ô matrix ở 8 worker và đường scaling W1. CP4 chia đều 6.000 kiện và so hai policy trên cùng trace. CP5 dùng throughput và cold start của fixture S1 cùng p95 replay S2 để lập thiết kế phân loại kiện qua camera cho 100 trạm kho.

## 3. Kết quả và bằng chứng

### S1 — GPU

Hai commit CP1 là `4a64cc9` (setup) và `a7c3536` (môi trường GPU). Lượt `baseline` ghi nhận 767,8 img/s train và 1.496,1 img/s infer. Commit `5b3b09a` lưu hai JSON gốc và chẩn đoán trước khi sửa code. Các lượt chờ đo là `workers1` ở `c4403e8`, `loss_sync` ở `525992b`, `infer_batch64` ở `59bd494`, `workers4` ở `ff4cfbc` và `infer_amp` ở `6b00149`. [Benchmark](../../results/s1/bench_baseline.json) · [Profile](../../results/s1/profile_baseline_summary.json) · [STACK.md](../../submission/s1/STACK.md) · [OPTIMISE.md](../../submission/s1/OPTIMISE.md) · [Notebook Colab](../../notebooks/cp2_trials_colab.ipynb)

### S2 — Cụm worker

Commit `b8db28a` lưu chín dự đoán cho 8 worker trước khi đo. Sau khi sửa spawn và executors, matrix đạt 12/12 ô. W1 nhanh nhất với processes (2,96×), W2 với threads (6,18×), còn W3 với threads và async đều khoảng 8×. Đường scaling W1 cho ước lượng Amdahl hiệu dụng `s ≈ 0,192`. [Dự đoán ban đầu](../../submission/s2/predictions.yaml) · [Matrix](../../results/s2/matrix.json) · [Scaling W1](../../results/s2/scale_w1_processes.json) · [FINDINGS.md](../../submission/s2/FINDINGS.md)

Shard xử lý đúng 6.000 kiện, mất 0, trùng 0 và imbalance 1,0313×. Trên cùng trace seed `1733` và cold start 20 s từ fixture, policy queue giảm p95 từ 121 s xuống 14 s và giảm chi phí từ 19.470,6 xuống 2.160,4 đơn vị mô phỏng. [Shard](../../results/s2/shard.json) · [CPU replay](../../results/s2/autoscale_cpu_sim.json) · [Queue replay](../../results/s2/autoscale_queue_sim.json) · [S2 export](../../results/s2.json)

### S3 — Thiết kế scale

LogiX-VN gợi ý làn phân loại từ ảnh kiện cho 100 trạm kho. Với tải giả định 1.200 request/s, thiết kế tính 5 API replica và 2 replica T4 ở peak, đặt SLO end-to-end p95 300 ms và giữ một GPU ấm ngoài peak. Sizing sẽ được tính lại từ tag thật khi CP2 có kết quả. [design.yaml](../../submission/s3/design.yaml) · [DESIGN.md](../../submission/s3/DESIGN.md) · [Namespace và quota](../../submission/s3/manifests/00-namespace.yaml) · [API](../../submission/s3/manifests/10-api.yaml) · [GPU](../../submission/s3/manifests/20-gpu.yaml) · [GPU autoscaler](../../submission/s3/manifests/30-gpu-scale.yaml)

## 4. Quyết định kỹ thuật

Thử 1 worker trước vì profile train ghi nhận trung vị 8,45 ms/bước chờ batch, và Colab có 2 vCPU. Giữ batch 16 để kiểm tra lợi ích chuẩn bị batch song song. S2 dùng hàm cấp module để process con có thể pickle lời gọi, dùng semaphore cho async và dùng BLAKE2b của toàn bộ ID kiện để chia ổn định. Policy queue dùng độ dài và tốc độ tăng của backlog để scale. Con số 14 s là phân vị 95 của thời gian tác vụ chờ được lấy từ hàng đợi mô phỏng. Nếu cold start tăng, lượng việc đến trước khi worker bổ sung Ready có thể làm p95 chờ tăng. [Giả thuyết S1](../../submission/s1/OPTIMISE.md) · [Executors](../../lab/s2/executors.py) · [Policy](../../lab/s2/policy.py) · [Queue replay](../../results/s2/autoscale_queue_sim.json)

## 5. Khó khăn và cách xử lý

Hai JSON baseline đã được chuyển về repo và hash pipeline khớp lượt đo. Laptop dùng Intel Iris Xe, nên phiên làm việc trên laptop cần runtime Colab để đo CP2. Notebook lấy từng commit đo, kiểm GPU, đo lại baseline khi runtime thay đổi và đóng gói kết quả gốc. Trong S2, lượt starter gặp `PicklingError` ở ba ô processes và `NotImplementedError` ở W3 async. Sau khi sửa runner, kiểm tra spawn, thứ tự trả kết quả và giới hạn concurrency đều đạt, matrix chạy đủ 12 ô.

## 6. Tự đánh giá

- CP1 đã có kiểm tra GPU, kiểm tra laptop và `data/cifar10k.npz`.
- CP2 có benchmark và profile baseline. Năm phiên bản đã được chuẩn bị. Còn đo GPU, xác nhận ít nhất một lượt không giúp ích bằng số thực nghiệm và export tag hợp lệ được chọn.
- CP3 đã commit dự đoán trước khi đo, chạy `s2 spawn`, đo matrix và scaling, rồi đối chiếu kết quả trong `FINDINGS.md`.
- CP4 có shard, hai policy replay và `s2.json`. CP5 có thiết kế, bốn manifest mẫu và đạt `s3 check` **19/19** trên đầu vào fixture. Manifest đã kiểm YAML và nhất quán với sizing. Việc chạy trên cụm thực cần các image và dịch vụ nêu trong thiết kế.
- `status` báo **13/14** theo sự hiện diện của file. `grade` báo **45/53** điểm script trong lần tự kiểm hiện tại, gồm 30/30 S2, 12/12 S3 và 3/11 các tiêu chí S1 đang hiện. Phần S1 thiếu số tối ưu và export hợp lệ. Điểm chính thức còn phụ thuộc rubric, phép đo và vấn đáp. [Điểm tự kiểm](../../results/score_public.json)
- Đã dùng ChatGPT/Codex để đọc đề, chuẩn bị môi trường và notebook, ghi chẩn đoán S1, xây dựng dự đoán S2, sửa code CP2–CP4, chạy CLI trên laptop, phân tích số đo và soạn S3. Baseline S1 đến từ lượt Colab của học viên. Kết quả CP3, CP4 và tự kiểm do CLI sinh trực tiếp. Học viên cần đối chiếu lại giả định và giải thích được số đo khi vấn đáp.

## 7. Tài liệu tham khảo

Đối chiếu tiền xử lý ảnh, cách bấm giờ và đặc điểm ba workload với code của lab. [Pipeline S1](../../lab/s1/pipeline.py) · [Benchmark S1](../../lab/s1/bench.py) · [Workload S2](../../lab/s2/workloads.py) · [Harness S2](../../lab/s2/measure.py)

Nguồn dùng trong [STACK.md](../../submission/s1/STACK.md)

- Yêu cầu tương thích giữa CUDA runtime và driver, cùng các mã lỗi khi khởi tạo CUDA hoặc gọi kernel. [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html) · [CUDA Runtime API](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html)
- Điều kiện tương thích của mã GPU và PTX trên Turing và Hopper. [NVIDIA Turing Compatibility Guide](https://docs.nvidia.com/cuda/turing-compatibility-guide/) · [NVIDIA Hopper Compatibility Guide](https://docs.nvidia.com/cuda/hopper-compatibility-guide/)
- Cách PyTorch báo lỗi driver cũ và cách xem danh sách kiến trúc của wheel. [PyTorch CUDAFunctions.cpp](https://github.com/pytorch/pytorch/blob/main/c10/cuda/CUDAFunctions.cpp) · [PyTorch `torch.cuda.get_arch_list()`](https://docs.pytorch.org/docs/main/generated/torch.cuda.get_arch_list.html)

Nguồn triển khai S3

- Giá T4 on-demand và cách chỉ định T4 cho node pool. [Bảng giá Google Cloud](https://cloud.google.com/products/compute/pricing/accelerator-optimized) · [GPU trên GKE](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/gpus)
- Tín hiệu hàng đợi, lịch giữ replica và các probe của pod. [KEDA Prometheus](https://keda.sh/docs/2.21/scalers/prometheus/) · [KEDA Cron](https://keda.sh/docs/2.21/scalers/cron/) · [Kubernetes probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
