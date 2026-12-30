"""Stage 0 hardware & software verification script (RTX 5060 Ti Blackwell sm_120 + vLLM)."""

from __future__ import annotations

import torch
import vllm


def main() -> None:
    assert torch.cuda.is_available(), "CUDA is not available"
    name = torch.cuda.get_device_name(0)
    cap = torch.cuda.get_device_capability(0)
    print(f"torch={torch.__version__} vllm={vllm.__version__} gpu={name!r} cap={cap}")
    assert cap == (12, 0), f"Expected Blackwell sm_120 (12, 0), got {cap}"
    x = torch.randn(1024, 1024, device="cuda")
    val = (x @ x).mean().item()
    assert val == val, "Non-finite matmul output"
    print(f"matmul_mean={val:.6f} -> PASS")


if __name__ == "__main__":
    main()
