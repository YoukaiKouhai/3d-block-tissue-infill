export async function runtime() {
  const url = new URL(
    import.meta.env.BASE_URL + "manifold/manifold.js",
    location.origin,
  );
  const { default: factory } = await import(/* @vite-ignore */ url.href);
  const md = await factory({ locateFile: (name) => new URL(name, url).href });
  md.setup();
  return md;
}
