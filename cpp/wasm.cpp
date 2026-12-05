#include "tissue_core.hpp"
#include <emscripten/bind.h>
using emscripten::val;
using namespace tissue;
template <class T> val copy_array(const char *type, const std::vector<T> &v) {
  if (v.empty())
    return val::global(type).new_(0);
  return val::global(type).new_(
      val(emscripten::typed_memory_view(v.size(), v.data())));
}
val packed(val input) {
  Config c;
#define SET(type, name, initial)                                               \
  if (!input[#name].isUndefined())                                             \
    c.name = input[#name].as<type>();
  TISSUE_FIELDS(SET)
#undef SET
  auto r = pack(c);
  val out = val::object(), stats = val::object(), log = val::array(),
      warnings = val::array();
  const char *names[] = {"x", "y", "z", "r"};
  std::vector<double> column(r.stones.size());
  for (int k = 0; k < 4; k++) {
    for (size_t i = 0; i < column.size(); i++)
      column[i] = r.stones[i][k];
    out.set(names[k], copy_array("Float64Array", column));
  }
  out.set("parent_id", copy_array("Int32Array", r.parents));
  out.set("anchored_flag", copy_array("Uint8Array", r.anchored));
  out.set("wall_flags", copy_array("Uint8Array", r.flags));
  for (const auto &[key, v] : r.stats)
    stats.set(key, v);
  if (r.stats.at("anchored_large_fraction") < 0)
    stats.set("anchored_large_fraction", val::null());
  for (const auto &w : r.warnings)
    warnings.call<void>("push", w);
  for (const auto &row : r.log) {
    val item = val::object();
    item.set("radius", row.radius);
    item.set("gain", row.gain);
    item.set("placed", row.placed);
    item.set("stop", row.stop);
    log.call<void>("push", item);
  }
  stats.set("warnings", warnings);
  stats.set("class_log", log);
  stats.set("stopping_reason", r.stop);
  stats.set("target_reached", val::null());
  stats.set("unreachable_ids_before_removal", val::array());
  out.set("stats", stats);
  return out;
}
EMSCRIPTEN_BINDINGS(tissue) { emscripten::function("pack", &packed); }
