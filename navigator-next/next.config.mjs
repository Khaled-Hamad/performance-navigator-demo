const basePath = process.env.NAVIGATOR_BASE_PATH ?? "";

if (basePath && !/^\/[\w-]+(?:\/[\w-]+)*$/.test(basePath)) {
  throw new Error("NAVIGATOR_BASE_PATH must be a URL path such as /demo/next, with no trailing slash.");
}

export default {
  basePath,
  output: "export",
  trailingSlash: true,
};
