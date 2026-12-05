import {createHash} from "node:crypto";
import {pack} from "./core.mjs";
const result = await pack(JSON.parse(process.argv[2]));
const bytes = Buffer.alloc(38*result.x.length);
for (let i=0;i<result.x.length;i++) {
  let off=38*i;
  for (const k of ["x","y","z","r"]) off=bytes.writeDoubleLE(result[k][i],off);
  off=bytes.writeInt32LE(result.parent_id[i],off);
  bytes[off++]=result.anchored_flag[i];
  bytes[off]=result.wall_flags[i];
}
console.log(createHash("sha256").update(bytes).digest("hex"));
