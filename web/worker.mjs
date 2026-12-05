import {pack} from "./core.mjs";

self.onmessage = async ({data:{id,config}}) => {
  try {
    const result = await pack(config);
    const buffers = Object.values(result).filter(ArrayBuffer.isView).map(a=>a.buffer);
    self.postMessage({id,result},buffers);
  } catch (err) {
    self.postMessage({id,error:String(err)});
  }
};
