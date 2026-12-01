# S1 — Stack GPU trên Google Colab

```mermaid
flowchart BT
    GPU["Tesla T4 · Turing · sm_75 · 15360 MiB"]
    OS["Linux 6.6.159+ · x86_64 · 2 vCPU"]
    Driver["Driver NVIDIA 580.82.07"]
    CUDA["CUDA 13.0 · phiên bản dùng để build PyTorch"]
    cuDNN["cuDNN · mã phiên bản 92800"]
    Torch["PyTorch 2.14.1+cu130 · Python 3.13.16"]
    GPU --> Driver
    OS --> Driver
    Driver --> CUDA
    CUDA --> cuDNN
    CUDA --> Torch
    cuDNN --> Torch
```

PyTorch ghi nhận CUDA khả dụng và GPU có compute capability 7.5. [Thông tin môi trường Colab](../../results/env.json)

## Driver không đáp ứng yêu cầu của CUDA runtime

Khi PyTorch khởi tạo CUDA, runtime truy vấn thiết bị qua driver, chẳng hạn bằng `cudaGetDeviceCount()`. Nếu driver đã cài không đáp ứng yêu cầu tương thích, CUDA có thể trả `cudaErrorInsufficientDriver` (35). Khi khởi tạo thiết bị, PyTorch có thể báo `RuntimeError` với thông báo `The NVIDIA driver on your system is too old`. Lỗi phát sinh ở giao tiếp giữa CUDA runtime và driver. Các phiên bản CUDA cùng dòng major có thể dùng chung driver từ phiên bản tối thiểu theo quy tắc minor-version compatibility. [CUDA Runtime API](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html) · [PyTorch CUDAFunctions.cpp](https://github.com/pytorch/pytorch/blob/main/c10/cuda/CUDAFunctions.cpp) · [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html)

## Image chỉ chứa kernel `sm_90` trên Tesla T4

`sm_90` là mã máy cho Hopper (compute capability 9.0). Tesla T4 dùng Turing (7.5), nên kernel `sm_90` không chạy được trên T4. PTX nhắm `compute_90` cũng không thể biên dịch ngược cho T4. Với driver tương thích và GPU được cấp cho container, PyTorch vẫn có thể nhận diện thiết bị. Khi gọi một kernel không có mã phù hợp với T4, CUDA có thể trả `cudaErrorNoKernelImageForDevice` (209). [NVIDIA Turing Compatibility Guide](https://docs.nvidia.com/cuda/turing-compatibility-guide/) · [NVIDIA Hopper Compatibility Guide](https://docs.nvidia.com/cuda/hopper-compatibility-guide/) · [CUDA Runtime API](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html)

Chạy cell dưới đây trên Colab ngoài thời gian benchmark để xem danh sách kiến trúc của bản PyTorch đang cài. [PyTorch `torch.cuda.get_arch_list()`](https://docs.pytorch.org/docs/main/generated/torch.cuda.get_arch_list.html)

```python
!python -c "import torch; print(torch.cuda.get_arch_list())"
```
