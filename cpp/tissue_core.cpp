#include "tissue_core.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <unordered_map>

namespace tissue {
constexpr double pi = 0x1.921fb54442d18p+1;
double vol(double r) { return (4 * pi / 3) * r * r * r; }
double sq(double x) { return x * x; }
double cap(double r, double h) { return pi * h * h * (3 * r - h) / 3; }
PCG32::PCG32(uint32_t seed) {
  next();
  state += seed;
  next();
}
uint32_t PCG32::next() {
  auto old = state;
  state = old * 6364136223846793005ULL + 109ULL;
  uint32_t x = uint32_t(((old >> 18) ^ old) >> 27), shift = uint32_t(old >> 59);
  return (x >> shift) | (x << ((-shift) & 31));
}
Point PCG32::direction() {
  for (;;) {
    Point p = {2 * uniform() - 1, 2 * uniform() - 1, 2 * uniform() - 1};
    double n = sq(p[0]) + sq(p[1]) + sq(p[2]);
    if (n > 0 && n <= 1) {
      double l = std::sqrt(n);
      for (auto &v : p)
        v /= l;
      return p;
    }
  }
}
double lens(double R, double r, double d) {
  if (d >= R + r)
    return 0;
  if (d <= std::abs(R - r))
    return vol(std::min(R, r));
  return pi * sq(R + r - d) * (d * d + 2 * d * (R + r) - 3 * sq(R - r)) /
         (12 * d);
}
double neck(double R, double r, double d) {
  if (d <= std::abs(R - r) || d >= R + r)
    return 0;
  return std::sqrt(std::max(0., (sq(R + r) - d * d) * (d * d - sq(R - r)))) / d;
}
double separation(double R, double r, double fraction) {
  double lo = std::abs(R - r), hi = R + r,
         target = vol(std::min(R, r)) * fraction;
  for (int i = 0; i < 40; i++) {
    double mid = (lo + hi) * .5;
    if (lens(R, r, mid) > target)
      lo = mid;
    else
      hi = mid;
  }
  return hi;
}
double height(double r, double fraction) {
  double lo = 0, hi = 2 * r;
  for (int i = 0; i < 40; i++) {
    double h = (lo + hi) * .5;
    if (cap(r, h) < fraction * vol(r))
      lo = h;
    else
      hi = h;
  }
  return (lo + hi) * .5;
}
void validate(const Config &c) {
#define CHECK(type, name, initial)                                             \
  if (!std::isfinite(double(c.name)))                                          \
    throw std::invalid_argument(#name " must be finite");
  TISSUE_FIELDS(CHECK)
#undef CHECK
  if (!(c.box_x > 2 * c.wall_side_mm && c.box_y > 2 * c.wall_side_mm &&
        c.box_z > c.wall_floor_mm + c.wall_top_mm &&
        std::max({c.box_x, c.box_y, c.box_z}) <= 350 && c.wall_side_mm >= .4 &&
        c.wall_floor_mm >= .4 && (c.wall_top_mm == 0 || c.wall_top_mm >= .4) &&
        c.r_max >= c.r_min && c.r_min >= .2 && c.r_max <= 350 &&
        c.neck_min >= .4 && c.overlap_min >= 0 &&
        c.overlap_min <= c.overlap_mode && c.overlap_mode <= c.overlap_max &&
        c.overlap_max <= 1 && c.overlap_max > 0 && c.class_ratio > 0 &&
        c.class_ratio < 1 && c.radius_noise >= 0 && c.radius_noise < 1 &&
        c.target_solid_fraction > 0 && c.target_solid_fraction <= 1 &&
        c.anchor_fraction >= 0 && c.anchor_fraction <= 1 &&
        c.large_stone_threshold > 0 && c.large_stone_threshold <= 1 &&
        c.saturation_gain >= 0 && c.time_budget_s >= 0 && c.max_stones > 0 &&
        c.max_stones <= 1000000 && c.max_triangles_estimate >= 24 &&
        c.pore_memory_mib >= 1 && c.pore_memory_mib <= 256))
    throw std::invalid_argument(
        "invalid dimensions, contact parameters or resource limits");
}
// Hash only for lookup; visit xyz cells lexicographically and IDs in insertion
// order.
struct Grid {
  double size;
  std::unordered_map<uint64_t, std::vector<int>> cells;
  static uint64_t key(int x, int y, int z) {
    return (uint64_t(x) << 40) | (uint64_t(y) << 20) | uint64_t(z);
  }
  int cell(double x) const { return std::max(0, int(std::floor(x / size))); }
  void add(const Stone &s, int i) {
    cells[key(cell(s[0]), cell(s[1]), cell(s[2]))].push_back(i);
  }
  template <class F> bool visit(const Stone &s, F f) const {
    double reach = size + s[3];
    for (int x = cell(s[0] - reach); x <= cell(s[0] + reach); ++x)
      for (int y = cell(s[1] - reach); y <= cell(s[1] + reach); ++y)
        for (int z = cell(s[2] - reach); z <= cell(s[2] + reach); ++z) {
          auto it = cells.find(key(x, y, z));
          if (it != cells.end())
            for (int i : it->second)
              if (!f(i))
                return false;
        }
    return true;
  }
};
struct Contact {
  int id;
  double fraction, diam, loss;
};
struct Fit {
  std::vector<Contact> hits;
  int count = 0, parent = -2;
  uint8_t flags = 0;
  double loss = 0;
};
struct State {
  const Config &c;
  PCG32 rng;
  Result out;
  Grid grid;
  double box, estimated;
  int large = 0, anchors = 0, triangles = 24;
  State(const Config &config)
      : c(config), rng(c.seed), grid{c.r_max * (1 + c.radius_noise), {}},
        box(c.box_x * c.box_y * c.box_z),
        estimated(box - (c.box_x - 2 * c.wall_side_mm) *
                            (c.box_y - 2 * c.wall_side_mm) *
                            (c.box_z - c.wall_floor_mm - c.wall_top_mm)) {}
  bool inspect(const Stone &s, Fit &fit) const {
    double r = s[3];
    if (s[0] < 0 || s[0] > c.box_x || s[1] < 0 || s[1] > c.box_y || s[2] < 0 ||
        s[2] > c.box_z)
      return false;
    auto contact = [&](int id, double v, double ref, double patch) {
      double f = v / ref;
      if (f > c.overlap_max + 1e-12 || f + 1e-12 < c.overlap_min)
        return false;
      fit.loss += v;
      fit.hits.push_back({id, f, patch, v});
      if (patch >= c.neck_min) {
        ++fit.count;
        if (id < 0)
          fit.flags |= uint8_t(1u << (-1 - id));
        else if (fit.parent == -2)
          fit.parent = id;
      }
      return true;
    };
    double clearance[] = {
        s[2] - c.wall_floor_mm,          s[0] - c.wall_side_mm,
        c.box_x - c.wall_side_mm - s[0], s[1] - c.wall_side_mm,
        c.box_y - c.wall_side_mm - s[1], c.box_z - c.wall_top_mm - s[2]};
    for (int j = 0; j < (c.wall_top_mm > 0 ? 6 : 5); j++) {
      double h = std::min(2 * r, r - clearance[j]);
      if (h <= 0)
        continue;
      if (!contact(-1 - j, cap(r, h), vol(r), 2 * std::sqrt(h * (2 * r - h))))
        return false;
    }
    if (!c.wall_top_mm)
      fit.loss += cap(r, std::max(0., r - clearance[5]));
    bool valid = grid.visit(s, [&](int id) {
      auto &p = out.stones[id];
      double R = p[3];
      double ds = sq(s[0] - p[0]) + sq(s[1] - p[1]) + sq(s[2] - p[2]);
      if (ds >= sq(R + r))
        return true;
      double d = std::sqrt(ds);
      // Clearance beyond either surface is shared by both stones. Test the
      // exact pair threshold (a single global clearance cutoff would reject
      // mixed radii).
      double v = lens(R, r, d), small = vol(std::min(R, r));
      if (v > (c.overlap_max + 1e-12) * small ||
          v < (c.overlap_min - 1e-12) * small)
        return false;
      if (d - R < separation(R, r, c.overlap_max) - R - 1e-10)
        return false;
      return contact(id, v, small, neck(R, r, d));
    });
    if (fit.flags)
      fit.parent = -1;
    return valid && fit.count &&
           (r < c.large_stone_threshold * c.r_max ||
            anchors + int(bool(fit.flags)) + 1e-12 >=
                c.anchor_fraction * (large + 1));
  }
  void accept(const Stone &s, const Fit &f) {
    int id = int(out.stones.size());
    grid.add(s, id);
    out.stones.push_back(s);
    out.parents.push_back(f.parent);
    out.flags.push_back(f.flags);
    out.anchored.push_back(bool(f.flags));
    estimated += vol(s[3]) - f.loss;
    if (s[3] >= c.large_stone_threshold * c.r_max) {
      ++large;
      anchors += bool(f.flags);
    }
    triangles += s[3] >= 2 ? 1280 : 320;
  }
  void audit() {
    // Rebuild spatial contacts from scratch; DSU includes one common wall
    // vertex.
    int n = int(out.stones.size());
    std::vector<int> roots(n + 1);
    std::iota(roots.begin(), roots.end(), 0);
    auto root = [&](int i) {
      while (roots[i] != i) {
        i = roots[i] = roots[roots[i]];
      }
      return i;
    };
    State check(c);
    std::vector<bool> support(n);
    double fs = 0, ns = 0, fmax = 0, weight = 0, ds = 0;
    int edges = 0;
    bool narrow = false;
    for (int i = 0; i < n; i++) {
      auto &s = out.stones[i];
      Fit f;
      if (!check.inspect(s, f) || f.flags != out.flags[i])
        throw std::logic_error("invalid contact graph");
      for (auto &e : f.hits) {
        ++edges;
        fs += e.fraction;
        ns += e.diam;
        fmax = std::max(fmax, e.fraction);
        narrow |= e.diam < .4;
        if (e.diam < c.neck_min)
          continue;
        roots[root(i)] = root(e.id < 0 ? n : e.id);
        if (e.id == -1 || (e.id >= 0 && out.stones[e.id][2] < s[2]))
          support[i] = true;
        if (e.id >= 0 && out.stones[e.id][2] > s[2])
          support[e.id] = true;
      }
      ds += vol(s[3]) * 2 * s[3];
      weight += vol(s[3]);
      check.accept(s, f);
    }
    for (int i = 0; i < n; i++)
      if (root(i) != root(n))
        throw std::logic_error("unreachable stone");
    out.stats = {
        {"seed", c.seed},
        {"sphere_count", double(n)},
        {"boundary_volume_mm3", box},
        {"expected_material_fraction", estimated / box},
        {"estimated_solid_volume_mm3", estimated},
        {"target_solid_fraction", c.target_solid_fraction},
        {"graph_components", 1},
        {"stones_removed", 0},
        {"anchored_large_fraction", large ? double(anchors) / large : -1},
        {"supported_percent",
         n ? 100. * std::count(support.begin(), support.end(), true) / n : 0},
        {"mean_overlap_fraction", edges ? fs / edges : 0},
        {"max_overlap_fraction", fmax},
        {"mean_neck_diameter_mm", edges ? ns / edges : 0},
        {"volume_weighted_diameter_mm", weight ? ds / weight : 0},
        {"triangles_estimate", double(triangles)}};
    if (estimated / box < c.target_solid_fraction)
      out.warnings.push_back("Packing estimate below target.");
    if (narrow)
      out.warnings.push_back("Incidental neck below 0.4 mm line width.");
    if (n >= 3000)
      out.warnings.push_back(
          "Large stone count: mesh generation may be expensive.");
    if (triangles > 2000000)
      out.warnings.push_back(
          "Multi-million triangle mesh may exceed slicer memory.");
    if (std::any_of(out.stones.begin(), out.stones.end(),
                    [](auto &s) { return s[3] > 5; }))
      out.warnings.push_back("TPU bridging risk: diameter above 10 mm.");
    out.warnings.push_back(
        "Side-wall attachments can sag; supports inside pores may be trapped.");
  }
};
// A frozen jittered lattice per class permits reproducible rescans. Keep the
// best 32768 feasible candidates; streaming bounds workspace even at small
// pitches.
struct Candidate {
  Stone stone;
  int contacts;
  uint32_t tie;
  uint64_t index;
};
struct Better {
  bool operator()(const Candidate &a, const Candidate &b) const {
    if (a.contacts != b.contacts)
      return a.contacts > b.contacts;
    if (a.tie != b.tie)
      return a.tie < b.tie;
    return a.index < b.index;
  }
};
Result pack(const Config &c) {
  validate(c);
  State st(c);
  using Clock = std::chrono::steady_clock;
  auto start = Clock::now();
  auto expired = [&] {
    return c.time_budget_s > 0 &&
           std::chrono::duration<double>(Clock::now() - start).count() >=
               c.time_budget_s;
  };
  // A plane is the infinite-parent limit and gives the widest admissible patch.
  double h = height(1., std::min(.5, c.overlap_max));
  double minimum = c.neck_min / (2 * std::sqrt(h * (2 - h)));
  double last = std::max(c.r_min, minimum);
  if (c.r_min < minimum)
    st.out.warnings.push_back(
        "Minimum radius raised to the exact planar contact-patch limit.");
  if (last > c.r_max)
    st.out.stop = "no_printable_radius";
  auto budget = [&](double r) {
    if (st.estimated / st.box >= c.target_solid_fraction &&
        c.target_solid_fraction < 1)
      return std::string("estimated_target");
    if (int(st.out.stones.size()) >= c.max_stones)
      return std::string("max_stones");
    if (st.triangles + (r >= 2 ? 1280 : 320) > c.max_triangles_estimate)
      return std::string("max_triangles_estimate");
    if (expired())
      return std::string("time_budget_s");
    return std::string();
  };
  for (double radius = c.r_max; st.out.stop.empty();
       radius = std::max(last, radius * c.class_ratio)) {
    auto first = st.out.stones.size();
    double before = st.estimated;
    uint32_t class_seed = st.rng.next();
    bool exhausted = false;
    int nx = int(std::ceil(c.box_x / radius)),
        ny = int(std::ceil(c.box_y / radius)),
        nz = int(std::ceil(c.box_z / radius));
    while (st.out.stop.empty() && !exhausted) {
      st.out.stop = budget(std::max(last, radius * (1 - c.radius_noise)));
      if (!st.out.stop.empty())
        break;
      PCG32 stream(class_seed);
      std::vector<Candidate> queue;
      uint64_t index = 0;
      for (int z = 0; z < nz && st.out.stop.empty(); z++)
        for (int y = 0; y < ny && st.out.stop.empty(); y++)
          for (int x = 0; x < nx; x++, index++) {
            if ((index & 255) == 0 && expired()) {
              st.out.stop = "time_budget_s";
              break;
            }
            Point dir = stream.direction();
            double jitter = .49 * stream.uniform();
            Stone s = {
                (x + .5 + jitter * dir[0]) * c.box_x / nx,
                (y + .5 + jitter * dir[1]) * c.box_y / ny,
                (z + .5 + jitter * dir[2]) * c.box_z / nz,
                std::max(last, radius * (1 + c.radius_noise *
                                                 (2 * stream.uniform() - 1)))};
            uint32_t tie = stream.next();
            Fit f;
            if (!st.inspect(s, f))
              continue;
            Candidate trial{s, f.count, tie, index};
            if (queue.size() == 32768) {
              if (!Better{}(trial, queue.front()))
                continue;
              std::pop_heap(queue.begin(), queue.end(), Better{});
              queue.pop_back();
            }
            queue.push_back(trial);
            std::push_heap(queue.begin(), queue.end(), Better{});
          }
      if (!st.out.stop.empty())
        break;
      std::sort(queue.begin(), queue.end(), Better{});
      exhausted = true;
      for (const auto &candidate : queue) {
        st.out.stop = budget(candidate.stone[3]);
        if (!st.out.stop.empty())
          break;
        Fit f;
        if (st.inspect(candidate.stone, f)) {
          st.accept(candidate.stone, f);
          exhausted = false;
        }
      }
    }
    double gain = (st.estimated - before) / st.box;
    if (st.out.stop.empty() && radius == last)
      st.out.stop = "all_classes_finished";
    if (st.out.stop.empty() && gain < c.saturation_gain)
      st.out.stop = "saturation_gain";
    st.out.log.push_back(
        {radius, gain, int(st.out.stones.size() - first),
         st.out.stop.empty() ? "lattice_exhausted" : st.out.stop});
  }
  st.audit();
  st.out.stats["minimum_connectable_radius_mm"] = minimum;
  st.out.stats["effective_r_min"] = last;
  st.out.stats["estimated_target_reached"] =
      st.estimated / st.box >= c.target_solid_fraction;
  if (c.pore_check)
    assess_pores(c, st.out);
  return st.out;
}
} // namespace tissue
