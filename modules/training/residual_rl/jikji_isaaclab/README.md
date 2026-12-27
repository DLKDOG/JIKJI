# `jikji_isaaclab` — Isaac Lab 3.0 Out-of-Tree Residual RL Extension

* **`~/IsaacLab` 원본 무수정 등록**:
  ```bash
  ~/IsaacLab/isaaclab.sh -p -m pip install --no-build-isolation --no-deps -e modules/training/residual_rl/jikji_isaaclab
  ```
* **3D USD 에셋 연동**: `modules/simulation/asset_manifest/usd_registry.yaml`을 파일 상대경로로만 읽어 `modules.simulation`과의 Python 코드 결합을 `0%`로 유지한다.
