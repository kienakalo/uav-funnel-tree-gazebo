# UAV Funnel Tree — Python port of the C++ Funnel Tree

Cài đặt Python của **Funnel Tree** trên mặt tam giác, port từ
`funnel_tree_orgin/algo/ft.cpp`. Input là mesh **OFF**; output là file đường đi
**GEOM**, cùng định dạng với `funnel_tree_orgin/output/*.geom`.

## 1. Ba stage

| Stage | Việc | Thời gian tham khảo |
| --- | --- | --- |
| `data` | Copy fixture; `city.glb` → OFF; crop một ô nhỏ; dựng envelope; vẽ ảnh | ~40 s |
| `plan` | Funnel Tree trên các mesh OFF, ghi `<mesh>.geom` và ảnh tuyến | fixture <1 s; envelope ~5 phút |
| `simulate` | Dựng world Gazebo cho một dòng GEOM, bay, chấm điểm | ~25 s mỗi goal |

```bash
python3 main.py data       # dữ liệu
python3 main.py plan       # OFF -> GEOM
python3 main.py simulate   # build world, fly, validate
python3 main.py            # cả ba
python3 main.py flow       # in lệnh, không chạy
```

## 2. Crop thành phố

`data` chạy:

1. `copy_meshes.py` — 5 fixture OFF.
2. `glb2off.py` — `data/raw/scenes/city.glb` → `data/processed/meshes/city.glb2off.off`.
3. `crop_mesh.py` — cắt một ô vuông nhỏ (mặc định **20 m × 20 m** quanh `(0, 0)`),
   bỏ tam giác suy biến, hàn đỉnh trùng, bỏ cạnh phi đa tạp → `city.crop.off`
   (6944 đỉnh / 9356 mặt).
4. `triangulation.py` — dựng envelope an toàn trên chính ô crop (nóc nhà +
   clearance, lan dốc 6 m quanh crop) → `city.crop.triangulation.off`
   (4489 đỉnh / 8712 mặt). Đây là mặt thuật toán chạy trên đó; bản crop thô chỉ
   là địa hình đầu vào.
5. `data_viz.py` — ảnh xem.

Không có bước voxel và không có mission json. Đổi vùng crop:

```bash
python3 main.py data --crop-center 20 -10 --crop-size 20 20
python3 main.py data --crop-bounds -30 30 -30 30
python3 main.py data --cell 0.25     # mịn hơn nữa, plan rất lâu
```

## 3. Plan

`plan` chạy `tools/plan/ft_main.py` trên các mesh OFF:

- fixture: `--source 0`;
- `city.crop.triangulation.off`: source/target là hai góc đối diện của crop, do
  `main.py` đọc lại từ mesh (không có file sidecar): **source 884**, **goal 3604**.

```bash
python3 main.py plan
python3 main.py plan --source 0 --seconds 1800
```

Envelope 0,5 m có **4489 đỉnh / 8712 mặt**. Plan giải 205 lượt lan phễu, tới được
cả 4489 đỉnh, mất khoảng **5 phút**. Từ nguồn 884 tới đích 3604: đường thẳng
**28,59 m**, đường đi **30,21 m**.

Sau đó `route_viz.py` vẽ `generated/routes/<mesh>.png`: fixture vẽ **mọi** tuyến
(legend ghi `line N — dài mét` khi ≤ 12 tuyến), còn envelope 4489 dòng chỉ vẽ
**tuyến Gazebo bay** để ảnh đọc được. Góc nhìn `--elev/--azim/--zoom` đổi được.

## 4. Simulate

`simulate` lấy **một dòng** của `city.crop.triangulation.geom` làm tuyến và dựng
world từ **`city.crop.off`** — nên Gazebo hiện đúng thành phố trong ô crop, còn
envelope chỉ là mặt dùng để lập tuyến:

```bash
python3 main.py simulate --goal 3604 --headless
```

- `--goal` là chỉ số đỉnh = chỉ số dòng trong GEOM; mặc định là đích của envelope
  (**3604**).
- Envelope được vẽ mờ đè lên thành phố (`<transparency>0.55</transparency>`,
  không đổ bóng); tắt bằng `--no-surface`.
- `build_world.py` rút tuyến 157 điểm còn 11 waypoint (30,21 m), dựng world; 
  `run_simulate.sh` bay; `validate.py` chấm telemetry.
- Lần chạy mẫu: 129 dòng telemetry, 12,9 s bay, sai số lớn nhất **0,900 m**,
  trung bình **0,190 m**, `valid: true`.

