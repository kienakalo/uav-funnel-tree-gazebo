# Dữ liệu

> [!abstract] Mục đích
> Nguồn duy nhất của mesh và scene. Không sửa tay; mọi thứ trong `processed/`
> được sinh lại từ đây.

## Cấu trúc

| Tệp | Nguồn | Giấy phép |
| --- | --- | --- |
| `raw/scenes/city.glb` | third-party, Saigon 3D City | CC BY 4.0 |
| `raw/meshes/cliff.off` | first-party | BSD-3-Clause |
| `raw/meshes/demo_mesh.off` | first-party | BSD-3-Clause |
| `raw/meshes/J17.off` | first-party | BSD-3-Clause |
| `raw/meshes/L.off` | first-party | BSD-3-Clause |
| `raw/meshes/star.off` | first-party | BSD-3-Clause |

Nguồn và giấy phép chi tiết ở [`../ATTRIBUTION.md`](../ATTRIBUTION.md).

## Năm fixture

| Mesh | Đỉnh | Mặt |
| --- | --- | --- |
| `cliff` | 7 | 10 |
| `demo_mesh` | 31 | 62 |
| `J17` | 10 | 16 |
| `L` | 12 | 20 |
| `star` | 16 | 28 |

`data/expected/*.geom` là output tham chiếu của bản C cho năm fixture, cùng định
dạng với `generated/routes/*.geom`. Pipeline không đọc các file này.

## Thành phố

`main.py data` chạy:

1. `glb2off.py`: `raw/scenes/city.glb` → `processed/meshes/city.glb2off.off`.
2. `crop_mesh.py`: cắt một ô nhỏ (mặc định 15 m × 15 m) → `city.crop.off`.
3. `triangulation.py`: dựng envelope trên ô crop (ô 1 m) → `city.crop.triangulation.off`.

Không còn bước voxel hay mission. Thuật toán chạy trên envelope; `city.glb` giữ
để sinh lại crop. Muốn vùng khác:

```bash
python3 main.py data --crop-center 20 -10 --crop-size 20 20
python3 main.py data --crop-bounds -30 30 -30 30
python3 main.py data --cell 0.5
```

## Định dạng `.off`

```
OFF
V F E
x y z        (V dòng)
3 a b c      (F dòng)
```

- Chỉ mặt tam giác; chỉ số đỉnh bắt đầu từ 0.
- `E` không được tin; cạnh thật suy từ danh sách mặt.
- Đọc bằng `lib/mesh_off.py: read_mesh`.

## Quy tắc sửa dữ liệu

- Không sửa tay `raw/` hoặc `processed/`; sửa nguồn rồi chạy lại tool.
- Các file `.off` được đối xử **byte-exact**: `.gitattributes` đặt
  `*.off -text` để Git không đổi kiểu xuống dòng.
- Muốn thêm mesh: thêm `raw/meshes/<tên>.off`, thêm dòng vào bảng, rồi chạy
  `python3 main.py data --fresh`.
