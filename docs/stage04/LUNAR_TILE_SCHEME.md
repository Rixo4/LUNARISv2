# Lunar Region-Local Raster Tile Scheme (`lunaris-local-pyramid-v1`)

**Implementation:** [tile_service.py](../../backend/services/tile_service.py)

---

## Specification

| Property | Value / Definition |
| --- | --- |
| **Scheme ID** | `lunaris-local-pyramid-v1` |
| **Earth Web Mercator Used?** | **False (`EPSG:3857` NEVER applied)** |
| **Coordinate Origin** | Top-left raster pixel `(col=0, row=0)` (`AREA_OR_POINT="Area"` corner origin) |
| **Axis Orientation** | `+x` right (Eastward pixel columns), `+y` down (Southward pixel rows) |
| **Tile Dimensions** | `256 x 256` RGBA PNG (user-configurable within `[64, 512]`, strictly rejecting `> 512`) |
| **Zoom-Level Formula** | `z_max = ceil(log2(max(width_px, height_px) / 256))`, `downsample_factor = 2^(z_max - z)` |
| **Apollo 17 `840x840` Ortho Pyramid** | `z=0`: `1x1` tiles (factor 4), `z=1`: `2x2` tiles (factor 2), `z=2`: `4x4` tiles (native 0.6 m/px) |
| **Apollo 17 `504x504` Analysis Grid** | `z=0`: `1x1` tiles (factor 2), `z=1`: `2x2` tiles (native 1.0 m grid spacing) |
| **Pixel -> Region Mapping** | Mapped via exact dataset `AffineTransform2D` to projected lunar East/North metres and `IAU_2015:30100` (`R=1,737,400 m`) |
| **Partial Edge Tiles** | Uncovered right/bottom edges padded with RGBA `(0, 0, 0, 0)` without warping pixel scale (`test_d02` edge check) |
| **Antimeridian & Polar Policy** | Region-local projected tiles never trigger `EPSG:3857` +/-85 deg polar blowup; geographic bounds normalize East-positive longitude `[-180, 180)` |