Folder: `generated/simulate/<geom-stem>-<goal>/`.

## 5. Thuật toán

Ba module trong `algo/`:

| File | Việc |
| --- | --- |
| `funnel_tree.py` | Fan khởi tạo, lan phễu, dựng lại đường kiểu C (`a`, `asp`) |
| `clip_funnels.py` | Procedure 2: loại nhánh trùng (Python thêm; C chưa có) |
| `shortest_paths.py` | Một cây nguồn + một cây mỗi đỉnh lõm, so đường, merge |

Độ dài lưu **bình phương** (`sp2`, `pq2`) như struct C++; chỉ lấy căn khi in.
Mỗi đỉnh lõm (tổng góc > `2π + 1e-5`; ở biên > `π + 1e-5`) sinh một cây phụ.
Sau `C-1` vòng so trên các đỉnh lõm và một vòng cuối trên đích, `pathInfos[v]`
giữ đường ngắn nhất. Không có A*, không có Bellman–Ford, không có SHA.

## 6. Định dạng

**Input OFF** — `OFF`, dòng `V F E`, `V` đỉnh, `F` mặt `3 a b c`.

**Output GEOM** — một dòng mỗi đỉnh:

```
m [x1 y1 z1] [x2 y2 z2] ... [xm ym zm]
```

`m` là số điểm của đường từ nguồn tới đỉnh đó; toạ độ 4 chữ số thập phân.

## 7. Đối chiếu với C++

Chạy trên 5 fixture (`J17`, `L`, `cliff`, `star`, `demo_mesh`), source = đỉnh 0:

| Mesh | Sai lệch độ dài lớn nhất |
| --- | --- |
| J17 | `4,8e-6` |
| L | `4,7e-10` |
| cliff | `1,9e-5` |
| star | `6,7e-6` |
| demo_mesh | `2,4e-7` |

Sai lệch còn lại là do output C làm tròn 4 chữ số. Vài đường có thể khác ở chỗ
**hoà độ dài** do thứ tự seed/tie-break.

Khác biệt có chủ ý so với C:

- Python có **clipping** (Procedure 2); C để trống.
- Python xử lý **fan biên**, bỏ qua nguồn phụ có fan không liên thông, và trả
  dòng `0` cho đỉnh không tới được; C giả định mesh kín.
- Python có giới hạn thời gian/node; C không có.

## 8. Cấu trúc

```
main.py                  # driver data + plan + simulate
algo/
  funnel_tree.py         # lan phễu + reconstruct kiểu C
  clip_funnels.py        # Procedure 2
  shortest_paths.py      # FunnelTree(): nhiều nguồn + merge
lib/
  mesh_off.py            # đọc/ghi OFF + lớp Mesh
  mesh_glb.py            # container GLB
  figstamp.py            # chân ảnh + metadata PNG
  plotting.py            # backend cửa sổ
tools/
  data/                  # copy_meshes, glb2off, crop_mesh, triangulation, data_viz
  plan/ft_main.py        # OFF -> GEOM
  plan/route_viz.py      # GEOM -> PNG
  simulate/              # build_world, run_simulate, validate, plugin
data/
  raw/scenes/city.glb
  raw/meshes/*.off       # 5 fixture
  processed/meshes/      # fixture + city.glb2off + city.crop + envelope
  expected/*.geom        # output C tham chiếu cho 5 fixture
docs/                    # tài liệu tool + định dạng
```

## 9. Cài đặt

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`main.py` tự dùng `.venv/bin/python` nếu có. Cần NumPy, Matplotlib, Shapely,
Pillow; xem `requirements.txt`. Simulate cần Gazebo hoặc Docker.

## 10. Giới hạn

- Không có bay thật.
- Chưa chứng minh tối ưu trên mặt không lồi.
- Bản C dựng một cây phụ cho mỗi đỉnh lõm, nên Python chậm hơn A* cũ; đây là
  lựa chọn có chủ ý để theo đúng C.
- Clipping là phần thêm của Python, không có trong C.
- Thành phố chỉ còn ô crop 20 m; `city.glb` giữ để sinh lại crop, nhưng thuật
  toán không đọc bản đầy đủ. Envelope là lưới kín nên không còn đỉnh không tới.

## 11. Giấy phép

BSD-3-Clause. Xem [`LICENSE`](LICENSE) và [`ATTRIBUTION.md`](ATTRIBUTION.md).
