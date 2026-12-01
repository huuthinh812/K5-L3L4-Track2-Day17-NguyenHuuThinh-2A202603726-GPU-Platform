# LogiX-VN · Phân loại kiện hàng qua camera

## 1. Ứng dụng và tải

Nhân viên ở trạm kho dùng camera để gợi ý làn phân loại cho kiện hàng. API nhận một ảnh cắt JPEG và ID kiện, kiểm tra đầu vào rồi đưa yêu cầu vào hàng đợi. Worker GPU lấy một batch, chạy ResNet-18 và trả nhãn làn cùng điểm tin cậy. Kiện dưới ngưỡng tin cậy chuyển sang bàn thủ công.

Thiết kế mở rộng từ 1 lên 100 trạm. Mỗi trạm có một camera gửi tối đa 12 ảnh/giây, tính cả các góc chụp lặp mà hệ thống cần xử lý trong giờ nhập hàng. Tải thiết kế là 1.200 request/s ở peak từ 18:00 đến 20:00 và trung bình 300 request/s. SLO đặt ở p95 ≤ 300 ms từ lúc gửi ảnh đến lúc nhận gợi ý làn. Quá hạn thì trạm điều hướng kiện sang bàn thủ công. Đây là giả định cho hệ thống mở rộng và cần xác nhận bằng dữ liệu camera thực tế.

## 2. Nút thắt và bằng chứng

API kiểm tra và giải mã JPEG bằng CPU. Redis Stream và việc trả kết quả theo ID có thời gian chờ IO. GPU chạy ResNet-18 theo batch. Lượt S1 `workers4` đo trên T4 thật đạt 2.356,6 ảnh/s, p95 forward 20,493 ms/batch 64 và cold start 0,7204 s. Hạ 50% thông lượng khi sizing để dự trù khác biệt về size ảnh, batch động và chi phí dịch vụ. Một request chứa một ảnh, nên ngân sách công suất mỗi T4 là khoảng 1.178,3 request/s trước khi áp mức sử dụng mục tiêu. [S1 export](../../results/s1.json) · [Benchmark workers4](../../results/s1/bench_workers4.json)

Trong replay S2 với cùng trace và cold start đo được 0,7204 s, p95 chờ giảm từ 121 s với policy CPU xuống 1 s với policy queue. Policy CPU đứng ở một worker trong khi hàng đợi phình lên. Thí nghiệm này cho thấy cần quan sát hàng đợi và trạng thái Ready của GPU. SLO 300 ms của ứng dụng phải được kiểm bằng phép đo end-to-end riêng. [S2 export](../../results/s2.json) · [Phân tích S2](../s2/FINDINGS.md)

## 3. Sizing

Mỗi tầng nhận toàn bộ tải. Dùng `replicas_peak = ⌈λ/(X·ρ)⌉` và `L = λW`. `W` là thời gian trung bình dự kiến trong tầng, gồm xử lý và chờ bên trong tầng. Công suất API 400 request/s là giả định cần đo trên cụm đích.

| Tầng | λ peak (req/s) | X mỗi replica (req/s) | ρ | Min / peak | W (s) | L (request) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| API | 1.200 | 400 | 0,65 | 2 / 5 | 0,015 | 18 |
| GPU infer | 1.200 | 1.178,3 | 0,65 | 1 / 2 | 0,140 | 168 |

Cold start lab cho `λ·T_cold = 1.200 × 0,7204 ≈ 864,4` lượt đến, tương ứng headroom 865 yêu cầu nếu làm tròn lên. Trong cụm, giả định 45 s cho lên lịch pod, tải image, đọc checkpoint và warm-up. Nếu không có replica Ready trong 45 s, có thể có 54.000 lượt đến ở peak. Nếu một T4 Ready phục vụ ở công suất kế hoạch khoảng 765,9 request/s, còn khoảng 19.535 lượt dư trước khi GPU thứ hai Ready. Vì vậy giữ một GPU ấm và khởi động GPU thứ hai trước peak. Hàng đợi thực thi có giới hạn 60 yêu cầu và deadline chờ 50 ms, với từ chối có kiểm soát khi quá tải. API dự trù 2 s để khởi động một pod, tương ứng 2.400 lượt đến ở peak. [Các tham số và công thức](design.yaml)

## 4. Kiến trúc và tín hiệu scale

```mermaid
flowchart LR
    A[Camera tại kho] --> B[API xác thực và kiểm ảnh]
    B --> C[Redis Stream có deadline]
    C --> D[Worker T4 chạy batch ResNet-18]
    D --> E[Kho kết quả theo ID kiện]
    E --> B
    B --> F[Gợi ý làn hoặc bàn thủ công]
    C --> G[Prometheus báo độ sâu hàng đợi]
    G --> H[KEDA và HPA]
    H --> D
```

