#include "tissue_core.hpp"
#include <algorithm>
#include <cmath>
#include <stdexcept>
namespace tissue {
// Cell centers, six face neighbors. One byte mask and four-byte BFS queue per
// voxel.
void assess_pores(const Config &c, Result &result) {
  const Point extent = {c.box_x, c.box_y, c.box_z};
  double pitch = c.r_min / 2;
  const size_t limit = size_t(c.pore_memory_mib) * 1024 * 1024 / 5;
  int n[3];
  size_t count = 0;
  do {
    for (int k = 0; k < 3; k++)
      n[k] = std::max(1, int(std::ceil(extent[k] / pitch)));
    const uint64_t total = uint64_t(n[0]) * n[1] * n[2];
    if (total <= limit) {
      count = size_t(total);
      break;
    }
    pitch *= 1.2;
  } while (true);
  Point step = {extent[0] / n[0], extent[1] / n[1], extent[2] / n[2]};
  std::vector<uint8_t> mask(count); // 0 pore, 1 solid, 2 accessible
  auto index = [&](int x, int y, int z) {
    return uint32_t((z * n[1] + y) * n[0] + x);
  };
  for (int z = 0; z < n[2]; z++)
    for (int y = 0; y < n[1]; y++)
      for (int x = 0; x < n[0]; x++) {
        double X = (x + .5) * step[0], Y = (y + .5) * step[1],
               Z = (z + .5) * step[2];
        mask[index(x, y, z)] =
            X < c.wall_side_mm || extent[0] - X < c.wall_side_mm ||
            Y < c.wall_side_mm || extent[1] - Y < c.wall_side_mm ||
            Z < c.wall_floor_mm || extent[2] - Z < c.wall_top_mm;
      }
  for (auto &s : result.stones) {
    int lo[3], hi[3];
    for (int k = 0; k < 3; k++) {
      lo[k] = std::max(0, int(std::floor((s[k] - s[3]) / step[k])));
      hi[k] = std::min(n[k] - 1, int(std::floor((s[k] + s[3]) / step[k])));
    }
    for (int z = lo[2]; z <= hi[2]; z++)
      for (int y = lo[1]; y <= hi[1]; y++)
        for (int x = lo[0]; x <= hi[0]; x++) {
          double a = (x + .5) * step[0] - s[0], b = (y + .5) * step[1] - s[1],
                 d = (z + .5) * step[2] - s[2];
          if (a * a + b * b + d * d <= s[3] * s[3])
            mask[index(x, y, z)] = 1;
        }
  }
  auto pores = std::count(mask.begin(), mask.end(), uint8_t(0));
  std::vector<uint32_t> queue;
  queue.reserve(count);
  auto enqueue = [&](uint32_t i) {
    if (!mask[i]) {
      mask[i] = 2;
      queue.push_back(i);
    }
  };
  if (c.wall_top_mm == 0)
    for (int y = 0; y < n[1]; y++)
      for (int x = 0; x < n[0]; x++)
        enqueue(index(x, y, n[2] - 1));
  const int plane = n[0] * n[1];
  for (size_t head = 0; head < queue.size(); head++) {
    int i = queue[head], x = i % n[0], y = (i / n[0]) % n[1];
    if (x)
      enqueue(i - 1);
    if (x + 1 < n[0])
      enqueue(i + 1);
    if (y)
      enqueue(i - n[0]);
    if (y + 1 < n[1])
      enqueue(i + n[0]);
    if (i >= plane)
      enqueue(i - plane);
    if (i + plane < int(count))
      enqueue(i + plane);
  }
  auto &stats = result.stats;
  stats["pore_voxels"] = double(pores);
  stats["pore_grid_voxels"] = double(count);
  stats["pore_voxel_pitch_mm"] = *std::max_element(step.begin(), step.end());
  stats["top_connected_pore_fraction"] =
      pores ? double(queue.size()) / pores : 0.;
  if (!pores)
    result.warnings.push_back("No pore voxels resolved.");
  if (stats["top_connected_pore_fraction"] < .9)
    result.warnings.push_back("Below 90% of resolved pore space reaches the "
                              "top; some pores may be sealed.");
}
} // namespace tissue
