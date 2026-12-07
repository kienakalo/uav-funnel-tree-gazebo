# Mã nguồn dùng chung

Bốn module. Đây **không phải package**: không có `__init__.py`, các module được
import trực tiếp theo tên (`from mesh_glb import write_glb`) sau khi chương trình
thêm `lib/` vào `sys.path`. Tool mới dùng `lib/` cần thêm cùng một dòng.

| Module | Vai trò | Import nội bộ |
| --- | --- | --- |
| `mesh_glb.py` | `read_glb`, `write_glb`, `indexed_from_triangles`: container GLB 2 | — (chỉ stdlib + NumPy) |
| `mesh_off.py` | `read_off`, `write_off`, `inspect_mesh`, `unique_edge_count` và lớp `Point`/`Mesh` | — (chỉ stdlib + NumPy) |
| `plotting.py` | `use_interactive`, `unavailable_message`: chọn backend cửa sổ, báo rõ khi thiếu | — (chỉ stdlib) |
| `figstamp.py` | `save`, `relative`: chân ảnh + PNG `tEXt` cho mọi hình | — (chỉ stdlib + Matplotlib) |

Lớp `Mesh` trong `mesh_off.py` là cấu trúc dữ liệu thuật toán đi trên: `points`,
`faces`, `vertex_faces`, `edge_faces`, `distance`, `angle`, `other_face`,
`third_vertex`, `stats`. Nó dựng từ mảng, không biết file.

## Trạng thái sử dụng

`mesh_glb.py` được `tools/simulate/build_world.py` dùng để ghi visual GLB;
`mesh_off.py` là reader/writer OFF duy nhất, dùng ở `copy_meshes`, `glb2off`,
`crop_mesh`, `data_viz` và `tools/plan/ft_main.py`. Thuật toán Funnel nằm trong
`algo/`: lõi lan phễu ở `funnel_tree.py`, Procedure 2 ở `clip_funnels.py`, tầng
nhiều nguồn ở `shortest_paths.py`.
`figstamp.py` là chỗ duy nhất ghi chân ảnh/metadata, dùng ở
`tools/data/data_viz.py` và `tools/simulate/validate.py`.

## Không còn hash, không còn sidecar

Repo này không ghi SHA256 vào bất kỳ file nào. Muốn biết một hình do lần chạy nào
sinh ra, đọc chân ảnh và metadata `tEXt` trong chính file PNG.
