#pragma once
#include <array>
#include <cstdint>
#include <map>
#include <string>
#include <vector>

namespace tissue {
using Stone = std::array<double, 4>;
using Point = std::array<double, 3>;
// One schema shared by native, pybind11 and WebAssembly.
// clang-format off
#define TISSUE_FIELDS(F) \
  F(double, box_x, 101.6) \
  F(double, box_y, 101.6) \
  F(double, box_z, 101.6) \
  F(uint32_t, seed, 1) \
  F(double, r_min, .75) \
  F(double, r_max, 12) \
  F(double, class_ratio, .8) \
  F(double, overlap_min, .03) \
  F(double, overlap_mode, .08) \
  F(double, overlap_max, .2) \
  F(double, neck_min, 1) \
  F(double, radius_noise, .1) \
  F(double, anchor_fraction, .3) \
  F(double, large_stone_threshold, .5) \
  F(double, wall_side_mm, 1.2) \
  F(double, wall_floor_mm, 1.5) \
  F(double, wall_top_mm, 0) \
  F(double, target_solid_fraction, .75) \
  F(double, saturation_gain, .002) \
  F(int, max_stones, 20000) \
  F(int, max_triangles_estimate, 4000000) \
  F(double, time_budget_s, 0) \
  F(int, pore_check, 0) \
  F(int, pore_memory_mib, 32)
// clang-format on
struct Config {
#define FIELD(type, name, initial) type name = initial;
  TISSUE_FIELDS(FIELD)
#undef FIELD
};
struct ClassLog {
  double radius, gain;
  int placed;
  std::string stop;
};
struct Result {
  std::vector<Stone> stones;
  std::vector<int32_t> parents;
  std::vector<uint8_t> flags, anchored;
  std::map<std::string, double> stats;
  std::vector<ClassLog> log;
  std::vector<std::string> warnings;
  std::string stop;
};
class PCG32 {
  uint64_t state = 0;

public:
  explicit PCG32(uint32_t seed);
  uint32_t next();
  double uniform() { return double(next()) * 0x1p-32; }
  Point direction();
};
double lens(double R, double r, double d);
double neck(double R, double r, double d);
double separation(double R, double r, double fraction);
Result pack(const Config &);
void assess_pores(const Config &, Result &);
} // namespace tissue
