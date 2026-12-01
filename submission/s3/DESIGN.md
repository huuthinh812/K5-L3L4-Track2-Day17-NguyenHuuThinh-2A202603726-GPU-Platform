# LogiX-VN · Phân loại kiện hàng qua camera

## 1. Ứng dụng và tải

Nhân viên ở trạm kho dùng camera để gợi ý làn phân loại cho kiện hàng. API nhận một ảnh cắt JPEG và ID kiện, kiểm tra đầu vào rồi đưa yêu cầu vào hàng đợi. Worker GPU lấy một batch, chạy ResNet-18 và trả nhãn làn cùng điểm tin cậy. Kiện dưới ngưỡng tin cậy chuyển sang bàn thủ công.

Thiết kế mở rộng từ 1 lên 100 trạm. Giả định mỗi trạm xử lý tối đa 4 kiện/giây và camera gửi 3 ảnh liên tiếp mỗi kiện để có nhiều góc nhìn. Mỗi request chứa một ảnh, nên giới hạn là 12 request/s mỗi trạm. Tải thiết kế là 1.200 request/s ở peak từ 18:00 đến 20:00 và trung bình 300 request/s. SLO đặt ở p95 ≤ 300 ms từ lúc gửi ảnh đến lúc nhận gợi ý làn. Quá hạn thì trạm điều hướng kiện sang bàn thủ công. Cần đối chiếu tốc độ kiện và số ảnh thực gửi mỗi kiện bằng log camera.

## 2. Nút thắt và bằng chứng

API kiểm tra và giải mã JPEG bằng CPU. Redis Stream và việc trả kết quả theo ID có thời gian chờ IO. GPU chạy ResNet-18 theo batch. Lượt S1 `workers4` đo được 2.356,6 ảnh/s, p95 20,493 ms cho `infer_step` ở batch 64 và cold start 0,7204 s. Thiết kế lấy 50% throughput S1 làm giả định sizing ban đầu cho batch động và các khâu phục vụ request, tương đương 1.178,3 request/s trước khi áp mức sử dụng mục tiêu. Mức giảm này chưa được kiểm chứng trên dịch vụ. [S1 export](../../results/s1.json) · [Benchmark workers4](../../results/s1/bench_workers4.json)

Khi còn hai GPU ở peak, mỗi GPU nhận khoảng 600 request/s nếu tải phân đều. Gom đủ 64 ảnh từ hàng đợi trống mất khoảng `64/600 ≈ 107 ms`. Với cửa sổ 10 ms, chỉ có khoảng 6 ảnh mới đến. Batch có thể lớn hơn khi GPU bận và hàng đợi đã tích ảnh. Vì vậy throughput batch 64 của S1 chưa đủ để xác nhận công suất khi phục vụ bằng batch động.

Trong replay S2 với cùng trace và cold start đo được 0,7204 s, p95 chờ giảm từ 121 s với policy CPU xuống 1 s với policy queue. Policy CPU đứng ở một worker trong khi hàng đợi phình lên. Thí nghiệm này cho thấy cần quan sát hàng đợi và trạng thái Ready của GPU. SLO 300 ms của ứng dụng phải được kiểm bằng phép đo end-to-end riêng. [S2 export](../../results/s2.json) · [Phân tích S2](../s2/FINDINGS.md)

## 3. Sizing

Mỗi tầng nhận toàn bộ tải. Dùng `replicas_peak = ⌈λ/(X·ρ)⌉` để tính số replica cần cho tải peak và `L = λW` để ước lượng số request đang ở mỗi tầng. Chọn `ρ = 0,65` cho cả hai tầng để giữ 35% công suất ước tính cho dao động tải và thời gian xử lý. Với API có request tài nguyên 1 vCPU, giả định mỗi ảnh tốn trung bình 2,5 ms CPU để kiểm tra và giải mã cho `X ≈ 1 / 0,0025 = 400 request/s`. Cần đo chi phí CPU trên ảnh thật để kiểm tra giả định này.

`W` trong định luật Little là thời gian trung bình ở tầng. Trước khi có phép đo dịch vụ, dùng `W = 0,14 s` làm giá trị quy hoạch cho GPU, với ngân sách 50 ms chờ queue, 10 ms gom batch, 30 ms truyền dữ liệu, forward và ghi kết quả, cùng 50 ms dự phòng dao động. Đây là phân bổ thiết kế. Cần thay bằng trung bình end-to-end của riêng tầng GPU sau kiểm tải để cập nhật `L`.

| Tầng | λ peak (req/s) | X mỗi replica (req/s) | ρ | Min / cần cho peak | W (s) | L (request) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| API | 1.200 | 400 | 0,65 | 2 / 5 | 0,015 | 18 |
| GPU infer | 1.200 | 1.178,3 | 0,65 | 1 / 2 | 0,140 | 168 |

