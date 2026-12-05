#include "tissue_core.hpp"
#include <cmath>
#include <iostream>
int main() {
  using namespace tissue;
  if (lens(3, 1, 4) != 0 ||
      std::abs(lens(3, 1, 2) - 4 * 3.141592653589793 / 3) > 1e-12 ||
      std::abs(separation(1, 1, .2) - 1.2168) > .0001)
    return 1;
  Config c;
  c.box_x = c.box_y = c.box_z = 16;
  c.r_max = 2;
  c.max_stones = 12;
  auto p = pack(c), q = pack(c);
  if (p.stones.empty() || p.stones != q.stones ||
      p.stats.at("graph_components") != 1)
    return 2;
  std::cout << "Verified contact math, repeatability and wall connectivity for "
            << p.stones.size() << " stones\n";
}