API là Deployment có HPA lấy CPU làm tín hiệu vì bước kiểm ảnh dùng CPU. GPU là Deployment lấy queue depth toàn cụm từ Prometheus. KEDA dùng mục tiêu 30 yêu cầu chờ mỗi replica và giữ tối thiểu hai GPU trong cửa sổ 17:55–20:00 theo giờ Việt Nam. Giữ quyết định scale-down 120 s để tránh bật tắt qua các đợt ngắn. Gateway chặn yêu cầu quá deadline trong khi autoscaler chờ pod Ready. [KEDA Prometheus](https://keda.sh/docs/2.21/scalers/prometheus/) · [KEDA Cron](https://keda.sh/docs/2.21/scalers/cron/)

## 5. GPU và quota

Chọn một T4 riêng cho mỗi pod infer, tối đa hai GPU trong namespace `logix`. Dedicated GPU giúp giới hạn nhiễu khi nhiều camera gửi ảnh đồng thời. Node pool dành cho T4 dùng driver NVIDIA và đặt quota hai GPU cho namespace. Cấu hình hiện dành cho một nhóm kho. Nếu chạy chung với nhóm huấn luyện, cấp quota riêng cho batch Jobs và cho Jobs chờ khi hết quota. [GPU node pool GKE](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/gpus)

## 6. Manifest

- Namespace và quota GPU. [00-namespace.yaml](manifests/00-namespace.yaml)
- Deployment, Service và HPA của API. [10-api.yaml](manifests/10-api.yaml)
- Deployment và Service của GPU worker. `startupProbe` kiểm tra warm-up ban đầu. `readinessProbe` chỉ thành công khi model đã load, phép chạy thử thành công và worker có thể đọc hàng đợi. Worker chỉ bắt đầu nhận kiện khi hoàn tất cùng điều kiện. [20-gpu.yaml](manifests/20-gpu.yaml) · [Kubernetes probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- KEDA ScaledObject cho queue depth và lịch peak. [30-gpu-scale.yaml](manifests/30-gpu-scale.yaml)

Manifest là thiết kế triển khai. Cần build hai image phục vụ, tạo Secret `parcel-queue`, cài KEDA, Metrics Server và Prometheus, rồi cấu hình Prometheus scrape exporter của Redis Stream tập trung. Image phải triển khai `/healthz`, `/readyz`, deadline của hàng đợi, warm-up và xử lý `SIGTERM`. Đổi các địa chỉ `registry.example.com` và Prometheus theo cụm đích. Rollout GPU trong cửa sổ hai replica Ready để giữ một replica hoạt động với quota hai GPU.

## 7. Khi hệ thống hỏng

| Tình huống | Phát hiện | Xử lý |
| --- | --- | --- |
| Camera rung hoặc ánh sáng yếu, model tự tin thấp | Tỷ lệ nhãn độ tin cậy thấp và ảnh lỗi tăng theo camera | Đưa kiện nghi ngờ sang bàn thủ công, báo hiệu chỉnh camera và lưu mẫu để kiểm model. |
| Weights lỗi hoặc kernel CUDA không tương thích | Pod không Ready, probe thất bại và log warm-up có lỗi | Giữ replica đang Ready, rollback image rồi kiểm lại lô ảnh chuẩn. |
| Worker chết giữa ghi kết quả và ACK | Redis Stream có pending entries lâu và cùng ID kiện được giao lại | Claim lại yêu cầu chưa quá hạn, ghi kết quả idempotent theo ID kiện, rồi ACK. |
| Burst ngắn hơn thời gian khởi động GPU | Queue depth cao, tuổi của yêu cầu cũ nhất quá 50 ms và có pod đang khởi động | Giới hạn hàng đợi, trả 429 khi đầy, gửi `Retry-After` và chuyển sang bàn thủ công khi tổng deadline đã hết. |

## 8. Chi phí

Giá on-demand T4 làm giả định là **0,35 USD/GPU-giờ**, dùng bảng Compute Engine. Một GPU ấm dùng 24 GPU-giờ/ngày. Hai GPU chạy cả ngày dùng 48 GPU-giờ/ngày. Lịch một GPU thường trực và GPU thứ hai thêm khoảng 2 giờ 5 phút dùng xấp xỉ 26,1 GPU-giờ, tức 9,13 USD/ngày trước thời gian scale-down. [Bảng giá GPU Google Cloud](https://cloud.google.com/products/compute/pricing/accelerator-optimized)

Ở peak, chi phí GPU là `2 × 0,35 ÷ (1.200 × 3.600) × 1.000 ≈ 0,000162 USD` mỗi 1.000 request. Ước tính này tính riêng GPU và cần cộng VM host, CPU API, Redis, mạng và logging khi lập ngân sách triển khai.

Phương án rẻ hơn là lọc ảnh trùng đã chắc chắn ở camera. Nếu lọc được 40% ảnh peak thì GPU nhận 720 request/s. Một T4 đạt ngân sách khoảng 765,9 request/s theo giả định, tiết kiệm 0,35 USD mỗi giờ cao điểm. Đánh đổi là giảm dư địa khi GPU hỏng hoặc camera lọc nhầm. Có thể giữ hai GPU khi chất lượng ảnh ở trạm giảm và lấy mẫu đối chiếu ảnh bị lọc trước khi hạ replica.