Theo sizing, hai GPU đủ công suất kế hoạch `2 × 1.178,3 × 0,65 ≈ 1.531,8 request/s`. Một GPU còn lại chỉ có 1.178,3 request/s ngay cả ở mức sử dụng 100%, thấp hơn tải 1.200 request/s. Vì vậy lịch peak giữ **ba GPU Ready**. Khi mất một GPU hoặc node, hai GPU còn lại có đủ công suất theo giả định.

Trước triển khai, kiểm tải trên T4 với ảnh đại diện, batch tối đa 64 và cửa sổ gom 10 ms. Đo phân bố batch thực tế, throughput bền vững mỗi GPU, p95 end-to-end và tỷ lệ 429/quá hạn. Với hai GPU phục vụ, kiểm tra 1.200 request/s cả ở trạng thái ổn định và khi tắt một pod trong nhóm ba pod. Để giữ `ρ = 0,65`, mỗi GPU cần đo được công suất bền vững ít nhất `1.200 / (2 × 0,65) ≈ 923,1 request/s` và dịch vụ cần đạt SLO 300 ms trong kịch bản tải đích. Nếu kết quả thấp hơn, tính lại `⌈1.200/(X_đo·0,65)⌉ + 1` GPU Ready ở peak và cập nhật quota.

Cold start lab cho `λ·T_cold = 1.200 × 0,7204 ≈ 864,4` lượt đến, tương ứng headroom 865 yêu cầu nếu làm tròn lên. Trong cụm, giả định 45 s cho lên lịch pod, tải image, đọc checkpoint và warm-up. Nếu không có replica Ready trong 45 s, có thể có 54.000 lượt đến ở peak. Nếu chỉ một T4 Ready phục vụ ở công suất kế hoạch khoảng 765,9 request/s, còn khoảng 19.535 lượt dư trước khi GPU khác Ready. Lịch giữ một GPU ấm ngoài peak và khởi động thêm hai GPU trước peak. Hàng đợi thực thi có giới hạn 60 yêu cầu và deadline chờ 50 ms, với từ chối có kiểm soát khi quá tải. API dự trù 2 s để khởi động một pod, tương ứng 2.400 lượt đến ở peak. [Các tham số và công thức](design.yaml)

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

