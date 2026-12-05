#include "tissue_core.hpp"
#include <cstring>
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
namespace py = pybind11;
using namespace tissue;
template <class T> py::array_t<T> array(const std::vector<T> &v) {
  py::array_t<T> a(v.size());
  if (!v.empty())
    std::memcpy(a.mutable_data(), v.data(), v.size() * sizeof(T));
  return a;
}
py::dict packed(py::dict input) {
  Config c;
#define SET(type, name, initial)                                               \
  if (input.contains(#name))                                                   \
    c.name = input[#name].cast<type>();
  TISSUE_FIELDS(SET)
#undef SET
  Result r;
  {
    py::gil_scoped_release release;
    r = pack(c);
  }
  py::ssize_t n = r.stones.size();
  py::array_t<double> spheres({n, py::ssize_t(4)});
  static_assert(sizeof(Stone) == 4 * sizeof(double));
  if (n)
    std::memcpy(spheres.mutable_data(), r.stones.data(), n * sizeof(Stone));
  py::dict d;
  d["spheres"] = spheres;
  const char *names[] = {"x", "y", "z", "r"};
  for (int k = 0; k < 4; k++)
    d[names[k]] = spheres[py::make_tuple(
        py::slice(py::none(), py::none(), py::none()), k)];
  d["parent_id"] = array(r.parents);
  d["anchored_flag"] = array(r.anchored);
  d["wall_flags"] = array(r.flags);
  py::dict stats = py::cast(r.stats);
  stats["warnings"] = r.warnings;
  stats["stopping_reason"] = r.stop;
  stats["target_reached"] = py::none();
  stats["unreachable_ids_before_removal"] = py::list();
  if (r.stats.at("anchored_large_fraction") < 0)
    stats["anchored_large_fraction"] = py::none();
  py::list log;
  for (auto &row : r.log) {
    py::dict item;
    item["radius"] = row.radius;
    item["gain"] = row.gain;
    item["placed"] = row.placed;
    item["stop"] = row.stop;
    log.append(item);
  }
  stats["class_log"] = log;
  d["stats"] = stats;
  return d;
}
PYBIND11_MODULE(_core, m) {
  m.def("pack", &packed);
  m.def("lens", &lens);
  m.def("neck", &neck);
  m.def("separation", &separation);
  m.def("pcg_vector", [](uint32_t seed) {
    PCG32 rng(seed);
    std::vector<uint32_t> v(20);
    for (auto &x : v)
      x = rng.next();
    return array(v);
  });
}
