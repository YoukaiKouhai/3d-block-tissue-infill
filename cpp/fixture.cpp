// Native parity probe: fixture output is a little-endian stream of <4diBB
// records.
#include "tissue_core.hpp"
#include <cstring>
#include <fstream>
#include <stdexcept>
template <class T> void le(std::ostream &out, T value) {
  uint64_t bits = 0;
  if constexpr (sizeof(T) == 8) {
    std::memcpy(&bits, &value, 8);
  } else {
    bits = static_cast<uint32_t>(value);
  }
  for (size_t i = 0; i < sizeof(T); ++i)
    out.put(static_cast<char>(bits >> (8 * i)));
}
int main(int argc, char **argv) {
  if (argc < 2)
    return 1;
  tissue::Config c;
  for (int i = 2; i < argc; i++) {
    std::string arg = argv[i];
    auto pos = arg.find('=');
    auto key = arg.substr(0, pos);
    auto v = std::stod(arg.substr(pos + 1));
#define SET(type, name, initial)                                               \
  if (key == #name) {                                                          \
    c.name = static_cast<type>(v);                                             \
    continue;                                                                  \
  }
    TISSUE_FIELDS(SET)
#undef SET
    throw std::invalid_argument("unknown fixture field: " + key);
  }
  auto r = tissue::pack(c);
  std::ofstream out(argv[1], std::ios::binary);
  for (size_t i = 0; i < r.stones.size(); ++i) {
    for (double v : r.stones[i])
      le(out, v);
    le(out, r.parents[i]);
    le(out, r.anchored[i]);
    le(out, r.flags[i]);
  }
  return out.good() ? 0 : 2;
}