API là Deployment có HPA lấy CPU làm tín hiệu vì bước kiểm ảnh dùng CPU. GPU là Deployment lấy queue depth toàn cụm từ Prometheus. KEDA dùng mục tiêu 30 yêu cầu chờ mỗi replica và yêu cầu ba GPU trong cửa sổ 17:55–20:00 theo giờ Việt Nam. Scale-down dùng cửa sổ ổn định 120 s để tránh bật tắt qua các đợt ngắn. Gateway chặn yêu cầu quá deadline trong lúc chờ pod Ready. [KEDA Prometheus](https://keda.sh/docs/2.21/scalers/prometheus/) · [KEDA Cron](https://keda.sh/docs/2.21/scalers/cron/)

## 5. GPU và quota

Chọn một T4 riêng cho mỗi pod infer để giảm nhiễu khi nhiều camera gửi ảnh đồng thời. Pod anti-affinity đặt các replica infer trên các node khác nhau, giúp mất một node chỉ làm mất một replica. Node pool cần cấp được tối đa bốn T4 trên bốn node. Quota namespace `logix` dành ba GPU phục vụ giờ cao điểm và một GPU tạm cho rollout. Cấu hình hiện dành cho một nhóm kho. Nếu chạy chung với nhóm huấn luyện, cấp quota riêng cho batch Jobs và cho Jobs chờ khi hết quota. [GPU node pool GKE](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/gpus)

## 6. Manifest

- Namespace và quota GPU. [00-namespace.yaml](manifests/00-namespace.yaml)
- Deployment, Service và HPA của API. [10-api.yaml](manifests/10-api.yaml)
- Deployment và Service của GPU worker. `startupProbe` kiểm tra warm-up ban đầu. `readinessProbe` chỉ thành công khi model đã load, phép chạy thử thành công và worker có thể đọc hàng đợi. Worker chỉ bắt đầu nhận kiện khi hoàn tất cùng điều kiện. [20-gpu.yaml](manifests/20-gpu.yaml) · [Kubernetes probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- KEDA ScaledObject cho queue depth và lịch peak. [30-gpu-scale.yaml](manifests/30-gpu-scale.yaml)

Manifest là thiết kế triển khai. Cần build hai image phục vụ, tạo Secret `parcel-queue`, cài KEDA, Metrics Server và Prometheus, rồi cấu hình Prometheus scrape exporter của Redis Stream tập trung. Image phải triển khai `/healthz`, `/readyz`, deadline của hàng đợi, warm-up và xử lý `SIGTERM`. Đổi các địa chỉ `registry.example.com` và Prometheus theo cụm đích.

Ưu tiên rollout ngoài peak. Với `maxSurge: 1` và `maxUnavailable: 0`, Deployment tạo thêm một pod mới và giữ pod cũ phục vụ cho tới khi pod mới Available. Quota bốn GPU cho phép surge ngay cả khi đang có ba replica. Nếu chưa có node T4 trống hoặc pod mới chưa qua readiness, rollout chờ và các pod cũ vẫn phục vụ. [Cập nhật Deployment theo rolling update](https://kubernetes.io/docs/tasks/run-application/update-deployment-rolling/)

## 7. Khi hệ thống hỏng

| Tình huống | Phát hiện | Xử lý |
| --- | --- | --- |
| Camera rung hoặc ánh sáng yếu, model tự tin thấp | Tỷ lệ nhãn độ tin cậy thấp và ảnh lỗi tăng theo camera | Đưa kiện nghi ngờ sang bàn thủ công, báo hiệu chỉnh camera và lưu mẫu để kiểm model. |
| Weights lỗi hoặc kernel CUDA không tương thích | Pod không Ready, probe thất bại và log warm-up có lỗi | Giữ replica đang Ready, rollback image rồi kiểm lại lô ảnh chuẩn. |
| Worker chết giữa ghi kết quả và ACK | Redis Stream có pending entries lâu và cùng ID kiện được giao lại | Claim lại yêu cầu chưa quá hạn, ghi kết quả idempotent theo ID kiện, rồi ACK. |
| Burst ngắn hơn thời gian khởi động GPU | Queue depth cao, tuổi của yêu cầu cũ nhất quá 50 ms và có pod đang khởi động | Giới hạn hàng đợi, trả 429 khi đầy, gửi `Retry-After` và chuyển sang bàn thủ công khi tổng deadline đã hết. |
| Mất một node T4 ở peak | Số replica infer Available giảm từ 3 xuống 2 và node báo lỗi hoặc mất kết nối | Hai replica còn lại tiếp tục xử lý trong lúc thay node. Nếu còn dưới hai replica hoặc SLO bị vượt, giới hạn tải và chuyển kiện sang bàn thủ công. |

## 8. Chi phí

Giá on-demand giả định là **0,35 USD/GPU-giờ**. Một GPU chạy cả ngày dùng 24 GPU-giờ. Nếu giữ ba GPU cả ngày thì dùng 72 GPU-giờ. Lịch một GPU thường trực và hai GPU bổ sung từ 17:55 đến 20:00 dùng `24 + 2 × (125/60) ≈ 28,17 GPU-giờ/ngày`, tức khoảng **9,86 USD/ngày**. [Bảng giá GPU Google Cloud](https://cloud.google.com/products/compute/pricing/accelerator-optimized)

- **Riêng giờ peak.** `3 × 0,35 ÷ (1.200 × 3.600) × 1.000 ≈ 0,000243 USD/1.000 request`.
- **Cả ngày.** Tải trung bình 300 request/s tương đương 25.920.000 request/ngày. Chi phí theo lịch là `9,8583 ÷ 25.920.000 × 1.000 ≈ 0,000380 USD/1.000 request`.
- **Đối chiếu phương án hai GPU ở peak.** Nếu giữ lịch cũ với một GPU bổ sung, chi phí GPU là khoảng 0,000162 USD/1.000 request ở peak và 0,000352 USD/1.000 request cả ngày. Phần chênh của phương án mới trả cho GPU dự phòng ở peak.

Các số trên chỉ tính GPU theo lịch, với giả định node pool giải phóng GPU sau scale-down. Cần cộng thời gian node chờ giải phóng, surge lúc rollout, VM host, CPU API, Redis, mạng và logging. Nếu cả hai GPU bổ sung ở lại đúng 120 s mỗi ngày rồi được giải phóng, phần thêm khoảng 0,023 USD/ngày đưa chi phí lên **0,000381 USD/1.000 request** cả ngày.

Phương án rẻ hơn là lọc ảnh trùng đã chắc chắn ở camera. Nếu lọc được 40% ảnh peak thì GPU nhận 720 request/s. Theo công suất giả định, cần một T4 phục vụ và một T4 dự phòng ở peak, tiết kiệm 0,35 USD mỗi giờ cao điểm. Cần kiểm tải lại trên batch động và lấy mẫu ảnh bị lọc để kiểm tra nguy cơ bỏ sót kiện trước khi giảm replica.
