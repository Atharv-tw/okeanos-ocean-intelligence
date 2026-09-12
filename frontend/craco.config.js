// craco.config.js
const fs = require("fs");
const path = require("path");
require("dotenv").config();

/**
 * Put maplibre's worker somewhere the browser can actually fetch it.
 *
 * maplibre-gl 6 is ESM-only and resolves its worker as
 * `new URL("./maplibre-gl-worker.mjs", import.meta.url)`. Bundled by webpack,
 * `import.meta.url` is the *chunk's* URL under /static/js/, where no such file
 * is emitted - so the request 404s, the dev server answers with index.html, and
 * the browser rejects it: "Failed to load module script: non-JavaScript MIME
 * type text/html".
 *
 * The map still draws, which is why this went unnoticed: raster and image
 * sources are decoded on the main thread. Everything GeoJSON is tiled in the
 * worker, so the current and wind arrows, the domain mask, the domain outline
 * and the selected-point marker were all stuck at `isSourceLoaded() === false`
 * with their features parsed and never drawn.
 *
 * Copying the file into public/ and pointing `config.WORKER_URL` at it (see
 * src/index.js) fixes dev and production alike. Staged here rather than
 * committed so it can never drift from the installed version - the copies that
 * were committed had already drifted - and with no new dependency, since CI
 * installs with --frozen-lockfile.
 */
// Both files, not just the worker: maplibre-gl-worker.mjs is itself a module
// and its first line imports "./maplibre-gl-shared.mjs". Staging only the
// worker moves the 404 one level down and produces the identical MIME error.
const MAPLIBRE_WORKER_FILES = ["maplibre-gl-worker.mjs", "maplibre-gl-shared.mjs"];

function stageMaplibreWorker() {
  for (const name of MAPLIBRE_WORKER_FILES) {
    const from = path.resolve(__dirname, "node_modules/maplibre-gl/dist", name);
    const to = path.resolve(__dirname, "public", name);
    try {
      if (!fs.existsSync(from)) continue;
      const src = fs.readFileSync(from);
      if (fs.existsSync(to) && Buffer.compare(fs.readFileSync(to), src) === 0) continue;
      fs.writeFileSync(to, src);
    } catch (err) {
      console.warn(`[maplibre] could not stage ${name} into public/:`, err.message);
    }
  }
}

stageMaplibreWorker();

// Check if we're in development/preview mode (not production build)
// Craco sets NODE_ENV=development for start, NODE_ENV=production for build
const isDevServer = process.env.NODE_ENV !== "production";

// Environment variable overrides
const config = {
  enableHealthCheck: process.env.ENABLE_HEALTH_CHECK === "true",
};

function makeDevServerV5Compatible(devServerConfig) {
  const {
    https,
    onAfterSetupMiddleware,
    onBeforeSetupMiddleware,
    onListening,
    setupMiddlewares,
    ...compatibleConfig
  } = devServerConfig;

  compatibleConfig.server =
    typeof https === "object"
      ? { type: "https", options: https }
      : https
        ? "https"
        : "http";
  compatibleConfig.headers = {
    ...compatibleConfig.headers,
    "Cross-Origin-Resource-Policy": "same-origin",
  };

  if (onBeforeSetupMiddleware || setupMiddlewares) {
    compatibleConfig.setupMiddlewares = (middlewares, devServer) => {
      if (onBeforeSetupMiddleware) {
        onBeforeSetupMiddleware(devServer);
      }

      return setupMiddlewares
        ? setupMiddlewares(middlewares, devServer)
        : middlewares;
    };
  }

  compatibleConfig.onListening = (devServer) => {
    devServer.close ??= (callback) => devServer.stopCallback(callback);

    if (onListening) {
      onListening(devServer);
    }
    if (onAfterSetupMiddleware) {
      onAfterSetupMiddleware(devServer);
    }
  };

  return compatibleConfig;
}

// Conditionally load health check modules only if enabled
let WebpackHealthPlugin;
let setupHealthEndpoints;
let healthPluginInstance;

if (config.enableHealthCheck) {
  WebpackHealthPlugin = require("./plugins/health-check/webpack-health-plugin");
  setupHealthEndpoints = require("./plugins/health-check/health-endpoints");
  healthPluginInstance = new WebpackHealthPlugin();
}

let webpackConfig = {
  eslint: {
    configure: {
      extends: ["plugin:react-hooks/recommended"],
      rules: {
        "react-hooks/rules-of-hooks": "error",
        "react-hooks/exhaustive-deps": "warn",
      },
    },
  },
  webpack: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
    configure: (webpackConfig) => {

      // CI builds with CI=true, where every webpack warning is an error - which
      // is what stops an unused import or a bad hook dependency reaching main.
      // Two warnings come from inside node_modules, so they fail the build for
      // something nobody here can fix, and they have had the frontend job red.
      // Both are ignored *only* when they come from a dependency: the same
      // warning from our own source still fails, which is the whole point.
      webpackConfig.ignoreWarnings = [
        ...(webpackConfig.ignoreWarnings || []),
        // @mediapipe/tasks-vision points at .js.map files it does not ship.
        (warning) => /Failed to parse source map/.test(warning.message || ""),
        // A dependency assembles a require() argument at runtime.
        (warning) =>
          /the request of a dependency is an expression/.test(warning.message || "") &&
          /node_modules/.test(
            warning.module?.resource || warning.module?.identifier?.() || "",
          ),
      ];

      // Add ignored patterns to reduce watched directories
        webpackConfig.watchOptions = {
          ...webpackConfig.watchOptions,
          ignored: [
            '**/node_modules/**',
            '**/.git/**',
            '**/build/**',
            '**/dist/**',
            '**/coverage/**',
        ],
      };

      // Add health check plugin to webpack if enabled
      if (config.enableHealthCheck && healthPluginInstance) {
        webpackConfig.plugins.push(healthPluginInstance);
      }
      return webpackConfig;
    },
  },
};

webpackConfig.devServer = (devServerConfig) => {
  // Add health check endpoints if enabled
  if (config.enableHealthCheck && setupHealthEndpoints && healthPluginInstance) {
    const originalSetupMiddlewares = devServerConfig.setupMiddlewares;

    devServerConfig.setupMiddlewares = (middlewares, devServer) => {
      // Call original setup if exists
      if (originalSetupMiddlewares) {
        middlewares = originalSetupMiddlewares(middlewares, devServer);
      }

      // Setup health endpoints
      setupHealthEndpoints(devServer, healthPluginInstance);

      return middlewares;
    };
  }

  return devServerConfig;
};

// Wrap with visual edits (automatically adds babel plugin, dev server, and overlay in dev mode)
if (isDevServer) {
  try {
    const { withVisualEdits } = require("@emergentbase/visual-edits/craco");
    webpackConfig = withVisualEdits(webpackConfig);
  } catch (err) {
    if (err.code === 'MODULE_NOT_FOUND' && err.message.includes('@emergentbase/visual-edits/craco')) {
      console.warn(
        "[visual-edits] @emergentbase/visual-edits not installed — visual editing disabled."
      );
    } else {
      throw err;
    }
  }
}

const configureDevServer = webpackConfig.devServer;
webpackConfig.devServer = (devServerConfig) =>
  makeDevServerV5Compatible(configureDevServer(devServerConfig));

module.exports = webpackConfig;
