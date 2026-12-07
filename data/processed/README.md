# Dữ liệu đã xử lý

Thư mục này chứa đầu vào đã xử lý cho thuật toán, không sửa tay.
Nguồn nằm ở [`data/raw/`](../raw).

| Tệp | Bước | Công cụ |
| --- | --- | --- |
| `meshes/<fixture>.off` | Pass-through (validate + copy) | `tools/data/copy_meshes.py` |
| `meshes/city.glb2off.off` | `city.glb` → OFF (bake transform, Z-up, rộng 200 m) | `tools/data/glb2off.py` |
| `meshes/city.crop.off` | Cắt ô 20 m × 20 m quanh `(0, 0)` | `tools/data/crop_mesh.py` |
| `meshes/city.crop.triangulation.off` | Envelope an toàn + lưới ô 2 m | `tools/data/triangulation.py` |

Không có sidecar, không có json, không có hash. Tên file theo chuỗi bước:
`city.crop.triangulation.off` = city → crop → triangulation.

## Vì sao từng bước

| Bước | Vì sao cần |
| --- | --- |
| Pass-through | Downstream chỉ đọc `processed/`; bản copy byte-identical tách "nguồn" khỏi "đầu vào đã kiểm tra" và phát hiện lệch giữa hai bản. |
| GLB → OFF | `city.glb` là scene Sketchfab thô: 55 node, transform lồng nhau, material/texture. Bước này bake transform, đổi Y-up → Z-up, chuẩn hoá rộng 200 m và bỏ material. |
| Crop | Thuật toán theo đúng bản C dựng một cây phụ cho mỗi đỉnh lõm; chạy trên cả thành phố (493 715 đỉnh) là không thực tế. Ô 20 m giữ đủ hình học để plan và simulate, và mọi thứ vẫn tái lập được. |
| Triangulation | Funnel Tree cần một mặt liên tục, đỉnh dùng chung, đóng kín. Crop thô là triangle soup hở (5100 cạnh biên, 721 fan rời), nên bước này dựng envelope an toàn trên nóc nhà rồi tam giác phân thành lưới ô: 4489 đỉnh / 8712 mặt, 0 cạnh phi đa tạp. |
| Visualization | `.off` không có viewer phổ quát; render PNG hoặc cửa sổ 3D để kiểm tra hình học và overlay đường tham chiếu. |

## Sinh lại

```bash
python3 tools/data/copy_meshes.py --write
python3 tools/data/glb2off.py --force
python3 tools/data/crop_mesh.py --force
python3 tools/data/triangulation.py --force
python3 tools/data/data_viz.py --all --skip city.glb2off.off
```

Hoặc `python3 main.py data` (thêm `--fresh` để xoá trước, `--cell 0.5` cho envelope
mịn hơn).

## Ghi chú

- `city.glb2off.off` (35 MB) là trung gian, bị `.gitignore`; `city.crop.off` và
  `city.crop.triangulation.off` được commit.
- Envelope có `surface_source` / `surface_target` in ra khi chạy; `main.py` đọc
  lại từ mesh chứ không lưu sidecar.
- Ảnh xem nằm ở `generated/data_viz/`; mesh có `data/expected/<tên>.geom` sẽ
  được vẽ đè đường tham chiếu màu đỏ.
- `data/expected/*.geom` là output của bản C cho 5 fixture, cùng định dạng với
  `generated/routes/*.geom`. Pipeline không đọc các file này; chúng chỉ để đối
  chiếu và để `data_viz` vẽ overlay.
